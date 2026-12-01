"""Explicit one-shot collection, feed import, and local API commands."""

from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

from .ab import collect_ab
from .api import serve, snapshot_info
from .feed import import_csv
from .http import SourceHTTP, SourceUnavailable
from .sklavenitis import probe_product
from .storage import compare_snapshots, latest_all, open_db, open_read_db, publish


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pricefeed")
    sub = parser.add_subparsers(dest="command", required=True)
    collect = sub.add_parser("collect-ab", help="Collect a bounded sample directly from AB's storefront")
    collect.add_argument("--db", type=Path, default=Path(".local/prices.db"))
    collection_size = collect.add_mutually_exclusive_group()
    collection_size.add_argument("--max-products", type=int, default=24)
    collection_size.add_argument("--full", action="store_true", help="Collect every product in AB's public sitemap")
    collect.add_argument("--batch-size", type=int, default=12)
    collect.add_argument("--interval", type=float, default=1.0)
    feed = sub.add_parser("import-feed", help="Import an independently supplied retailer CSV")
    feed.add_argument("file", type=Path)
    feed.add_argument("--retailer", required=True)
    feed.add_argument("--minimum-rows", type=int, default=1)
    feed.add_argument("--db", type=Path, default=Path(".local/prices.db"))
    status = sub.add_parser("status", help="Show the last validated snapshots")
    status.add_argument("--db", type=Path, default=Path(".local/prices.db"))
    compare = sub.add_parser("compare-snapshots", help="Compare two validated snapshots for one retailer")
    compare.add_argument("--retailer", required=True)
    compare.add_argument("--db", type=Path, default=Path(".local/prices.db"))
    compare.add_argument("--older-id", type=int)
    compare.add_argument("--newer-id", type=int)
    probe = sub.add_parser("probe-sklavenitis", help="Inspect one public product page without saving it")
    probe.add_argument("url")
    server = sub.add_parser("serve", help="Serve saved snapshots; never contacts a retailer")
    server.add_argument("--db", type=Path, default=Path(".local/prices.db"))
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    try:
        if args.command == "collect-ab":
            def progress(done: int, total: int) -> None:
                if args.full and (done == total or done % 500 == 0):
                    print(f"AB products requested: {done}/{total}", file=sys.stderr, flush=True)

            candidate = collect_ab(SourceHTTP(interval=args.interval),
                                   None if args.full else args.max_products,
                                   args.batch_size, progress)
            with closing(open_db(args.db)) as connection:
                snapshot_id = publish(connection, candidate)
                receipt = snapshot_info(connection.execute(
                    "SELECT * FROM snapshots WHERE id=?", (snapshot_id,)).fetchone())
            print(json.dumps(receipt, ensure_ascii=False, indent=2))
        elif args.command == "import-feed":
            candidate = import_csv(args.file, args.retailer, args.minimum_rows)
            with closing(open_db(args.db)) as connection:
                snapshot_id = publish(connection, candidate)
                receipt = snapshot_info(connection.execute(
                    "SELECT * FROM snapshots WHERE id=?", (snapshot_id,)).fetchone())
            print(json.dumps(receipt, ensure_ascii=False, indent=2))
        elif args.command == "status":
            with closing(open_db(args.db)) as connection:
                print(json.dumps([snapshot_info(row) for row in latest_all(connection)],
                                 ensure_ascii=False, indent=2))
        elif args.command == "compare-snapshots":
            with closing(open_read_db(args.db)) as connection:
                result = compare_snapshots(connection, args.retailer, args.older_id, args.newer_id)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.command == "probe-sklavenitis":
            result = probe_product(SourceHTTP(allowed_origin="www.sklavenitis.gr"), args.url)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            serve(args.db, args.host, args.port)
    except (OSError, SourceUnavailable, ValueError, sqlite3.Error) as exc:
        print(f"pricefeed: {exc}", file=sys.stderr)
        return 1
    return 0
