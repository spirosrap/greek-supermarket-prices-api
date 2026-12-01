from __future__ import annotations

from contextlib import closing
from datetime import datetime, timedelta, timezone
from dataclasses import replace
from gzip import compress
from html import escape
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pricefeed.ab import Candidate, Quote, collect_ab
from pricefeed.api import make_handler
from pricefeed.feed import import_csv
from pricefeed.http import SourceHTTP, SourceUnavailable
from pricefeed.sklavenitis import parse_product
from pricefeed.storage import compare_snapshots, latest, list_quotes, open_db, publish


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
            {"code": "10001", "name": "  Γάλα  ", "available": True,
             "price": {"value": 1.2, "currencyIso": "EUR", "unit": "Κομμάτι"}},
            {"code": "10002", "name": "Τυρί", "available": False,
             "price": {"value": 2.45, "currencyIso": "EUR", "unit": "Κιλό"}},
        ]}}}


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

    def test_ab_sitemap_batch_and_unavailable_flag(self):
        source = FakeAB()
        result = collect_ab(source, max_products=2, batch_size=2)
        self.assertEqual(result.discovered_count, 2)
        self.assertEqual(result.scope, "pilot_sample")
        self.assertEqual(set(source.product_ids), {"10001", "10002"})
        self.assertEqual([(q.name, q.price_cents, q.price_unit, q.available) for q in result.quotes],
                         [("Γάλα", 120, "Κομμάτι", True), ("Τυρί", 245, "Κιλό", False)])

    def test_full_ab_mode_requests_every_sitemap_product(self):
        result = collect_ab(FakeAB(), max_products=None, batch_size=2)
        self.assertEqual(result.scope, "storefront_sitemap_unverified")
        self.assertEqual(result.selection_key, "ab:sitemap-all")
        self.assertEqual(result.requested_count, result.discovered_count)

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
                    data = json.load(response)
                self.assertEqual(data["snapshot"]["coverage_mode"], "pilot_sample")
                self.assertEqual(data["snapshot"]["requested_count"], 3)
                self.assertEqual(len(data["items"]), 2)
                self.assertEqual(data["items"][0]["price_unit"], "piece")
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
