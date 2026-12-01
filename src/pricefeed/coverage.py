"""Read-only product-identity audit against a local PosoKanei comparison capture."""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import sqlite3
import unicodedata

from .storage import latest, snapshot_by_id
from .text import words as _words


# These manufacturers occur as an extra leading word in the Sklavenitis title.
# Retain the rest of the title byte-for-byte after normalisation, including pack size.
SKLAVENITIS_EXTRA_PREFIXES = frozenset({
    "ΠΑΠΑΔΟΠΟΥΛΟΥ", "NESTLE", "GARNIER", "PAPOUTSANIS", "DANONE", "ΠΑΥΛΙΔΗΣ",
    "TASTY", "WELLA", "L'OREAL", "ΚΡΗΤΙΚΟΣ", "ΜΙΝΕΡΒΑ", "TOTTIS", "TSANOS",
    "ΤΣΑΤΣΑΡΩΝΑΚΗΣ", "ΠΗΓΕΣ", "ΓΙΩΤΗΣ",
})

# Aliases observed in the saved AB/PosoKanei captures. These can only add
# suggestions to the human review queue; they never create identity links.
AB_REVIEW_BRAND_ALIASES = {
    "3 αλφα": "3α", "melissa": "μελισσα", "fuzetea": "fuze",
    "lay s": "lays", "kyknos": "κυκνος", "ifantis": "υφαντης",
    "kalamata papadimitriou": "παπαδημητριου", "ηβη": "hbh",
    "boutari": "μπουταρη", "trata": "τρατα",
}


def _keys(value: str) -> tuple[str, str, tuple[str, ...], tuple[str, ...]]:
    words = _words(value)
    canonical = {"τεμαχια": "τεμ", "τεμαχιο": "τεμ", "τμχ": "τεμ", "τεμ": "τεμ",
                 "gr": "g", "γρ": "g", "g": "g", "lt": "l", "λιτρο": "l",
                 "λιτρα": "l", "l": "l", "νο": "no", "no": "no"}
    split = re.findall(r"[^\W\d_]+|\d+", " ".join(words), flags=re.UNICODE)
    return (" ".join(words), "".join(words), tuple(sorted(words)),
            tuple(sorted(canonical.get(word, word) for word in split)))


def _numbers(value: str) -> tuple[str, ...]:
    """Include digits attached to units, such as 400 in 400g."""
    return tuple(sorted(re.findall(r"\d+", " ".join(_words(value)))))


def _pack_signature(value: str) -> tuple[tuple[str, Decimal, int], ...]:
    """Normalize explicit g/kg and ml/l packs for review suggestions only."""
    normalized = unicodedata.normalize("NFD", value.casefold())
    normalized = "".join(char for char in normalized if unicodedata.category(char) != "Mn")
    packs = []
    pattern = r"(?<!\w)(?:(\d+)\s*[xχ×]\s*)?(\d+(?:[.,]\d+)?)\s*(ml|lt|l|kg|gr|g)(?!\w)"
    for match in re.finditer(pattern, normalized):
        if re.match(r"\s*(?:protein\b|πρωτειν\w*)", normalized[match.end():]):
            # A nutrient claim such as "22g protein" is not the package size.
            continue
        multiplier, amount, unit = match.groups()
        quantity = Decimal(amount.replace(",", "."))
        kind = "volume_ml" if unit in ("ml", "lt", "l") else "mass_g"
        if unit in ("lt", "l", "kg"):
            quantity *= 1000
        packs.append((kind, quantity, int(multiplier or 1)))
    return tuple(sorted(packs))


def _price_cents(value: object) -> int:
    try:
        price = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("PosoKanei comparison price is invalid") from exc
    cents = price * 100
    if not price.is_finite() or price <= 0 or cents != cents.to_integral_value():
        raise ValueError("PosoKanei comparison price has invalid precision")
    return int(cents)


