"""Read-only HTTP API backed by the last validated local snapshot."""

from __future__ import annotations

from contextlib import ExitStack, closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import parse_qs, urlparse

from .storage import (get_quote, latest, latest_all, list_quotes, list_snapshots, search_quotes,
                      open_read_db, snapshot_by_id)
from .identity import POSOKANEI_ID, load_identity_audit
from .groups import GROUP_ID, ProductGroup, load_product_groups
from .sklavenitis_catalog import HUBS
from .source_ids import RETAILER, parse_source_product_id, source_quote
from .text import words


IDENTITY_LINK = re.compile(r"/v1/identity-links/([a-z][a-z0-9_-]{1,39})/([0-9a-f]{32})")


def _region_selection_valid(row: sqlite3.Row | None, region: str) -> bool:
    if row is None:
        return False
    keys = {f"sklavenitis:hub:{region}"}
    if region == "attica":
        keys.add("sklavenitis:all-top-categories")
    return row["retailer"] == "sklavenitis" and row["selection_key"] in keys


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


def group_quotes(group: ProductGroup,
                 connections: dict[tuple[str, str | None], sqlite3.Connection]) -> list[dict] | None:
    """Resolve a reviewed group only while its source identity evidence still agrees."""
    items = []
    for member in group.members:
        connection = connections[(member.retailer, member.region)]
        snapshot = latest(connection, member.retailer)
        if snapshot is None or (member.region and
                                not _region_selection_valid(snapshot, member.region)):
            return None
        quote = get_quote(connection, snapshot["id"], member.sku)
        if (quote is None or quote["name"] != member.name
                or quote["source_url"] != member.source_url
                or quote["manufacturer"] != member.manufacturer):
            return None
        info = snapshot_info(snapshot)
        if member.region:
            info["region"] = member.region
        items.append({"source_product_id": member.source_product_id,
                      "snapshot": info, "quote": source_quote(quote, member.region)})
    return items


