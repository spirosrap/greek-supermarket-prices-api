"""Collect a fixed sample of packaged products from My Market's public pages."""

from datetime import date, datetime, timezone
from html.parser import HTMLParser
import json
from urllib.robotparser import RobotFileParser
from zoneinfo import ZoneInfo

from .ab import Candidate, Quote, _price_cents
from .http import SourceHTTP, SourceUnavailable, USER_AGENT


ORIGIN = "https://www.mymarket.gr"
# Each offer is for one package. Keep variable-weight items out of this sample.
PACKAGES = {
    "234001": "barilla-zymarika-spaghetti-no5-500gr",
    "117221": "fage-total-straggisto-giaourti-2-lipara-200gr",
    "119234": "total-giaourti-2-lipara-choris-laktozi-200gr-3tem",
}


class StructuredData(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_json = False
        self.blocks = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.in_json = dict(attrs).get("type", "").lower() == "application/ld+json"

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_json = False

    def handle_data(self, data):
        if self.in_json:
            self.blocks.append(data)


def read_package(raw: bytes, sku: str, url: str, observed_at: str) -> Quote:
    parser = StructuredData()
    parser.feed(raw.decode("utf-8"))
    parser.close()
    products = []
    for block in parser.blocks:
        doc = json.loads(block)
        nodes = doc.get("@graph", [doc]) if isinstance(doc, dict) else doc
        if isinstance(nodes, list):
            products.extend(n for n in nodes if isinstance(n, dict) and n.get("@type") == "Product"
                            and n.get("url") == url and str(n.get("sku")) == sku)
    if len(products) != 1:
        raise SourceUnavailable(f"My Market package {sku} was missing or ambiguous")
    product = products[0]
    name = product.get("name")
    offer = product.get("offers")
    if (not isinstance(name, str) or not name.strip() or not isinstance(offer, dict)
            or offer.get("@type") != "Offer" or offer.get("url") != url
            or offer.get("priceCurrency") != "EUR"):
        raise SourceUnavailable(f"My Market package {sku} had an invalid offer")
    availability = str(offer.get("availability")).removeprefix("https://schema.org/")
    if availability not in {"InStock", "OutOfStock"}:
        raise SourceUnavailable(f"My Market package {sku} had unknown availability")
    expiry = offer.get("priceValidUntil")
    observed = datetime.fromisoformat(observed_at).astimezone(ZoneInfo("Europe/Athens"))
    if expiry is not None and date.fromisoformat(expiry) < observed.date():
        raise SourceUnavailable(f"My Market package {sku} had an expired offer")
    return Quote("mymarket", sku, name.strip(), _price_cents(offer.get("price")),
                 "EUR", "package", url, observed_at, availability == "InStock")


def collect_mymarket(http: SourceHTTP) -> Candidate:
    robots = RobotFileParser()
    robots.parse(http.get(ORIGIN + "/robots.txt", limit=200_000).decode("utf-8").splitlines())
    observed_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    quotes = []
    for sku, slug in PACKAGES.items():
        url = f"{ORIGIN}/{slug}"
        if not robots.can_fetch(USER_AGENT, url):
            raise SourceUnavailable("My Market robots policy excludes a sample page")
        quotes.append(read_package(http.get(url, limit=2_000_000), sku, url, observed_at))
    return Candidate("mymarket", "retailer_storefront", ORIGIN, "pilot_sample",
                     "mymarket:packaged-staples:v1", observed_at, None, len(PACKAGES), tuple(quotes))
