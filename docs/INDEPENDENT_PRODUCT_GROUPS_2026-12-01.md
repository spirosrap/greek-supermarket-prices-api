# Independent product groups — 2026-12-01

This trial uses saved AB and Sklavenitis Attica retailer snapshots and this API's own source product IDs. It does not read a PosoKanei capture, infer groups automatically, or commit retailer databases or the local reviewed-group file.

## First two local groups

Two packaged products were selected after a manual review of saved manufacturer, title, explicit pack, retailer SKU, and source URL. The normalized manufacturer-plus-title was unique in the AB snapshot and the corresponding normalized title was unique in the Sklavenitis Attica snapshot for each pair.

| Product in saved metadata | AB SKU | Sklavenitis Attica SKU | Saved AB / Sklavenitis price |
| --- | ---: | ---: | ---: |
| DE CECCO spaghetti No12 500g | 7083768 | 5130331 | €2.76 / €2.65 |
| ΓΙΩΤΗΣ millefeuille mix 532g | 7065486 | 4086682 | €7.19 / €6.98 |

The saved source URLs were checked for the recorded SKUs, but these product pages were not opened during this review and no shared GTIN was available. These are **saved-metadata reviewed examples**, not a statistically validated cross-retailer match rate or proof that arbitrary exact titles denote the same product. Price agreement was not required and is not identity evidence.

The two-group JSON file remains local. A read-only API smoke test using `--product-groups` and no PosoKanei audit returned both groups, with each retailer's own quote and snapshot. `/readyz` reported two groups ready. Lookup by either member's `source_product_id` returned the same independent group ID. The server checks each member's saved name, manufacturer, and URL on every group read; a changed identity field makes that group unavailable until reviewed. A price-only change does not change the group.

## Next matching work

Expand only through retailer-provided GTINs or crosswalks, or product-by-product review with documented source evidence. Review distinct pack sizes and variants separately. Measure precision on a representative sample before making groups central to a consumer comparison. Keep ungrouped retailer products searchable and priced rather than forcing a match.
