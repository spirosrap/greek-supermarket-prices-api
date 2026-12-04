from __future__ import annotations

from contextlib import closing
from contextlib import redirect_stderr
from contextlib import redirect_stdout
import csv
from datetime import datetime, timedelta, timezone
from dataclasses import replace
from gzip import compress
from html import escape
from http.server import ThreadingHTTPServer
import json
import io
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import urlopen
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pricefeed.ab import Candidate, Quote, _one_pack_price, collect_ab
from pricefeed.api import make_handler, parse_source_product_id, serve, source_quote
from pricefeed.cli import main
from pricefeed.coverage import _keys, _numbers, _pack_signature, audit_capture, review_queue
from pricefeed.feed import import_csv
from pricefeed.group_review import group_review_queue, read_group_rejections
from pricefeed.group_pages import _gtins, check_group_pages, read_group_queue, sample_group_queue
from pricefeed.groups import load_product_groups
from pricefeed.http import SourceHTTP, SourceUnavailable
from pricefeed.regional import combine_regional_audits
from pricefeed.sklavenitis import parse_product
from pricefeed.sklavenitis_catalog import collect_sklavenitis, parse_listing_page
from pricefeed.storage import SCHEMA, compare_snapshots, latest, list_quotes, open_db, publish, search_quotes


NOW = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def candidate(count: int, selection: str = "sample:3") -> Candidate:
    quotes = tuple(Quote("ab", str(10000 + i), f"Item {i}", 100 + i, "EUR", "piece",
                         f"https://www.ab.gr/el/eshop/example/p/{10000 + i}", NOW)
                   for i in range(count))
    return Candidate("ab", "retailer_storefront", "https://www.ab.gr/api/v1/",
                     "pilot_sample", selection, NOW, 100, 3, quotes)


