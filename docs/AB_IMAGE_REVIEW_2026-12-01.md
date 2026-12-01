# Bounded AB image review — 2026-12-01

This continues the [pack and image follow-up](AB_PACK_IMAGE_FOLLOWUP_2026-12-01.md) on the same saved AB and PosoKanei captures. The 15,301 priced AB quotes and 3,631 priced PosoKanei AB listings were not recollected. This review used AB's public product-detail images and the image URLs in the saved PosoKanei capture only as local identity evidence. No retailer images, image embeddings, or image-derived matcher were added to the API or repository.

An offline pilot compared seven already confirmed product image pairs with seven intentionally wrong same-brand or nearby-variant pairs using ORB feature matching and geometric verification. The correct pair ranked above its negative in each of those seven tests, but one gap was only 58 versus 54 geometric inliers. A wider 138-pair candidate inspection then found a Grant's bottle pair with 854 inliers despite visibly different bottle and label artwork. Image scores therefore served only to order manual review. They are **not** calibrated to make an automatic identity decision.

We individually viewed candidates from an ambiguous set and the ranked same-pack, same-saved-price review queue. We accepted 113 additional one-to-one pairs after checking the visible brand, line or variant, package size, and artwork alongside their saved titles, source URLs, and cent prices. The accepted pairs include a Bio Farma honey-waffle wrapper below the primary image-score cutoff. The local crosswalk has a specific note for every decision. The draft candidate selection accidentally included eight pairs already judged inconclusive; these were removed before the final audit or publication. Different packaging and uncertain variants remain unresolved, even if their image similarity score is high. A product image can be reused or become outdated, so this evidence does not establish a shared GTIN or guarantee current shelf identity.

| Audit against 3,631 priced PosoKanei AB listings | Count |
| --- | ---: |
| Confirmed automatically by current code, before local reviews | 1,019 |
| Additional individually reviewed links, including this image review | 367 |
| **Confirmed with local reviewed links** | **1,386** |
| Same saved cent price among confirmed | 1,362 |
| Different saved cent price among confirmed | 24 |
| **Unresolved priced listings** | **2,245** |
| Baseline listings without an AB price | 271 |

The final local crosswalk has 855 accepted decisions and one rejection. All 1,273 previously confirmed ID/SKU mappings remain unchanged, and accepted SKUs are unique. The refreshed queue suggests at least one AB SKU for 1,886 unresolved PosoKanei IDs and none for 359. These counts do not show whether any of the latter 359 products are absent from AB. The baseline identity gate remains **failed**.

To reproduce the local audit with the separately saved captures, place the reviewed CSV from the working files at `.local/ab-reviewed-links.csv` and run:

```bash
pricefeed audit-posokanei .local/posokanei-ab.json \
  --retailer ab --baseline-retailer ab_vasilopoulos \
  --db .local/ab-manufacturer-full.db \
  --links .local/ab-reviewed-links.csv \
  --report .local/ab-reviewed-audit.json \
  --review-queue .local/ab-reviewed-queue.csv --require-complete
```

The expected exit code is 2 while unresolved identities remain. The next material gain needs a shared product identifier from a permitted source, retailer-supplied data, or sustained product-by-product verification of the queued candidates. Separate freshness, location, promotion, source-reuse, and price-difference checks are still required before claiming that this API replaces the government feed.
