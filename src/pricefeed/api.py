"""Read-only HTTP API backed by the last validated local snapshot."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import parse_qs, urlparse

from .storage import (get_quote, latest, latest_all, list_quotes, list_snapshots, search_quotes,
                      open_read_db, snapshot_by_id)
from .text import words


RETAILER = re.compile(r"^[a-z][a-z0-9_-]{1,39}$")
def snapshot_info(row: sqlite3.Row) -> dict:
    observed = datetime.fromisoformat(row["observed_at"].replace("Z", "+00:00"))
    age = max(0, int((datetime.now(timezone.utc) - observed).total_seconds()))
    return {
        "retailer": row["retailer"], "snapshot_id": row["id"],
        "source_kind": row["source_kind"], "source_ref": row["source_ref"],
        "coverage_mode": row["scope"], "selection_key": row["selection_key"],
        "observed_at": row["observed_at"],
        "published_at": row["published_at"], "discovered_count": row["discovered_count"],
        "requested_count": row["requested_count"], "quote_count": row["quote_count"],
        "age_seconds": age, "stale": age > 24 * 3600,
    }


def make_handler(db_path: Path):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Pricefeed/0.1"

        def respond(self, code: int, body: dict) -> None:
            payload = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "public, max-age=60")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/healthz":
                self.respond(200, {"status": "ok"})
                return
            try:
                with closing(open_read_db(db_path)) as connection:
                    self.route(parsed.path, parse_qs(parsed.query, max_num_fields=10,
                                                     keep_blank_values=True), connection)
            except ValueError:
                self.respond(400, {"error": "invalid_query"})
            except sqlite3.Error:
                self.respond(503, {"error": "storage_unavailable"})

        def route(self, path: str, params: dict, connection: sqlite3.Connection) -> None:
            def positive_id(name: str) -> int | None:
                raw = params.get(name, [None])
                if len(raw) != 1 or (raw[0] is not None and
                                     (not raw[0].isdecimal() or not 1 <= int(raw[0]) <= 2**63 - 1)):
                    raise ValueError("Invalid snapshot ID")
                return int(raw[0]) if raw[0] is not None else None

            if path == "/v1/status":
                snapshots = [snapshot_info(row) for row in latest_all(connection)]
                self.respond(200, {"status": "pilot" if snapshots else "empty", "retailers": snapshots})
                return
            if path == "/v1/snapshots":
                retailer = params.get("retailer", [""])[0]
                try:
                    limit = int(params.get("limit", ["50"])[0])
                except ValueError:
                    limit = 0
                before_id = positive_id("before_id")
                if not RETAILER.fullmatch(retailer) or not 1 <= limit <= 100:
                    raise ValueError("Invalid query")
                rows, next_before_id = list_snapshots(connection, retailer, limit, before_id)
                self.respond(200, {"retailer": retailer,
                                   "items": [snapshot_info(row) for row in rows],
                                   "next_before_id": next_before_id})
                return
            if path == "/v1/quotes":
                retailer = params.get("retailer", [""])[0]
                cursor = params.get("cursor", [""])[0]
                query_values = params.get("q")
                try:
                    limit = int(params.get("limit", ["50"])[0])
                except ValueError:
                    limit = 0
                if not RETAILER.fullmatch(retailer) or not (1 <= limit <= 100) or len(cursor) > 120:
                    self.respond(400, {"error": "invalid_query"})
                    return
                if query_values is not None and (len(query_values) != 1 or
                        not 2 <= len(query_values[0].strip()) <= 120 or
                        not 1 <= len(words(query_values[0])) <= 8):
                    self.respond(400, {"error": "invalid_query"})
                    return
                snapshot_id = positive_id("snapshot_id")
                snapshot = (snapshot_by_id(connection, retailer, snapshot_id) if snapshot_id
                            else latest(connection, retailer))
                if not snapshot:
                    self.respond(404, {"error": "snapshot_not_found" if snapshot_id
                                       else "retailer_not_found"})
                    return
                if query_values is None:
                    items, next_cursor = list_quotes(connection, snapshot["id"], limit, cursor)
                else:
                    items, next_cursor = search_quotes(connection, snapshot["id"],
                                                       query_values[0], limit, cursor)
                body = {"snapshot": snapshot_info(snapshot), "items": items,
                        "next_cursor": next_cursor}
                if query_values is not None:
                    body["query"] = query_values[0].strip()
                self.respond(200, body)
                return
            match = re.fullmatch(r"/v1/quotes/([a-z][a-z0-9_-]{1,39})/([a-zA-Z0-9_.-]{1,120})", path)
            if match:
                snapshot_id = positive_id("snapshot_id")
                snapshot = (snapshot_by_id(connection, match.group(1), snapshot_id) if snapshot_id
                            else latest(connection, match.group(1)))
                item = get_quote(connection, snapshot["id"], match.group(2)) if snapshot else None
                if item:
                    self.respond(200, {"snapshot": snapshot_info(snapshot), "item": item})
                else:
                    self.respond(404, {"error": "quote_not_found"})
                return
            self.respond(404, {"error": "not_found"})

    return Handler


def serve(db_path: Path, host: str = "127.0.0.1", port: int = 8765) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(db_path))
    print(f"Serving read-only pilot API on http://{host}:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