def read_capture(path: Path, retailer: str) -> tuple[list[dict], int]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("retailer") != retailer:
        raise ValueError("Comparison capture has the wrong retailer")
    products = data.get("products")
    if not isinstance(products, list) or not products:
        raise ValueError("Comparison capture has no products")
    priced: list[dict] = []
    unpriced = 0
    seen: set[str] = set()
    for product in products:
        if not isinstance(product, dict) or not isinstance(product.get("id"), str):
            raise ValueError("Comparison capture has an invalid product")
        product_id = product["id"]
        if product_id in seen:
            raise ValueError("Comparison capture has duplicate product IDs")
        seen.add(product_id)
        name = product.get("name")
        entries = product.get("retailer_prices")
        if not isinstance(name, str) or not name.strip() or not isinstance(entries, list):
            raise ValueError("Comparison capture has an invalid product name or prices")
        selected = [entry for entry in entries if isinstance(entry, dict)
                    and entry.get("retailer") == retailer]
        if len(selected) > 1:
            raise ValueError("Comparison capture repeats a retailer price")
        if not selected:
            unpriced += 1
            continue
        brand = product.get("brand")
        priced.append({"id": product_id, "name": name.strip(),
                       "brand": brand.strip() if isinstance(brand, str) else None,
                       "price_cents": _price_cents(selected[0].get("price"))})
    return priced, unpriced


def _reviewed_links(path: Path | None, baseline_ids: set[str], source: dict[str, sqlite3.Row]
                    ) -> tuple[dict[str, tuple[str, str]], list[dict]]:
    if path is None:
        return {}, []
    links: dict[str, tuple[str, str]] = {}
    rejections: list[dict] = []
    seen_pairs: set[tuple[str, str]] = set()
    claimed_skus: set[str] = set()
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not {"posokanei_id", "sku", "source_url", "note"} <= set(reader.fieldnames):
            raise ValueError("Reviewed links need posokanei_id,sku,source_url,note columns")
        for row in reader:
            def field(name: str) -> str:
                value = row.get(name)
                return value.strip() if isinstance(value, str) else ""

            product_id, sku = field("posokanei_id"), field("sku")
            decision = field("decision").lower() if "decision" in reader.fieldnames else "accept"
            note = field("note")
            if (product_id not in baseline_ids or sku not in source
                    or field("source_url") != source[sku]["source_url"]
                    or not note or decision not in ("accept", "reject")
                    or (product_id, sku) in seen_pairs):
                raise ValueError("Reviewed decision is missing evidence, duplicated, or outside this snapshot")
            seen_pairs.add((product_id, sku))
            if decision == "reject":
                rejections.append({"posokanei_id": product_id, "sku": sku, "note": note})
            else:
                if product_id in links or sku in claimed_skus:
                    raise ValueError("Reviewed accept decisions repeat a product ID or SKU")
                links[product_id] = (sku, note)
                claimed_skus.add(sku)
    return links, rejections


