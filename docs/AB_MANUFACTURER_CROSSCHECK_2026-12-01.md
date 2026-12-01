# AB manufacturer and PosoKanei identity cross-check — 2026-12-01

The saved full AB snapshot has **15,301** priced storefront SKUs. The separately captured PosoKanei AB subset has **3,631** products with an AB price and 271 without one. The existing title-only identity audit confirmed just 25 one-to-one titles; AB's storefront price response often omits the brand that appears at the start of PosoKanei's title.

## Verify the missing brand, not just the price

Removing PosoKanei's leading `brand` field from its own title suggested 553 additional one-to-one AB title pairs. This was only a candidate search. A bounded request to AB's public product endpoint for those 553 SKUs returned the retailer's `manufacturerName`, name, URL, and current price. The requests used the collector's identified user agent, 25-SKU maximum batches, and at least one second between requests. All 553 responded; raw responses and the PosoKanei capture remain local.

| Candidate check | Count |
| --- | ---: |
| Unique title candidates after removing baseline brand prefix | 553 |
| Manufacturer name matches PosoKanei brand after case/accent normalization | 499 |
| Manufacturer and title match, with same saved cent price | **488** |
| Manufacturer and title match, but saved cent price differs | 11 |
| Manufacturer differs from the PosoKanei brand | 54 |

The manufacturer check prevented concrete false links. For example, PosoKanei's BALI Basmati rice title would match AB's generic `Ρύζι Basmati 500g` after stripping its brand, but [the retailer product page](https://www.ab.gr/el/eshop/Vasika-typopoiimena-trofima/Ryzi-Ospria/Ryzi-aromatiko/Ryzi-Basmati-500g/p/7618036) identifies that SKU as **WORLD'S MARKET**. Another candidate labelled MISKO was **ΖΥΜΑΡΙΚΑ ΣΠΑΡΤΗΣ** at AB. Some of the 54 differences may be brand aliases; they were not accepted automatically. The 11 matching-manufacturer pairs with different saved prices also remain for focused price-context review.

The 488 pairs that passed manufacturer, full normalized title, unique SKU, source URL, and saved-price checks were recorded with evidence notes in a **local** reviewed-links CSV. Re-running `audit-posokanei` against the older full AB snapshot with that file produced:

| Local audit result | Count |
| --- | ---: |
| Original one-to-one title links | 25 |
| Additional manufacturer-verified, price-agreeing links | 488 |
| Confirmed PosoKanei AB listings | **513 / 3,631** |
| Unresolved priced listings | **3,118** |

This is a conservative identity count, not a measured absence rate for the remaining listings. Matching price helped select the reviewed subset; it was not used alone to assign identity. Neither the raw manufacturer evidence nor the reviewed links are committed or served as a public feed.

## Collector follow-up

The AB product query now requests `manufacturerName` with each price batch. New quotes save it as a nullable `manufacturer` field; an older SQLite database is migrated when opened for writing. The read API exposes this source field. For a new snapshot, the audit can match a unique retailer **manufacturer plus title** to the full PosoKanei title, still enforcing one-to-one SKU claims and reporting price agreement separately. A fresh 24-product pilot succeeded and populated manufacturer on all 24 quotes. The earlier 15,301-quote snapshot predates this field; no full new collection with manufacturer has been run yet.

Reproduce the local reviewed result with the separate saved capture and decision file:

```bash
pricefeed audit-posokanei .local/posokanei-ab.json \
  --retailer ab --baseline-retailer ab_vasilopoulos \
  --db .local/ab-full.db --links .local/ab-manufacturer-reviewed-links.csv \
  --report .local/ab-manufacturer-audit.json
```

A later [full manufacturer snapshot and audit](AB_FULL_MANUFACTURER_2026-12-01.md) measured the automatic rule and kept the 11 price differences separate from identity. Later-day freshness, source access and reuse terms, location, availability, and promotion semantics remain separate deployment gates.