def make_handler(db_path: Path, region_dbs: dict[str, Path] | None = None,
                 cors_origin: str | None = None,
                 required_snapshots: dict[str, str] | None = None,
                 identity_audits: dict[str, Path] | None = None,
                 region_identity_audits: dict[str, Path] | None = None,
                 product_groups_path: Path | None = None):
    region_dbs = dict(region_dbs or {})
    required_snapshots = dict(required_snapshots or {})
    identity_audits = dict(identity_audits or {})
    region_identity_audits = dict(region_identity_audits or {})
    if set(region_dbs) - set(HUBS):
        raise ValueError("Unknown Sklavenitis public region")
    if any(not RETAILER.fullmatch(retailer) or not selection_key
           for retailer, selection_key in required_snapshots.items()):
        raise ValueError("Required snapshots need a retailer and selection key")
    if region_dbs and "sklavenitis" in required_snapshots:
        raise ValueError("Regional Sklavenitis snapshots are required by --region-db")
    if any(not RETAILER.fullmatch(retailer) for retailer in identity_audits):
        raise ValueError("Identity audit has an invalid retailer")
    if region_dbs and "sklavenitis" in identity_audits:
        raise ValueError("Use a separate identity audit for each served Sklavenitis region")
    if set(region_identity_audits) - set(region_dbs):
        raise ValueError("Regional identity audit needs a configured region database")
    audits = {}
    for retailer, path in identity_audits.items():
        with closing(open_read_db(db_path)) as connection:
            audits[(retailer, None)] = load_identity_audit(path, retailer, connection)
    for region, path in region_identity_audits.items():
        with closing(open_read_db(region_dbs[region])) as connection:
            audit = load_identity_audit(path, "sklavenitis", connection)
            if not _region_selection_valid(
                    snapshot_by_id(connection, "sklavenitis", audit.snapshot_id), region):
                raise ValueError("Regional identity audit has the wrong hub snapshot")
            audits[("sklavenitis", region)] = audit
    group_index = load_product_groups(product_groups_path) if product_groups_path else None
    if group_index and any(member.region and
                           (member.retailer != "sklavenitis" or member.region not in region_dbs)
                           for group in group_index.groups.values() for member in group.members):
        raise ValueError("Product group needs a configured Sklavenitis region database")

    class Handler(BaseHTTPRequestHandler):
        server_version = "Pricefeed/0.1"

        def respond(self, code: int, body: dict) -> None:
            payload = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store" if self.path.startswith(
                ("/readyz", "/v1/identity-links", "/v1/product-groups"))
                             else "private, max-age=60")
            if cors_origin:
                self.send_header("Vary", "Origin")
            if cors_origin and self.headers.get("Origin") == cors_origin:
                self.send_header("Access-Control-Allow-Origin", cors_origin)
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
                params = parse_qs(parsed.query, max_num_fields=10, keep_blank_values=True)
                if parsed.path == "/readyz":
                    checks = []
                    with closing(open_read_db(db_path)) as connection:
                        for retailer, selection_key in sorted(required_snapshots.items()):
                            row = latest(connection, retailer)
                            info = snapshot_info(row) if row else None
                            state = ("missing" if info is None else
                                     "selection_mismatch" if info["selection_key"] != selection_key else
                                     "stale" if info["stale"] else "ready")
                            checks.append({"retailer": retailer, "required_selection_key": selection_key,
                                           "state": state, "snapshot": info})
                    for region, path in sorted(region_dbs.items()):
                        with closing(open_read_db(path)) as connection:
                            row = latest(connection, "sklavenitis")
                            info = snapshot_info(row) if row else None
                            state = ("missing" if info is None else
                                     "selection_mismatch" if not _region_selection_valid(row, region) else
                                     "stale" if info["stale"] else "ready")
                            checks.append({"retailer": "sklavenitis", "region": region,
                                           "state": state, "snapshot": info})
                    for (retailer, region), audit in sorted(audits.items(),
                                                           key=lambda item: (item[0][0], item[0][1] or "")):
                        path = region_dbs[region] if region else db_path
                        with closing(open_read_db(path)) as connection:
                            row = latest(connection, retailer)
                            state = ("ready" if row and row["id"] == audit.snapshot_id and
                                     row["observed_at"] == audit.observed_at else "outdated")
                        checks.append({"retailer": retailer, "region": region,
                                       "kind": "identity_audit", "state": state,
                                       "snapshot_id": audit.snapshot_id,
                                       "linked_products": len(audit.links)})
                    if group_index:
                        sources = {(member.retailer, member.region)
                                   for group in group_index.groups.values()
                                   for member in group.members}
                        with ExitStack() as stack:
                            connections = {
                                source: stack.enter_context(closing(open_read_db(
                                    region_dbs[source[1]] if source[1] else db_path)))
                                for source in sources
                            }
                            invalid = sum(group_quotes(group, connections) is None
                                          for group in group_index.groups.values())
                        checks.append({"kind": "product_groups", "state": "ready" if not invalid
                                       else "needs_review", "group_count": len(group_index.groups),
                                       "needs_review_count": invalid})
                    ready = bool(required_snapshots or region_dbs) and all(
                        check["state"] == "ready" for check in checks)
                    self.respond(200 if ready else 503,
                                 {"status": "ready" if ready else "not_ready", "checks": checks})
                    return
                if parsed.path == "/v1/status":
                    with closing(open_read_db(db_path)) as connection:
                        snapshots = [snapshot_info(row) for row in latest_all(connection)
                                     if row["retailer"] != "sklavenitis" or not region_dbs]
                    regional = []
                    for region, path in sorted(region_dbs.items()):
                        with closing(open_read_db(path)) as connection:
                            row = latest(connection, "sklavenitis")
                            if not _region_selection_valid(row, region):
                                self.respond(503, {"error": "region_unavailable"})
                                return
                            regional.append({**snapshot_info(row), "region": region})
                    body = {"status": "pilot" if snapshots or regional else "empty",
                            "retailers": snapshots}
                    if region_dbs:
                        body["regional_snapshots"] = regional
                    self.respond(200, body)
                    return
                if parsed.path == "/v1/product-groups":
                    if group_index is None:
                        self.respond(404, {"error": "product_groups_not_configured"})
                        return
                    ids, source_ids = params.get("id", []), params.get("source_product_id", [])
                    if len(ids) + len(source_ids) > 1 or (ids and not GROUP_ID.fullmatch(ids[0])):
                        raise ValueError("Specify at most one group or source product ID")
                    if not ids and not source_ids:
                        try:
                            limit = int(params.get("limit", ["50"])[0])
                        except ValueError:
                            limit = 0
                        cursor_values = params.get("cursor", [""])
                        if (not 1 <= limit <= 100 or len(cursor_values) != 1 or
                                cursor_values[0] and not GROUP_ID.fullmatch(cursor_values[0])):
                            raise ValueError("Invalid product group page")
                        page, next_cursor = group_index.page(limit, cursor_values[0])
                        sources = {(member.retailer, member.region)
                                   for group in page for member in group.members}
                        with ExitStack() as stack:
                            connections = {
                                source: stack.enter_context(closing(open_read_db(
                                    region_dbs[source[1]] if source[1] else db_path)))
                                for source in sources
                            }
                            items = []
                            for group in page:
                                quotes = group_quotes(group, connections)
                                item = {"group_id": group.group_id,
                                        "evidence_note": group.evidence_note,
                                        "state": "ready" if quotes is not None else "needs_review"}
                                if quotes is None:
                                    item["source_product_ids"] = [member.source_product_id
                                                                  for member in group.members]
                                else:
                                    item["members"] = quotes
                                items.append(item)
                        self.respond(200, {"items": items, "next_cursor": next_cursor,
                                           "group_count": len(group_index.groups)})
                        return
                    if source_ids:
                        parse_source_product_id(source_ids[0])
                    group_id = ids[0] if ids else group_index.by_source.get(source_ids[0])
                    group = group_index.groups.get(group_id) if group_id else None
                    if group is None:
                        self.respond(404, {"error": "product_group_not_found"})
                        return
                    with ExitStack() as stack:
                        connections = {
                            (member.retailer, member.region): stack.enter_context(closing(
                                open_read_db(region_dbs[member.region] if member.region else db_path)))
                            for member in group.members
                        }
                        items = group_quotes(group, connections)
                    if items is None:
                        self.respond(503, {"error": "product_group_needs_review"})
                    else:
                        self.respond(200, {"group_id": group.group_id,
                                           "evidence_note": group.evidence_note,
                                           "members": items})
                    return
                region_values = params.get("region")
                region = None
                if region_values is not None:
                    if len(region_values) != 1 or region_values[0] not in region_dbs:
                        raise ValueError("Invalid region")
                    region = region_values[0]
                source_id = None
                if parsed.path == "/v1/source-products":
                    if region_values is not None or len(params.get("id", [])) != 1:
                        raise ValueError("Invalid source product query")
                    source_id = parse_source_product_id(params["id"][0])
                    if source_id[1] is not None and source_id[1] not in region_dbs:
                        raise ValueError("Unconfigured source product region")
                    region = source_id[1]
                item_match = re.fullmatch(
                    r"/v1/quotes/([a-z][a-z0-9_-]{1,39})/([a-zA-Z0-9_.-]{1,120})",
                    parsed.path)
                identity_match = IDENTITY_LINK.fullmatch(parsed.path)
                retailer = (item_match.group(1) if item_match else
                            identity_match.group(1) if identity_match else
                            source_id[0] if source_id else
                            params.get("retailer", [""])[0] if parsed.path in
                            ("/v1/quotes", "/v1/snapshots", "/v1/identity-links") else None)
                if retailer == "sklavenitis" and region_dbs and region is None:
                    self.respond(400, {"error": "region_required"})
                    return
                if region is not None and retailer != "sklavenitis":
                    raise ValueError("Region only applies to Sklavenitis")
                with closing(open_read_db(region_dbs[region] if region else db_path)) as connection:
                    if region and not _region_selection_valid(latest(connection, "sklavenitis"), region):
                        self.respond(503, {"error": "region_unavailable"})
                        return
                    self.route(parsed.path, params, connection, region)
            except ValueError:
                self.respond(400, {"error": "invalid_query"})
            except (sqlite3.Error, OSError):
                self.respond(503, {"error": "storage_unavailable"})

        def route(self, path: str, params: dict, connection: sqlite3.Connection,
                  region: str | None = None) -> None:
            def info(row: sqlite3.Row) -> dict:
                result = snapshot_info(row)
                if region:
                    if not _region_selection_valid(row, region):
                        raise sqlite3.DatabaseError("Regional snapshot selection changed")
                    result["region"] = region
                return result

            def positive_id(name: str) -> int | None:
                raw = params.get(name, [None])
                if len(raw) != 1 or (raw[0] is not None and
                                     (not raw[0].isdecimal() or not 1 <= int(raw[0]) <= 2**63 - 1)):
                    raise ValueError("Invalid snapshot ID")
                return int(raw[0]) if raw[0] is not None else None

            if path == "/v1/source-products":
                retailer, source_region, sku = parse_source_product_id(params["id"][0])
                snapshot = latest(connection, retailer)
                item = get_quote(connection, snapshot["id"], sku) if snapshot else None
                if item is None:
                    self.respond(404, {"error": "source_product_not_found"})
                else:
                    self.respond(200, {"snapshot": info(snapshot),
                                       "item": source_quote(item, source_region)})
                return

            identity_match = IDENTITY_LINK.fullmatch(path)
            if path == "/v1/identity-links" or identity_match:
                retailer = (identity_match.group(1) if identity_match else
                            params.get("retailer", [""])[0])
                if not RETAILER.fullmatch(retailer):
                    raise ValueError("Invalid retailer")
                audit = audits.get((retailer, region))
                if audit is None:
                    self.respond(404, {"error": "identity_audit_not_configured"})
                    return
                snapshot = latest(connection, retailer)
                if (snapshot is None or snapshot["id"] != audit.snapshot_id
                        or snapshot["observed_at"] != audit.observed_at):
                    self.respond(503, {"error": "identity_audit_outdated"})
                    return
                if identity_match:
                    link = audit.links.get(identity_match.group(2))
                    if link is None:
                        self.respond(404, {"error": "identity_not_confirmed"})
                        return
                    items = [link]
                    next_cursor = None
                else:
                    cursor = params.get("cursor", [""])[0]
                    try:
                        limit = int(params.get("limit", ["50"])[0])
                    except ValueError:
                        limit = 0
                    if (not 1 <= limit <= 100 or
                            (cursor and not POSOKANEI_ID.fullmatch(cursor))):
                        raise ValueError("Invalid identity page")
                    items, next_cursor = audit.page(limit, cursor)
                linked_items = []
                for link in items:
                    quote = get_quote(connection, snapshot["id"], link["retailer_sku"])
                    if quote is None:
                        self.respond(503, {"error": "identity_audit_outdated"})
                        return
                    linked_items.append({**link, "quote": source_quote(quote, region)})
                body = {"snapshot": info(snapshot),
                        "identity_coverage": {"linked_products": len(audit.links),
                                              "baseline_priced_count": audit.baseline_priced_count,
                                              "unresolved_count": audit.unresolved_count},
                        "items": linked_items}
                if not identity_match:
                    body["next_cursor"] = next_cursor
                self.respond(200, body)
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
                                   "items": [info(row) for row in rows],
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
                body = {"snapshot": info(snapshot),
                        "items": [source_quote(item, region) for item in items],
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
                    self.respond(200, {"snapshot": info(snapshot),
                                       "item": source_quote(item, region)})
                else:
                    self.respond(404, {"error": "quote_not_found"})
                return
            self.respond(404, {"error": "not_found"})

    return Handler


def serve(db_path: Path, host: str = "127.0.0.1", port: int = 8765,
          region_dbs: dict[str, Path] | None = None, cors_origin: str | None = None,
          required_snapshots: dict[str, str] | None = None,
          identity_audits: dict[str, Path] | None = None,
          region_identity_audits: dict[str, Path] | None = None,
          product_groups_path: Path | None = None) -> None:
    for region, path in (region_dbs or {}).items():
        with closing(open_read_db(path)) as connection:
            if not _region_selection_valid(latest(connection, "sklavenitis"), region):
                raise ValueError(f"{region} database has no matching Sklavenitis hub snapshot")
    server = ThreadingHTTPServer((host, port),
                                 make_handler(db_path, region_dbs, cors_origin, required_snapshots,
                                              identity_audits, region_identity_audits,
                                              product_groups_path))
    print(f"Serving read-only pilot API on http://{host}:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
