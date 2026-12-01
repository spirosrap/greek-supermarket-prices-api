"""Import a retailer-provided CSV feed without pretending it is complete."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from pathlib import Path
import re
from urllib.parse import urlparse

from .ab import Candidate, Quote


RETAILER = re.compile(r"^[a-z][a-z0-9_-]{1,39}$")
REQUIRED = {"sku", "name", "price_eur", "price_unit", "observed_at", "source_url"}


def _timestamp(value: str) -> str:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Feed observed_at must be an ISO timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError("Feed observed_at needs a timezone")
    if parsed > datetime.now(timezone.utc):
        raise ValueError("Feed observed_at cannot be in the future")
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _cents(value: str) -> int:
    try:
        price = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("Feed price is not decimal") from exc
    cents = price * 100
    if not price.is_finite() or price <= 0 or price > 10_000 or cents != cents.to_integral_value():
        raise ValueError("Feed price is outside the accepted range or precision")
    return int(cents)


def import_csv(path: Path, retailer: str, minimum_rows: int = 1) -> Candidate:
    if not RETAILER.fullmatch(retailer) or not (1 <= minimum_rows <= 100_000):
        raise ValueError("Invalid retailer or minimum row count")
    raw = path.read_bytes()
    if len(raw) > 20_000_000:
        raise ValueError("Feed file exceeds 20 MB")
    digest = sha256(raw).hexdigest()
    try:
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Feed must be UTF-8 CSV") from exc
    reader = csv.DictReader(decoded.splitlines())
    if not reader.fieldnames or not REQUIRED.issubset(reader.fieldnames):
        raise ValueError("Feed needs sku,name,price_eur,price_unit,observed_at,source_url columns")
    quotes: dict[str, Quote] = {}
    observed: list[str] = []
    for row in reader:
        sku = (row.get("sku") or "").strip()
        name = (row.get("name") or "").strip()
        url = (row.get("source_url") or "").strip()
        parsed = urlparse(url)
        if not sku or len(sku) > 120 or not name or len(name) > 500:
            raise ValueError("Feed has an invalid SKU or product name")
        if sku in quotes:
            raise ValueError(f"Feed has duplicate SKU {sku}")
        if parsed.scheme != "https" or not parsed.hostname or parsed.username:
            raise ValueError("Feed source_url must be a public HTTPS URL")
        timestamp = _timestamp((row.get("observed_at") or "").strip())
        if (row.get("currency") or "EUR").strip() != "EUR":
            raise ValueError("Only EUR feed prices are supported")
        unit = (row.get("price_unit") or "").strip()
        if not unit or len(unit) > 40:
            raise ValueError("Feed needs a price_unit for every row")
        available = (row.get("available") or "true").strip().lower()
        if available not in {"true", "false", "1", "0"}:
            raise ValueError("Feed available must be true or false")
        quotes[sku] = Quote(retailer, sku, name, _cents((row.get("price_eur") or "").strip()),
                            "EUR", unit, url, timestamp, available in {"true", "1"},
                            "retailer_feed_unspecified_location")
        observed.append(timestamp)
        if len(quotes) > 100_000:
            raise ValueError("Feed has too many rows")
    if len(quotes) < minimum_rows:
        raise ValueError(f"Feed has {len(quotes)} rows, below the required {minimum_rows}")
    return Candidate(retailer, "retailer_feed", f"sha256:{digest}", "feed_unverified",
                     f"feed:{retailer}", max(observed), None, len(quotes),
                     tuple(quotes[sku] for sku in sorted(quotes)))
