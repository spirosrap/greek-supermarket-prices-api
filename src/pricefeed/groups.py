"""Explicit, locally reviewed groups of retailer source products."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
import json
from pathlib import Path
import re

from .source_ids import parse_source_product_id


GROUP_ID = re.compile(r"^pg1_[0-9a-f]{32}$")


@dataclass(frozen=True)
class GroupMember:
    source_product_id: str
    retailer: str
    region: str | None
    sku: str
    name: str
    manufacturer: str | None
    source_url: str


@dataclass(frozen=True)
class ProductGroup:
    group_id: str
    evidence_note: str
    members: tuple[GroupMember, ...]


@dataclass(frozen=True)
class GroupIndex:
    groups: dict[str, ProductGroup]
    by_source: dict[str, str]
    ids: tuple[str, ...]

    def page(self, limit: int, cursor: str) -> tuple[list[ProductGroup], str | None]:
        start = bisect_right(self.ids, cursor)
        ids = self.ids[start:start + limit + 1]
        next_cursor = ids[limit - 1] if len(ids) > limit else None
        return [self.groups[group_id] for group_id in ids[:limit]], next_cursor


def load_product_groups(path: Path) -> GroupIndex:
    document = json.loads(path.read_text(encoding="utf-8"))
    records = document.get("groups") if isinstance(document, dict) else None
    if not isinstance(records, list) or not records or len(records) > 10_000:
        raise ValueError("Product groups need a nonempty bounded groups list")
    groups: dict[str, ProductGroup] = {}
    by_source: dict[str, str] = {}
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Product group is invalid")
        group_id, note, entries = (record.get("group_id"), record.get("evidence_note"),
                                   record.get("members"))
        if (not isinstance(group_id, str) or not GROUP_ID.fullmatch(group_id)
                or group_id in groups or not isinstance(note, str) or not note.strip()
                or not isinstance(entries, list) or not 2 <= len(entries) <= 10):
            raise ValueError("Product group needs a unique ID, evidence, and 2–10 members")
        members = []
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError("Product group member is invalid")
            source_id, name, manufacturer, source_url = (
                entry.get("source_product_id"), entry.get("name"),
                entry.get("manufacturer"), entry.get("source_url"))
            if not isinstance(source_id, str):
                raise ValueError("Product group member needs a source product ID")
            retailer, region, sku = parse_source_product_id(source_id)
            if (source_id in by_source or not isinstance(name, str) or not name.strip()
                    or manufacturer is not None and not isinstance(manufacturer, str)
                    or not isinstance(source_url, str) or
                    not source_url.startswith("https://")):
                raise ValueError("Product group member is duplicated or lacks source evidence")
            members.append(GroupMember(source_id, retailer, region, sku, name,
                                       manufacturer or None, source_url))
            by_source[source_id] = group_id
        if len({member.retailer for member in members}) < 2:
            raise ValueError("Product group needs at least two different retailers")
        groups[group_id] = ProductGroup(group_id, note.strip(), tuple(members))
    return GroupIndex(groups, by_source, tuple(sorted(groups)))
