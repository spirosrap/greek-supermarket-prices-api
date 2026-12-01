"""Conservative, unconfirmed cross-retailer review suggestions."""

from __future__ import annotations

from collections import defaultdict
import csv
from pathlib import Path
import sqlite3

from .coverage import _pack_signature
from .groups import GroupIndex
from .sklavenitis_catalog import HUBS
from .source_ids import parse_source_product_id, source_quote
from .storage import latest
from .text import words


QUEUE_COLUMNS = ("ab_source_product_id", "skl_source_product_id", "ab_sku", "skl_sku",
                 "ab_manufacturer", "ab_name", "skl_name", "pack_signature",
                 "ab_price_cents", "skl_price_cents", "ab_source_url", "skl_source_url")


def read_group_rejections(path: Path | None, region: str) -> set[tuple[str, str]]:
    if path is None:
        return set()
    rejected: set[tuple[str, str]] = set()
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not {"ab_source_product_id", "skl_source_product_id", "note"} <= set(reader.fieldnames):
            raise ValueError("Group rejections need ab_source_product_id,skl_source_product_id,note")
        for row in reader:
            ab_id = (row.get("ab_source_product_id") or "").strip()
            skl_id = (row.get("skl_source_product_id") or "").strip()
            note = (row.get("note") or "").strip()
            if (parse_source_product_id(ab_id)[0:2] != ("ab", None)
                    or parse_source_product_id(skl_id)[0:2] != ("sklavenitis", region)
                    or not note or (ab_id, skl_id) in rejected):
                raise ValueError("Group rejection is duplicated or lacks review evidence")
            rejected.add((ab_id, skl_id))
    return rejected


def group_review_queue(ab_db: sqlite3.Connection, skl_db: sqlite3.Connection, region: str,
                       groups: GroupIndex | None = None,
                       rejected: set[tuple[str, str]] | None = None) -> tuple[dict, list[dict]]:
    if region not in HUBS:
        raise ValueError("Unknown Sklavenitis region")
    ab_snapshot, skl_snapshot = latest(ab_db, "ab"), latest(skl_db, "sklavenitis")
    valid_selections = {f"sklavenitis:hub:{region}"}
    if region == "attica":
        valid_selections.add("sklavenitis:all-top-categories")
    if (ab_snapshot is None or skl_snapshot is None
            or skl_snapshot["selection_key"] not in valid_selections):
        raise ValueError("Group review needs matching AB and Sklavenitis region snapshots")
    if "manufacturer" not in {row["name"] for row in ab_db.execute("PRAGMA table_info(quotes)")}:
        raise ValueError("AB snapshot needs manufacturer evidence for this review queue")
    ab_quotes = ab_db.execute(
        "SELECT sku,name,manufacturer,price_cents,source_url FROM quotes WHERE snapshot_id=?",
        (ab_snapshot["id"],)).fetchall()
    skl_quotes = skl_db.execute(
        "SELECT sku,name,price_cents,source_url FROM quotes WHERE snapshot_id=?",
        (skl_snapshot["id"],)).fetchall()
    ab_by_title: dict[str, list[sqlite3.Row]] = defaultdict(list)
    skl_by_title: dict[str, list[sqlite3.Row]] = defaultdict(list)
    for row in ab_quotes:
        if row["manufacturer"]:
            ab_by_title[" ".join(words(row["manufacturer"] + " " + row["name"]))].append(row)
    for row in skl_quotes:
        skl_by_title[" ".join(words(row["name"]))].append(row)
    excluded = groups.by_source if groups else {}
    rejected = rejected or set()
    rows = []
    already_grouped = rejected_count = strict_count = 0
    for title in sorted(ab_by_title.keys() & skl_by_title.keys()):
        left, right = ab_by_title[title], skl_by_title[title]
        if len(left) != 1 or len(right) != 1:
            continue
        ab_quote, skl_quote = left[0], right[0]
        pack = _pack_signature(ab_quote["name"])
        if not pack or pack != _pack_signature(skl_quote["name"]):
            continue
        strict_count += 1
        ab_id = source_quote({"retailer": "ab", "sku": ab_quote["sku"]})["source_product_id"]
        skl_id = source_quote({"retailer": "sklavenitis", "sku": skl_quote["sku"]},
                              region)["source_product_id"]
        if ab_id in excluded or skl_id in excluded:
            already_grouped += 1
            continue
        if (ab_id, skl_id) in rejected:
            rejected_count += 1
            continue
        rows.append({
            "ab_source_product_id": ab_id, "skl_source_product_id": skl_id,
            "ab_sku": ab_quote["sku"], "skl_sku": skl_quote["sku"],
            "ab_manufacturer": ab_quote["manufacturer"], "ab_name": ab_quote["name"],
            "skl_name": skl_quote["name"],
            "pack_signature": ";".join(f"{kind}:{amount}:{count}" for kind, amount, count in pack),
            "ab_price_cents": ab_quote["price_cents"],
            "skl_price_cents": skl_quote["price_cents"],
            "ab_source_url": ab_quote["source_url"],
            "skl_source_url": skl_quote["source_url"],
        })
    rows.sort(key=lambda row: (row["ab_sku"], row["skl_sku"]))
    return {
        "region": region, "ab_snapshot_id": ab_snapshot["id"],
        "skl_snapshot_id": skl_snapshot["id"],
        "ab_selection_key": ab_snapshot["selection_key"],
        "skl_selection_key": skl_snapshot["selection_key"],
        "ab_observed_at": ab_snapshot["observed_at"],
        "skl_observed_at": skl_snapshot["observed_at"],
        "ab_quote_count": len(ab_quotes), "skl_quote_count": len(skl_quotes),
        "strict_packaged_candidates": strict_count,
        "already_grouped": already_grouped,
        "rejected_candidates": rejected_count,
        "pending_review": len(rows),
    }, rows
