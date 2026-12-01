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

## Retailer-only review queue

The `review-groups` CLI compares the latest saved full AB snapshot (15,301 quotes) with the latest saved Sklavenitis Attica snapshot (7,681 quotes). It requires a unique normalized AB manufacturer-plus-name match to a unique normalized Sklavenitis name, plus the same explicit mass or volume pack. This produced **228 candidate pairs** from these snapshots. The two previously reviewed groups are excluded, leaving **226 unconfirmed pairs** in the local CSV queue. No PosoKanei data or price similarity enters this candidate selection.

The CSV contains the source IDs, SKUs, names, pack signature, prices, and source URLs needed to check each pair. A reviewer can record a false match in a separate rejection CSV with `ab_source_product_id,skl_source_product_id,note` and rerun the command. An accepted pair must be entered into the explicit group JSON with its own evidence note and exact member metadata. The CLI never accepts a candidate itself. These counts describe the particular saved snapshots, not catalog coverage or match precision; unrecognized equivalent titles and products without explicit packs are outside this narrow queue.

The API can now page through accepted groups with `GET /v1/product-groups?limit=50&cursor=`. It returns an item state for each group. If saved identity evidence has changed, that item says `needs_review` and omits current quote members; other groups remain available on the same page. This allows clients to discover accepted groups without knowing their IDs in advance.

## Next matching work

Expand only through retailer-provided GTINs or crosswalks, or product-by-product review with documented source evidence. Review distinct pack sizes and variants separately. Measure precision on a representative sample before making groups central to a consumer comparison. Keep ungrouped retailer products searchable and priced rather than forcing a match.
