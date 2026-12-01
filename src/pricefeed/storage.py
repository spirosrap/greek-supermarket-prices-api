"""Transactional snapshot storage; failed candidates never replace published data."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from .ab import Candidate
from .text import words


SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS snapshots (
  id INTEGER PRIMARY KEY,
  retailer TEXT NOT NULL,
  source_kind TEXT NOT NULL,
  source_ref TEXT NOT NULL,
  scope TEXT NOT NULL,
  selection_key TEXT NOT NULL,
  observed_at TEXT NOT NULL,
  published_at TEXT NOT NULL,
  discovered_count INTEGER,
  requested_count INTEGER NOT NULL,
  quote_count INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS snapshots_latest ON snapshots(retailer, id DESC);
CREATE TABLE IF NOT EXISTS quotes (
  snapshot_id INTEGER NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
  retailer TEXT NOT NULL,
  sku TEXT NOT NULL,
  name TEXT NOT NULL,
  price_cents INTEGER NOT NULL,
  currency TEXT NOT NULL,
  price_unit TEXT NOT NULL,
  source_url TEXT NOT NULL,
  observed_at TEXT NOT NULL,
  available INTEGER NOT NULL,
  context TEXT NOT NULL,
  manufacturer TEXT,
  PRIMARY KEY(snapshot_id, sku)
);
"""


def open_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    if "manufacturer" not in {row["name"] for row in connection.execute("PRAGMA table_info(quotes)")}:
        connection.execute("ALTER TABLE quotes ADD COLUMN manufacturer TEXT")
        connection.commit()
    return connection


def open_read_db(path: Path) -> sqlite3.Connection:
    """Open an existing database without creating or changing it."""
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=15)
    connection.row_factory = sqlite3.Row
    return connection


def publish(connection: sqlite3.Connection, candidate: Candidate) -> int:
    if not candidate.quotes or len(candidate.quotes) > candidate.requested_count:
        raise ValueError("Candidate count is invalid")
    if len({quote.sku for quote in candidate.quotes}) != len(candidate.quotes):
        raise ValueError("Candidate has duplicate product IDs")
    if any(quote.retailer != candidate.retailer or quote.price_cents <= 0
           or quote.currency != "EUR" for quote in candidate.quotes):
        raise ValueError("Candidate has an invalid product quote")
    published_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    try:
        connection.execute("BEGIN IMMEDIATE")
        previous = connection.execute(
            "SELECT id, quote_count, selection_key FROM snapshots WHERE retailer=? ORDER BY id DESC LIMIT 1",
            (candidate.retailer,),
        ).fetchone()
        if previous and len(candidate.quotes) < previous["quote_count"] * 0.9:
            raise ValueError("Candidate coverage fell more than 10% below the previous snapshot")
        if previous and candidate.selection_key == previous["selection_key"]:
            previous_skus = {row["sku"] for row in connection.execute(
                "SELECT sku FROM quotes WHERE snapshot_id=?", (previous["id"],)
            )}
            retained = sum(quote.sku in previous_skus for quote in candidate.quotes)
            if retained * 100 < previous["quote_count"] * 95:
                raise ValueError("Candidate retained fewer than 95% of previous product IDs")
        row = connection.execute(
            "INSERT INTO snapshots(retailer,source_kind,source_ref,scope,selection_key,observed_at,"
            "published_at,discovered_count,requested_count,quote_count) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (candidate.retailer, candidate.source_kind, candidate.source_ref, candidate.scope,
             candidate.selection_key, candidate.observed_at, published_at, candidate.discovered_count,
             candidate.requested_count, len(candidate.quotes)),
        )
        connection.executemany(
            "INSERT INTO quotes(snapshot_id,retailer,sku,name,price_cents,currency,price_unit,source_url,observed_at,available,context,manufacturer) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            [(row.lastrowid, quote.retailer, quote.sku, quote.name, quote.price_cents,
              quote.currency, quote.price_unit, quote.source_url, quote.observed_at,
              int(quote.available), quote.context, quote.manufacturer)
             for quote in candidate.quotes],
        )
        connection.commit()
        return int(row.lastrowid)
    except Exception:
        connection.rollback()
        raise


def latest(connection: sqlite3.Connection, retailer: str) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT * FROM snapshots WHERE retailer=? ORDER BY id DESC LIMIT 1", (retailer,),
    ).fetchone()


def latest_all(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    return connection.execute(
        "SELECT s.* FROM snapshots s JOIN "
        "(SELECT retailer, MAX(id) id FROM snapshots GROUP BY retailer) m ON s.id=m.id ORDER BY s.retailer",
    ).fetchall()


def snapshot_by_id(connection: sqlite3.Connection, retailer: str, snapshot_id: int) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT * FROM snapshots WHERE retailer=? AND id=?", (retailer, snapshot_id),
    ).fetchone()


def list_snapshots(connection: sqlite3.Connection, retailer: str, limit: int,
                   before_id: int | None) -> tuple[list[sqlite3.Row], int | None]:
    rows = connection.execute(
        "SELECT * FROM snapshots WHERE retailer=? AND (? IS NULL OR id<?) "
        "ORDER BY id DESC LIMIT ?", (retailer, before_id, before_id, limit + 1),
    ).fetchall()
    next_before_id = rows[limit - 1]["id"] if len(rows) > limit else None
    return rows[:limit], next_before_id


