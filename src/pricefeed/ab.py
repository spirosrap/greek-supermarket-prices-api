"""AB Vasilopoulos public sitemap and storefront price adapter."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from gzip import decompress
from hashlib import sha256
from math import ceil
import re
from typing import Callable
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

from .http import SourceHTTP, SourceUnavailable, USER_AGENT


ROBOT_URL = "https://www.ab.gr/robots.txt"
SITEMAP_INDEX = "https://www.ab.gr/sitemapgr/delhaizesitemapindex.xml"
GRAPHQL_URL = "https://www.ab.gr/api/v1/"
QUERY = """query GetProductsDetails($productCodes:[String!]!, $lang:String!, $inStockOnly:Boolean!) {
  products(productIds:$productCodes, lang:$lang, inStockOnly:$inStockOnly) {
    products {
      code name url available manufacturerName stock { inStock }
      price { value currencyIso unit discountedPriceFormatted showStrikethroughPrice }
      potentialPromotions {
        promotionTypeCode redemptionLevel qualifyingCount freeCount percentageDiscount
        toDisplay restrictionType memberAccountId points priceToBurn fromDate toDate simplePromotionMessage
      }
    }
  }
}"""
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
CODE_PATTERN = re.compile(r"/p/([0-9]{5,12})/?$")


@dataclass(frozen=True)
class Quote:
    retailer: str
    sku: str
    name: str
    price_cents: int
    currency: str
    price_unit: str
    source_url: str
    observed_at: str
    available: bool = True
    context: str = "anonymous_default"
    manufacturer: str | None = None


@dataclass(frozen=True)
class Candidate:
    retailer: str
    source_kind: str
    source_ref: str
    scope: str
    selection_key: str
    observed_at: str
    discovered_count: int | None
    requested_count: int
    quotes: tuple[Quote, ...]


def _locations(raw: bytes) -> list[str]:
    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError as exc:
        raise SourceUnavailable("Retailer sitemap is invalid XML") from exc
    return [node.text.strip() for node in root.findall("s:sitemap/s:loc", NS)
            + root.findall("s:url/s:loc", NS) if node.text]


def _approved_sitemap(url: str) -> bool:
    parsed = urlparse(url)
    return (parsed.scheme == "https" and parsed.netloc == "www.ab.gr"
            and parsed.path.startswith("/sitemapgr/") and parsed.path.endswith(".xml.gz"))


def discover_product_urls(http: SourceHTTP) -> dict[str, str]:
    robots = RobotFileParser()
    robots.parse(http.get(ROBOT_URL, limit=200_000).decode("utf-8").splitlines())
    if not all(robots.can_fetch(USER_AGENT, url) for url in (SITEMAP_INDEX, GRAPHQL_URL)):
        raise SourceUnavailable("Retailer robots policy does not allow this collection path")
    sitemap_urls = _locations(http.get(SITEMAP_INDEX, limit=1_000_000))
    if not sitemap_urls or len(sitemap_urls) > 20 or not all(map(_approved_sitemap, sitemap_urls)):
        raise SourceUnavailable("Retailer sitemap index changed unexpectedly")
    products: dict[str, str] = {}
    for sitemap_url in sitemap_urls:
        if not robots.can_fetch(USER_AGENT, sitemap_url):
            raise SourceUnavailable("Retailer robots policy excludes a sitemap")
        compressed = http.get(sitemap_url, limit=8_000_000)
        try:
            xml = decompress(compressed)
        except (OSError, EOFError) as exc:
            raise SourceUnavailable("Retailer sitemap is not valid gzip") from exc
        if len(xml) > 60_000_000:
            raise SourceUnavailable("Retailer sitemap exceeds the safety limit")
        for url in _locations(xml):
            parsed = urlparse(url)
            match = CODE_PATTERN.search(parsed.path)
            if parsed.scheme != "https" or parsed.netloc != "www.ab.gr" or not match:
                continue
            products.setdefault(match.group(1), url)
    if not products:
        raise SourceUnavailable("Retailer sitemap listed no product pages")
    return products


def _price_cents(value: object) -> int:
    try:
        price = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise SourceUnavailable("Retailer price was invalid") from exc
    cents = price * 100
    if not price.is_finite() or price <= 0 or price > 10_000 or cents != cents.to_integral_value():
        raise SourceUnavailable("Retailer price was outside the accepted range or precision")
    return int(cents)


def _one_pack_price(price: dict, promotions: list, observed_at: str) -> int | None:
    base = _price_cents(price.get("value"))
    strike = price.get("showStrikethroughPrice")
    label = price.get("discountedPriceFormatted")
    if label is None:
        return base if strike is False else None
    if not isinstance(label, str):
        return None
    amount = re.fullmatch(r"€\s*((?:\d{1,3}(?:\.\d{3})+|\d+),\d{2})", label.strip())
    if not amount:
        return None
    displayed = int(amount[1].replace(".", "").replace(",", ""))
    if displayed == base:
        return base
    if not 0 < displayed < base or not promotions:
        return None

    # The crossed-out amount is a base price. The lower display price can also
    # belong to a member or multi-buy offer, so check the terms for one pack.
    observed = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
    today = observed.astimezone(ZoneInfo("Europe/Athens")).date()
    unverified = False
    for promo in promotions:
        if promo.get("toDisplay") is False:
            continue
        try:
            if promo.get("fromDate") and datetime.strptime(promo["fromDate"], "%d/%m/%y").date() > today:
                continue
            if promo.get("toDate") and datetime.strptime(promo["toDate"], "%d/%m/%y").date() < today:
                continue
        except (TypeError, ValueError):
            unverified = True
            continue
        if (promo.get("redemptionLevel") == "MEMBER" or promo.get("memberAccountId")
                or (promo.get("qualifyingCount") or 0) > 1 or promo.get("freeCount")
                or promo.get("points") or promo.get("priceToBurn")):
            continue
        unverified = True
        if (promo.get("toDisplay") is not True or promo.get("redemptionLevel") != "MASS"
                or promo.get("qualifyingCount") != 1 or promo.get("restrictionType")):
            continue
        if promo.get("promotionTypeCode") == "BuyXGetPercentageOffAllProductsPromotion":
            rate = promo.get("percentageDiscount")
            if isinstance(rate, (int, float)) and 0 < rate <= 100:
                payable = Decimal(base) * (1 - Decimal(str(rate)) / 100)
                if displayed == payable.quantize(Decimal(1), rounding=ROUND_HALF_UP):
                    return displayed
        # AB also describes cash savings in its customer-facing one-item terms.
        saving = re.fullmatch(r"Προσφορά για όλους:\s*Κερδίζεις\s+(\d+(?:[,.]\d{1,2})?)\s*€\s+με κάθε προϊόν",
                              promo.get("simplePromotionMessage") or "", re.IGNORECASE)
        if saving and base - _price_cents(saving[1].replace(",", ".")) == displayed:
            return displayed
    # Use the regular price only when every reduction was explicitly conditional or inactive.
    return None if unverified else base


def _quote(row: dict, source_url: str, observed_at: str) -> Quote | None:
    sku = str(row.get("code", ""))
    if not CODE_PATTERN.search("/p/" + sku):
        raise SourceUnavailable("Retailer product ID was invalid")
    name = row.get("name")
    price = row.get("price")
    if not isinstance(name, str) or not name.strip() or not isinstance(price, dict):
        raise SourceUnavailable("Retailer product name or price was missing")
    if price.get("currencyIso") != "EUR":
        raise SourceUnavailable("Retailer price currency was not EUR")
    unit = price.get("unit")
    if not isinstance(unit, str) or not unit.strip() or len(unit) > 40:
        raise SourceUnavailable("Retailer price unit was missing")
    manufacturer = row.get("manufacturerName")
    if manufacturer is not None and (not isinstance(manufacturer, str) or len(manufacturer) > 160):
        raise SourceUnavailable("Retailer manufacturer name was invalid")
    cents = _one_pack_price(price, row.get("potentialPromotions") or [], observed_at)
    if cents is None:
        return None
    available = row.get("available") is True and (row.get("stock") or {}).get("inStock") is True
    return Quote("ab", sku, name.strip(), cents,
                 "EUR", unit.strip(), source_url, observed_at, available,
                 manufacturer=manufacturer.strip() if manufacturer else None)


def collect_ab(http: SourceHTTP, max_products: int | None = 24, batch_size: int = 12,
               progress: Callable[[int, int], None] | None = None) -> Candidate:
    if not (1 <= batch_size <= 25) or (max_products is not None and not 1 <= max_products <= 200):
        raise ValueError("Collection allows samples of 1-200 products in batches of 1-25")
    product_urls = discover_product_urls(http)
    all_codes = sorted(product_urls, key=lambda code: sha256(code.encode()).digest())
    full = max_products is None
    if full and len(all_codes) > 25_000:
        raise SourceUnavailable("Retailer sitemap exceeds the full-collection safety limit")
    selected = sorted(all_codes if full else all_codes[:max_products])
    if not full and len(selected) < max_products:
        raise SourceUnavailable("Retailer sitemap has fewer products than requested")
    observed_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    quotes: dict[str, Quote] = {}
    for offset in range(0, len(selected), batch_size):
        batch = selected[offset:offset + batch_size]
        payload = {"operationName": "GetProductsDetails", "query": QUERY,
                   "variables": {"productCodes": batch, "lang": "gr", "inStockOnly": False}}
        result = http.post_json(GRAPHQL_URL, payload, "GetProductsDetails")
        observed_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        if result.get("errors"):
            raise SourceUnavailable("Retailer product request returned GraphQL errors")
        rows = (result.get("data") or {}).get("products")
        rows = rows.get("products") if isinstance(rows, dict) else None
        if not isinstance(rows, list):
            raise SourceUnavailable("Retailer product request changed shape")
        for row in rows:
            if not isinstance(row, dict) or str(row.get("code")) not in product_urls:
                raise SourceUnavailable("Retailer returned an unexpected product")
            sku = str(row["code"])
            if sku not in batch or sku in quotes:
                raise SourceUnavailable("Retailer returned a duplicate or unrequested product")
            if row.get("price") is None:
                continue
            quote = _quote(row, product_urls[sku], observed_at)
            if quote is not None:
                quotes[sku] = quote
        if progress:
            progress(min(offset + len(batch), len(selected)), len(selected))
    if len(quotes) < max(1, ceil(len(selected) * 0.9)):
        raise SourceUnavailable(f"Only {len(quotes)} of {len(selected)} products had valid prices")
    scope = "storefront_sitemap_unverified" if full else "pilot_sample"
    selection_key = "ab:sitemap-all" if full else f"ab:sitemap-hash-sample:{max_products}"
    return Candidate("ab", "retailer_storefront", GRAPHQL_URL, scope,
                     selection_key, observed_at,
                     len(product_urls), len(selected), tuple(quotes[sku] for sku in sorted(quotes)))