def audit_capture(connection: sqlite3.Connection, capture: Path, retailer: str,
                  snapshot_id: int | None = None, links_path: Path | None = None,
                  baseline_retailer: str | None = None) -> dict:
    snapshot = (snapshot_by_id(connection, retailer, snapshot_id) if snapshot_id is not None
                else latest(connection, retailer))
    if snapshot is None:
        raise ValueError("Retailer snapshot was not found")
    has_manufacturer = "manufacturer" in {
        row["name"] for row in connection.execute("PRAGMA table_info(quotes)")}
    manufacturer_field = "manufacturer" if has_manufacturer else "NULL AS manufacturer"
    source = connection.execute(
        f"SELECT sku,name,price_cents,price_unit,source_url,{manufacturer_field} "
        "FROM quotes WHERE snapshot_id=?", (snapshot["id"],),
    ).fetchall()
    if not source:
        raise ValueError("Retailer snapshot has no quotes")
    baseline_retailer = baseline_retailer or retailer
    baseline, unpriced = read_capture(capture, baseline_retailer)
    indexes: list[dict[object, set[str]]] = [defaultdict(set) for _ in range(8)]
    by_sku = {quote["sku"]: quote for quote in source}
    reviewed, rejections = _reviewed_links(links_path, {product["id"] for product in baseline}, by_sku)
    for quote in source:
        for index, key in zip(indexes[:4], _keys(quote["name"])):
            index[key].add(quote["sku"])
        if retailer == "sklavenitis":
            prefix, separator, remainder = quote["name"].partition(" ")
            if separator and prefix.upper() in SKLAVENITIS_EXTRA_PREFIXES:
                indexes[4][_keys(remainder)[0]].add(quote["sku"])
        if retailer == "ab" and quote["manufacturer"]:
            manufacturer_keys = _keys(quote["manufacturer"] + " " + quote["name"])
            indexes[5][manufacturer_keys[0]].add(quote["sku"])
            indexes[6][manufacturer_keys[2]].add(quote["sku"])
            indexes[7][manufacturer_keys[3]].add(quote["sku"])

    proposed: dict[str, tuple[str, str]] = {}
    unresolved: list[dict] = []
    reviewed_skus = {sku for sku, _ in reviewed.values()}
    rejected_by_id: dict[str, set[str]] = defaultdict(set)
    for row in rejections:
        rejected_by_id[row["posokanei_id"]].add(row["sku"])
    for product in baseline:
        if product["id"] in reviewed:
            proposed[product["id"]] = (reviewed[product["id"]][0], "reviewed_link")
            continue
        title_keys = _keys(product["name"])
        keys = (*title_keys, title_keys[0], title_keys[0], title_keys[2], title_keys[3])
        methods = ("exact_title", "compact_title", "same_tokens", "canonical_tokens",
                   "extra_manufacturer_prefix", "source_manufacturer_title",
                   "source_manufacturer_same_tokens", "source_manufacturer_canonical_tokens")
        checks = list(zip(indexes, keys, methods))
        if retailer == "ab" and product["brand"]:
            brand_words = _words(product["brand"])
            title_words = _words(product["name"])
            if brand_words and title_words[:len(brand_words)] == brand_words:
                remainder_keys = _keys(" ".join(title_words[len(brand_words):]))
                checks.extend((
                    (indexes[5], remainder_keys[0], "parent_brand_manufacturer_title"),
                    (indexes[6], remainder_keys[2], "parent_brand_manufacturer_same_tokens"),
                ))
        for index, key, method in checks:
            candidates = index.get(key, set()) - rejected_by_id[product["id"]]
            if method == "source_manufacturer_canonical_tokens":
                pack = _pack_signature(product["name"])
                candidates = {sku for sku in candidates
                              if pack and pack == _pack_signature(by_sku[sku]["name"])}
            if candidates:
                if len(candidates) == 1:
                    sku = next(iter(candidates))
                    if sku in reviewed_skus:
                        unresolved.append({**product, "reason": "claimed_by_reviewed_link",
                                           "candidate_skus": [sku]})
                    else:
                        proposed[product["id"]] = (sku, method)
                else:
                    unresolved.append({**product, "reason": "multiple_source_titles",
                                       "candidate_skus": sorted(candidates)})
                break
        else:
            reason = "reviewed_rejection" if rejected_by_id[product["id"]] else "no_conservative_title_match"
            unresolved.append({**product, "reason": reason,
                               "candidate_skus": []})

    # A new token candidate must not displace an existing, stronger link.
    proposed_by_sku: dict[str, list[str]] = defaultdict(list)
    for product_id, (sku, _) in proposed.items():
        proposed_by_sku[sku].append(product_id)
    baseline_by_id = {product["id"]: product for product in baseline}
    for sku, product_ids in proposed_by_sku.items():
        def rank(product_id: str) -> int:
            method = proposed[product_id][1]
            return {"source_manufacturer_same_tokens": 1,
                    "source_manufacturer_canonical_tokens": 2,
                    "parent_brand_manufacturer_title": 3,
                    "parent_brand_manufacturer_same_tokens": 4}.get(method, 0)

        strongest_rank = min(rank(product_id) for product_id in product_ids)
        stronger = [product_id for product_id in product_ids
                    if rank(product_id) == strongest_rank]
        if len(stronger) == 1:
            for product_id in product_ids:
                if product_id != stronger[0]:
                    unresolved.append({**baseline_by_id[product_id],
                                       "reason": "claimed_by_stronger_match",
                                       "candidate_skus": [sku]})
                    del proposed[product_id]

    claims = Counter(sku for sku, _ in proposed.values())
    accepted: list[dict] = []
    for product_id, (sku, method) in proposed.items():
        product = baseline_by_id[product_id]
        if claims[sku] > 1:
            unresolved.append({**product, "reason": "duplicate_baseline_claim",
                               "candidate_skus": [sku]})
            continue
        quote = by_sku[sku]
        accepted.append({"posokanei_id": product_id, "posokanei_name": product["name"],
                         "posokanei_price_cents": product["price_cents"], "retailer_sku": sku,
                         "retailer_name": quote["name"], "retailer_price_cents": quote["price_cents"],
                         "price_unit": quote["price_unit"], "source_url": quote["source_url"],
                         "method": method, "review_note": reviewed[product_id][1] if method == "reviewed_link" else None,
                         "same_price": quote["price_cents"] == product["price_cents"]})
    accepted.sort(key=lambda row: row["posokanei_id"])
    unresolved.sort(key=lambda row: row["id"])
    if len(accepted) + len(unresolved) != len(baseline):
        raise AssertionError("Comparison partition is incomplete")
    return {
        "retailer": retailer, "baseline_retailer": baseline_retailer,
        "snapshot_id": snapshot["id"],
        "snapshot_observed_at": snapshot["observed_at"],
        "baseline_source": str(capture), "baseline_priced_count": len(baseline),
        "baseline_unpriced_count": unpriced, "retailer_quote_count": len(source),
        "linked_products": len(accepted),
        "one_to_one_title_links": sum(row["method"] != "reviewed_link" for row in accepted),
        "reviewed_link_count": sum(row["method"] == "reviewed_link" for row in accepted),
        "reviewed_rejection_count": len(rejections),
        "unresolved_count": len(unresolved),
        "unresolved_by_reason": dict(Counter(row["reason"] for row in unresolved)),
        "same_price_count": sum(row["same_price"] for row in accepted),
        "different_price_count": sum(not row["same_price"] for row in accepted),
        "baseline_identity_gate_passed": not unresolved,
        "links": accepted, "unresolved": unresolved, "rejected_pairs": rejections,
    }


