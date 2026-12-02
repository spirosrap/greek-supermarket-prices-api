"""Explicit one-shot collection, feed import, and local API commands."""

from __future__ import annotations

import argparse
import csv
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
from urllib.parse import urlparse

from .mymarket import collect_mymarket
from .ab import collect_ab
from .api import serve, snapshot_info
from .coverage import audit_capture, review_queue
from .feed import import_csv
from .group_review import QUEUE_COLUMNS, group_review_queue, read_group_rejections
from .group_pages import check_group_pages, read_group_queue, sample_group_queue
from .groups import load_product_groups
from .http import SourceHTTP, SourceUnavailable
from .regional import combine_regional_audits
from .sklavenitis import probe_product
from .sklavenitis_catalog import HUBS, collect_sklavenitis
from .storage import compare_snapshots, latest, latest_all, open_db, open_read_db, publish


def _named_paths(values: list[str], allowed: set[str]) -> dict[str, Path]:
    paths: dict[str, Path] = {}
    for value in values:
        name, separator, path = value.partition("=")
        if not separator or name not in allowed or not path or name in paths:
            raise ValueError("Regional paths need a unique public hub name and NAME=PATH")
        paths[name] = Path(path)
    return paths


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
    market = sub.add_parser("collect-mymarket", help="Collect three My Market package offers")
    market.add_argument("--db", type=Path, default=Path(".local/prices.db"))
    skl_collect = sub.add_parser("collect-sklavenitis", help="Collect a full anonymous eMarket category pass")
    skl_collect.add_argument("--full", action="store_true", required=True,
                             help="Explicitly request all products in the current category listing")
    skl_collect.add_argument("--db", type=Path, default=Path(".local/prices.db"))
    skl_collect.add_argument("--interval", type=float, default=1.0)
    skl_collect.add_argument("--timeout", type=float, default=90.0)
    skl_collect.add_argument("--hub", choices=sorted(HUBS),
                             help="Select one public eMarket region; use a separate database per region")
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
    audit = sub.add_parser("audit-posokanei", help="Compare a local baseline capture with a saved retailer snapshot")
    audit.add_argument("capture", type=Path)
    audit.add_argument("--retailer", default="sklavenitis")
    audit.add_argument("--baseline-retailer", help="Retailer identifier used by the comparison capture")
    audit.add_argument("--db", type=Path, default=Path(".local/prices.db"))
    audit.add_argument("--snapshot-id", type=int)
    audit.add_argument("--links", type=Path, help="CSV of reviewed accept/reject decisions for PosoKanei ID to retailer SKU pairs")
    audit.add_argument("--report", type=Path, help="Write full local link and review details as JSON")
    audit.add_argument("--review-queue", type=Path, help="Write ranked, unconfirmed title suggestions as CSV")
    audit.add_argument("--require-complete", action="store_true", help="Exit with code 2 if any identities are unresolved")
    regional = sub.add_parser("audit-posokanei-regions",
                              help="Combine independent Sklavenitis hub audits into one local review queue")
    regional.add_argument("capture", type=Path)
    regional.add_argument("--region", action="append", required=True, metavar="HUB=DB",
                          help="Saved hub snapshot database; repeat for each hub")
    regional.add_argument("--links", action="append", default=[], metavar="HUB=CSV",
                          help="Hub-specific reviewed accept/reject decisions")
    regional.add_argument("--report", type=Path, help="Write local summary and review queue as JSON")
    regional.add_argument("--review-queue", type=Path, help="Write unconfirmed cross-region suggestions as CSV")
    regional.add_argument("--require-complete", action="store_true")
    group_review = sub.add_parser("review-groups",
                                  help="Write unconfirmed AB/Sklavenitis product-group review candidates")
    group_review.add_argument("--ab-db", type=Path, required=True)
    group_review.add_argument("--skl-db", type=Path, required=True)
    group_review.add_argument("--region", choices=sorted(HUBS), required=True)
    group_review.add_argument("--groups", type=Path,
                              help="Existing accepted product groups to exclude")
    group_review.add_argument("--rejections", type=Path,
                              help="Reviewed rejected source-ID pairs to exclude")
    group_review.add_argument("--output", type=Path, required=True,
                              help="Write unconfirmed candidate pairs as CSV")
    page_review = sub.add_parser("check-group-pages",
                                 help="Inspect a bounded sample of unconfirmed retailer product pages")
    page_review.add_argument("--queue", type=Path, required=True)
    page_review.add_argument("--sample-size", type=int, default=24)
    page_review.add_argument("--seed", type=int, default=0)
    page_review.add_argument("--interval", type=float, default=1.0)
    page_review.add_argument("--output", type=Path, required=True,
                             help="Write page evidence as JSON; no groups are accepted")
    probe = sub.add_parser("probe-sklavenitis", help="Inspect one public product page without saving it")
    probe.add_argument("url")
    server = sub.add_parser("serve", help="Serve saved snapshots; never contacts a retailer")
    server.add_argument("--db", type=Path, default=Path(".local/prices.db"))
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8765)
    server.add_argument("--region-db", action="append", default=[], metavar="HUB=DB",
                        help="Serve a saved Sklavenitis hub snapshot from a separate database")
    server.add_argument("--require-snapshot", action="append", default=[],
                        metavar="RETAILER=SELECTION_KEY",
                        help="Require this current scope for /readyz (repeat for each main-db retailer)")
    server.add_argument("--identity-audit", action="append", default=[], metavar="RETAILER=JSON",
                        help="Serve confirmed PosoKanei links from a local audit of a main-db snapshot")
    server.add_argument("--region-identity-audit", action="append", default=[], metavar="HUB=JSON",
                        help="Serve confirmed links from a local audit of a configured Sklavenitis hub")
    server.add_argument("--product-groups", type=Path, metavar="JSON",
                        help="Serve manually reviewed cross-retailer groups from a local JSON file")
    server.add_argument("--cors-origin", help="Allow browser reads from this exact origin")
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
        elif args.command == "collect-mymarket":
            candidate = collect_mymarket(SourceHTTP(allowed_origin="www.mymarket.gr"))
            with closing(open_db(args.db)) as connection:
                snapshot_id = publish(connection, candidate)
                receipt = snapshot_info(connection.execute(
                    "SELECT * FROM snapshots WHERE id=?", (snapshot_id,)).fetchone())
            print(json.dumps(receipt, ensure_ascii=False, indent=2))
        elif args.command == "collect-sklavenitis":
            if args.interval < 1:
                raise ValueError("Sklavenitis collection requires at least one second between requests")
            if args.hub and args.db == Path(".local/prices.db"):
                raise ValueError("Regional Sklavenitis collection requires an explicit, separate --db")
            selection_key = (f"sklavenitis:hub:{args.hub}" if args.hub
                             else "sklavenitis:all-top-categories")
            if args.db.exists():
                with closing(open_read_db(args.db)) as connection:
                    previous = latest(connection, "sklavenitis")
                    if previous and previous["selection_key"] != selection_key:
                        raise ValueError("Sklavenitis hub differs from this database's existing snapshot")

            def skl_progress(done: int, total: int, category: str) -> None:
                print(f"Sklavenitis categories: {done}/{total} ({category})",
                      file=sys.stderr, flush=True)

            candidate = collect_sklavenitis(
                SourceHTTP(interval=args.interval, timeout=args.timeout,
                           allowed_origin="www.sklavenitis.gr"), skl_progress, args.hub)
            with closing(open_db(args.db)) as connection:
                previous = latest(connection, "sklavenitis")
                if previous and previous["selection_key"] != candidate.selection_key:
                    raise ValueError("Sklavenitis hub differs from this database's existing snapshot")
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
        elif args.command == "audit-posokanei":
            with closing(open_read_db(args.db)) as connection:
                result = audit_capture(connection, args.capture, args.retailer,
                                       args.snapshot_id, args.links, args.baseline_retailer)
                queue = review_queue(connection, result) if args.review_queue else None
            if args.report:
                args.report.parent.mkdir(parents=True, exist_ok=True)
                args.report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            if queue is not None:
                args.review_queue.parent.mkdir(parents=True, exist_ok=True)
                with args.review_queue.open("w", encoding="utf-8", newline="") as handle:
                    columns = ("posokanei_id", "posokanei_name", "posokanei_price_cents", "sku",
                               "retailer_name", "retailer_manufacturer", "retailer_price_cents", "source_url",
                               "title_score", "same_numeric_tokens", "same_pack", "same_price",
                               "lead_token_present", "candidate_strategy")
                    writer = csv.DictWriter(handle, fieldnames=columns)
                    writer.writeheader()
                    writer.writerows(queue)
            summary = {key: value for key, value in result.items()
                       if key not in ("links", "unresolved", "rejected_pairs")}
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            if args.require_complete and not result["baseline_identity_gate_passed"]:
                return 2
        elif args.command == "audit-posokanei-regions":
            databases = _named_paths(args.region, set(HUBS))
            links = _named_paths(args.links, set(databases))
            if len({path.resolve() for path in databases.values()}) != len(databases):
                raise ValueError("Each region requires a separate snapshot database")
            regions = {}
            for name, path in sorted(databases.items()):
                with closing(open_read_db(path)) as connection:
                    snapshot = latest(connection, "sklavenitis")
                    expected = {f"sklavenitis:hub:{name}"}
                    if name == "attica":
                        expected.add("sklavenitis:all-top-categories")
                    if snapshot is None or snapshot["selection_key"] not in expected:
                        raise ValueError(f"{name} database has no matching Sklavenitis hub snapshot")
                    result = audit_capture(connection, args.capture, "sklavenitis",
                                           links_path=links.get(name))
                    unclaimed = review_queue(connection, result)
                    with_claims = review_queue(connection, result, include_claimed=True)
                    seen = {(row["posokanei_id"], row["sku"], row["source_url"])
                            for row in unclaimed}
                    extra = [row for row in with_claims
                             if (row["posokanei_id"], row["sku"], row["source_url"]) not in seen]
                    regions[name] = result, unclaimed + extra
            summary, queue = combine_regional_audits(regions)
            if args.report:
                args.report.parent.mkdir(parents=True, exist_ok=True)
                args.report.write_text(json.dumps({"summary": summary, "review_queue": queue},
                                                  ensure_ascii=False, indent=2), encoding="utf-8")
            if args.review_queue:
                args.review_queue.parent.mkdir(parents=True, exist_ok=True)
                with args.review_queue.open("w", encoding="utf-8", newline="") as handle:
                    columns = ("posokanei_id", "posokanei_name", "posokanei_price_cents", "sku",
                               "source_url", "title_score", "same_numeric_tokens",
                               "same_pack", "claimed_by_other_baseline_id",
                               "claimed_baseline_ids", "duplicate_baseline_ids",
                               "competing_candidate_ids",
                               "regions", "observations_json")
                    writer = csv.DictWriter(handle, fieldnames=columns)
                    writer.writeheader()
                    for row in queue:
                        writer.writerow({**{key: (";".join(row[key]) if isinstance(row[key], list)
                                                  else row[key]) for key in columns[:-2]},
                                         "regions": ";".join(item["region"] for item in row["observations"]),
                                         "observations_json": json.dumps(row["observations"], ensure_ascii=False)})
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            if args.require_complete and summary["unresolved_baseline_count"]:
                return 2
        elif args.command == "probe-sklavenitis":
            result = probe_product(SourceHTTP(allowed_origin="www.sklavenitis.gr"), args.url)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.command == "review-groups":
            if args.ab_db.resolve() == args.skl_db.resolve():
                raise ValueError("Group review needs distinct retailer databases")
            groups = load_product_groups(args.groups) if args.groups else None
            rejected = read_group_rejections(args.rejections, args.region)
            with closing(open_read_db(args.ab_db)) as ab_db, closing(open_read_db(args.skl_db)) as skl_db:
                summary, rows = group_review_queue(ab_db, skl_db, args.region, groups, rejected)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=QUEUE_COLUMNS)
                writer.writeheader()
                writer.writerows(rows)
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        elif args.command == "check-group-pages":
            if args.queue.resolve() == args.output.resolve():
                raise ValueError("Group page evidence output must differ from the input queue")
            rows = read_group_queue(args.queue)
            selected = sample_group_queue(rows, args.sample_size, args.seed)
            report = check_group_pages(selected, interval=args.interval)
            report.update({"queue_count": len(rows), "sample_size": len(selected),
                           "sample_seed": args.seed})
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8")
            print(json.dumps({key: value for key, value in report.items() if key != "items"},
                             ensure_ascii=False, indent=2))
        else:
            region_dbs = _named_paths(args.region_db, set(HUBS))
            required_snapshots = {}
            for entry in args.require_snapshot:
                retailer, separator, selection_key = entry.partition("=")
                if not separator or not retailer or not selection_key or retailer in required_snapshots:
                    raise ValueError("Each required snapshot needs a unique RETAILER=SELECTION_KEY")
                required_snapshots[retailer] = selection_key
            identity_audits = {}
            for entry in args.identity_audit:
                retailer, separator, path = entry.partition("=")
                if not separator or not retailer or not path or retailer in identity_audits:
                    raise ValueError("Each identity audit needs a unique RETAILER=JSON")
                identity_audits[retailer] = Path(path)
            region_identity_audits = _named_paths(args.region_identity_audit, set(region_dbs))
            if len({path.resolve() for path in [args.db, *region_dbs.values()]}) != 1 + len(region_dbs):
                raise ValueError("Every served database path must be distinct")
            if args.cors_origin:
                origin = urlparse(args.cors_origin)
                if (origin.scheme not in ("http", "https") or not origin.hostname
                        or origin.path or origin.params or origin.query or origin.fragment
                        or origin.username or origin.password):
                    raise ValueError("CORS origin must be one exact HTTP(S) origin")
            serve(args.db, args.host, args.port, region_dbs, args.cors_origin,
                  required_snapshots, identity_audits, region_identity_audits,
                  args.product_groups)
    except (OSError, SourceUnavailable, ValueError, sqlite3.Error) as exc:
        print(f"pricefeed: {exc}", file=sys.stderr)
        return 1
    return 0
