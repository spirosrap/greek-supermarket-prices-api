# AB brand and count review — 2026-12-01

This continues the [transliteration review](AB_TEXT_TRANSLITERATION_REVIEW_2026-12-01.md) on the same saved AB and PosoKanei captures. There was no new bulk collection. The 15,301-quote AB snapshot and 3,631 priced PosoKanei AB listings are still a one-day, anonymous-storefront comparison.

## Review-only candidate discovery

The queue now has two additional **unconfirmed** suggestion paths. First, when the baseline title begins with its saved brand, a curated AB review alias can compare the remaining title against an AB product at the same saved cent price and explicit g/ml pack. The candidate must have the expected AB manufacturer, the same numeric tokens after removing the baseline brand, and a brandless title score of at least 0.43. For example, the leading `3` in `3 ΑΛΦΑ Ρύζι Basmati Ινδίας 500g` is a brand token, not a second pack number; the AB manufacturer is `3Α`. The alias table is used only for review suggestions.

Second, products described by a count rather than g/ml can be suggested when their saved price, numeric count, and brand/manufacturer agree and their brandless title score reaches 0.3. This surfaced candidates such as `TENA Discreet Mini` 20 pieces. Both paths run only after the earlier queue strategies find no suggestion. Neither path changes automatic identity matching or counts a suggestion as coverage. Tests check an unrelated brand, a different product type, and a different count stay out of the corresponding queues.

The first path surfaced suggestions for 48 previously unserved baseline IDs; the count path surfaced another 16. We manually checked and accepted 37 brand/pack pairs and eight count-based pairs. The local crosswalk notes the distinguishing product line, flavor or shape, pack or count, manufacturer/title, source URL, and saved price for each. Product pages and images were not individually inspected for these text reviews. We kept uncertain variants unresolved, including FuzeTea lemon/lemongrass versus AB lemon/verbena, Ariel Extra Stain Removal versus AB Extra Clean, and TENA Extra versus AB Mini.

| Audit against 3,631 priced PosoKanei AB listings | Count |
| --- | ---: |
| Confirmed automatically by current code, before local reviews | 1,019 |
| Additional individually reviewed links | 458 |
| **Confirmed with local reviewed links** | **1,477** |
| Same saved cent price among confirmed | 1,453 |
| Different saved cent price among confirmed | 24 |
| **Unresolved priced listings** | **2,154** |
| Baseline listings without an AB price | 271 |

The local crosswalk has 946 accepted decisions and one rejection. All 1,432 previously confirmed ID/SKU mappings remain unchanged, and accepted SKUs are unique. The refreshed queue suggests at least one AB SKU for 1,914 unresolved IDs and none for 240. A suggestion is an investigation lead, not evidence that the baseline product is present under that AB SKU. The baseline identity gate remains **failed**.

To reproduce the local audit with separately saved captures and reviewed CSV:

```bash
pricefeed audit-posokanei .local/posokanei-ab.json \
  --retailer ab --baseline-retailer ab_vasilopoulos \
  --db .local/ab-manufacturer-full.db \
  --links .local/ab-reviewed-links.csv \
  --report .local/ab-reviewed-audit.json \
  --review-queue .local/ab-reviewed-queue.csv --require-complete
```

Exit code 2 is expected while IDs remain unresolved. The 240 no-suggestion IDs and the 1,914 suggested IDs still need separate evidence checks. Some may refer to a different variant, a changed pack or price, or a product absent from this public AB snapshot. A shared product identifier or a retailer-provided crosswalk would materially reduce the remaining manual work. Multi-day freshness, location, promotion, source-reuse, and price-difference checks remain separate requirements for a replacement feed.
