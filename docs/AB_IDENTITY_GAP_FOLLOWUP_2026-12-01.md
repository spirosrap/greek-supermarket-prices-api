# AB identity gap follow-up — 2026-12-01

This continues the [high-signal title review](AB_HIGH_SIGNAL_TITLE_REVIEW_2026-12-01.md) on the same saved 15,301-quote AB snapshot and 3,631 priced PosoKanei AB products. No bulk collection was repeated. All reviewed decisions remain in a local CSV outside Git; PosoKanei data is used for this audit, not for API quote serving.

We accepted **232 additional one-to-one product identities** in four bounded text reviews:

| Review path | New links | Evidence required |
| --- | ---: | --- |
| Saved queue, title score 0.70–0.82 | 109 | Distinctive line/variant read individually; same explicit pack, numeric tokens, and saved cent price; next eligible suggestion at least 0.1 weaker; no other strong same-pack/price/numeric claim for the AB SKU |
| Direct catalogue search for previously unserved IDs | 14 | Unclaimed AB SKU; saved manufacturer/title and variant read individually; same explicit pack and saved cent price |
| Strong title and pack, different price | 6 | Distinctive manufacturer/title, numeric tokens and pack; score at least 0.86; price discrepancy retained |
| Saved queue, title score 0.60–0.70 | 103 | The same one-to-one, pack, numeric, price, margin, and individual text checks as the first queue pass |

The direct catalogue pass found Latin/Greek brand and shortened-title cases including `IFANTIS`/`ΥΦΑΝΤΗΣ` sliced meat, two distinct Ben's 220g rice flavours, Kyknos grated tomato and tomato paste, and Macedonian tahini. The six different-price pairs are Rodoula Katiki pie, Katselis wheat toast, Dodoni 2% and 8% yogurt in distinct packs, and Adoro 35% cream. Their price differences remain visible because price agreement is a separate measurement, not an identity rule. These are **saved-text reviews**: the individual AB pages and product images were not inspected in this pass.

We left plausible but unsafe suggestions unresolved, including carbonated versus non-carbonated VIKOS orange soda, milk versus dark chocolate Digestive biscuits, Olympos full-fat versus light milk, and variants where AB omits a meaningful flavour, product line, packaging, or origin detail. A matching pack and price alone did not promote those pairs.

| Audit against 3,631 priced PosoKanei AB listings | Count |
| --- | ---: |
| Confirmed before this follow-up | 1,663 |
| Newly reviewed links | 232 |
| **Confirmed with local crosswalk** | **1,895** |
| Same saved cent price among confirmed | 1,865 |
| Different saved cent price among confirmed | 30 |
| **Unresolved priced listings** | **1,736** |
| Unresolved IDs with at least one unconfirmed queue suggestion | 1,519 |
| Unresolved IDs without a queue suggestion | 217 |
| Baseline listings without an AB price | 271 |

The local crosswalk has 1,364 accepted decisions and two rejected decisions. All 1,663 previously confirmed ID/SKU mappings remain unchanged, and accepted IDs and SKUs are unique. The audit's `--require-complete` gate still exits 2. Compared with the preceding pass, the identity gap fell by 232, or about 12% of the preceding 1,968 unresolved priced listings.

To reproduce with the separately saved captures and local reviewed CSV:

```bash
pricefeed audit-posokanei .local/posokanei-ab.json \
  --retailer ab --baseline-retailer ab_vasilopoulos \
  --db .local/ab-manufacturer-full.db \
  --links .local/ab-reviewed-links.csv \
  --report .local/ab-reviewed-audit.json \
  --review-queue .local/ab-reviewed-queue.csv --require-complete
```

The next identity pass should verify the 1,519 suggested IDs against source pages, images, or stronger shared identifiers, especially where near-duplicate variants compete. The 217 without suggestions need direct catalogue searches and careful treatment of promotional packs and spelling differences. The 30 saved price differences need separate freshness, promotion, and location checks. Full replacement still requires repeated collection and measured geographic and promotion semantics; one day's identity audit cannot establish catalogue completeness or a dependable refresh schedule.