class FakeAB:
    def get(self, url: str, limit: int = 0) -> bytes:
        if url.endswith("robots.txt"):
            return b"User-agent: *\nAllow: /\n"
        if url.endswith("sitemapindex.xml"):
            return (b'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    b'<sitemap><loc>https://www.ab.gr/sitemapgr/one.xml.gz</loc></sitemap></sitemapindex>')
        if url.endswith("one.xml.gz"):
            xml = (b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                   b'<url><loc>https://www.ab.gr/el/eshop/a/p/10001</loc></url>'
                   b'<url><loc>https://www.ab.gr/el/eshop/b/p/10002</loc></url></urlset>')
            return compress(xml)
        raise AssertionError(url)

    def post_json(self, url: str, payload: dict, operation: str, limit: int = 0) -> dict:
        self.product_ids = payload["variables"]["productCodes"]
        return {"data": {"products": {"products": [
            {"code": "10001", "name": "  Γάλα  ", "available": True, "stock": {"inStock": True},
             "manufacturerName": "TEST BRAND",
             "price": {"value": 1.2, "currencyIso": "EUR", "unit": "Κομμάτι", "showStrikethroughPrice": False}},
            {"code": "10002", "name": "Τυρί", "available": True, "stock": {"inStock": False},
             "price": {"value": 2.45, "currencyIso": "EUR", "unit": "Κιλό", "showStrikethroughPrice": False}},
        ]}}}


def skl_card(sku: str, name: str, path: str, displayed: str, unit: str,
             analytics: float, *, available: bool = True, data_price: str | None = None) -> str:
    product = {"sku": sku, "unitDisplay": "γρ." if unit == "κιλό" else unit,
               "step": 1300 if unit == "κιλό" else 1, "notBuyable": not available,
               "stock": {"available": 10 if available else 0}}
    event = {"Call": {"event": "view_item_list", "ecommerce": {"items": [
        {"item_id": sku, "item_name": name, "price": analytics}]}}}
    return (f'<div data-plugin-product="{escape(json.dumps(product))}" '
            f'data-plugin-analyticsimpressions="{escape(json.dumps(event))}">'
            f'<h4 class="product__title"><a href="{path}">{name}</a></h4>'
            f'<div class="main-price"><div class="price" data-price="{data_price or displayed}">'
            f'{displayed} €<span>/{unit}</span></div></div></div>')


class FakeSklavenitis:
    def __init__(self, *, missing: bool = False, conflict: bool = False):
        self.missing = missing
        self.conflict = conflict

    def get(self, url: str, limit: int = 0) -> bytes:
        root = "https://www.sklavenitis.gr"
        if url.endswith("/robots.txt"):
            return b"User-agent: *\nAllow: /\n"
        if url.endswith("/sitemap/Products/sitemap_index.xml"):
            return (f'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    f'<sitemap><loc>{root}/sitemap/Products/1.xml</loc></sitemap></sitemapindex>').encode()
        if url.endswith("/sitemap/Products/1.xml"):
            paths = ["/foods/cat/a-12345/", "/foods/cat/b-12346/", "/drinks/cat/c-12347/"]
            return ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    + ''.join(f'<url><loc>{root}{path}</loc></url>' for path in paths)
                    + '</urlset>').encode()
        if url == root + "/foods/":
            return (skl_card("12345", "Banana", "/foods/cat/a-12345/", "1,88", "κιλό", 2.44)
                    + ('' if self.missing else '<section class="pagination go-next" data-pg="2"></section>')).encode()
        if url == root + "/foods/?pg=2":
            return (skl_card("12345", "Banana", "/foods/cat/a-12345/",
                             "1,89" if self.conflict else "1,88", "κιλό", 2.44)
                    + skl_card("12346", "Honey", "/foods/cat/b-12346/", "8,60", "τεμ.", 8.60)).encode()
        if url == root + "/drinks/":
            return skl_card("12347", "Milk", "/drinks/cat/c-12347/", "1,86", "συσκ.",
                            1.86, data_price="1,55").encode()
        raise AssertionError(url)


class AdapterTests(unittest.TestCase):
    def test_sklavenitis_probe_reads_product_event_and_stock(self):
        product = {"sku": "1645325", "unitDisplay": "τεμ.", "notBuyable": True,
                   "stock": {"available": 0}}
        event = {"event": "view_item", "ecommerce": {"currency": "EUR", "items": [
            {"item_id": "1645325", "item_name": "Γιαούρτι 240g", "price": 1.68}]}}
        html = (f'<div data-plugin-product="{escape(json.dumps(product))}"></div>'
                f'<script>window.dataLayer.push({json.dumps(event)});</script>').encode()
        quote = parse_product(html, "https://www.sklavenitis.gr/example/", NOW)
        self.assertEqual((quote["sku"], quote["price_cents"], quote["price_unit"],
                          quote["analytics_price_cents"], quote["available"]),
                         ("1645325", None, None, 168, False))
        banana = {"sku": "1168271", "unitDisplay": "γρ.", "step": 1300,
                  "notBuyable": False, "stock": {"available": 31200}}
        banana_event = {"event": "view_item", "ecommerce": {"currency": "EUR", "items": [
            {"item_id": "1168271", "item_name": "Μπανάνες", "price": 2.44}]}}
        banana_html = (f'<div data-plugin-product="{escape(json.dumps(banana))}"></div>'
                       '<div class="main-price"><div class="price" data-price="1,88">'
                       '1,88 €<span>/κιλό</span></div></div>'
                       f'<script>window.dataLayer.push({json.dumps(banana_event)});</script>').encode()
        banana_quote = parse_product(banana_html, "https://www.sklavenitis.gr/example/", NOW)
        self.assertEqual((banana_quote["price_cents"], banana_quote["price_unit"],
                          banana_quote["analytics_price_cents"], banana_quote["selection_step"],
                          banana_quote["selection_unit"], banana_quote["available"]),
                         (188, "κιλό", 244, 1300, "γρ.", True))
        discounted = banana_html.replace(
            'data-price="1,88">1,88 €<span>/κιλό'.encode(),
            'data-price="1,55">1,86 €<span>/συσκ.'.encode(),
        ).replace(b'"price": 2.44', b'"price": 1.86')
        discounted_quote = parse_product(discounted, "https://www.sklavenitis.gr/example/", NOW)
        self.assertEqual((discounted_quote["price_cents"], discounted_quote["price_unit"],
                          discounted_quote["analytics_price_cents"]), (186, "συσκ.", 186))
        event["ecommerce"]["items"][0]["item_id"] = "9999999"
        invalid = (f'<div data-plugin-product="{escape(json.dumps(product))}"></div>'
                   f'<script>window.dataLayer.push({json.dumps(event)});</script>').encode()
        with self.assertRaisesRegex(SourceUnavailable, "does not match"):
            parse_product(invalid, "https://www.sklavenitis.gr/example/", NOW)

    def test_sklavenitis_categories_collect_visible_prices_and_deduplicate_pages(self):
        candidate = collect_sklavenitis(FakeSklavenitis())
        self.assertEqual((candidate.discovered_count, candidate.requested_count,
                          len(candidate.quotes), candidate.scope),
                         (3, 3, 3, "storefront_categories_unverified"))
        quotes = {quote.sku: quote for quote in candidate.quotes}
        self.assertEqual((quotes["12345"].price_cents, quotes["12345"].price_unit,
                          quotes["12347"].price_cents, quotes["12347"].price_unit),
                         (188, "κιλό", 186, "συσκ."))

    def test_sklavenitis_product_probe_accepts_colour_variant_sku(self):
        product = {"sku": "1342866white", "unitDisplay": "τεμ.", "notBuyable": False,
                   "stock": {"available": 24}}
        event = {"event": "view_item", "ecommerce": {"currency": "EUR", "items": [
            {"item_id": "1342866white", "item_name": "MR PENCIL Μολύβια Λευκά 6τεμ",
             "price": 1.20}]}}
        html = (f'<div data-plugin-product="{escape(json.dumps(product))}"></div>'
                '<div class="price" data-price="1,20">1,20 €<span>/τεμ.</span></div>'
                f'<script>window.dataLayer.push({json.dumps(event)});</script>').encode()
        quote = parse_product(html, "https://www.sklavenitis.gr/chartopoleio/example/", NOW)
        self.assertEqual((quote["sku"], quote["price_cents"]), ("1342866white", 120))

    def test_sklavenitis_listing_accepts_variant_sku(self):
        path = "/chartopoleio/molivia/mr-pencil-white-1342866/"
        page = skl_card("1342866white", "MR PENCIL Μολύβια Λευκά", path,
                        "1,20", "τεμ.", 1.20).encode()
        listing = parse_listing_page(page, "https://www.sklavenitis.gr/chartopoleio/", NOW)
        self.assertEqual(listing.listed_skus, ("1342866white",))
        self.assertEqual(listing.quotes[0].price_cents, 120)

    def test_sklavenitis_listing_decodes_nested_html_entity_in_product_link(self):
        page = skl_card("1599479", "Μ&#179; ΣΤΟΝ ΚΥΒΟ Ερυθρός Οίνος 750ml",
                        "/kava/krasia/m&#179;-ston-kuvo-eruthros-oinos-750ml-1599479/",
                        "9,30", "τεμ.", 9.30).encode()
        quote = parse_listing_page(page, "https://www.sklavenitis.gr/kava/", NOW).quotes[0]
        self.assertEqual(quote.name, "Μ³ ΣΤΟΝ ΚΥΒΟ Ερυθρός Οίνος 750ml")
        self.assertIn("m%C2%B3-ston-kuvo", quote.source_url)
        for href in ("https://example.com/kava/x/", "/kava/x/#fragment"):
            bad = skl_card("1599479", "Wine", href, "9,30", "τεμ.", 9.30).encode()
            with self.assertRaisesRegex(SourceUnavailable, "product URL changed shape"):
                parse_listing_page(bad, "https://www.sklavenitis.gr/kava/", NOW)

    def test_sklavenitis_categories_reject_missing_or_conflicting_products(self):
        with self.assertRaisesRegex(SourceUnavailable, "missed 1 sitemap URLs"):
            collect_sklavenitis(FakeSklavenitis(missing=True))
        with self.assertRaisesRegex(SourceUnavailable, "disagree for a SKU"):
            collect_sklavenitis(FakeSklavenitis(conflict=True))

    def test_sklavenitis_public_hub_has_its_own_selection_and_quote_context(self):
        class Regional(FakeSklavenitis):
            def get(self, url, limit=0):
                root = "https://www.sklavenitis.gr"
                if url == root + "/":
                    return (b'<a data-plugin-previewhub="{&quot;hubID&quot;:7,'
                            b'&quot;url&quot;:&quot;/ajax/Atcom.Sites.Yoda.Components.HubInfo.PreviewHubCatalogue/&quot;}">'
                            b'Thessaloniki</a>')
                if url == root + "/katigories/":
                    return (b'<p class="mainNav__subtitle">\xce\x98\xce\xb5\xcf\x83\xcf\x83\xce\xb1\xce\xbb\xce\xbf\xce\xbd\xce\xaf\xce\xba\xce\xb7\xcf\x82</p>'
                            b'<div class="categories_item"><a href="/foods/cat/">Foods</a></div>')
                if url == root + "/foods/":
                    return (skl_card("8078495", "Regional berries", "/foods/cat/berries-8078495/",
                                     "2,50", "τεμ.", 2.50)
                            + '<span class="current-page">1 από τα 1 προϊόντα</span>').encode()
                return super().get(url, limit)

            def post_empty(self, url, headers, limit=0):
                self.asserted_url = url
                self.asserted_headers = headers
                return b'{"url":"/katigories/"}'

        source = Regional()
        result = collect_sklavenitis(source, hub="thessaloniki")
        self.assertEqual((result.source_ref, result.discovered_count, result.requested_count, result.selection_key,
                          result.quotes[0].context, result.quotes[0].sku),
                         ("https://www.sklavenitis.gr/katigories/", None, 1,
                          "sklavenitis:hub:thessaloniki", "sklavenitis_hub_7", "8078495"))
        self.assertIn("hubID=7", source.asserted_url)
        self.assertEqual(source.asserted_headers["X-UserFlow-New"], "true")

    def test_sklavenitis_listing_reads_thousands_separator_in_page_total(self):
        page = (skl_card("12345", "Sample", "/foods/cat/sample-12345/", "1,20", "τεμ.", 1.20)
                + '<span class="current-page">2.400 από τα 2.625 προϊόντα</span>'
                + '<section class="pagination go-next" data-pg="101"></section>')
        listing = parse_listing_page(page.encode(), "https://www.sklavenitis.gr/foods/", NOW)
        self.assertEqual((listing.displayed_count, listing.total_count, listing.next_page),
                         (2400, 2625, 101))

    def test_ab_sitemap_batch_and_unavailable_flag(self):
        source = FakeAB()
        result = collect_ab(source, max_products=2, batch_size=2)
        self.assertEqual(result.discovered_count, 2)
        self.assertEqual(result.scope, "pilot_sample")
        self.assertEqual(set(source.product_ids), {"10001", "10002"})
        self.assertEqual([(q.name, q.price_cents, q.price_unit, q.available) for q in result.quotes],
                         [("Γάλα", 120, "Κομμάτι", True), ("Τυρί", 245, "Κιλό", False)])
        self.assertEqual(result.quotes[0].manufacturer, "TEST BRAND")

    def test_full_ab_mode_requests_every_sitemap_product(self):
        result = collect_ab(FakeAB(), max_products=None, batch_size=2)
        self.assertEqual(result.scope, "storefront_sitemap_unverified")
        self.assertEqual(result.selection_key, "ab:sitemap-all")
        self.assertEqual(result.requested_count, result.discovered_count)

    def test_ab_one_pack_price_checks_promotion_terms_and_displayed_amount(self):
        price = {"value": 10.48, "showStrikethroughPrice": True, "discountedPriceFormatted": "€7,34"}
        offer = {"promotionTypeCode": "BuyXGetPercentageOffAllProductsPromotion", "redemptionLevel": "MASS",
                 "qualifyingCount": 1, "toDisplay": True, "percentageDiscount": 30,
                 "fromDate": "03/12/26", "toDate": "13/12/26"}
        observed = "2026-12-02T22:30:00Z"  # Already 3 December in Greece.
        conditional = [{"redemptionLevel": "MEMBER"}, {"qualifyingCount": 2}, {"freeCount": 1},
                       {"points": 250}, {"priceToBurn": 2}, {"toDisplay": False}]
        for terms in conditional:
            with self.subTest(terms=terms):
                self.assertEqual(_one_pack_price(price, [offer | terms], observed), 1048)
        self.assertEqual(_one_pack_price(price, [offer, offer | conditional[0]], observed), 734)
        self.assertEqual(_one_pack_price(price | {"showStrikethroughPrice": False}, [offer], observed), 734)
        self.assertEqual(_one_pack_price(price, [offer], "2026-12-13T22:10:00Z"), 1048)
        self.assertEqual(_one_pack_price(price, [offer], "2026-12-02T21:59:59Z"), 1048)
        self.assertIsNone(_one_pack_price(price, [], observed))
        self.assertIsNone(_one_pack_price(price, [offer | {"toDate": "unknown"}], observed))
        self.assertIsNone(_one_pack_price(price, [offer | {"restrictionType": "COUPON"}], observed))
        for label in ("€6,00", "€7,34/kg", None):
            with self.subTest(label=label):
                self.assertIsNone(_one_pack_price(price | {"discountedPriceFormatted": label}, [offer], observed))
        cash = offer | {"promotionTypeCode": None, "percentageDiscount": None,
                        "simplePromotionMessage": "Προσφορά για όλους: Κερδίζεις 3,14€ με κάθε προϊόν"}
        self.assertEqual(_one_pack_price(price, [cash], observed), 734)

    def test_missing_priced_rows_rejects_candidate(self):
        class Incomplete(FakeAB):
            def post_json(self, url, payload, operation, limit=0):
                response = super().post_json(url, payload, operation, limit)
                response["data"]["products"]["products"][1]["price"] = None
                return response
        with self.assertRaisesRegex(SourceUnavailable, "valid prices"):
            collect_ab(Incomplete(), max_products=2, batch_size=2)

    def test_source_403_is_not_retried(self):
        from unittest.mock import patch
        error = HTTPError("https://www.ab.gr/api/v1/", 403, "Forbidden", {}, None)
        with patch("pricefeed.http.build_opener") as opener:
            opener.return_value.open.side_effect = error
            with self.assertRaisesRegex(SourceUnavailable, "HTTP 403"):
                SourceHTTP(interval=0.5).get("https://www.ab.gr/api/v1/")
        error.close()
        opener.return_value.open.assert_called_once()

    def test_source_redirect_cannot_leave_approved_origin(self):
        from pricefeed.http import _SameOriginRedirect
        with self.assertRaisesRegex(SourceUnavailable, "redirected outside"):
            _SameOriginRedirect("www.sklavenitis.gr").redirect_request(
                None, None, 302, "Found", {}, "https://example.com/product")


class StorageTests(unittest.TestCase):
    def test_group_page_review_samples_pack_strata_and_rejects_bad_urls(self):
        rows = []
        for index, (ab_name, skl_name, pack) in enumerate((
            ("Pasta 500g", "Brand A Pasta 500g", "mass_g:500:1"),
            ("Pasta 2x500g", "Brand B Pasta 2x500g", "mass_g:500:2"),
            ("Juice 1l", "Brand C Juice 1l", "volume_ml:1000:1"),
            ("Juice 4x250ml", "Brand D Juice 4x250ml", "volume_ml:250:4"),
        ), start=1):
            rows.append({"ab_source_product_id": f"pf1:ab:_:{index}",
                         "skl_source_product_id": f"pf1:sklavenitis:attica:{index + 10}",
                         "ab_sku": str(index), "skl_sku": str(index + 10),
                         "ab_manufacturer": f"Brand {chr(64 + index)}",
                         "ab_name": ab_name, "skl_name": skl_name,
                         "pack_signature": pack, "ab_price_cents": "100",
                         "skl_price_cents": "120",
                         "ab_source_url": f"https://www.ab.gr/p/{index}",
                         "skl_source_url": f"https://www.sklavenitis.gr/p/{index + 10}/"})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.csv"
            with path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            loaded = read_group_queue(path)
            self.assertEqual(len(sample_group_queue(loaded, 4, 17)), 4)
            self.assertEqual({row["pack_signature"] for row in sample_group_queue(loaded, 4, 17)},
                             {row["pack_signature"] for row in rows})
            rows[0]["ab_source_url"] = "https://example.com/p/1"
            with path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "invalid or duplicate"):
                read_group_queue(path)
            rows[0]["ab_source_url"] = "https://www.ab.gr/p/1"
            rows[1]["ab_source_product_id"] = rows[0]["ab_source_product_id"]
            with path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "invalid or duplicate"):
                read_group_queue(path)

    def test_group_page_review_only_reports_checksum_valid_declared_identifiers(self):
        self.assertEqual(_gtins('{"gtin13":"4006381333931","ean":"4006381333932"}'
                                '{"barcode":"not a product identifier"}'), ["4006381333931"])

    def test_group_page_checker_keeps_page_agreement_unreviewed(self):
        row = {"ab_source_product_id": "pf1:ab:_:12345",
               "skl_source_product_id": "pf1:sklavenitis:attica:54321",
               "ab_sku": "12345", "skl_sku": "54321", "ab_manufacturer": "Brand",
               "ab_name": "Pasta 500g", "skl_name": "Brand Pasta 500g",
               "pack_signature": "mass_g:500:1", "ab_price_cents": "100",
               "skl_price_cents": "120", "ab_source_url": "https://www.ab.gr/p/12345",
               "skl_source_url": "https://www.sklavenitis.gr/p/54321/"}
        product = {"sku": "54321", "unitDisplay": "τεμ.", "notBuyable": False,
                   "stock": {"available": 1}}
        event = {"event": "view_item", "ecommerce": {"currency": "EUR", "items": [
            {"item_id": "54321", "item_name": "Brand Pasta 500g", "price": 1.2}]}}
        skl_html = (f'<div data-plugin-product="{escape(json.dumps(product))}"></div>'
                    f'<script>window.dataLayer.push({json.dumps(event)});</script>').encode()

        class FakeHTTP:
            def __init__(self, *, allowed_origin, **kwargs):
                self.origin = allowed_origin

            def get(self, url, limit=0):
                if url.endswith("/robots.txt"):
                    return b"User-agent: *\nAllow: /\n"
                if self.origin == "www.ab.gr":
                    return (b'<title>Pasta 500g</title>'
                            b'{"code":"12345","manufacturerName":"Brand"}')
                return skl_html

        with patch("pricefeed.group_pages.SourceHTTP", FakeHTTP):
            report = check_group_pages([row])
        self.assertEqual(report["fields_agree_count"], 1)
        self.assertEqual(report["accepted_count"], 0)
        self.assertEqual(report["items"][0]["decision"], "unreviewed")
        self.assertEqual(report["items"][0]["state"], "fields_agree")

    def test_group_review_queue_excludes_accepted_rejected_and_ambiguous_pairs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ab_path, skl_path = root / "ab.db", root / "skl.db"
            ab_products = [("1", "Pasta 500g"), ("2", "Rice 1kg"),
                           ("3", "Sugar 500g"), ("4", "Milk"),
                           ("5", "Jam 300g"), ("6", "Jam 300g")]
            skl_products = [("11", "Brand Pasta 500g"), ("12", "Brand Rice 1kg"),
                            ("13", "Brand Sugar 500g"), ("14", "Brand Milk"),
                            ("15", "Brand Jam 300g")]
            ab_quotes = tuple(Quote("ab", sku, name, 100, "EUR", "piece",
                                    f"https://www.ab.gr/p/{sku}", NOW,
                                    manufacturer="Brand") for sku, name in ab_products)
            skl_quotes = tuple(Quote("sklavenitis", sku, name, 199, "EUR", "piece",
                                     f"https://www.sklavenitis.gr/p/{sku}", NOW)
                               for sku, name in skl_products)
            with closing(open_db(ab_path)) as db:
                publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                      "full", "ab:sitemap-all", NOW, 6, 6, ab_quotes))
            with closing(open_db(skl_path)) as db:
                publish(db, Candidate("sklavenitis", "retailer_storefront",
                                      "https://www.sklavenitis.gr/", "full",
                                      "sklavenitis:hub:attica", NOW, 5, 5, skl_quotes))
            group_path = root / "groups.json"
            group_path.write_text(json.dumps({"groups": [{
                "group_id": "pg1_" + "a" * 32, "evidence_note": "Reviewed fixture",
                "members": [
                    {"source_product_id": "pf1:ab:_:1", "name": "Pasta 500g",
                     "manufacturer": "Brand", "source_url": "https://www.ab.gr/p/1"},
                    {"source_product_id": "pf1:sklavenitis:attica:11",
                     "name": "Brand Pasta 500g", "manufacturer": None,
                     "source_url": "https://www.sklavenitis.gr/p/11"},
                ],
            }]}), encoding="utf-8")
            rejection_path = root / "rejections.csv"
            rejection_path.write_text(
                "ab_source_product_id,skl_source_product_id,note\n"
                "pf1:ab:_:2,pf1:sklavenitis:attica:12,Reviewed as different products\n",
                encoding="utf-8")
            with closing(open_db(ab_path)) as ab_db, closing(open_db(skl_path)) as skl_db:
                summary, rows = group_review_queue(
                    ab_db, skl_db, "attica", load_product_groups(group_path),
                    read_group_rejections(rejection_path, "attica"))
            self.assertEqual(summary["strict_packaged_candidates"], 3)
            self.assertEqual(summary["already_grouped"], 1)
            self.assertEqual(summary["rejected_candidates"], 1)
            self.assertEqual(summary["pending_review"], 1)
            self.assertEqual([(row["ab_sku"], row["skl_sku"]) for row in rows],
                             [("3", "13")])
            self.assertNotEqual(rows[0]["ab_price_cents"], rows[0]["skl_price_cents"])
            with self.assertRaises(ValueError):
                read_group_rejections(rejection_path, "patras")
            output_path = root / "queue.csv"
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(["review-groups", "--ab-db", str(ab_path),
                                       "--skl-db", str(skl_path), "--region", "attica",
                                       "--groups", str(group_path), "--rejections",
                                       str(rejection_path), "--output", str(output_path)]), 0)
            self.assertEqual(json.loads(output.getvalue())["pending_review"], 1)
            with output_path.open(newline="", encoding="utf-8") as handle:
                self.assertEqual([row["ab_sku"] for row in csv.DictReader(handle)], ["3"])

    def test_sklavenitis_cli_rejects_mixed_hub_before_source_requests(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.db"
            quote_row = Quote("sklavenitis", "12345", "Sample", 120, "EUR", "τεμ.",
                              "https://www.sklavenitis.gr/foods/cat/sample-12345/", NOW,
                              context="sklavenitis_hub_14")
            with closing(open_db(path)) as db:
                publish(db, Candidate("sklavenitis", "retailer_storefront",
                                      "https://www.sklavenitis.gr/katigories/",
                                      "storefront_categories_unverified", "sklavenitis:hub:patras",
                                      NOW, None, 1, (quote_row,)))
            with patch("pricefeed.cli.collect_sklavenitis") as collector, redirect_stderr(io.StringIO()):
                code = main(["collect-sklavenitis", "--full", "--hub", "thessaloniki",
                             "--db", str(path)])
            self.assertEqual(code, 1)
            collector.assert_not_called()

    def test_title_matching_normalizes_multipliers_and_mixed_script_word(self):
        self.assertEqual(_keys("Μπισκότα 3Χ225g"), _keys("Μπισκότα 3x225g"))
        self.assertEqual(_keys("Ταμπλέτες Mε Λεβάντα"), _keys("Ταμπλέτες με Λεβάντα"))
        self.assertNotEqual(_keys("Μπισκότα 3x225g"), _keys("Μπισκότα 3x250g"))

    def test_numeric_review_tokens_include_digits_attached_to_units(self):
        self.assertEqual(_numbers("Νιφάδες 400g 2x250ml"), ("2", "250", "400"))
        self.assertNotEqual(_numbers("Νιφάδες 400g"), _numbers("Νιφάδες 380g"))

    def test_review_pack_signal_equates_explicit_volume_and_mass_units(self):
        self.assertEqual(_pack_signature("6x1,5lt"), _pack_signature("6x1500ml"))
        self.assertEqual(_pack_signature("0.5kg"), _pack_signature("500gr"))
        self.assertNotEqual(_pack_signature("6x1,5lt"), _pack_signature("1,5lt"))
        self.assertEqual(_pack_signature("Cottage 22gr Πρωτεΐνη 2.5% 200gr"),
                         _pack_signature("Cottage Protein 200g"))

    def test_review_queue_suggests_same_brand_pack_and_price_below_title_threshold(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quote = Quote("sklavenitis", "12345", "DON SIMON Ερυθρός Οίνος Sangria 1,5lt",
                          320, "EUR", "τεμ.", "https://www.sklavenitis.gr/a/b/", NOW)
            publish(db, Candidate("sklavenitis", "retailer_storefront", "https://www.sklavenitis.gr/",
                                  "storefront_categories_unverified", "sklavenitis:hub:attica",
                                  NOW, 1, 1, (quote,)))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "sklavenitis", "products": [
                {"id": "p1", "name": "DON SIMON Σαγκρία 1500ml",
                 "retailer_prices": [{"retailer": "sklavenitis", "price": 3.20}]},
            ]}), encoding="utf-8")
            audit = audit_capture(db, capture, "sklavenitis")
            self.assertEqual(audit["linked_products"], 0)
            queue = review_queue(db, audit)
            self.assertEqual(len(queue), 1)
            self.assertTrue(queue[0]["same_pack"])
            self.assertFalse(queue[0]["same_numeric_tokens"])

    def test_posokanei_audit_keeps_identity_and_price_checks_separate(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quotes = (Quote("sklavenitis", "12345", "ΚΟΡΠΗ Φυσικό Μεταλλικό Νερό 1,5lt",
                            32, "EUR", "τεμ.", "https://www.sklavenitis.gr/water/a/", NOW),
                      Quote("sklavenitis", "12346", "AIM Οδοντόκρεμα White System 75ml",
                            199, "EUR", "τεμ.", "https://www.sklavenitis.gr/care/b/", NOW))
            publish(db, Candidate("sklavenitis", "retailer_storefront", "https://www.sklavenitis.gr/",
                                  "storefront_categories_unverified", "sklavenitis:all-top-categories",
                                  NOW, 2, 2, quotes))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "sklavenitis", "products": [
                {"id": "p1", "name": "ΚΟΡΠΗ Νερό Φυσικό Μεταλλικό 1,5lt",
                 "retailer_prices": [{"retailer": "sklavenitis", "price": 0.32}]},
                {"id": "p2", "name": "AIM Οδοντόκρεμα White System 75ml",
                 "retailer_prices": [{"retailer": "sklavenitis", "price": 2.19}]},
                {"id": "p3", "name": "Missing 100g",
                 "retailer_prices": [{"retailer": "sklavenitis", "price": 1.99}]},
                {"id": "p4", "name": "Unpriced", "retailer_prices": []},
            ]}), encoding="utf-8")
            result = audit_capture(db, capture, "sklavenitis")
            self.assertEqual((result["baseline_priced_count"], result["baseline_unpriced_count"],
                              result["one_to_one_title_links"], result["same_price_count"],
                              result["different_price_count"], result["unresolved_count"]),
                             (3, 1, 2, 1, 1, 1))
            self.assertFalse(result["baseline_identity_gate_passed"])
            self.assertEqual(result["unresolved"][0]["reason"], "no_conservative_title_match")

    def test_posokanei_audit_accepts_a_distinct_baseline_retailer_code(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                  "storefront_sitemap_unverified", "ab:sitemap-all",
                                  NOW, 1, 1, (Quote("ab", "12345", "Example 100g", 100,
                                                  "EUR", "piece", "https://www.ab.gr/p/12345", NOW),)))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "ab_vasilopoulos", "products": [
                {"id": "p1", "name": "Example 100g", "retailer_prices": [
                    {"retailer": "ab_vasilopoulos", "price": 1.00}]},
            ]}), encoding="utf-8")
            result = audit_capture(db, capture, "ab", baseline_retailer="ab_vasilopoulos")
            self.assertEqual(result["linked_products"], 1)
            self.assertEqual(result["baseline_retailer"], "ab_vasilopoulos")

    def test_ab_manufacturer_title_match_rejects_another_brand(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quotes = (Quote("ab", "12345", "Rice Basmati 500g", 130, "EUR", "piece",
                            "https://www.ab.gr/p/12345", NOW, manufacturer="WORLD'S MARKET"),
                      Quote("ab", "12346", "Pasta Twists 500g", 315, "EUR", "piece",
                            "https://www.ab.gr/p/12346", NOW, manufacturer="OTHER BRAND"))
            publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                  "storefront_sitemap_unverified", "ab:sitemap-all",
                                  NOW, 2, 2, quotes))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "ab_vasilopoulos", "products": [
                {"id": "p1", "name": "WORLD'S MARKET Rice Basmati 500g",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 1.30}]},
                {"id": "p2", "name": "BALI Rice Basmati 500g",
                 "brand": "BALI",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 3.57}]},
            ]}), encoding="utf-8")
            result = audit_capture(db, capture, "ab", baseline_retailer="ab_vasilopoulos")
            self.assertEqual(result["linked_products"], 1)
            self.assertEqual(result["links"][0]["method"], "source_manufacturer_title")
            self.assertEqual(result["unresolved"][0]["id"], "p2")

    def test_ab_review_queue_searches_manufacturer_without_confirming_identity(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quotes = (Quote("ab", "12345", "Olive Oil Extra Virgin 500ml", 450, "EUR", "piece",
                            "https://www.ab.gr/p/12345", NOW, manufacturer="ACME"),
                      Quote("ab", "12346", "Olive Oil Extra Virgin 500ml", 450, "EUR", "piece",
                            "https://www.ab.gr/p/12346", NOW, manufacturer="OTHER"))
            publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                  "storefront_sitemap_unverified", "ab:sitemap-all",
                                  NOW, 2, 2, quotes))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "ab_vasilopoulos", "products": [
                {"id": "p1", "name": "ACME Olive Oil Virgin 500ml",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 4.50}]},
            ]}), encoding="utf-8")
            audit = audit_capture(db, capture, "ab", baseline_retailer="ab_vasilopoulos")
            self.assertEqual(audit["linked_products"], 0)
            queue = review_queue(db, audit)
            self.assertEqual([row["sku"] for row in queue], ["12345"])
            self.assertEqual(queue[0]["retailer_manufacturer"], "ACME")
            self.assertTrue(queue[0]["lead_token_present"])

    def test_ab_review_queue_flags_parent_brand_fallback_as_unconfirmed(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quote = Quote("ab", "12345", "Pudding Chocolate 200g", 190, "EUR", "piece",
                          "https://www.ab.gr/p/12345", NOW, manufacturer="VITALINE")
            publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                  "storefront_sitemap_unverified", "ab:sitemap-all",
                                  NOW, 1, 1, (quote,)))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "ab_vasilopoulos", "products": [
                {"id": "p1", "name": "DELTA Vitaline Pudding Chocolate 200g",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 1.90}]},
            ]}), encoding="utf-8")
            audit = audit_capture(db, capture, "ab", baseline_retailer="ab_vasilopoulos")
            self.assertEqual(audit["linked_products"], 0)
            queue = review_queue(db, audit)
            self.assertEqual([row["sku"] for row in queue], ["12345"])
            self.assertFalse(queue[0]["lead_token_present"])

    def test_ab_review_queue_surfaces_unique_brand_price_pack_without_linking(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quotes = (Quote("ab", "12345", "Dark Roast Strong Bitter Espresso Beans Classic Arabica Ground 200g", 450, "EUR", "piece",
                            "https://www.ab.gr/p/12345", NOW, manufacturer="ACME"),
                      Quote("ab", "12346", "Medium Roast Strong Bitter Espresso Beans Classic Arabica Ground 200g", 499, "EUR", "piece",
                            "https://www.ab.gr/p/12346", NOW, manufacturer="ACME"))
            publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                  "storefront_sitemap_unverified", "ab:sitemap-all",
                                  NOW, 2, 2, quotes))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "ab_vasilopoulos", "products": [
                {"id": "p1", "name": "ACME Madagascar Vanilla Caramel Decaf Organic Instant Coffee 200g", "brand": "ACME",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 4.50}]},
            ]}), encoding="utf-8")
            audit = audit_capture(db, capture, "ab", baseline_retailer="ab_vasilopoulos")
            self.assertEqual(audit["linked_products"], 0)
            queue = review_queue(db, audit)
            self.assertEqual([(row["sku"], row["candidate_strategy"]) for row in queue],
                             [("12345", "brand_price_pack")])

    def test_ab_brand_price_pack_fallback_requires_unique_candidate(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quotes = tuple(Quote("ab", str(sku), title, 450, "EUR", "piece",
                                 f"https://www.ab.gr/p/{sku}", NOW, manufacturer="ACME")
                           for sku, title in ((12345, "Dark Roast Strong Bitter Espresso Beans Classic Arabica Ground 200g"),
                                              (12346, "Medium Roast Strong Bitter Espresso Beans Classic Arabica Ground 200g")))
            publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                  "storefront_sitemap_unverified", "ab:sitemap-all",
                                  NOW, 2, 2, quotes))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "ab_vasilopoulos", "products": [
                {"id": "p1", "name": "ACME Madagascar Vanilla Caramel Decaf Organic Instant Coffee 200g", "brand": "ACME",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 4.50}]},
            ]}), encoding="utf-8")
            audit = audit_capture(db, capture, "ab", baseline_retailer="ab_vasilopoulos")
            self.assertEqual(review_queue(db, audit), [])

    def test_ab_price_pack_title_fallback_keeps_transliterated_brand_for_review(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quote = Quote("ab", "12345", "Τοματοπολτός Διπλής Συμπύκνωσης 28% 860g",
                          463, "EUR", "piece", "https://www.ab.gr/p/12345", NOW,
                          manufacturer="ΚΥΚΝΟΣ")
            publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                  "storefront_sitemap_unverified", "ab:sitemap-all",
                                  NOW, 1, 1, (quote,)))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "ab_vasilopoulos", "products": [
                {"id": "p1", "name": "KYKNOS Ντοματοπολτός Διπλής Συμπύκνωσης 860g",
                 "brand": "KYKNOS",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 4.63}]},
            ]}), encoding="utf-8")
            audit = audit_capture(db, capture, "ab", baseline_retailer="ab_vasilopoulos")
            self.assertEqual(audit["linked_products"], 0)
            queue = review_queue(db, audit)
            self.assertEqual([(row["sku"], row["candidate_strategy"]) for row in queue],
                             [("12345", "price_pack_title")])

    def test_ab_review_queue_surfaces_transliterated_brand_with_matching_pack_and_price(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quotes = (Quote("ab", "12345", "Σιμιγδάλι Χονδρό  500 gr", 99, "EUR", "piece",
                            "https://www.ab.gr/p/12345", NOW, manufacturer="ΜΕΛΙΣΣΑ"),
                      Quote("ab", "12346", "Σιμιγδάλι Ψιλό  500 gr", 99, "EUR", "piece",
                            "https://www.ab.gr/p/12346", NOW, manufacturer="ΜΕΛΙΣΣΑ"))
            publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                  "storefront_sitemap_unverified", "ab:sitemap-all",
                                  NOW, 2, 2, quotes))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "ab_vasilopoulos", "products": [
                {"id": "p1", "name": "MELISSA Σιμιγδάλι Χονδρό 500gr", "brand": "MELISSA",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 0.99}]},
            ]}), encoding="utf-8")
            audit = audit_capture(db, capture, "ab", baseline_retailer="ab_vasilopoulos")
            self.assertEqual(audit["linked_products"], 0)
            queue = review_queue(db, audit)
            self.assertEqual([row["sku"] for row in queue], ["12345"])
            self.assertFalse(queue[0]["lead_token_present"])

    def test_ab_review_queue_strips_parent_brand_only_for_unconfirmed_suggestions(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quotes = (Quote("ab", "12345", "Ρύζι Basmati Ινδίας 500gr", 219, "EUR", "piece",
                            "https://www.ab.gr/p/12345", NOW, manufacturer="3Α"),
                      Quote("ab", "12346", "Φακές Χονδρές Εισαγωγής 500gr", 219, "EUR", "piece",
                            "https://www.ab.gr/p/12346", NOW, manufacturer="3Α"),
                      Quote("ab", "12347", "Ρύζι Basmati Ινδίας 500gr", 219, "EUR", "piece",
                            "https://www.ab.gr/p/12347", NOW, manufacturer="OTHER"))
            publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                  "storefront_sitemap_unverified", "ab:sitemap-all",
                                  NOW, 3, 3, quotes))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "ab_vasilopoulos", "products": [
                {"id": "p1", "name": "3 ΑΛΦΑ Ρύζι Basmati Ινδίας 500g", "brand": "3 αλφα",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 2.19}]},
            ]}), encoding="utf-8")
            audit = audit_capture(db, capture, "ab", baseline_retailer="ab_vasilopoulos")
            self.assertEqual(audit["linked_products"], 0)
            queue = review_queue(db, audit)
            self.assertEqual([(row["sku"], row["candidate_strategy"]) for row in queue],
                             [("12345", "brandless_price_pack")])

    def test_ab_review_queue_suggests_count_based_product_without_auto_linking(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quotes = (Quote("ab", "12345", "Σερβιέτες Ακράτειας Discreet Mini 20 Τεμάχια",
                            419, "EUR", "piece", "https://www.ab.gr/p/12345", NOW,
                            manufacturer="TENA"),
                      Quote("ab", "12346", "Σερβιέτες Ακράτειας Discreet Mini 20 Τεμάχια",
                            419, "EUR", "piece", "https://www.ab.gr/p/12346", NOW,
                            manufacturer="OTHER"),
                      Quote("ab", "12347", "Σερβιέτες Ακράτειας Discreet Mini 12 Τεμάχια",
                            419, "EUR", "piece", "https://www.ab.gr/p/12347", NOW,
                            manufacturer="TENA"))
            publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                  "storefront_sitemap_unverified", "ab:sitemap-all",
                                  NOW, 3, 3, quotes))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "ab_vasilopoulos", "products": [
                {"id": "p1", "name": "TENA Discreet Mini Σερβιέτα Ακράτειας 20τεμ", "brand": "TENA",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 4.19}]},
            ]}), encoding="utf-8")
            audit = audit_capture(db, capture, "ab", baseline_retailer="ab_vasilopoulos")
            self.assertEqual(audit["linked_products"], 0)
            queue = review_queue(db, audit)
            self.assertEqual([(row["sku"], row["candidate_strategy"]) for row in queue],
                             [("12345", "count_price_brand")])

    def test_ab_parent_brand_and_source_subbrand_match_exact_or_reordered_title(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quotes = (Quote("ab", "12345", "Pudding Chocolate 200g", 190, "EUR", "piece",
                            "https://www.ab.gr/p/12345", NOW, manufacturer="VITALINE"),
                      Quote("ab", "12346", "Pudding Vanilla 200g", 190, "EUR", "piece",
                            "https://www.ab.gr/p/12346", NOW, manufacturer="VITALINE"))
            publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                  "storefront_sitemap_unverified", "ab:sitemap-all",
                                  NOW, 2, 2, quotes))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "ab_vasilopoulos", "products": [
                {"id": "p1", "name": "DELTA Vitaline Pudding Chocolate 200g", "brand": "DELTA",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 1.90}]},
                {"id": "p2", "name": "DELTA Vitaline Vanilla Pudding 200g", "brand": "DELTA",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 2.00}]},
            ]}), encoding="utf-8")
            audit = audit_capture(db, capture, "ab", baseline_retailer="ab_vasilopoulos")
            self.assertEqual(audit["linked_products"], 2)
            self.assertEqual({row["method"] for row in audit["links"]},
                             {"parent_brand_manufacturer_title",
                              "parent_brand_manufacturer_same_tokens"})
            self.assertEqual(audit["different_price_count"], 1)

    def test_ab_saved_search_uses_manufacturer_and_keeps_brands_distinct(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quotes = (Quote("ab", "12345", "Rice Basmati 500g", 130, "EUR", "piece",
                            "https://www.ab.gr/p/12345", NOW, manufacturer="WORLD'S MARKET"),
                      Quote("ab", "12346", "Rice Basmati 500g", 357, "EUR", "piece",
                            "https://www.ab.gr/p/12346", NOW, manufacturer="BALI"))
            snapshot_id = publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                                "storefront_sitemap_unverified", "ab:sitemap-all",
                                                NOW, 2, 2, quotes))
            items, _ = search_quotes(db, snapshot_id, "bali basmati", 10, "")
            self.assertEqual([item["sku"] for item in items], ["12346"])
            items, _ = search_quotes(db, snapshot_id, "world basmati", 10, "")
            self.assertEqual([item["sku"] for item in items], ["12345"])

    def test_ab_reordered_manufacturer_title_requires_same_words_and_unique_sku(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quotes = (Quote("ab", "12345", "Milk Blue 500g", 190, "EUR", "piece",
                            "https://www.ab.gr/p/12345", NOW, manufacturer="BRAND"),
                      Quote("ab", "12346", "Milk Blue 500g", 190, "EUR", "piece",
                            "https://www.ab.gr/p/12346", NOW, manufacturer="OTHER"))
            publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                  "storefront_sitemap_unverified", "ab:sitemap-all",
                                  NOW, 2, 2, quotes))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "ab_vasilopoulos", "products": [
                {"id": "p1", "name": "BRAND Blue Milk 500g",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 2.00}]},
                {"id": "p2", "name": "BRAND Blue Milk 250g",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 1.50}]},
            ]}), encoding="utf-8")
            audit = audit_capture(db, capture, "ab", baseline_retailer="ab_vasilopoulos")
            self.assertEqual(audit["linked_products"], 1)
            self.assertEqual(audit["links"][0]["method"], "source_manufacturer_same_tokens")
            self.assertFalse(audit["links"][0]["same_price"])
            self.assertEqual(audit["unresolved"][0]["id"], "p2")

    def test_ab_reordered_candidate_does_not_displace_exact_link(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                  "storefront_sitemap_unverified", "ab:sitemap-all",
                                  NOW, 1, 1, (Quote("ab", "12345", "Milk Blue 500g", 190,
                                                   "EUR", "piece", "https://www.ab.gr/p/12345",
                                                   NOW, manufacturer="BRAND"),)))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "ab_vasilopoulos", "products": [
                {"id": "p1", "name": "BRAND Milk Blue 500g",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 1.90}]},
                {"id": "p2", "name": "BRAND Blue Milk 500g",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 1.90}]},
            ]}), encoding="utf-8")
            audit = audit_capture(db, capture, "ab", baseline_retailer="ab_vasilopoulos")
            self.assertEqual(audit["linked_products"], 1)
            self.assertEqual(audit["links"][0]["posokanei_id"], "p1")
            self.assertEqual(audit["unresolved"][0]["reason"], "claimed_by_stronger_match")

    def test_ab_canonical_manufacturer_match_requires_equal_explicit_pack(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quotes = (Quote("ab", "12345", "Oil Olive 500gr", 190, "EUR", "piece",
                            "https://www.ab.gr/p/12345", NOW, manufacturer="BRAND"),
                      Quote("ab", "12346", "Juice 1.5lt", 250, "EUR", "piece",
                            "https://www.ab.gr/p/12346", NOW, manufacturer="BRAND"))
            publish(db, Candidate("ab", "retailer_storefront", "https://www.ab.gr/",
                                  "storefront_sitemap_unverified", "ab:sitemap-all",
                                  NOW, 2, 2, quotes))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "ab_vasilopoulos", "products": [
                {"id": "p1", "name": "BRAND Olive Oil 500g",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 1.90}]},
                {"id": "p2", "name": "BRAND Juice 5.1lt",
                 "retailer_prices": [{"retailer": "ab_vasilopoulos", "price": 2.50}]},
            ]}), encoding="utf-8")
            audit = audit_capture(db, capture, "ab", baseline_retailer="ab_vasilopoulos")
            self.assertEqual(audit["linked_products"], 1)
            self.assertEqual(audit["links"][0]["method"], "source_manufacturer_canonical_tokens")
            self.assertEqual(audit["unresolved"][0]["id"], "p2")

    def test_open_db_adds_manufacturer_to_existing_quotes_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy.db"
            with closing(sqlite3.connect(path)) as db:
                db.executescript(SCHEMA.replace("  manufacturer TEXT,\n", ""))
            with closing(open_db(path)) as db:
                columns = {row["name"] for row in db.execute("PRAGMA table_info(quotes)")}
                self.assertIn("manufacturer", columns)

    def test_posokanei_audit_rejects_duplicate_baseline_claims(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quote = Quote("sklavenitis", "12345", "Example 100g", 100, "EUR", "τεμ.",
                          "https://www.sklavenitis.gr/a/b/", NOW)
            publish(db, Candidate("sklavenitis", "retailer_storefront", "https://www.sklavenitis.gr/",
                                  "storefront_categories_unverified", "sklavenitis:all-top-categories",
                                  NOW, 1, 1, (quote,)))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "sklavenitis", "products": [
                {"id": product_id, "name": "Example 100g",
                 "retailer_prices": [{"retailer": "sklavenitis", "price": 1.0}]}
                for product_id in ("p1", "p2")
            ]}), encoding="utf-8")
            result = audit_capture(db, capture, "sklavenitis")
            self.assertEqual(result["one_to_one_title_links"], 0)
            self.assertEqual(result["unresolved_by_reason"], {"duplicate_baseline_claim": 2})
            links = Path(tmp) / "reviewed.csv"
            links.write_text("posokanei_id,sku,source_url,note\n"
                             "p1,12345,https://www.sklavenitis.gr/a/b/,Pack verified\n",
                             encoding="utf-8")
            reviewed = audit_capture(db, capture, "sklavenitis", links_path=links)
            self.assertEqual((reviewed["linked_products"], reviewed["reviewed_link_count"]), (1, 1))
            self.assertEqual(reviewed["unresolved_by_reason"], {"claimed_by_reviewed_link": 1})
            self.assertEqual(reviewed["links"][0]["review_note"], "Pack verified")
            self.assertEqual(review_queue(db, reviewed), [])
            self.assertEqual(review_queue(db, reviewed, include_claimed=True)[0]["sku"], "12345")

            rejected_file = Path(tmp) / "rejected.csv"
            rejected_file.write_text("posokanei_id,sku,source_url,decision,note\n"
                                     "p1,12345,https://www.sklavenitis.gr/a/b/,reject,Wrong variant\n",
                                     encoding="utf-8")
            rejected = audit_capture(db, capture, "sklavenitis", links_path=rejected_file)
            self.assertEqual(rejected["linked_products"], 1)
            self.assertEqual(rejected["reviewed_rejection_count"], 1)
            self.assertEqual(rejected["unresolved_by_reason"], {"reviewed_rejection": 1})

    def test_posokanei_audit_strips_only_vetted_extra_manufacturer_prefix(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            quotes = (Quote("sklavenitis", "12345", "NESTLE Fitness Δημητριακά 375g",
                            430, "EUR", "τεμ.", "https://www.sklavenitis.gr/a/b/", NOW),
                      Quote("sklavenitis", "12346", "OTHER Fitness Δημητριακά 540g",
                            490, "EUR", "τεμ.", "https://www.sklavenitis.gr/a/c/", NOW))
            publish(db, Candidate("sklavenitis", "retailer_storefront", "https://www.sklavenitis.gr/",
                                  "storefront_categories_unverified", "sklavenitis:all-top-categories",
                                  NOW, 2, 2, quotes))
            capture = Path(tmp) / "baseline.json"
            capture.write_text(json.dumps({"retailer": "sklavenitis", "products": [
                {"id": "p1", "name": "Fitness Δημητριακά 375g",
                 "retailer_prices": [{"retailer": "sklavenitis", "price": 4.30}]},
                {"id": "p2", "name": "Fitness Δημητριακά 540g",
                 "retailer_prices": [{"retailer": "sklavenitis", "price": 4.90}]},
            ]}), encoding="utf-8")
            result = audit_capture(db, capture, "sklavenitis")
            self.assertEqual((result["linked_products"], result["unresolved_count"]), (1, 1))
            self.assertEqual(result["links"][0]["method"], "extra_manufacturer_prefix")
            queue = review_queue(db, result)
            self.assertEqual(queue[0]["posokanei_id"], "p2")
            self.assertEqual(queue[0]["sku"], "12346")
            self.assertEqual(result["linked_products"], 1)
            reviews = Path(tmp) / "reviews.csv"
            reviews.write_text("posokanei_id,sku,source_url,decision,note\n"
                               "p2,12346,https://www.sklavenitis.gr/a/c/,reject,Not same brand\n",
                               encoding="utf-8")
            reviewed = audit_capture(db, capture, "sklavenitis", links_path=reviews)
            self.assertEqual(review_queue(db, reviewed), [])

    def test_regional_audit_confirms_across_hubs_and_preserves_candidate_prices(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            capture = root / "baseline.json"
            capture.write_text(json.dumps({"retailer": "sklavenitis", "products": [
                {"id": "p1", "name": "BRAND Water 1lt", "retailer_prices": [
                    {"retailer": "sklavenitis", "price": 1.00}]},
                {"id": "p2", "name": "BRAND Tea 250g", "retailer_prices": [
                    {"retailer": "sklavenitis", "price": 2.00}]},
                {"id": "p3", "name": "BRAND Blue Soap 100g", "retailer_prices": [
                    {"retailer": "sklavenitis", "price": 1.50}]},
            ]}), encoding="utf-8")
            for hub, primary, price in (("attica", ("1", "BRAND Water 1lt", 100), 150),
                                        ("thessaloniki", ("2", "BRAND Tea 250g", 200), 160)):
                quotes = tuple(Quote("sklavenitis", sku, name, cents, "EUR", "τεμ.",
                                     f"https://www.sklavenitis.gr/a/{sku}/", NOW)
                               for sku, name, cents in (primary, ("3", "BRAND Blue Hand Soap 100g", price)))
                with closing(open_db(root / f"{hub}.db")) as db:
                    publish(db, Candidate("sklavenitis", "retailer_storefront",
                                          "https://www.sklavenitis.gr/",
                                          "storefront_categories_unverified", f"sklavenitis:hub:{hub}",
                                          NOW, 2, 2, quotes))
            report = root / "regional.json"
            queue_file = root / "review.csv"
            with redirect_stdout(io.StringIO()):
                code = main(["audit-posokanei-regions", str(capture),
                             "--region", f"attica={root / 'attica.db'}",
                             "--region", f"thessaloniki={root / 'thessaloniki.db'}",
                             "--report", str(report), "--review-queue", str(queue_file),
                             "--require-complete"])
            self.assertEqual(code, 2)
            result = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual((result["summary"]["confirmed_baseline_count"],
                              result["summary"]["unresolved_baseline_count"],
                              result["summary"]["reviewable_baseline_count"]), (2, 1, 1))
            self.assertEqual(len(result["review_queue"]), 1)
            self.assertEqual(result["review_queue"][0]["posokanei_id"], "p3")
            self.assertEqual({row["region"]: row["retailer_price_cents"]
                              for row in result["review_queue"][0]["observations"]},
                             {"attica": 150, "thessaloniki": 160})
            self.assertIn("observations_json", queue_file.read_text(encoding="utf-8"))

    def test_regional_audit_rejects_mismatched_baselines(self):
        def audit(product_id: str) -> dict:
            return {"retailer": "sklavenitis", "links": [], "unresolved": [
                {"id": product_id, "name": "Item", "price_cents": 100}],
                "baseline_priced_count": 1, "snapshot_id": 1,
                "snapshot_observed_at": NOW, "retailer_quote_count": 1,
                "linked_products": 0}

        with self.assertRaisesRegex(ValueError, "different or incomplete priced baselines"):
            combine_regional_audits({"attica": (audit("a"), []),
                                     "thessaloniki": (audit("b"), [])})

    def test_regional_queue_flags_duplicate_baseline_claims(self):
        audit = {"retailer": "sklavenitis", "links": [], "unresolved": [
            {"id": product_id, "name": "BRAND Soap 100g", "price_cents": 100}
            for product_id in ("p1", "p2")],
            "baseline_priced_count": 2, "snapshot_id": 1,
            "snapshot_observed_at": NOW, "retailer_quote_count": 1,
            "linked_products": 0}
        queue = [{"posokanei_id": product_id, "posokanei_name": "BRAND Soap 100g",
                  "posokanei_price_cents": 100, "sku": "123", "source_url": "https://www.sklavenitis.gr/a/b/",
                  "title_score": 1.0, "same_numeric_tokens": True, "same_pack": True,
                  "retailer_name": "BRAND Soap 100g", "retailer_price_cents": 100,
                  "same_price": True} for product_id in ("p1", "p2")]
        summary, rows = combine_regional_audits({"attica": (audit, queue)})
        self.assertEqual(summary["duplicate_title_price_unresolved_count"], 2)
        self.assertEqual(summary["candidates_with_competing_baseline_ids"], 2)
        self.assertEqual(rows[0]["duplicate_baseline_ids"], ["p2"])
        self.assertEqual(rows[0]["competing_candidate_ids"], ["p2"])

    def test_regional_queue_names_an_already_claimed_hub_sku(self):
        audit = {"retailer": "sklavenitis", "links": [
            {"posokanei_id": "p1", "posokanei_name": "BRAND Soap 100g",
             "posokanei_price_cents": 100, "retailer_sku": "123",
             "source_url": "https://www.sklavenitis.gr/a/b/", "method": "reviewed_link"}],
            "unresolved": [{"id": "p2", "name": "BRAND Soap 100g", "price_cents": 100}],
            "baseline_priced_count": 2, "snapshot_id": 1,
            "snapshot_observed_at": NOW, "retailer_quote_count": 1,
            "linked_products": 1}
        suggestion = {"posokanei_id": "p2", "posokanei_name": "BRAND Soap 100g",
                      "posokanei_price_cents": 100, "sku": "123",
                      "source_url": "https://www.sklavenitis.gr/a/b/",
                      "title_score": 1.0, "same_numeric_tokens": True,
                      "same_pack": True, "retailer_name": "BRAND Soap 100g",
                      "retailer_price_cents": 100, "same_price": True}
        summary, rows = combine_regional_audits({"attica": (audit, [suggestion])})
        self.assertEqual(summary["confirmed_baseline_count"], 1)
        self.assertEqual(rows[0]["claimed_baseline_ids"], ["p1"])
        self.assertTrue(rows[0]["claimed_by_other_baseline_id"])

    def test_comparison_excludes_changed_units_from_price_movement(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            first = publish(db, candidate(3))
            changed = candidate(3)
            changed = replace(changed, quotes=(replace(changed.quotes[0], price_cents=150),
                                               replace(changed.quotes[1], available=False),
                                               replace(changed.quotes[2], price_unit="kilo")))
            second = publish(db, changed)
            result = compare_snapshots(db, "ab")
            self.assertEqual((result["older_snapshot_id"], result["newer_snapshot_id"]),
                             (first, second))
            self.assertEqual(result["retention_percent"], 100.0)
            self.assertEqual((result["price_increased"], result["price_decreased"],
                              result["price_unchanged"], result["price_unit_changed"],
                              result["availability_changed"]), (1, 0, 1, 1, 1))
            with self.assertRaisesRegex(ValueError, "chronological order"):
                compare_snapshots(db, "ab", second, first)

    def test_failed_candidate_keeps_prior_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            first = publish(db, candidate(3))
            self.assertEqual(first, 1)
            with self.assertRaisesRegex(ValueError, "coverage fell"):
                publish(db, candidate(2))
            self.assertEqual(latest(db, "ab")["id"], first)
            items, cursor = list_quotes(db, first, 2, "")
            self.assertEqual([item["sku"] for item in items], ["10000", "10001"])
            self.assertEqual(cursor, "10001")

    def test_equal_count_with_different_products_does_not_replace_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp, closing(open_db(Path(tmp) / "prices.db")) as db:
            first = publish(db, candidate(3))
            changed = candidate(3)
            changed = replace(changed, quotes=(replace(changed.quotes[0], sku="99999"),
                                               *changed.quotes[1:]))
            with self.assertRaisesRegex(ValueError, "95%"):
                publish(db, changed)
            self.assertEqual(latest(db, "ab")["id"], first)

    def test_feed_import_requires_timestamps_and_unique_skus(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "feed.csv"
            header = "sku,name,price_eur,price_unit,observed_at,source_url,available\n"
            row = f"ABC,Example,1.23,piece,{NOW},https://retailer.example/products/ABC,true\n"
            path.write_text(header + row, encoding="utf-8")
            result = import_csv(path, "partner")
            self.assertEqual(result.scope, "feed_unverified")
            self.assertEqual(result.quotes[0].price_cents, 123)
            path.write_text(header + row + row, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate"):
                import_csv(path, "partner")


class ApiTests(unittest.TestCase):
    def test_committed_attica_group_seed_is_valid(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "attica-reviewed-product-groups.json"
        index = load_product_groups(path)
        self.assertEqual(len(index.groups), 14)
        self.assertEqual(len(index.by_source), 28)
        self.assertEqual({(member.retailer, member.region)
                          for group in index.groups.values() for member in group.members},
                         {("ab", None), ("sklavenitis", "attica")})

    def test_reviewed_product_group_survives_price_change_but_stops_on_identity_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            main_db, region_db, groups_path = (root / "ab.db", root / "patras.db",
                                                root / "groups.json")
            with closing(open_db(main_db)) as db:
                publish(db, candidate(3))
            regional_quote = Quote("sklavenitis", "12345", "Example 100g", 145, "EUR", "τεμ.",
                                   "https://www.sklavenitis.gr/a/b/", NOW)
            second_quote = Quote("sklavenitis", "12346", "Other 200g", 275, "EUR", "τεμ.",
                                 "https://www.sklavenitis.gr/a/c/", NOW)
            regional_candidate = Candidate("sklavenitis", "retailer_storefront",
                                           "https://www.sklavenitis.gr/",
                                           "storefront_categories_unverified", "sklavenitis:hub:patras",
                                           NOW, 2, 2, (regional_quote, second_quote))
            with closing(open_db(region_db)) as db:
                publish(db, regional_candidate)
            group_id = "pg1_" + "a" * 32
            second_group_id = "pg1_" + "b" * 32
            groups_path.write_text(json.dumps({"groups": [{
                "group_id": group_id,
                "evidence_note": "Synthetic reviewed fixture for group serving behavior",
                "members": [
                    {"source_product_id": "pf1:ab:_:10000", "name": "Item 0",
                     "manufacturer": None,
                     "source_url": "https://www.ab.gr/el/eshop/example/p/10000"},
                    {"source_product_id": "pf1:sklavenitis:patras:12345",
                     "name": "Example 100g", "manufacturer": None,
                     "source_url": "https://www.sklavenitis.gr/a/b/"},
                ],
            }, {
                "group_id": second_group_id,
                "evidence_note": "Second synthetic reviewed fixture",
                "members": [
                    {"source_product_id": "pf1:ab:_:10001", "name": "Item 1",
                     "manufacturer": None,
                     "source_url": "https://www.ab.gr/el/eshop/example/p/10001"},
                    {"source_product_id": "pf1:sklavenitis:patras:12346",
                     "name": "Other 200g", "manufacturer": None,
                     "source_url": "https://www.sklavenitis.gr/a/c/"},
                ],
            }]}), encoding="utf-8")
            same_retailer = json.loads(groups_path.read_text(encoding="utf-8"))
            same_retailer["groups"][0]["members"][1]["source_product_id"] = "pf1:ab:_:10001"
            invalid_path = root / "invalid-groups.json"
            invalid_path.write_text(json.dumps(same_retailer), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "different retailers"):
                load_product_groups(invalid_path)
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0), make_handler(main_db, {"patras": region_db},
                                                 required_snapshots={"ab": "sample:3"},
                                                 product_groups_path=groups_path))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                with urlopen(base + f"/v1/product-groups?id={group_id}") as response:
                    group = json.load(response)
                    self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertEqual(group["group_id"], group_id)
                self.assertEqual([x["quote"]["price_cents"] for x in group["members"]],
                                 [100, 145])
                with urlopen(base + "/v1/product-groups?limit=1") as response:
                    first_page = json.load(response)
                self.assertEqual(first_page["group_count"], 2)
                self.assertEqual([item["group_id"] for item in first_page["items"]], [group_id])
                self.assertEqual(first_page["next_cursor"], group_id)
                with urlopen(base + "/v1/product-groups?limit=1&cursor=" + group_id) as response:
                    second_page = json.load(response)
                self.assertEqual([item["group_id"] for item in second_page["items"]],
                                 [second_group_id])
                self.assertIsNone(second_page["next_cursor"])
                self.assertEqual(second_page["items"][0]["state"], "ready")
                with urlopen(base + "/readyz") as response:
                    ready = json.load(response)
                self.assertEqual(ready["checks"][-1]["state"], "ready")
                with urlopen(base + "/v1/product-groups?source_product_id=" +
                             quote("pf1:sklavenitis:patras:12345", safe="")) as response:
                    self.assertEqual(json.load(response)["group_id"], group_id)
                with closing(open_db(main_db)) as db:
                    next_ab = candidate(3)
                    publish(db, replace(next_ab, quotes=(replace(next_ab.quotes[0], price_cents=125),
                                                      *next_ab.quotes[1:])))
                with urlopen(base + f"/v1/product-groups?id={group_id}") as response:
                    changed_price = json.load(response)
                self.assertEqual(changed_price["members"][0]["quote"]["price_cents"], 125)
                with closing(open_db(region_db)) as db:
                    publish(db, replace(regional_candidate,
                                        quotes=(replace(regional_quote,
                                                        name="Different product 100g"),
                                                second_quote)))
                with self.assertRaises(HTTPError) as outdated:
                    urlopen(base + f"/v1/product-groups?id={group_id}")
                self.assertEqual(outdated.exception.code, 503)
                outdated.exception.close()
                with self.assertRaises(HTTPError) as readiness:
                    urlopen(base + "/readyz")
                self.assertEqual(readiness.exception.code, 503)
                with readiness.exception:
                    checks = json.load(readiness.exception)["checks"]
                self.assertEqual(checks[-1]["state"], "needs_review")
                self.assertEqual(checks[-1]["needs_review_count"], 1)
                with urlopen(base + "/v1/product-groups?limit=1") as response:
                    stale_page = json.load(response)
                self.assertEqual(stale_page["items"][0]["state"], "needs_review")
                self.assertNotIn("members", stale_page["items"][0])
                with urlopen(base + "/v1/quotes?retailer=sklavenitis&region=patras") as response:
                    self.assertEqual(response.status, 200)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_source_product_id_is_independent_of_price_and_posokanei(self):
        quote_row = {"retailer": "partner", "sku": "A/B:C", "price_cents": 100}
        original = source_quote(quote_row)
        changed = source_quote({**quote_row, "price_cents": 200})
        regional = source_quote(quote_row, "patras")
        self.assertEqual(original["source_product_id"], "pf1:partner:_:A%2FB%3AC")
        self.assertEqual(changed["source_product_id"], original["source_product_id"])
        self.assertEqual(regional["source_product_id"], "pf1:partner:patras:A%2FB%3AC")
        self.assertEqual(parse_source_product_id(original["source_product_id"]),
                         ("partner", None, "A/B:C"))
        with self.assertRaises(ValueError):
            parse_source_product_id("pf1:partner:_:A/B:C")

    def test_identity_links_serve_only_pinned_confirmed_quotes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path, audit_path = root / "prices.db", root / "audit.json"
            with closing(open_db(db_path)) as db:
                publish(db, candidate(3))
            first_id, unresolved_id, second_id = "a" * 32, "b" * 32, "c" * 32
            report = {
                "retailer": "ab", "snapshot_id": 1, "snapshot_observed_at": NOW,
                "retailer_quote_count": 3, "baseline_priced_count": 3,
                "linked_products": 2, "unresolved_count": 1,
                "links": [{"posokanei_id": first_id, "retailer_sku": "10000",
                           "retailer_name": "Item 0", "retailer_price_cents": 100,
                           "price_unit": "piece",
                           "source_url": "https://www.ab.gr/el/eshop/example/p/10000",
                           "method": "reviewed_link", "review_note": "Checked exact product identity"},
                          {"posokanei_id": second_id, "retailer_sku": "10001",
                           "retailer_name": "Item 1", "retailer_price_cents": 101,
                           "price_unit": "piece",
                           "source_url": "https://www.ab.gr/el/eshop/example/p/10001",
                           "method": "exact_title"}],
                "unresolved": [{"id": unresolved_id}],
            }
            audit_path.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "saved quote"):
                report["links"][0]["retailer_price_cents"] = 101
                audit_path.write_text(json.dumps(report), encoding="utf-8")
                make_handler(db_path, identity_audits={"ab": audit_path})
            report["links"][0]["retailer_price_cents"] = 100
            audit_path.write_text(json.dumps(report), encoding="utf-8")
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0), make_handler(db_path,
                                                 required_snapshots={"ab": "sample:3"},
                                                 identity_audits={"ab": audit_path}))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                with urlopen(base + "/v1/identity-links?retailer=ab&limit=1") as response:
                    page = json.load(response)
                    self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertEqual(page["identity_coverage"], {
                    "linked_products": 2, "baseline_priced_count": 3, "unresolved_count": 1})
                self.assertEqual(page["items"][0]["posokanei_id"], first_id)
                self.assertTrue(page["items"][0]["reviewed"])
                self.assertEqual(page["items"][0]["quote"]["price_cents"], 100)
                self.assertEqual(page["items"][0]["quote"]["source_product_id"],
                                 "pf1:ab:_:10000")
                self.assertEqual(page["next_cursor"], first_id)
                with urlopen(base + f"/v1/identity-links?retailer=ab&limit=1&cursor={first_id}") as response:
                    second_page = json.load(response)
                self.assertEqual(second_page["items"][0]["posokanei_id"], second_id)
                self.assertIsNone(second_page["next_cursor"])
                with urlopen(base + f"/v1/identity-links/ab/{first_id}") as response:
                    self.assertEqual(json.load(response)["items"][0]["retailer_sku"], "10000")
                with self.assertRaises(HTTPError) as unresolved:
                    urlopen(base + f"/v1/identity-links/ab/{unresolved_id}")
                self.assertEqual(unresolved.exception.code, 404)
                unresolved.exception.close()
                with closing(open_db(db_path)) as db:
                    publish(db, candidate(3))
                for path in ("/readyz", f"/v1/identity-links/ab/{first_id}"):
                    with self.assertRaises(HTTPError) as outdated:
                        urlopen(base + path)
                    self.assertEqual(outdated.exception.code, 503)
                    outdated.exception.close()
                with urlopen(base + "/v1/quotes?retailer=ab&limit=1") as response:
                    self.assertEqual(response.status, 200)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_readiness_requires_fresh_expected_snapshots_and_regions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            main_db = root / "main.db"
            region_db = root / "patras.db"
            old_time = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat()
            with closing(open_db(main_db)) as db:
                publish(db, candidate(3))
            region_quote = Quote("sklavenitis", "12345", "Example 100g", 145, "EUR", "τεμ.",
                                 "https://www.sklavenitis.gr/a/b/", old_time)
            region_candidate = Candidate("sklavenitis", "retailer_storefront",
                                         "https://www.sklavenitis.gr/",
                                         "storefront_categories_unverified", "sklavenitis:hub:patras",
                                         old_time, 1, 1, (region_quote,))
            with closing(open_db(region_db)) as db:
                publish(db, region_candidate)
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0),
                make_handler(main_db, {"patras": region_db},
                             required_snapshots={"ab": "ab:sitemap-all"}))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"

                def readiness():
                    try:
                        response = urlopen(base + "/readyz")
                    except HTTPError as error:
                        response = error
                    with response:
                        return response.code, json.load(response), response.headers["Cache-Control"]

                code, payload, cache = readiness()
                self.assertEqual(code, 503)
                self.assertEqual(cache, "no-store")
                self.assertEqual([(x["state"], x.get("region")) for x in payload["checks"]],
                                 [("selection_mismatch", None), ("stale", "patras")])
                with closing(open_db(main_db)) as db:
                    publish(db, candidate(3, "ab:sitemap-all"))
                code, payload, _ = readiness()
                self.assertEqual(code, 503)
                self.assertEqual([x["state"] for x in payload["checks"]], ["ready", "stale"])
                with closing(open_db(region_db)) as db:
                    fresh = replace(region_candidate, observed_at=NOW,
                                    quotes=(replace(region_quote, observed_at=NOW),))
                    publish(db, fresh)
                code, payload, _ = readiness()
                self.assertEqual(code, 200)
                self.assertEqual(payload["status"], "ready")
                self.assertEqual([x["state"] for x in payload["checks"]], ["ready", "ready"])
                with urlopen(base + "/healthz") as response:
                    self.assertEqual(response.status, 200)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_readiness_needs_explicit_requirements(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "prices.db"
            with closing(open_db(db_path)) as db:
                publish(db, candidate(3))
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(db_path))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with self.assertRaises(HTTPError) as error:
                    urlopen(f"http://127.0.0.1:{server.server_port}/readyz")
                self.assertEqual(error.exception.code, 503)
                with error.exception:
                    self.assertEqual(json.load(error.exception)["checks"], [])
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_readiness_reports_missing_required_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "prices.db"
            with closing(open_db(db_path)):
                pass
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0), make_handler(db_path,
                                                 required_snapshots={"ab": "ab:sitemap-all"}))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with self.assertRaises(HTTPError) as error:
                    urlopen(f"http://127.0.0.1:{server.server_port}/readyz")
                self.assertEqual(error.exception.code, 503)
                with error.exception:
                    check = json.load(error.exception)["checks"][0]
                self.assertEqual(check["state"], "missing")
                self.assertIsNone(check["snapshot"])
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_server_rejects_mislabeled_regional_database_before_listening(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "patras.db"
            with closing(open_db(path)) as db:
                quote_row = Quote("sklavenitis", "12345", "Example 100g", 145, "EUR", "τεμ.",
                                  "https://www.sklavenitis.gr/a/b/", NOW)
                publish(db, Candidate("sklavenitis", "retailer_storefront",
                                      "https://www.sklavenitis.gr/",
                                      "storefront_categories_unverified", "sklavenitis:hub:patras",
                                      NOW, 1, 1, (quote_row,)))
            with self.assertRaisesRegex(ValueError, "attica database has no matching"):
                serve(Path(tmp) / "main.db", port=0, region_dbs={"attica": path})

    def test_region_aware_reads_keep_hub_prices_separate_and_require_region(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            main_db = root / "main.db"
            with closing(open_db(main_db)) as db:
                publish(db, candidate(3))
            regions = {name: root / f"{name}.db" for name in ("attica", "patras")}
            regional_audits = {}
            for name, price in (("attica", 120), ("patras", 145)):
                with closing(open_db(regions[name])) as db:
                    quote_row = Quote("sklavenitis", "12345", "Example 100g", price, "EUR", "τεμ.",
                                      "https://www.sklavenitis.gr/a/b/", NOW,
                                      context=f"sklavenitis_hub_{1 if name == 'attica' else 14}")
                    publish(db, Candidate("sklavenitis", "retailer_storefront",
                                          "https://www.sklavenitis.gr/",
                                          "storefront_categories_unverified", f"sklavenitis:hub:{name}",
                                          NOW, 1, 1, (quote_row,)))
                audit_path = root / f"{name}-audit.json"
                audit_path.write_text(json.dumps({
                    "retailer": "sklavenitis", "snapshot_id": 1,
                    "snapshot_observed_at": NOW, "retailer_quote_count": 1,
                    "baseline_priced_count": 1, "linked_products": 1, "unresolved_count": 0,
                    "links": [{"posokanei_id": "a" * 32, "retailer_sku": "12345",
                               "retailer_name": "Example 100g", "retailer_price_cents": price,
                               "price_unit": "τεμ.", "source_url": "https://www.sklavenitis.gr/a/b/",
                               "method": "exact_title"}], "unresolved": [],
                }), encoding="utf-8")
                regional_audits[name] = audit_path
            server = ThreadingHTTPServer(("127.0.0.1", 0),
                                         make_handler(main_db, regions, "http://localhost:3000",
                                                      region_identity_audits=regional_audits))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                with urlopen(base + "/v1/status") as response:
                    status = json.load(response)
                self.assertEqual([x["retailer"] for x in status["retailers"]], ["ab"])
                self.assertEqual([x["region"] for x in status["regional_snapshots"]],
                                 ["attica", "patras"])
                for name, price in (("attica", 120), ("patras", 145)):
                    with urlopen(base + f"/v1/quotes?retailer=sklavenitis&region={name}") as response:
                        payload = json.load(response)
                    self.assertEqual(payload["snapshot"]["region"], name)
                    self.assertEqual(payload["items"][0]["price_cents"], price)
                    self.assertEqual(payload["items"][0]["source_product_id"],
                                     f"pf1:sklavenitis:{name}:12345")
                    source_id = quote(payload["items"][0]["source_product_id"], safe="")
                    with urlopen(base + f"/v1/source-products?id={source_id}") as response:
                        source_product = json.load(response)
                    self.assertEqual(source_product["item"]["price_cents"], price)
                    self.assertEqual(source_product["snapshot"]["region"], name)
                    with urlopen(base + f"/v1/quotes/sklavenitis/12345?region={name}&snapshot_id=1") as response:
                        item = json.load(response)
                    self.assertEqual(item["item"]["price_cents"], price)
                    with urlopen(base + f"/v1/snapshots?retailer=sklavenitis&region={name}") as response:
                        history = json.load(response)
                    self.assertEqual(history["items"][0]["region"], name)
                    with urlopen(base + f"/v1/identity-links/sklavenitis/{'a' * 32}?region={name}") as response:
                        linked = json.load(response)
                    self.assertEqual(linked["items"][0]["quote"]["price_cents"], price)
                    self.assertFalse(linked["items"][0]["reviewed"])
                for path, error in (("/v1/quotes?retailer=sklavenitis", "region_required"),
                                    ("/v1/quotes/sklavenitis/12345", "region_required"),
                                    ("/v1/snapshots?retailer=sklavenitis", "region_required"),
                                    ("/v1/identity-links?retailer=sklavenitis", "region_required"),
                                    ("/v1/quotes?retailer=ab&region=patras", "invalid_query")):
                    with self.assertRaises(HTTPError) as invalid:
                        urlopen(base + path)
                    self.assertEqual(invalid.exception.code, 400)
                    self.assertEqual(json.load(invalid.exception)["error"], error)
                    invalid.exception.close()
                with urlopen(base + "/v1/quotes?retailer=ab") as response:
                    self.assertEqual(json.load(response)["snapshot"]["retailer"], "ab")
                from urllib.request import Request
                request = Request(base + "/v1/status", headers={"Origin": "http://localhost:3000"})
                with urlopen(request) as response:
                    self.assertEqual(response.headers["Access-Control-Allow-Origin"],
                                     "http://localhost:3000")
                request = Request(base + "/v1/status", headers={"Origin": "https://other.example"})
                with urlopen(request) as response:
                    self.assertIsNone(response.headers.get("Access-Control-Allow-Origin"))
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_saved_quote_search_is_accent_insensitive_and_paginated(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "prices.db"
            quotes = tuple(Quote("sklavenitis", sku, name, 100, "EUR", "τεμ.",
                                 f"https://www.sklavenitis.gr/test/{sku}/", NOW)
                           for sku, name in (
                               ("10001", "ΜΑΡΑΤΑ Κρουασάν Φράουλας 85g"),
                               ("10002", "ELITE Φρυγανιές Σταρένιες 250g"),
                               ("10003", "ΜΑΡΑΤΑ Μαρμελάδα Φράουλα 450g")))
            with closing(open_db(db_path)) as db:
                publish(db, Candidate("sklavenitis", "retailer_storefront",
                                      "https://www.sklavenitis.gr/", "storefront_categories_unverified",
                                      "sklavenitis:all-top-categories", NOW, 3, 3, quotes))
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(db_path))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}/v1/quotes?retailer=sklavenitis"
                with urlopen(base + "&q=" + quote("μαρατ φραουλ") + "&limit=1") as response:
                    first = json.load(response)
                self.assertEqual(first["snapshot"]["selection_key"], "sklavenitis:all-top-categories")
                self.assertEqual([x["sku"] for x in first["items"]], ["10001"])
                self.assertEqual(first["next_cursor"], "10001")
                with urlopen(base + "&q=" + quote("ΜΑΡΑΤ ΦΡΑΟΥΛ") + "&limit=1&cursor=10001") as response:
                    second = json.load(response)
                self.assertEqual([x["sku"] for x in second["items"]], ["10003"])
                self.assertIsNone(second["next_cursor"])
                with self.assertRaises(HTTPError) as invalid:
                    urlopen(base + "&q=")
                self.assertEqual(invalid.exception.code, 400)
                invalid.exception.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_read_api_exposes_scope_provenance_and_pagination(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "prices.db"
            with closing(open_db(db_path)) as db:
                publish(db, candidate(3))
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(db_path))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                with urlopen(base + "/v1/quotes?retailer=ab&limit=2") as response:
                    self.assertIsNone(response.headers.get("Access-Control-Allow-Origin"))
                    data = json.load(response)
                self.assertEqual(data["snapshot"]["coverage_mode"], "pilot_sample")
                self.assertEqual(data["snapshot"]["requested_count"], 3)
                self.assertEqual(len(data["items"]), 2)
                self.assertEqual(data["items"][0]["price_unit"], "piece")
                source_id = quote(data["items"][0]["source_product_id"], safe="")
                with urlopen(base + f"/v1/source-products?id={source_id}") as response:
                    lookup = json.load(response)
                self.assertEqual(lookup["item"]["sku"], data["items"][0]["sku"])
                self.assertEqual(data["next_cursor"], "10001")
                with urlopen(base + "/v1/quotes?retailer=ab&limit=2&cursor=10001") as response:
                    next_page = json.load(response)
                self.assertEqual(next_page["items"][0]["sku"], "10002")
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

    def test_history_reads_specific_snapshot_and_does_not_create_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "prices.db"
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(db_path))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                with self.assertRaises(HTTPError) as missing:
                    urlopen(base + "/v1/status")
                self.assertEqual(missing.exception.code, 503)
                missing.exception.close()
                self.assertFalse(db_path.exists())
                with closing(open_db(db_path)) as db:
                    first = publish(db, candidate(3))
                    second = candidate(3)
                    second = replace(second, quotes=(replace(second.quotes[0], price_cents=999),
                                                     *second.quotes[1:]))
                    publish(db, second)
                with urlopen(base + "/v1/snapshots?retailer=ab&limit=1") as response:
                    page = json.load(response)
                self.assertEqual(len(page["items"]), 1)
                self.assertEqual(page["next_before_id"], 2)
                with urlopen(base + "/v1/snapshots?retailer=ab&limit=1&before_id=2") as response:
                    older_page = json.load(response)
                self.assertEqual(older_page["items"][0]["snapshot_id"], first)
                with urlopen(base + f"/v1/quotes/ab/10000?snapshot_id={first}") as response:
                    older_quote = json.load(response)
                self.assertEqual(older_quote["item"]["price_cents"], 100)
                with urlopen(base + "/v1/quotes/ab/10000") as response:
                    current_quote = json.load(response)
                self.assertEqual(current_quote["item"]["price_cents"], 999)
                self.assertEqual(older_quote["item"]["source_product_id"],
                                 current_quote["item"]["source_product_id"])
                with self.assertRaises(HTTPError) as invalid:
                    urlopen(base + "/v1/quotes?retailer=ab&snapshot_id=-1")
                self.assertEqual(invalid.exception.code, 400)
                invalid.exception.close()
                old_time = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat()
                with closing(open_db(db_path)) as db:
                    old = candidate(3)
                    publish(db, replace(old, observed_at=old_time,
                                        quotes=tuple(replace(q, observed_at=old_time) for q in old.quotes)))
                with urlopen(base + "/v1/status") as response:
                    status = json.load(response)
                self.assertTrue(status["retailers"][0]["stale"])
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
