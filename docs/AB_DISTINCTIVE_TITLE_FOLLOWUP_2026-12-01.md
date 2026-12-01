# AB distinctive-title follow-up — 2026-12-01

This continues the [identity gap follow-up](AB_IDENTITY_GAP_FOLLOWUP_2026-12-01.md) on the same saved 15,301-quote AB snapshot and 3,631 priced PosoKanei AB products. No new bulk collection was run. The raw captures and individual reviewed decisions stay local and do not provide API quotes.

We reviewed **147 more distinct PosoKanei–AB pairs** in the saved queue. Their numeric title scores are modest because AB often omits the PosoKanei brand or rewrites product words. The score was used only to find candidates: each full saved product/manufacturer title was read for its named line and variant. Every accepted pair also had an equal explicit pack, numeric tokens, and saved cent price; its next eligible same-pack/price/numeric suggestion was at least 0.1 weaker, and its AB SKU had no other high-title same-pack/price/numeric claim in the current queue. The 147 consist of 47 pairs scoring 0.60–0.70, 76 scoring 0.50–0.60, and 24 scoring 0.40–0.50. None became an automatic matching rule.

Examples include distinct Pantene Smooth & Sleek shampoo sizes, Ben's 10-minute 1kg rice, distinct ARLA Protein Food to Go flavours, Misko pasta shapes, and strawberry versus chocolate Nutri Valley protein bars. We excluded the same-price SYOSS Repair suggestion for a Color shampoo SKU because it competed with the distinct Color product, and left other flavour, ingredient, origin, and pack-form uncertainties unresolved. Product pages and images were **not** individually inspected for these text reviews.

| Audit against 3,631 priced PosoKanei AB listings | Count |
| --- | ---: |
| Confirmed before this pass | 1,895 |
| Newly reviewed links | 147 |
| **Confirmed with local crosswalk** | **2,042** |
| Same saved cent price among confirmed | 2,012 |
| Different saved cent price among confirmed | 30 |
| **Unresolved priced listings** | **1,589** |
| Unresolved IDs with at least one unconfirmed queue suggestion | 1,372 |
| Unresolved IDs without a queue suggestion | 217 |
| Baseline listings without an AB price | 271 |

The local crosswalk has 1,511 accepted decisions and two rejected decisions. All 1,895 previously confirmed ID/SKU mappings remain unchanged; accepted IDs and SKUs are unique. `audit-posokanei --require-complete` still exits 2 because the identity gate is not met. The 30 saved price differences are unchanged from the preceding pass.

To reproduce with the separately saved captures and local reviewed CSV:

```bash
pricefeed audit-posokanei .local/posokanei-ab.json \
  --retailer ab --baseline-retailer ab_vasilopoulos \
  --db .local/ab-manufacturer-full.db \
  --links .local/ab-reviewed-links.csv \
  --report .local/ab-reviewed-audit.json \
  --review-queue .local/ab-reviewed-queue.csv --require-complete
```

Further identity decisions need stronger evidence for the 1,372 suggested products, especially source-page and image checks for near-duplicate variants. The 217 without suggestions need direct catalogue searches and careful treatment of promotional packs and spelling differences. The separate replacement-feed gates still include repeated collection, location and promotion semantics, price-difference investigation, and source-reuse terms. Text agreement in one day's capture cannot establish full coverage or production freshness.
