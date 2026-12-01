# AB high-signal title review — 2026-12-01

This continues the [title and package follow-up](AB_TITLE_PACKAGE_REVIEW_2026-12-01.md) using the same saved AB snapshot of 15,301 priced SKUs and separately captured PosoKanei AB baseline of 3,631 priced products. No new bulk collection was run. Raw captures, individual decisions, and the review queue stay local; none are used to serve API quotes.

We compared another **156 distinct PosoKanei–AB pairs** in two bounded passes through the saved review queue. Each accepted pair had the same explicit pack, numeric tokens, and saved cent price, one unclaimed AB SKU, and a title score at least 0.1 above its next eligible same-pack/price/numeric suggestion. The first 50 scored at least 0.88; the next 106 scored at least 0.82. For each, the full saved titles were read for product line and variant, and the crosswalk records both names, the AB source URL, and the specific text-review basis. These are **manual text decisions**, not a new automatic matching rule. The individual pages and images were not inspected in this pass.

Examples include separate 250ml and 1L Olympos fruit-juice variants, the 200g Vitaline chocolate and vanilla protein puddings, separate Kris Kris wheat-toast pack sizes, Misko wholemeal pasta shapes, and distinct 2% and 5% Olympos yogurt packs. Product variants were not inferred from equal prices. We deliberately left apparently close pairs unresolved where the saved title omits a potentially important distinction: Colgate Max White Purple Reveal versus Purple, Oral-B Luxe Perfection versus its peppermint variant, President plain versus Soft butter, Life Kalimera versus plain orange juice, and Dove Advanced Care versus plain Nourishing Care. The duplicate-claim PescANOVA shrimp and Ajax Classic glass-cleaner pairs also remain unresolved.

| Audit against 3,631 priced PosoKanei AB listings | Count |
| --- | ---: |
| Confirmed in preceding review | 1,507 |
| Newly reviewed links | 156 |
| **Confirmed with local crosswalk** | **1,663** |
| Same saved cent price among confirmed | 1,639 |
| Different saved cent price among confirmed | 24 |
| **Unresolved priced listings** | **1,968** |
| Unresolved IDs with at least one unconfirmed queue suggestion | 1,736 |
| Unresolved IDs with no queue suggestion | 232 |
| Baseline listings without an AB price | 271 |

The local crosswalk now contains 1,132 accepted pairs and two rejected pairs. All 1,507 previously confirmed ID/SKU mappings remain unchanged; accepted IDs and SKUs are unique. The 24 price differences predate this pass and still need separate freshness, promotion, and location analysis. The audit's `--require-complete` gate exits 2 because 1,968 priced identities remain unresolved.

To reproduce with the separately saved captures and local reviewed CSV:

```bash
pricefeed audit-posokanei .local/posokanei-ab.json \
  --retailer ab --baseline-retailer ab_vasilopoulos \
  --db .local/ab-manufacturer-full.db \
  --links .local/ab-reviewed-links.csv \
  --report .local/ab-reviewed-audit.json \
  --review-queue .local/ab-reviewed-queue.csv --require-complete
```

The next identity work is to verify the remaining queue candidates against source pages or images, especially near-duplicate variants and multiple claims to one SKU. The 232 without suggestions require direct catalogue search, promotional-pack normalization, or stronger shared identifiers. Neither text/price agreement nor AB's larger raw SKU count proves complete product coverage. Multi-day freshness, geographic price scope, promotion semantics, reuse terms, and the existing price differences remain separate replacement-feed gates.
