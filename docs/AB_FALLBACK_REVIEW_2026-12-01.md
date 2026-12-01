# AB identity fallback and review — 2026-12-01

This continues the [earlier AB identity review](AB_REVIEW_CONTINUATION_2026-12-01.md) against the same saved 15,301-quote AB storefront snapshot and 3,631 priced PosoKanei AB listings. No new bulk retailer collection was made. The goal is to identify more genuine product pairs while keeping uncertain matches out of confirmed coverage.

The saved-snapshot review queue now uses two additional **suggestion-only** fallbacks when its title search finds nothing. For AB, it indexes unclaimed SKUs by saved cent price and normalized explicit g/kg or ml/l pack. It suggests a pair only when exactly one unclaimed SKU has that price and pack and either (a) the PosoKanei brand exactly matches AB's manufacturer, or (b) the existing combined title score is at least 0.5. `candidate_strategy` marks these as `brand_price_pack` or `price_pack_title`. The title route can cross Greek/Latin brand spellings and subbrand differences, so a reviewer must still check the brand or producer. Neither route changes the automatic identity matcher, and an equal price is never identity proof.

We reviewed 58 previously queued unique product-line/pack pairs, then 29 of the 37 new exact-manufacturer fallback leads, then 30 of the 46 higher-scoring price/pack title leads. The 117 new accepted pairs retain a product-specific explanation and saved AB source URL in the local crosswalk. The same-price/pack fallback also surfaced an **incorrect** pair: PosoKanei's `AGRINO Brown Family` parboiled rice for pilaf versus AB's brown rice for stuffed vegetables. It is recorded as a rejected decision, so that pair will not reappear in future review queues. Other ambiguous suggestions, including `ILLY Decaffeinato` versus `Classico` and `7 ΘΑΛΑΣΣΕΣ` shrimp versus an AB-labelled shrimp product, were not accepted. The 117 accept decisions were based on saved source manufacturer, title, URL, and price; their product pages were not individually opened.

| Audit against 3,631 priced PosoKanei AB listings | Count |
| --- | ---: |
| Confirmed automatically by current code, before local reviews | 1,019 |
| Additional individually reviewed links | 228 |
| **Confirmed with local reviewed links** | **1,247** |
| Same saved cent price among confirmed | 1,223 |
| Different saved cent price among confirmed | 24 |
| **Unresolved priced listings** | **2,384** |
| Baseline listings without an AB price | 271 |

The local decision file has 716 accepted rows and one explicit rejection. The audit validated source URLs and one-to-one accepted ID/SKU claims against the saved AB snapshot. All 1,130 links confirmed in the earlier stage retained their exact ID/SKU mapping. The refreshed queue offers at least one candidate for 1,999 of the unresolved IDs; 385 have no suggestion from these rules. Suggestions remain review work, not confirmed coverage or evidence of product absence. The identity gate still fails.

The separately saved audit can be reproduced with:

```bash
pricefeed audit-posokanei .local/posokanei-ab.json \
  --retailer ab --baseline-retailer ab_vasilopoulos \
  --db .local/ab-manufacturer-full.db \
  --links .local/ab-reviewed-links.csv \
  --report .local/ab-reviewed-audit.json \
  --review-queue .local/ab-reviewed-queue.csv --require-complete
```

`--require-complete` exits 2 for this audit. The unresolved inventory should be reviewed by candidate strategy and then checked against the actual source product; wrong brand, origin, stage, flavor, formulation, or pack must be rejected. Cases without a safe candidate need a different identifier or additional retailer context. A government baseline entry lacking an AB price is a separate group. Multi-day refresh behavior, location-specific availability and promotions, the 24 saved price differences, and source access or reuse terms remain separate requirements for a replacement consumer API.
