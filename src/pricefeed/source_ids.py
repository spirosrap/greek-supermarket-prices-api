"""Stable identifiers for retailer-owned source records."""

from __future__ import annotations

import re
from urllib.parse import quote as url_quote, unquote

from .sklavenitis_catalog import HUBS


RETAILER = re.compile(r"^[a-z][a-z0-9_-]{1,39}$")


def source_quote(item: dict, region: str | None = None) -> dict:
    """Give a saved retailer quote its own stable, region-scoped identity."""
    return {**item, "source_product_id":
            f"pf1:{item['retailer']}:{region or '_'}:{url_quote(item['sku'], safe='')}"}


def parse_source_product_id(value: str) -> tuple[str, str | None, str]:
    parts = value.split(":", 3)
    if len(parts) != 4 or parts[0] != "pf1" or not RETAILER.fullmatch(parts[1]):
        raise ValueError("Invalid source product ID")
    region = None if parts[2] == "_" else parts[2]
    if region is not None and region not in HUBS:
        raise ValueError("Invalid source product region")
    sku = unquote(parts[3])
    if not sku or len(sku) > 120 or url_quote(sku, safe="") != parts[3]:
        raise ValueError("Invalid source product SKU")
    return parts[1], region, sku
