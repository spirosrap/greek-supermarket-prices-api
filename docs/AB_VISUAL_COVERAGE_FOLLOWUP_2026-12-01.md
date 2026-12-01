# AB visual coverage follow-up — 2026-12-01

This continues the [distinctive-title review](AB_DISTINCTIVE_TITLE_FOLLOWUP_2026-12-01.md) on the same saved 15,301-quote AB snapshot and 3,631 priced PosoKanei AB products. No new bulk catalogue collection was run. Saved PosoKanei images and AB public gallery images were used only as local identity evidence; no images or image matcher were added to the API or repository.

We visually compared unresolved pairs side by side, reading the printed line, variant, size, and other distinguishing package details. **Nineteen** pairs from a prior saved image pilot and **13** from a second saved pilot were accepted. They include separate Sanola 1L and 2L oils, four distinct AB prepared-chicken packs, Ipiros Zemytha 1% 200g, Kanaki round puff pastries, and 5-cheese Melissa tortellini. Different artwork was accepted only when the printed product details and saved text still agreed.

A focused public AB gallery request supplied current images for 12 previously unsuggested PosoKanei IDs. **Eleven** pairs were accepted after visual inspection, including Fage Total 5% 200g, Kyknos Hot mustard, Dewar's White Label, Life's cranberry/raspberry/blueberry juice, and the matching 470g Attiki honey squeeze pack. The local crosswalk records each product's observed visual detail, AB source URL, and image evidence. Its decisions are not automatic image-score promotions.

Three pairs were **rejected** after inspection: a Digestive red-fruit bar versus AB's hazelnut-chocolate bar; Gillette Series Calming with aloe versus AB Series Sensitive; and 3 Alpha medium beans marked **Larissa** on the PosoKanei bag versus **Thessaloniki** on the AB bag. All three had plausible text/price/pack signals. Other pairs remain unresolved where packaging or formulation may have changed, including Hungry Not cookie-dough bars marked 17g versus 15g protein and NAN Optipro 2 tins showing different HMO formulations. A PosoKanei Sheba record has a **chicken title but a turkey image**; that internal conflict was left unresolved rather than used to reject a chicken AB listing.

| Audit against 3,631 priced PosoKanei AB listings | Count |
| --- | ---: |
| Confirmed before this pass | 2,042 |
| Newly image-reviewed links | 43 |
| **Confirmed with local crosswalk** | **2,085** |
| Same saved cent price among confirmed | 2,055 |
| Different saved cent price among confirmed | 30 |
| **Unresolved priced listings** | **1,546** |
| Unresolved IDs with at least one unconfirmed queue suggestion | 1,337 |
| Unresolved IDs without a queue suggestion | 209 |
| Baseline listings without an AB price | 271 |

The local crosswalk has 1,554 accepted decisions and five rejected decisions. All 2,042 previously confirmed ID/SKU mappings remain unchanged; accepted IDs and SKUs are unique. The 209 without a suggestion include IDs whose reviewed pair was rejected, so they cannot all be interpreted as absent AB products. The audit's `--require-complete` gate still exits 2.

To reproduce with the separately saved captures and local reviewed CSV:

```bash
pricefeed audit-posokanei .local/posokanei-ab.json \
  --retailer ab --baseline-retailer ab_vasilopoulos \
  --db .local/ab-manufacturer-full.db \
  --links .local/ab-reviewed-links.csv \
  --report .local/ab-reviewed-audit.json \
  --review-queue .local/ab-reviewed-queue.csv --require-complete
```

The remaining 1,337 suggested identities require further page, label, and pack verification. The 209 without suggestions need direct catalogue searches and careful handling of promotional packs and naming changes. Image similarity is useful for ordering review but can rate wrong labels highly; old imagery can also disagree with current products. Replacement-feed readiness still requires a complete identity audit, repeated collection, location and promotion semantics, price-difference investigation, and source-reuse checks.
