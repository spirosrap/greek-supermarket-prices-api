# AB identity review continuation — 2026-12-01

This continues the [first focused review](AB_FOCUSED_REVIEW_2026-12-01.md) using the same locally saved AB snapshot of 15,301 priced quotes and PosoKanei capture of 3,631 AB-priced listings. It made no new bulk collection. The 96 new decisions were made in two batches of 39 and 57. The local crosswalk now has 599 accepted decisions: the earlier 488 manufacturer/title pairs, the first 15 focused decisions, and these 96. Raw retailer quotes, the PosoKanei response, audit reports, review queues, and the full crosswalk remain outside Git.

The manufacturer-aware queue was used to find candidates with one suggestion for the baseline ID, one queue claim for the AB SKU, equal normalized brand and explicit pack, the same numeric title tokens and saved cent price, and a shared leading title token. These are review filters, **not identity proof**. Each accepted pair was checked for the product line, flavor or formulation where stated, pack, and source URL. The CSV has a product-specific reason for each decision. We withheld pairs where a missing qualifier could distinguish another product, including an `OVERLAY Express` chlorine cleaner when AB omitted `Express`, a `HAIG Gold Label` whisky when AB omitted `Gold Label`, and a `ΜΕΓΑ Hygiene` soap for which AB described a `Kids` product. Price agreement alone never promoted a candidate.

In the 39-decision batch, we checked several public AB listings directly, including [NOXZEMA Rice Milk refill](https://www.ab.gr/el/eshop/Eidi-prosopikis-peripoiisis/Frontida-somatos/Kremosapoyna/Kremosapoyno-Rice-Milk-Antallaktiko-750ml/p/7726465), [ALFA Anevato and feta pastry triangles](https://www.ab.gr/el/eshop/Katepsygmena-trofima/Katepsygmenes-Pitses-and-Fylla-and-Pites/Katepsygmenes-Pites-and-Pitakia/Trigonaria-Tsalakota-me-Tyri-Anevato-kai-Feta-700g/p/7618655), and [PIZ BUIN Aloe Vera SPF30 lip sunscreen](https://www.ab.gr/el/eshop/Eidi-prosopikis-peripoiisis/Antiliaka/Antiliaka-Prosopoy/Antiliako-Lipstick-Moisturising-Aloe-Vera-SPF30-4-9g/p/7484553). The other decisions use saved AB manufacturer, title, source URL, and price; their product pages were not individually opened. This is a conservative hand-reviewed crosswalk, not independent confirmation of every package barcode.

| Audit against 3,631 priced PosoKanei AB listings | Count |
| --- | ---: |
| Confirmed automatically by current code, before local reviews | 1,019 |
| Additional individually reviewed links | 111 |
| **Confirmed with local reviewed links** | **1,130** |
| Same saved cent price among confirmed | 1,106 |
| Different saved cent price among confirmed | 24 |
| **Unresolved priced listings** | **2,501** |
| Baseline listings without an AB price | 271 |

The audit validated all reviewed source URLs and unique IDs/SKUs against the saved AB snapshot. All 1,034 previously confirmed ID/SKU pairs retained their mapping. Of the 2,501 unresolved priced listings, the review queue suggests at least one AB SKU for 2,033 and none for 468. These are unresolved identity cases, not a measured number of products absent from AB. After the new decisions, 110 queue pairs still pass the strict mechanical filters above, but they remain unconfirmed until individual variant and competing-product checks.

To reproduce the audit with separately saved comparison files:

```bash
pricefeed audit-posokanei .local/posokanei-ab.json \
  --retailer ab --baseline-retailer ab_vasilopoulos \
  --db .local/ab-manufacturer-full.db \
  --links .local/ab-reviewed-links.csv \
  --report .local/ab-reviewed-audit.json \
  --review-queue .local/ab-reviewed-queue.csv
```

The next coverage work should review the remaining unique candidates, then investigate the 468 no-suggestion listings through category and brand aliases, pack normalization, and products unavailable in the default storefront. Any broader matcher needs explicit negative examples and one-to-one conflict checks. Before this API can replace a government consumer feed, it also needs multi-day refresh measurements, location and promotion semantics, price-difference investigation, and source access or reuse terms. The current baseline identity gate is **not passed**.
