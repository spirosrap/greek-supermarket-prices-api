"""Anonymous Sklavenitis category-page collector with sitemap coverage checks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
import json
from math import ceil
import re
from typing import Callable
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

from .ab import Candidate, Quote
from .http import SourceHTTP, SourceUnavailable, USER_AGENT
from .sklavenitis import DISPLAY_PRICE, ROBOT_URL


ORIGIN = "https://www.sklavenitis.gr"
SITEMAP_INDEX = ORIGIN + "/sitemap/Products/sitemap_index.xml"
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
SITEMAP_CHILD = re.compile(r"/sitemap/Products/[0-9]+\.xml\Z")
CARD_START = re.compile(r"<div\s+data-plugin-product=")
TITLE = re.compile(r'<h4 class="product__title">\s*<a href="([^"]+)">([^<]+)</a>')
NEXT_PAGE = re.compile(r'<section class="pagination go-next" data-pg="([0-9]+)"')
# Colour and scent variants append a lowercase suffix to the numeric product code.
SKU = re.compile(r"[0-9]{5,12}[a-z]{0,24}\Z")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _xml_locations(raw: bytes, kind: str) -> list[str]:
    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError as exc:
        raise SourceUnavailable("Sklavenitis sitemap is invalid XML") from exc
    xpath = "s:sitemap/s:loc" if kind == "index" else "s:url/s:loc"
    return [node.text.strip() for node in root.findall(xpath, NS) if node.text]


def _product_url(url: str) -> bool:
    parsed = urlparse(url)
    return (parsed.scheme == "https" and parsed.netloc == "www.sklavenitis.gr"
            and parsed.path.endswith("/") and len(parsed.path.strip("/").split("/")) >= 3
            and not parsed.query and not parsed.fragment)


def discover_product_urls(http: SourceHTTP, robots: RobotFileParser) -> set[str]:
    if not robots.can_fetch(USER_AGENT, SITEMAP_INDEX):
        raise SourceUnavailable("Sklavenitis robots policy excludes the product sitemap")
    children = _xml_locations(http.get(SITEMAP_INDEX, limit=1_000_000), "index")
    if (not 1 <= len(children) <= 20 or len(children) != len(set(children))
            or any(urlparse(url).scheme != "https" or urlparse(url).netloc != "www.sklavenitis.gr"
                   or not SITEMAP_CHILD.fullmatch(urlparse(url).path) for url in children)):
        raise SourceUnavailable("Sklavenitis sitemap index changed shape")
    urls: set[str] = set()
    for child in children:
        if not robots.can_fetch(USER_AGENT, child):
            raise SourceUnavailable("Sklavenitis robots policy excludes a product sitemap")
        found = _xml_locations(http.get(child, limit=3_000_000), "products")
        if not found or len(found) > 2_000 or any(not _product_url(url) for url in found):
            raise SourceUnavailable("Sklavenitis product sitemap changed shape")
        urls.update(found)
        if len(urls) > 30_000:
            raise SourceUnavailable("Sklavenitis sitemap exceeds the safety limit")
    return urls


class _CardAttributes(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.cards: list[dict[str, str | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        item = dict(attrs)
        if tag == "div" and "data-plugin-product" in item:
            self.cards.append(item)


@dataclass(frozen=True)
class ListingPage:
    quotes: tuple[Quote, ...]
    listed_skus: tuple[str, ...]
    next_page: int | None


def _cents(value: object) -> int:
    try:
        price = Decimal(str(value).replace(",", "."))
    except (InvalidOperation, ValueError) as exc:
        raise SourceUnavailable("Sklavenitis listing price is invalid") from exc
    cents = price * 100
    if not price.is_finite() or price <= 0 or price > 10_000 or cents != cents.to_integral_value():
        raise SourceUnavailable("Sklavenitis listing price is outside accepted range")
    return int(cents)


def parse_listing_page(raw: bytes, page_url: str, observed_at: str) -> ListingPage:
    try:
        html = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SourceUnavailable("Sklavenitis category page is not UTF-8") from exc
    parser = _CardAttributes()
    parser.feed(html)
    starts = list(CARD_START.finditer(html))
    if len(starts) != len(parser.cards) or not 1 <= len(starts) <= 48:
        raise SourceUnavailable("Sklavenitis category cards changed shape")
    quotes: list[Quote] = []
    listed: list[str] = []
    for i, card in enumerate(parser.cards):
        segment = html[starts[i].start():starts[i + 1].start() if i + 1 < len(starts) else len(html)]
        try:
            product = json.loads(card["data-plugin-product"])
            event = json.loads(card["data-plugin-analyticsimpressions"])["Call"]
            item = event["ecommerce"]["items"][0]
            sku = product["sku"]
            name = item["item_name"].strip()
            stock = product["stock"]["available"]
            not_buyable = product["notBuyable"]
        except (KeyError, IndexError, TypeError, AttributeError, ValueError) as exc:
            raise SourceUnavailable("Sklavenitis category metadata changed shape") from exc
        if (not isinstance(sku, str) or not SKU.fullmatch(sku) or item.get("item_id") != sku
                or not isinstance(name, str) or not name or type(not_buyable) is not bool
                or isinstance(stock, bool) or not isinstance(stock, (int, float))):
            raise SourceUnavailable("Sklavenitis category product fields changed shape")
        title = TITLE.search(segment)
        if title is None:
            raise SourceUnavailable("Sklavenitis category product URL is missing")
        product_url = urljoin(page_url, title.group(1))
        if not _product_url(product_url):
            raise SourceUnavailable("Sklavenitis category product URL changed shape")
        listed.append(sku)
        displayed = DISPLAY_PRICE.findall(segment)
        if len(displayed) > 1:
            raise SourceUnavailable("Sklavenitis category product has ambiguous prices")
        if not displayed:
            continue
        unit = displayed[0][1].strip()
        if not unit or len(unit) > 40:
            raise SourceUnavailable("Sklavenitis category price unit is invalid")
        quotes.append(Quote("sklavenitis", sku, name, _cents(displayed[0][0]), "EUR", unit,
                            product_url, observed_at, not not_buyable and stock > 0))
    next_pages = [int(value) for value in NEXT_PAGE.findall(html)]
    if len(next_pages) > 1:
        raise SourceUnavailable("Sklavenitis category has ambiguous next page")
    return ListingPage(tuple(quotes), tuple(listed), next_pages[0] if next_pages else None)


def collect_sklavenitis(http: SourceHTTP,
                        progress: Callable[[int, int, str], None] | None = None) -> Candidate:
    robots = RobotFileParser()
    robots.parse(http.get(ROBOT_URL, limit=200_000).decode("utf-8").splitlines())
    sitemap_urls = discover_product_urls(http, robots)
    categories = sorted({urlparse(url).path.strip("/").split("/")[0] for url in sitemap_urls})
    if not 1 <= len(categories) <= 40:
        raise SourceUnavailable("Sklavenitis category inventory changed shape")
    by_sku: dict[str, Quote | None] = {}
    catalogue_urls: set[str] = set()
    observed_at = _utc_now()
    for category_index, category in enumerate(categories, 1):
        page = 1
        while True:
            if page > 100:
                raise SourceUnavailable("Sklavenitis category exceeded 100 pages")
            page_url = ORIGIN + "/" + category + "/" + (f"?pg={page}" if page > 1 else "")
            if not robots.can_fetch(USER_AGENT, page_url):
                raise SourceUnavailable("Sklavenitis robots policy excludes a category page")
            raw = http.get(page_url, limit=3_000_000)
            observed_at = _utc_now()
            listing = parse_listing_page(raw, page_url, observed_at)
            if len(listing.listed_skus) != len(set(listing.listed_skus)):
                raise SourceUnavailable("Sklavenitis category page repeats a SKU")
            quote_by_sku = {quote.sku: quote for quote in listing.quotes}
            for sku in listing.listed_skus:
                quote = quote_by_sku.get(sku)
                if sku in by_sku:
                    previous = by_sku[sku]
                    if previous is None or quote is None or (previous.name, previous.price_cents,
                            previous.price_unit, previous.source_url, previous.available) != (
                            quote.name, quote.price_cents, quote.price_unit, quote.source_url,
                            quote.available):
                        raise SourceUnavailable("Sklavenitis category pages disagree for a SKU")
                else:
                    by_sku[sku] = quote
                if quote:
                    catalogue_urls.add(quote.source_url)
            if len(by_sku) > 30_000:
                raise SourceUnavailable("Sklavenitis catalogue exceeds the safety limit")
            if listing.next_page is None:
                break
            if listing.next_page != page + 1:
                raise SourceUnavailable("Sklavenitis pagination changed shape")
            page = listing.next_page
        if progress:
            progress(category_index, len(categories), category)
    missing_urls = sitemap_urls - catalogue_urls
    if missing_urls:
        raise SourceUnavailable(f"Sklavenitis categories missed {len(missing_urls)} sitemap URLs")
    quotes = tuple(sorted((quote for quote in by_sku.values() if quote), key=lambda q: q.sku))
    if len(quotes) < ceil(len(by_sku) * 0.98):
        raise SourceUnavailable("Sklavenitis categories omitted too many visible prices")
    return Candidate("sklavenitis", "retailer_storefront", SITEMAP_INDEX,
                     "storefront_categories_unverified", "sklavenitis:all-top-categories",
                     observed_at, len(sitemap_urls), len(by_sku), quotes)
