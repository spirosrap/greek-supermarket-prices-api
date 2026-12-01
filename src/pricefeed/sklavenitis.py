"""One-product, non-publishing Sklavenitis storefront diagnostic."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
import json
import re
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

from .http import SourceHTTP, SourceUnavailable, USER_AGENT


ROBOT_URL = "https://www.sklavenitis.gr/robots.txt"
SKU = re.compile(r"[0-9]{5,12}[a-z]{0,24}\Z")
DISPLAY_PRICE = re.compile(
    r'<div\s+class="price"\s+data-price="[^"]+"[^>]*>\s*'
    r'([0-9]+,[0-9]{2})\s*€\s*<span>\s*/([^<]+)</span>',
    re.IGNORECASE,
)


class _ProductAttributes(HTMLParser):
    def __init__(self):
        super().__init__()
        self.products: list[dict] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        raw = dict(attrs).get("data-plugin-product")
        if raw is not None:
            try:
                product = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise SourceUnavailable("Sklavenitis product metadata is invalid") from exc
            if not isinstance(product, dict):
                raise SourceUnavailable("Sklavenitis product metadata changed shape")
            self.products.append(product)


def parse_product(raw: bytes, url: str, observed_at: str) -> dict:
    try:
        html = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SourceUnavailable("Sklavenitis product page is not UTF-8") from exc
    parser = _ProductAttributes()
    parser.feed(html)
    if len(parser.products) != 1:
        raise SourceUnavailable("Sklavenitis product page did not contain one product")
    product = parser.products[0]
    sku = product.get("sku")
    unit = product.get("unitDisplay")
    stock = product.get("stock")
    if (not isinstance(sku, str) or not SKU.fullmatch(sku)
            or not isinstance(unit, str) or not unit.strip()
            or not isinstance(stock, dict) or type(product.get("notBuyable")) is not bool
            or not isinstance(stock.get("available"), (int, float))):
        raise SourceUnavailable("Sklavenitis product fields changed shape")

    marker = "window.dataLayer.push("
    events = []
    cursor = 0
    while (cursor := html.find(marker, cursor)) != -1:
        cursor += len(marker)
        try:
            event, _ = json.JSONDecoder().raw_decode(html[cursor:].lstrip())
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("event") == "view_item":
            events.append(event)
    if len(events) != 1:
        raise SourceUnavailable("Sklavenitis page did not contain one product price event")
    ecommerce = events[0].get("ecommerce")
    if not isinstance(ecommerce, dict) or ecommerce.get("currency") != "EUR":
        raise SourceUnavailable("Sklavenitis price currency is unavailable")
    items = ecommerce.get("items")
    if not isinstance(items, list) or len(items) != 1 or not isinstance(items[0], dict):
        raise SourceUnavailable("Sklavenitis price event changed shape")
    item = items[0]
    if (item.get("item_id") != sku or not isinstance(item.get("item_name"), str)
            or not item["item_name"].strip()):
        raise SourceUnavailable("Sklavenitis price event does not match product")
    def price_cents(value: object) -> int:
        try:
            price = Decimal(str(value).replace(",", "."))
        except (InvalidOperation, ValueError) as exc:
            raise SourceUnavailable("Sklavenitis product price is invalid") from exc
        cents = price * 100
        if not price.is_finite() or price <= 0 or price > 10_000 or cents != cents.to_integral_value():
            raise SourceUnavailable("Sklavenitis product price is outside accepted range")
        return int(cents)

    displayed = DISPLAY_PRICE.findall(html)
    if len(displayed) > 1:
        raise SourceUnavailable("Sklavenitis page has ambiguous displayed prices")
    displayed_cents = price_cents(displayed[0][0]) if displayed else None
    displayed_unit = displayed[0][1].strip() if displayed else None
    if displayed and not displayed_unit:
        raise SourceUnavailable("Sklavenitis displayed price unit is missing")
    return {
        "retailer": "sklavenitis", "sku": sku, "name": item["item_name"].strip(),
        "price_cents": displayed_cents, "currency": "EUR", "price_unit": displayed_unit,
        "analytics_price_cents": price_cents(item.get("price")),
        "selection_step": product.get("step"), "selection_unit": unit.strip(),
        "available": not product["notBuyable"] and stock["available"] > 0,
        "source_url": url, "observed_at": observed_at, "context": "anonymous_default",
    }


def probe_product(http: SourceHTTP, url: str) -> dict:
    parsed = urlparse(url)
    if (parsed.scheme != "https" or parsed.netloc != "www.sklavenitis.gr"
            or not parsed.path.endswith("/") or parsed.query or parsed.fragment):
        raise ValueError("Expected a public Sklavenitis product URL")
    robots = RobotFileParser()
    robots.parse(http.get(ROBOT_URL, limit=200_000).decode("utf-8").splitlines())
    if not robots.can_fetch(USER_AGENT, url):
        raise SourceUnavailable("Sklavenitis robots policy excludes this page")
    raw = http.get(url, limit=1_000_000)
    observed_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return parse_product(raw, url, observed_at)
