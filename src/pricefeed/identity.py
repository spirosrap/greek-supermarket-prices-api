"""Validate a local identity audit before exposing its confirmed links."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sqlite3

from .storage import get_quote, snapshot_by_id


POSOKANEI_ID = re.compile(r"^[0-9a-f]{32}$")


@dataclass(frozen=True)
class IdentityAudit:
    retailer: str
    snapshot_id: int
    observed_at: str
    baseline_priced_count: int
    unresolved_count: int
    links: dict[str, dict]
    ids: tuple[str, ...]

    def page(self, limit: int, cursor: str) -> tuple[list[dict], str | None]:
        start = bisect_right(self.ids, cursor)
        ids = self.ids[start:start + limit + 1]
        next_cursor = ids[limit - 1] if len(ids) > limit else None
        return [self.links[product_id] for product_id in ids[:limit]], next_cursor


def load_identity_audit(path: Path, retailer: str,
                        connection: sqlite3.Connection) -> IdentityAudit:
    report = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(report, dict) or report.get("retailer") != retailer:
        raise ValueError("Identity audit has the wrong retailer")
    snapshot_id = report.get("snapshot_id")
    if type(snapshot_id) is not int or snapshot_id < 1:
        raise ValueError("Identity audit has an invalid snapshot ID")
    snapshot = snapshot_by_id(connection, retailer, snapshot_id)
    if (snapshot is None or report.get("snapshot_observed_at") != snapshot["observed_at"]
            or report.get("retailer_quote_count") != snapshot["quote_count"]):
        raise ValueError("Identity audit does not match its saved snapshot")
    links = report.get("links")
    unresolved = report.get("unresolved")
    baseline_count = report.get("baseline_priced_count")
    if (not isinstance(links, list) or not isinstance(unresolved, list)
            or type(baseline_count) is not int or baseline_count < 1
            or report.get("linked_products") != len(links)
            or report.get("unresolved_count") != len(unresolved)
            or baseline_count != len(links) + len(unresolved)):
        raise ValueError("Identity audit has inconsistent coverage counts")
    accepted: dict[str, dict] = {}
    claimed_skus: set[str] = set()
    for link in links:
        if not isinstance(link, dict):
            raise ValueError("Identity audit has an invalid link")
        product_id, sku, method = (link.get("posokanei_id"), link.get("retailer_sku"),
                                   link.get("method"))
        if (not isinstance(product_id, str) or not POSOKANEI_ID.fullmatch(product_id)
                or not isinstance(sku, str) or not sku or not isinstance(method, str)
                or not method or product_id in accepted or sku in claimed_skus
                or (method == "reviewed_link" and
                    (not isinstance(link.get("review_note"), str) or
                     not link["review_note"].strip()))):
            raise ValueError("Identity audit has a duplicate or invalid link")
        quote = get_quote(connection, snapshot_id, sku)
        fields = (("retailer_name", "name"), ("retailer_price_cents", "price_cents"),
                  ("price_unit", "price_unit"), ("source_url", "source_url"))
        if quote is None or any(link.get(audit_key) != quote[quote_key]
                                for audit_key, quote_key in fields):
            raise ValueError("Identity audit link does not match its saved quote")
        accepted[product_id] = {"posokanei_id": product_id, "retailer_sku": sku,
                                "method": method, "reviewed": method == "reviewed_link"}
        claimed_skus.add(sku)
    unresolved_ids = [item.get("id") if isinstance(item, dict) else None for item in unresolved]
    if (any(not isinstance(product_id, str) or not POSOKANEI_ID.fullmatch(product_id)
            for product_id in unresolved_ids)
            or len(set(unresolved_ids)) != len(unresolved_ids)
            or set(unresolved_ids) & set(accepted)):
        raise ValueError("Identity audit has overlapping or invalid unresolved IDs")
    return IdentityAudit(retailer, snapshot_id, snapshot["observed_at"], baseline_count,
                         len(unresolved), accepted, tuple(sorted(accepted)))
