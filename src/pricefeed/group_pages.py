"""Bounded live page evidence for unconfirmed cross-retailer group candidates."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from html import unescape
import json
from pathlib import Path
import random
import re
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

from .coverage import _pack_signature
from .group_review import QUEUE_COLUMNS
from .http import SourceHTTP, SourceUnavailable, USER_AGENT
from .sklavenitis import parse_product
from .source_ids import parse_source_product_id
from .text import words


STRATA = ("mass_g:single", "mass_g:multi", "volume_ml:single", "volume_ml:multi")
AB_ROBOTS = "https://www.ab.gr/robots.txt"
SKL_ROBOTS = "https://www.sklavenitis.gr/robots.txt"
TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
MANUFACTURER = re.compile(r'"manufacturerName":"((?:\\.|[^"\\])*)"')
DECLARED_GTIN = re.compile(
    r'"(?:gtin(?:8|12|13|14)?|ean(?:8|13)?|barcode)"\s*:\s*"?(\d{8,14})"?',
    re.IGNORECASE,
)


def _pack_text(name: str) -> str:
    return ";".join(f"{kind}:{amount}:{count}" for kind, amount, count in _pack_signature(name))


def _same_words(left: str | None, right: str) -> bool:
    return isinstance(left, str) and words(left) == words(right)


def _url_ok(url: str, origin: str, suffix: str) -> bool:
    parsed = urlparse(url)
    return (parsed.scheme == "https" and parsed.netloc == origin and not parsed.query
            and not parsed.fragment and parsed.path.endswith(suffix))


def read_group_queue(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not set(QUEUE_COLUMNS) <= set(reader.fieldnames):
            raise ValueError("Group page review needs a review-groups queue CSV")
        rows = list(reader)
    if not rows or len(rows) > 10_000:
        raise ValueError("Group page review needs 1-10,000 queue rows")
    seen: set[str] = set()
    for row in rows:
        if any(not isinstance(row.get(key), str) or not row[key] for key in QUEUE_COLUMNS):
            raise ValueError("Group review queue contains an incomplete candidate")
        ab_id, skl_id = row["ab_source_product_id"], row["skl_source_product_id"]
        ab_retailer, ab_region, ab_sku = parse_source_product_id(ab_id)
        skl_retailer, region, skl_sku = parse_source_product_id(skl_id)
        if (ab_retailer != "ab" or ab_region is not None
                or skl_retailer != "sklavenitis" or region is None
                or ab_sku != row["ab_sku"] or skl_sku != row["skl_sku"]
                or ab_id in seen or skl_id in seen or not row["ab_manufacturer"]
                or not _url_ok(row["ab_source_url"], "www.ab.gr", "/p/" + ab_sku)
                or not _url_ok(row["skl_source_url"], "www.sklavenitis.gr", "/")
                or not row["pack_signature"]
                or row["pack_signature"] != _pack_text(row["ab_name"])
                or row["pack_signature"] != _pack_text(row["skl_name"])):
            raise ValueError("Group review queue contains an invalid or duplicate candidate")
        seen.update((ab_id, skl_id))
    return rows


def _stratum(row: dict[str, str]) -> str:
    parts = row["pack_signature"].split(";")
    kind = parts[0].split(":", 1)[0]
    multi = any(int(part.rsplit(":", 1)[1]) > 1 for part in parts)
    result = f"{kind}:{'multi' if multi else 'single'}"
    if result not in STRATA:
        raise ValueError("Unsupported group review pack stratum")
    return result


def sample_group_queue(rows: list[dict[str, str]], count: int, seed: int) -> list[dict[str, str]]:
    if not 1 <= count <= 50:
        raise ValueError("Group page review samples 1-50 pairs")
    buckets = {stratum: [] for stratum in STRATA}
    for row in rows:
        buckets[_stratum(row)].append(row)
    rng = random.Random(seed)
    for bucket in buckets.values():
        rng.shuffle(bucket)
    selected, brands = [], set()
    while len(selected) < min(count, len(rows)) and any(buckets.values()):
        for stratum in STRATA:
            bucket = buckets[stratum]
            if not bucket or len(selected) >= count:
                continue
            index = next((i for i, row in enumerate(bucket)
                          if row["ab_manufacturer"] not in brands), 0)
            row = bucket.pop(index)
            selected.append(row)
            brands.add(row["ab_manufacturer"])
    return sorted(selected, key=lambda row: (row["ab_sku"], row["skl_sku"]))


def _gtins(html: str) -> list[str]:
    """Return checksum-valid values from explicit page field names, only as review leads."""
    found = set()
    for value in DECLARED_GTIN.findall(html):
        total = sum(int(digit) * (3 if index % 2 == 0 else 1)
                    for index, digit in enumerate(reversed(value[:-1])))
        if (10 - total % 10) % 10 == int(value[-1]):
            found.add(value)
    return sorted(found)


def _ab_fields(raw: bytes, sku: str) -> dict:
    html = raw.decode("utf-8")
    title = TITLE.search(html)
    manufacturers = []
    for value in MANUFACTURER.findall(html):
        try:
            decoded = unescape(json.loads('"' + value + '"'))
        except ValueError:
            continue
        if decoded not in manufacturers:
            manufacturers.append(decoded)
    return {
        "title": unescape(title.group(1).strip()) if title else None,
        "manufacturers": manufacturers,
        "code_present": bool(re.search(r'"code":"' + re.escape(sku) + r'"', html)),
        "declared_gtin_leads": _gtins(html),
    }


def check_group_pages(rows: list[dict[str, str]], *, interval: float = 1.0) -> dict:
    """Inspect selected pages. No result creates or accepts a product group."""
    ab_http = SourceHTTP(interval=interval, allowed_origin="www.ab.gr")
    skl_http = SourceHTTP(interval=interval, allowed_origin="www.sklavenitis.gr")
    robots = {}
    for origin, client, url in (("ab", ab_http, AB_ROBOTS), ("sklavenitis", skl_http, SKL_ROBOTS)):
        parser = RobotFileParser()
        parser.parse(client.get(url, limit=200_000).decode("utf-8").splitlines())
        robots[origin] = parser
    results = []
    for row in rows:
        observed_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        item = {key: row[key] for key in QUEUE_COLUMNS}
        item.update({"observed_at": observed_at, "stratum": _stratum(row),
                     "decision": "unreviewed"})
        try:
            if (not robots["ab"].can_fetch(USER_AGENT, row["ab_source_url"])
                    or not robots["sklavenitis"].can_fetch(USER_AGENT, row["skl_source_url"])):
                raise SourceUnavailable("Retailer robots policy excludes a product page")
            ab_raw = ab_http.get(row["ab_source_url"], limit=2_000_000)
            skl_raw = skl_http.get(row["skl_source_url"], limit=1_000_000)
            ab = _ab_fields(ab_raw, row["ab_sku"])
            skl = parse_product(skl_raw, row["skl_source_url"], observed_at)
            skl_html = skl_raw.decode("utf-8")
            item["live_ab"] = ab
            item["live_skl"] = {key: skl[key] for key in (
                "sku", "name", "price_cents", "price_unit", "available")}
            item["live_skl"]["declared_gtin_leads"] = _gtins(skl_html)
            item["page_fields_agree"] = (
                _same_words(ab["title"], row["ab_name"])
                and len(ab["manufacturers"]) == 1
                and _same_words(ab["manufacturers"][0], row["ab_manufacturer"])
                and ab["code_present"]
                and skl["sku"] == row["skl_sku"]
                and _same_words(skl["name"], row["skl_name"])
                and _pack_text(ab["title"] or "") == row["pack_signature"]
                and _pack_text(skl["name"]) == row["pack_signature"])
            item["state"] = "fields_agree" if item["page_fields_agree"] else "needs_review"
        except (SourceUnavailable, UnicodeDecodeError, ValueError) as exc:
            if isinstance(exc, SourceUnavailable) and exc.status in (403, 429):
                raise
            item["state"] = "page_unavailable"
            item["error"] = str(exc)
        results.append(item)
    return {"method": "bounded_live_page_review", "candidate_count": len(rows),
            "fields_agree_count": sum(item["state"] == "fields_agree" for item in results),
            "needs_review_count": sum(item["state"] != "fields_agree" for item in results),
            "accepted_count": 0, "items": results}