def compare_snapshots(connection: sqlite3.Connection, retailer: str,
                      older_id: int | None = None, newer_id: int | None = None) -> dict:
    """Compare product identity, listed prices, and availability for one source scope."""
    if (older_id is None) != (newer_id is None):
        raise ValueError("Provide both snapshot IDs or neither")
    if older_id is None:
        snapshots = connection.execute(
            "SELECT * FROM snapshots WHERE retailer=? ORDER BY id DESC LIMIT 2", (retailer,)
        ).fetchall()
        if len(snapshots) != 2:
            raise ValueError("Two snapshots are required for comparison")
        newer, older = snapshots
    else:
        older = snapshot_by_id(connection, retailer, older_id)
        newer = snapshot_by_id(connection, retailer, newer_id)
        if not older or not newer or older["id"] >= newer["id"]:
            raise ValueError("Snapshot IDs must belong to this retailer and be in chronological order")
    if older["selection_key"] != newer["selection_key"]:
        raise ValueError("Snapshots have different collection scopes")

    def quotes(snapshot_id: int) -> dict[str, sqlite3.Row]:
        return {row["sku"]: row for row in connection.execute(
            "SELECT sku,price_cents,price_unit,available,context FROM quotes WHERE snapshot_id=?",
            (snapshot_id,),
        )}

    before, after = quotes(older["id"]), quotes(newer["id"])
    common = before.keys() & after.keys()
    comparable = {sku for sku in common if before[sku]["price_unit"] == after[sku]["price_unit"]
                  and before[sku]["context"] == after[sku]["context"]}
    increased = sum(after[sku]["price_cents"] > before[sku]["price_cents"] for sku in comparable)
    decreased = sum(after[sku]["price_cents"] < before[sku]["price_cents"] for sku in comparable)
    return {
        "retailer": retailer,
        "selection_key": older["selection_key"],
        "older_snapshot_id": older["id"],
        "newer_snapshot_id": newer["id"],
        "older_observed_at": older["observed_at"],
        "newer_observed_at": newer["observed_at"],
        "older_quote_count": len(before),
        "newer_quote_count": len(after),
        "retained_skus": len(common),
        "removed_skus": len(before.keys() - after.keys()),
        "added_skus": len(after.keys() - before.keys()),
        "retention_percent": round(100 * len(common) / len(before), 2),
        "price_comparable_skus": len(comparable),
        "price_increased": increased,
        "price_decreased": decreased,
        "price_unchanged": len(comparable) - increased - decreased,
        "price_unit_changed": sum(before[sku]["price_unit"] != after[sku]["price_unit"]
                                  for sku in common),
        "context_changed": sum(before[sku]["context"] != after[sku]["context"]
                               for sku in common),
        "availability_changed": sum(before[sku]["available"] != after[sku]["available"]
                                    for sku in common),
    }


def quote_to_dict(row: sqlite3.Row) -> dict:
    item = {key: row[key] for key in ("retailer", "sku", "name", "price_cents", "currency", "price_unit",
                                      "source_url", "observed_at", "context")}
    item["available"] = bool(row["available"])
    item["manufacturer"] = row["manufacturer"] if "manufacturer" in row.keys() else None
    return item


def get_quote(connection: sqlite3.Connection, snapshot_id: int, sku: str) -> dict | None:
    row = connection.execute("SELECT * FROM quotes WHERE snapshot_id=? AND sku=?",
                             (snapshot_id, sku)).fetchone()
    return quote_to_dict(row) if row else None


def list_quotes(connection: sqlite3.Connection, snapshot_id: int, limit: int, cursor: str) -> tuple[list[dict], str | None]:
    rows = connection.execute(
        "SELECT * FROM quotes WHERE snapshot_id=? AND sku>? ORDER BY sku LIMIT ?",
        (snapshot_id, cursor, limit + 1),
    ).fetchall()
    next_cursor = rows[limit - 1]["sku"] if len(rows) > limit else None
    return [quote_to_dict(row) for row in rows[:limit]], next_cursor


def search_quotes(connection: sqlite3.Connection, snapshot_id: int, query: str,
                  limit: int, cursor: str) -> tuple[list[dict], str | None]:
    """Search saved titles and AB manufacturers, never the retailer site."""
    terms = words(query)
    matches: list[sqlite3.Row] = []
    for row in connection.execute(
        "SELECT * FROM quotes WHERE snapshot_id=? AND sku>? ORDER BY sku",
        (snapshot_id, cursor),
    ):
        title = words(row["name"])
        if row["retailer"] == "ab" and "manufacturer" in row.keys() and row["manufacturer"]:
            title.extend(words(row["manufacturer"]))
        if all(any(token.startswith(term) for token in title) for term in terms):
            matches.append(row)
            if len(matches) > limit:
                break
    next_cursor = matches[limit - 1]["sku"] if len(matches) > limit else None
    return [quote_to_dict(row) for row in matches[:limit]], next_cursor
