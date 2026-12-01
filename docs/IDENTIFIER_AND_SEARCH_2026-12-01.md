# Product identifiers and saved-catalogue search — 2026-12-01

The next step toward a PosoKanei-independent consumer API is product discovery and stable cross-retailer identity. This follow-up adds search over saved quotes and checks whether a small sample of retailer product pages exposes a shared product identifier.

## Bounded identifier inspection

We inspected the page metadata for one numeric Sklavenitis SKU and one colour-variant SKU. Both exposed the retailer SKU, name, unit, stock, and displayed price, but no GTIN/EAN or JSON-LD product identifier. One AB product page's embedded product data exposed its AB product code and name but no GTIN/EAN in that page response. A single exploratory AB GraphQL request for `ean`, `barcode`, and `gtin` fields returned HTTP 400; we did not continue probing. These observations do not establish that neither retailer has such identifiers in another feed or page.

The Sklavenitis catalogue contains 98 alphanumeric variant SKUs in the local snapshot. The one-product diagnostic previously accepted numeric-only SKUs; it now accepts the same bounded numeric-plus-lowercase-suffix format as the full collector. A live colour-variant page returned SKU `1342866white`, its visible price, name, and availability through `probe-sklavenitis`.

## Saved quote search

`GET /v1/quotes?retailer=sklavenitis&q=<query>` now searches only the selected SQLite snapshot. It folds case and Greek accents, matches every query term as a title-word prefix, and retains the existing SKU cursor, `limit`, `snapshot_id`, provenance, and freshness fields. Empty or oversized queries are rejected. No government or retailer request occurs while serving a query.

A local smoke check against the 7,681-quote Sklavenitis snapshot returned five MARATA strawberry results in about 120 ms and two MR PENCIL results in about 107 ms. A query for `volcanic` returned zero saved quotes in about 103 ms. These measurements are from one local run, not a load benchmark. The current implementation scans the selected snapshot; indexing is needed before high-volume deployment.

For a combined local read check, we copied the already saved snapshots into a fresh SQLite database without new retailer requests. `/v1/status` reported 15,301 AB quotes and 7,681 Sklavenitis quotes, and title searches returned results for both retailers. This checks multi-retailer storage and reads, not cross-retailer product grouping. The combined database remains local and is not committed.

Search makes the independent retailer catalogue inspectable but does not group equivalent AB and Sklavenitis products. The [coverage review](SKLAVENITIS_COVERAGE_REVIEW_2026-12-01.md) still confirms 2,413 of 6,111 priced PosoKanei Sklavenitis listings, with 3,698 unresolved. A shared GTIN/EAN, retailer-provided crosswalk, or carefully reviewed product links remains necessary before a cross-retailer product API can replace PosoKanei's product identity.
