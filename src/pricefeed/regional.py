"""Combine independent regional identity audits without merging regional prices."""

from __future__ import annotations

from collections import Counter, defaultdict

from .coverage import _keys


def combine_regional_audits(regions: dict[str, tuple[dict, list[dict]]]) -> tuple[dict, list[dict]]:
    """Return a union coverage summary and an unconfirmed cross-region review queue.

    Each input audit must use the same priced baseline. A confirmed link in any
    region removes that baseline ID from review, while candidate quotes retain
    their own region, price, and source URL.
    """
    if not regions:
        raise ValueError("At least one regional audit is required")
    baseline: dict[str, tuple[str, int]] | None = None
    confirmed: dict[str, list[dict]] = defaultdict(list)
    region_summary: dict[str, dict] = {}
    suggestions: dict[tuple[str, str, str], dict] = {}
    for region, (audit, queue) in sorted(regions.items()):
        if not region or audit.get("retailer") != "sklavenitis":
            raise ValueError("Regional audit must be for Sklavenitis")
        rows = [*audit["links"], *audit["unresolved"]]
        current = {
            row.get("posokanei_id", row.get("id")): (
                row.get("posokanei_name", row.get("name")),
                row.get("posokanei_price_cents", row.get("price_cents")),
            ) for row in rows
        }
        if (len(current) != len(rows) or len(current) != audit["baseline_priced_count"]
                or baseline is not None and current != baseline):
            raise ValueError("Regional audits use different or incomplete priced baselines")
        if baseline is None:
            baseline = current
        region_summary[region] = {
            "snapshot_id": audit["snapshot_id"],
            "snapshot_observed_at": audit["snapshot_observed_at"],
            "retailer_quote_count": audit["retailer_quote_count"],
            "linked_products": audit["linked_products"],
        }
        for link in audit["links"]:
            confirmed[link["posokanei_id"]].append({
                "region": region, "sku": link["retailer_sku"],
                "source_url": link["source_url"], "method": link["method"],
            })
        unresolved_ids = {row["id"] for row in audit["unresolved"]}
        for row in queue:
            product_id = row["posokanei_id"]
            if product_id not in unresolved_ids or (row["posokanei_name"],
                    row["posokanei_price_cents"]) != current[product_id]:
                raise ValueError("Regional review suggestion is outside its unresolved baseline")
            key = product_id, row["sku"], row["source_url"]
            candidate = suggestions.setdefault(key, {
                "posokanei_id": product_id,
                "posokanei_name": row["posokanei_name"],
                "posokanei_price_cents": row["posokanei_price_cents"],
                "sku": row["sku"], "source_url": row["source_url"],
                "title_score": row["title_score"],
                "same_numeric_tokens": row["same_numeric_tokens"],
                "same_pack": row["same_pack"],
                "observations": [],
            })
            candidate["title_score"] = max(candidate["title_score"], row["title_score"])
            candidate["same_numeric_tokens"] = (candidate["same_numeric_tokens"]
                                                and row["same_numeric_tokens"])
            candidate["same_pack"] = candidate["same_pack"] and row["same_pack"]
            candidate["observations"].append({
                "region": region, "retailer_name": row["retailer_name"],
                "retailer_price_cents": row["retailer_price_cents"],
                "same_price": row["same_price"],
            })
    assert baseline is not None
    title_price_groups: dict[tuple[str, int], list[str]] = defaultdict(list)
    for product_id, (name, price_cents) in baseline.items():
        title_price_groups[(_keys(name)[0], price_cents)].append(product_id)
    baseline_siblings = {
        product_id: sorted(set(group) - {product_id})
        for group in title_price_groups.values() if len(group) > 1 for product_id in group
    }
    claimed_skus = defaultdict(set)
    for product_id, links in confirmed.items():
        for link in links:
            claimed_skus[(link["region"], link["sku"])].add(product_id)
    queue_out = []
    for candidate in suggestions.values():
        product_id = candidate["posokanei_id"]
        if product_id in confirmed:
            continue
        candidate["claimed_baseline_ids"] = sorted(set().union(*(
            claimed_skus[(item["region"], candidate["sku"])]
            for item in candidate["observations"])) - {product_id})
        candidate["claimed_by_other_baseline_id"] = bool(candidate["claimed_baseline_ids"])
        candidate["duplicate_baseline_ids"] = baseline_siblings.get(product_id, [])
        queue_out.append(candidate)
    candidate_claims: dict[tuple[str, str], set[str]] = defaultdict(set)
    for row in queue_out:
        for item in row["observations"]:
            candidate_claims[(item["region"], row["sku"])].add(row["posokanei_id"])
    for row in queue_out:
        row["competing_candidate_ids"] = sorted(set().union(*(
            candidate_claims[(item["region"], row["sku"])]
            for item in row["observations"])) - {row["posokanei_id"]})
    queue_out.sort(key=lambda row: (
        bool(row["duplicate_baseline_ids"] or row["competing_candidate_ids"]
             or row["claimed_by_other_baseline_id"]),
        not (row["same_numeric_tokens"] or row["same_pack"]), -row["title_score"],
        not any(item["same_price"] for item in row["observations"]),
        -len(row["observations"]), row["posokanei_id"], row["sku"],
    ))
    unresolved_ids = set(baseline) - set(confirmed)
    suggested_ids = {row["posokanei_id"] for row in queue_out}
    summary = {
        "baseline_priced_count": len(baseline),
        "confirmed_baseline_count": len(confirmed),
        "unresolved_baseline_count": len(unresolved_ids),
        "regions": region_summary,
        "review_candidate_count": len(queue_out),
        "reviewable_baseline_count": len(suggested_ids),
        "no_suggestion_baseline_count": len(unresolved_ids - suggested_ids),
        "duplicate_title_price_baseline_count": len(baseline_siblings),
        "duplicate_title_price_unresolved_count": len(set(baseline_siblings) & unresolved_ids),
        "candidates_with_competing_baseline_ids": sum(bool(row["competing_candidate_ids"])
                                                       for row in queue_out),
        "review_candidates_by_region_count": dict(Counter(
            item["region"] for row in queue_out for item in row["observations"])),
    }
    return summary, queue_out