def review_queue(connection: sqlite3.Connection, audit: dict, per_product: int = 3,
                 include_claimed: bool = False) -> list[dict]:
    """Rank possible links for human review; these never count as confirmed coverage."""
    if not 1 <= per_product <= 10:
        raise ValueError("Review queue needs between one and ten suggestions per product")
    has_manufacturer = "manufacturer" in {
        row["name"] for row in connection.execute("PRAGMA table_info(quotes)")}
    manufacturer_field = "manufacturer" if has_manufacturer else "NULL AS manufacturer"
    source = connection.execute(
        f"SELECT sku,name,price_cents,source_url,{manufacturer_field} "
        "FROM quotes WHERE snapshot_id=?",
        (audit["snapshot_id"],),
    ).fetchall()
    claimed = {row["retailer_sku"] for row in audit["links"]}
    rejected = {(row["posokanei_id"], row["sku"]) for row in audit["rejected_pairs"]}
    available = {row["sku"]: row for row in source if include_claimed or row["sku"] not in claimed}
    search_names = {
        sku: (f"{row['manufacturer']} {row['name']}"
              if audit["retailer"] == "ab" and row["manufacturer"] else row["name"])
        for sku, row in available.items()
    }
    words = {sku: set(_words(name)) for sku, name in search_names.items()}
    numbers = {sku: _numbers(row["name"]) for sku, row in available.items()}
    packs = {sku: _pack_signature(row["name"]) for sku, row in available.items()}
    inverted: dict[str, set[str]] = defaultdict(set)
    ab_price_pack: dict[tuple[int, tuple], set[str]] = defaultdict(set)
    ab_price_numbers: dict[tuple[int, tuple[str, ...]], set[str]] = defaultdict(set)
    for sku, tokens in words.items():
        for token in tokens:
            if len(token) >= 4:
                inverted[token].add(sku)
        if audit["retailer"] == "ab" and packs[sku]:
            ab_price_pack[(available[sku]["price_cents"], packs[sku])].add(sku)
        if audit["retailer"] == "ab" and numbers[sku]:
            ab_price_numbers[(available[sku]["price_cents"], numbers[sku])].add(sku)
    suggestions: list[dict] = []
    for product in audit["unresolved"]:
        baseline_words = _words(product["name"])
        tokens = set(baseline_words)
        lead = next((token for token in baseline_words if len(token) >= 3), None)
        baseline_numbers = _numbers(product["name"])
        baseline_pack = _pack_signature(product["name"])
        rare = sorted((token for token in tokens if len(token) >= 4 and
                       1 <= len(inverted[token]) <= 250),
                      key=lambda token: (len(inverted[token]), token))[:3]
        candidates: set[str] = set()
        for token in rare:
            candidates.update(inverted[token])
        ranked: list[tuple[float, str, bool, str]] = []
        normalized = " ".join(_words(product["name"]))

        def candidate_score(title: str) -> float:
            title_words = _words(title)
            title_tokens = set(title_words)
            overlap = len(tokens & title_tokens) / len(tokens | title_tokens)
            similarity = SequenceMatcher(None, normalized, " ".join(title_words)).ratio()
            return (overlap + similarity) / 2

        def rank_candidates(fallback: bool) -> None:
            for sku in candidates:
                if (product["id"], sku) in rejected:
                    continue
                lead_present = not lead or lead in words[sku]
                if fallback and lead_present:
                    continue
                if not fallback and not lead_present:
                    continue
                score = candidate_score(available[sku]["name"])
                if search_names[sku] != available[sku]["name"]:
                    score = max(score, candidate_score(search_names[sku]))
                score = round(score, 4)
                same_pack = bool(baseline_pack) and packs[sku] == baseline_pack
                same_price = available[sku]["price_cents"] == product["price_cents"]
                same_numbers = numbers[sku] == baseline_numbers
                if fallback:
                    # A transliterated leading brand can lower the title score even
                    # when the remaining title, numeric tokens, pack and price agree.
                    if (audit["retailer"] == "ab" and available[sku]["manufacturer"]
                            and same_price and ((same_pack and same_numbers and score >= 0.5)
                                                    or ((same_pack or same_numbers) and score >= 0.65))):
                        ranked.append((score, sku, lead_present, "title"))
                elif score >= 0.5 or (same_pack and same_price and score >= 0.3):
                    ranked.append((score, sku, lead_present, "title"))

        rank_candidates(False)
        if not ranked and audit["retailer"] == "ab":
            rank_candidates(True)
        if not ranked and audit["retailer"] == "ab" and product.get("brand") and baseline_pack:
            # A unique same-price/pack candidate with the same manufacturer is useful
            # for review when title vocabulary diverges. It is never an identity link.
            matches = ab_price_pack.get((product["price_cents"], baseline_pack), set())
            if len(matches) == 1:
                sku = next(iter(matches))
                manufacturer = available[sku]["manufacturer"]
                if (manufacturer and _keys(product["brand"])[0] == _keys(manufacturer)[0]
                        and (product["id"], sku) not in rejected):
                    score = max(candidate_score(available[sku]["name"]),
                                candidate_score(search_names[sku]))
                    ranked.append((round(score, 4), sku, not lead or lead in words[sku],
                                   "brand_price_pack"))
        if not ranked and audit["retailer"] == "ab" and baseline_pack:
            matches = ab_price_pack.get((product["price_cents"], baseline_pack), set())
            if len(matches) == 1:
                sku = next(iter(matches))
                if (product["id"], sku) not in rejected:
                    score = max(candidate_score(available[sku]["name"]),
                                candidate_score(search_names[sku]))
                    if score >= 0.5:
                        ranked.append((round(score, 4), sku, not lead or lead in words[sku],
                                       "price_pack_title"))
        if not ranked and audit["retailer"] == "ab" and product.get("brand") and baseline_pack:
            # A different-script or parent brand can hide an otherwise distinctive
            # title. Keep these same-price/pack suggestions for human review only.
            brand_words = _words(product["brand"])
            if brand_words and baseline_words[:len(brand_words)] == brand_words:
                remainder = baseline_words[len(brand_words):]
                remainder_tokens = set(remainder)
                remainder_title = " ".join(remainder)
                remainder_numbers = _numbers(remainder_title)
                brand_key = _keys(product["brand"])[0]
                expected_manufacturer = AB_REVIEW_BRAND_ALIASES.get(brand_key)
                candidates = (ab_price_pack.get((product["price_cents"], baseline_pack), set())
                              if expected_manufacturer else ())
                for sku in candidates:
                    if ((product["id"], sku) in rejected or not available[sku]["manufacturer"]
                            or numbers[sku] != remainder_numbers
                            or _keys(available[sku]["manufacturer"])[0] != expected_manufacturer):
                        continue
                    source_words = _words(available[sku]["name"])
                    source_tokens = set(source_words)
                    overlap = len(remainder_tokens & source_tokens) / len(remainder_tokens | source_tokens)
                    similarity = SequenceMatcher(None, remainder_title, " ".join(source_words)).ratio()
                    score = round((overlap + similarity) / 2, 4)
                    if score >= 0.43:
                        ranked.append((score, sku, not lead or lead in words[sku],
                                       "brandless_price_pack"))
        if not ranked and audit["retailer"] == "ab" and product.get("brand") and not baseline_pack:
            # Count-based products such as tablets or doses have no g/ml pack.
            # Equal counts and prices may help review, but cannot prove identity.
            brand_words = _words(product["brand"])
            if brand_words and baseline_words[:len(brand_words)] == brand_words:
                remainder = baseline_words[len(brand_words):]
                remainder_title = " ".join(remainder)
                remainder_numbers = _numbers(remainder_title)
                brand_key = _keys(product["brand"])[0]
                expected_manufacturer = AB_REVIEW_BRAND_ALIASES.get(brand_key, brand_key)
                for sku in ab_price_numbers.get((product["price_cents"], remainder_numbers), set()):
                    if (not remainder_numbers or (product["id"], sku) in rejected
                            or _keys(available[sku]["manufacturer"] or "")[0] != expected_manufacturer):
                        continue
                    source_words = _words(available[sku]["name"])
                    overlap = len(set(remainder) & set(source_words)) / len(set(remainder) | set(source_words))
                    similarity = SequenceMatcher(None, remainder_title, " ".join(source_words)).ratio()
                    score = round((overlap + similarity) / 2, 4)
                    if score >= 0.3:
                        ranked.append((score, sku, not lead or lead in words[sku],
                                       "count_price_brand"))
        ranked.sort(key=lambda pair: (
            numbers[pair[1]] != baseline_numbers and not (
                baseline_pack and packs[pair[1]] == baseline_pack),
            -pair[0], pair[1]))
        for score, sku, lead_present, strategy in ranked[:per_product]:
            row = available[sku]
            suggestions.append({
                "posokanei_id": product["id"], "posokanei_name": product["name"],
                "posokanei_price_cents": product["price_cents"], "sku": sku,
                "retailer_name": row["name"], "retailer_price_cents": row["price_cents"],
                "retailer_manufacturer": row["manufacturer"],
                "source_url": row["source_url"], "title_score": score,
                "same_numeric_tokens": numbers[sku] == baseline_numbers,
                "same_pack": bool(baseline_pack) and packs[sku] == baseline_pack,
                "same_price": row["price_cents"] == product["price_cents"],
                "lead_token_present": lead_present,
                "candidate_strategy": strategy,
            })
    suggestions.sort(key=lambda row: (not (row["same_numeric_tokens"] or row["same_pack"]),
                                      -row["title_score"],
                                      not row["same_price"], row["posokanei_id"], row["sku"]))
    return suggestions
