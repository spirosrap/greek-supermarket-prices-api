"""Anonymous Sklavenitis category-page collector with sitemap coverage checks."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from html import unescape
from html.parser import HTMLParser
import json
from math import ceil
import re
from typing import Callable
from urllib.parse import quote, urljoin, urlparse
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

from .ab import Candidate, Quote
from .http import SourceHTTP, SourceUnavailable, USER_AGENT
from .sklavenitis import DISPLAY_PRICE, ROBOT_URL, SKU


ORIGIN = "https://www.sklavenitis.gr"
HUB_PREVIEW = ORIGIN + "/ajax/Atcom.Sites.Yoda.Components.HubInfo.PreviewHubCatalogue/"
# Public region links on the anonymous eMarket welcome page (not delivery postcodes).
HUBS = {"attica": (1, "Πειραιά"), "thessaloniki": (7, "Θεσσαλονίκης"),
        "patras": (14, "Πάτρας"), "larissa": (12, "Λάρισας"),
        "ioannina": (16, "Ιωαννίνων")}
SITEMAP_INDEX = ORIGIN + "/sitemap/Products/sitemap_index.xml"
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
SITEMAP_CHILD = re.compile(r"/sitemap/Products/[0-9]+\.xml\Z")
CARD_START = re.compile(r"<div\s+data-plugin-product=")
TITLE = re.compile(r'<h4 class="product__title">\s*<a href="([^"]+)">([^<]+)</a>')
NEXT_PAGE = re.compile(r'<section class="pagination go-next" data-pg="([0-9]+)"')
PAGE_COUNT = re.compile(r'<span class="current-page">\s*([0-9.]+) από τα ([0-9.]+) προϊόντα\s*</span>')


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


class _HubLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[int] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        value = dict(attrs).get("data-plugin-previewhub")
        if tag != "a" or not value:
            return
        try:
            data = json.loads(value)
        except ValueError as exc:
            raise SourceUnavailable("Sklavenitis region preview changed shape") from exc
        if data.get("url") == urlparse(HUB_PREVIEW).path and type(data.get("hubID")) is int:
            self.ids.add(data["hubID"])


def select_hub(http: SourceHTTP, robots: RobotFileParser, hub: str) -> tuple[str, list[str]]:
    if hub not in HUBS:
        raise ValueError("Unknown Sklavenitis public region")
    hub_id, expected_name = HUBS[hub]
    preview_url = f"{HUB_PREVIEW}?hubID={hub_id}"
    if not all(robots.can_fetch(USER_AGENT, url) for url in (ORIGIN + "/", preview_url,
                                                            ORIGIN + "/katigories/")):
        raise SourceUnavailable("Sklavenitis robots policy excludes region selection")
    links = _HubLinks()
    links.feed(http.get(ORIGIN + "/", limit=500_000).decode("utf-8"))
    if hub_id not in links.ids:
        raise SourceUnavailable("Sklavenitis public region link is unavailable")
    try:
        response = json.loads(http.post_empty(preview_url, {
            "X-Requested-With": "XMLHttpRequest", "X-UserFlow-New": "true",
            "Referer": ORIGIN + "/",
        }))
    except (ValueError, UnicodeDecodeError) as exc:
        raise SourceUnavailable("Sklavenitis region preview response changed shape") from exc
    if response != {"url": "/katigories/"}:
        raise SourceUnavailable("Sklavenitis region preview response changed shape")
    page = http.get(ORIGIN + "/katigories/", limit=1_000_000).decode("utf-8")
    if not re.search(r'mainNav__subtitle[^>]*>\s*' + re.escape(expected_name) + r'\s*</p>', page):
        raise SourceUnavailable("Sklavenitis selected region could not be verified")
    # Use this hub's own category menu for its inventory. A different hub can
    # list products absent from the default snapshot.
    cards = re.split(r'<div class="categories_item">', page)[1:]
    categories = []
    for card in cards:
        match = re.search(r'<a href="/([a-z0-9-]+)/', card)
        if not match:
            raise SourceUnavailable("Sklavenitis regional category menu changed shape")
        categories.append(match.group(1))
    if not 1 <= len(categories) <= 40 or len(categories) != len(set(categories)):
        raise SourceUnavailable("Sklavenitis regional category inventory changed shape")
    return f"sklavenitis_hub_{hub_id}", sorted(categories)


@dataclass(frozen=True)
class ListingPage:
    quotes: tuple[Quote, ...]
    listed_skus: tuple[str, ...]
    next_page: int | None
    displayed_count: int | None = None
    total_count: int | None = None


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
            name = unescape(item["item_name"]).strip()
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
        href = unescape(title.group(1))
        parsed_href = urlparse(href)
        if (not href.startswith("/") or href.startswith("//") or parsed_href.scheme
                or parsed_href.netloc or parsed_href.query or parsed_href.fragment):
            raise SourceUnavailable("Sklavenitis category product URL changed shape")
        product_url = urljoin(page_url, quote(href, safe="/%"))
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
    counts = PAGE_COUNT.findall(html)
    if len(counts) > 1:
        raise SourceUnavailable("Sklavenitis category has ambiguous item count")
    displayed = total = None
    if counts:
        displayed, total = (int(value.replace(".", "")) for value in counts[0])
        if not len(listed) <= displayed <= total <= 30_000:
            raise SourceUnavailable("Sklavenitis category item count is invalid")
    return ListingPage(tuple(quotes), tuple(listed), next_pages[0] if next_pages else None,
                       displayed, total)


def collect_sklavenitis(http: SourceHTTP,
                        progress: Callable[[int, int, str], None] | None = None,
                        hub: str | None = None) -> Candidate:
    robots = RobotFileParser()
    robots.parse(http.get(ROBOT_URL, limit=200_000).decode("utf-8").splitlines())
    if hub:
        context, categories = select_hub(http, robots, hub)
        sitemap_urls = None
    else:
        context = "anonymous_default"
        sitemap_urls = discover_product_urls(http, robots)
        categories = sorted({urlparse(url).path.strip("/").split("/")[0] for url in sitemap_urls})
    if not 1 <= len(categories) <= 40:
        raise SourceUnavailable("Sklavenitis category inventory changed shape")
    by_sku: dict[str, Quote | None] = {}
    catalogue_urls: set[str] = set()
    observed_at = _utc_now()
    for category_index, category in enumerate(categories, 1):
        page = 1
        listed_in_category = 0
        declared_total: int | None = None
        while True:
            if page > 200:
                raise SourceUnavailable("Sklavenitis category exceeded 200 pages")
            page_url = ORIGIN + "/" + category + "/" + (f"?pg={page}" if page > 1 else "")
            if not robots.can_fetch(USER_AGENT, page_url):
                raise SourceUnavailable("Sklavenitis robots policy excludes a category page")
            raw = http.get(page_url, limit=3_000_000)
            observed_at = _utc_now()
            try:
                listing = parse_listing_page(raw, page_url, observed_at)
            except SourceUnavailable as exc:
                raise SourceUnavailable(f"{exc} at {page_url}") from exc
            if hub:
                listed_in_category += len(listing.listed_skus)
                if listing.total_count is None or listing.displayed_count != listed_in_category:
                    raise SourceUnavailable("Sklavenitis regional category item count changed shape")
                if declared_total is not None and listing.total_count != declared_total:
                    raise SourceUnavailable("Sklavenitis regional category item total changed during collection")
                declared_total = listing.total_count
                if (listing.next_page is None) != (listed_in_category == declared_total):
                    raise SourceUnavailable("Sklavenitis regional category pagination is incomplete")
            if len(listing.listed_skus) != len(set(listing.listed_skus)):
                raise SourceUnavailable("Sklavenitis category page repeats a SKU")
            quote_by_sku = {quote.sku: quote for quote in listing.quotes}
            for sku in listing.listed_skus:
                quote = quote_by_sku.get(sku)
                if quote and hub:
                    quote = replace(quote, context=context)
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
    missing_urls = sitemap_urls - catalogue_urls if sitemap_urls is not None else set()
    if missing_urls:
        raise SourceUnavailable(f"Sklavenitis categories missed {len(missing_urls)} sitemap URLs")
    quotes = tuple(sorted((quote for quote in by_sku.values() if quote), key=lambda q: q.sku))
    if len(quotes) < ceil(len(by_sku) * 0.98):
        raise SourceUnavailable("Sklavenitis categories omitted too many visible prices")
    selection_key = f"sklavenitis:hub:{hub}" if hub else "sklavenitis:all-top-categories"
    return Candidate("sklavenitis", "retailer_storefront",
                     ORIGIN + "/katigories/" if hub else SITEMAP_INDEX,
                     "storefront_categories_unverified", selection_key,
                     observed_at, len(sitemap_urls) if sitemap_urls is not None else None,
                     len(by_sku), quotes)
