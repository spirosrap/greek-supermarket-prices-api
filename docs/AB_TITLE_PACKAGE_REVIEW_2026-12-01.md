# AB title and package follow-up — 2026-12-01

This continues the [brand and count review](AB_BRAND_COUNT_REVIEW_2026-12-01.md) on the same saved 15,301-quote AB snapshot and 3,631 priced PosoKanei AB listings. No bulk collection was repeated. Local reviewed decisions and the raw captures remain outside Git.

Twenty further queue pairs were reviewed by their distinctive saved product line, variant, explicit pack, brand/manufacturer, source URL, and cent price. Each had one unclaimed AB SKU and no competing PosoKanei ID in the queue. Examples include separate 0% and 2% Ageladitsa yogurts, Lay's 0%-added-salt and Sour Cream/Black Pepper bags, and the explicitly named sausage/ketchup/mustard sesame pastry. These were **text reviews**: their individual source pages and images were not inspected.

Targeted searches of the saved AB quote database found eight additional pairs that the queue had missed. They include separate Melissa `Κοφτό` and `Κοφτάκι` 500g SKUs, pastitsio no. 2 pasta, Lay's salt-and-vinegar 120g, Papadimitriou mild mustard and balsamic vinegar, and Dettol pomegranate/lime and lemon/lime 500ml sprays. Each pair was checked for an unclaimed SKU, matching brand and named variant, explicit pack, and saved cent price. These were also text reviews. Their product-specific evidence and source URLs are retained in the local crosswalk; this review did not lower the general queue threshold to accommodate them.

We separately viewed the saved product images for three Family Farm candidates. The fine-lentil and small-chickpea bags have matching Family Farm artwork, Thessaly origin, variant, and 500g size, despite AB reporting `AGRIFARM` as the manufacturer. Both were accepted as reviewed links. The medium-bean pair was **rejected**: the PosoKanei bag says Lamia while AB's title and bag say Thessaly. Equal saved price and pack did not override that difference. No images were committed.

| Audit against 3,631 priced PosoKanei AB listings | Count |
| --- | ---: |
| Confirmed automatically by current code, before local reviews | 1,019 |
| Additional individually reviewed links | 488 |
| **Confirmed with local reviewed links** | **1,507** |
| Same saved cent price among confirmed | 1,483 |
| Different saved cent price among confirmed | 24 |
| **Unresolved priced listings** | **2,124** |
| Baseline listings without an AB price | 271 |

The local crosswalk has 976 accepted decisions and two rejections. All 1,477 previously confirmed ID/SKU mappings remain unchanged, and accepted SKUs are unique. The refreshed queue suggests at least one AB SKU for 1,891 unresolved IDs and none for 233. The rejected medium-bean pair is excluded from that queue; rejection does not establish that the PosoKanei item is absent from AB.

Reproduce the local audit with the separately saved captures and reviewed CSV:

```bash
pricefeed audit-posokanei .local/posokanei-ab.json \
  --retailer ab --baseline-retailer ab_vasilopoulos \
  --db .local/ab-manufacturer-full.db \
  --links .local/ab-reviewed-links.csv \
  --report .local/ab-reviewed-audit.json \
  --review-queue .local/ab-reviewed-queue.csv --require-complete
```

Exit code 2 remains expected. This one-day comparison cannot establish full AB baseline identity coverage. A shared product identifier or retailer-provided crosswalk would materially reduce the 2,124 remaining identity investigations. Multi-day freshness, location, promotion, source-reuse, and price-difference checks remain separate requirements for a replacement feed.
