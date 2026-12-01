# AB text and transliteration follow-up — 2026-12-01

This continues the [bounded image review](AB_IMAGE_REVIEW_2026-12-01.md) with the same saved AB and PosoKanei captures. No new bulk collection was made. We checked 28 distinctive product lines in the saved review queue by title, variant, explicit pack, saved cent price, and one-to-one SKU selection. These were local human-reviewed links, not new automatic rules; their notes name the specific product and say that the pages and images were not individually inspected.

The remaining no-suggestion group exposed a review-queue gap. `MELISSA Σιμιγδάλι Χονδρό 500gr` and AB's `ΜΕΛΙΣΣΑ Σιμιγδάλι Χονδρό 500 gr` agreed in product words, 500g pack, and saved price, but the Latin leading brand word was absent from AB's Greek manufacturer/title. The former fallback title-score threshold excluded it. The AB-only review queue now also suggests a candidate with a missing lead token at score 0.5 or higher when manufacturer, numeric tokens, explicit pack, and saved cent price all agree. This still does **not** make an automatic identity link. A focused test keeps the fine-semolina variant out of the coarse-semolina queue.

On the same audit, the queue change surfaced candidates for 54 previously unserved PosoKanei IDs. We manually checked 18 Melissa pasta or semolina pairs, including gluten-free, wholemeal, Golden Selection, and size variants, and accepted their distinct AB SKUs. The other new suggestions remain unconfirmed. Price equality supported review; it was not treated as identity proof on its own.

| Audit against 3,631 priced PosoKanei AB listings | Count |
| --- | ---: |
| Confirmed automatically by current code, before local reviews | 1,019 |
| Additional individually reviewed links | 413 |
| **Confirmed with local reviewed links** | **1,432** |
| Same saved cent price among confirmed | 1,408 |
| Different saved cent price among confirmed | 24 |
| **Unresolved priced listings** | **2,199** |
| Baseline listings without an AB price | 271 |

The local crosswalk has 901 accepted decisions and one rejection. All 1,386 previously confirmed ID/SKU mappings remain unchanged; accepted SKUs are unique. The refreshed queue suggests at least one AB SKU for 1,895 unresolved IDs and none for 304. The 304 may include missing products, changed packs, different prices, and vocabulary the queue cannot yet bridge. The baseline identity gate remains **failed**.

Reproduce the local audit with the separately saved captures and reviewed CSV:

```bash
pricefeed audit-posokanei .local/posokanei-ab.json \
  --retailer ab --baseline-retailer ab_vasilopoulos \
  --db .local/ab-manufacturer-full.db \
  --links .local/ab-reviewed-links.csv \
  --report .local/ab-reviewed-audit.json \
  --review-queue .local/ab-reviewed-queue.csv --require-complete
```

An exit code of 2 remains expected. Completing the comparison requires further identity evidence for the 1,895 suggested and 304 unsuggested IDs, then separate freshness, location, promotion, source-reuse, and price-difference checks. Neither the 15,301 AB quote count nor a suggested text match proves the public catalogue contains every PosoKanei product.
