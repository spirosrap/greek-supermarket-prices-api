# Independent product groups — 2026-12-01

This trial uses saved AB and Sklavenitis Attica retailer snapshots and this API's own source product IDs. It does not read a PosoKanei capture, infer groups automatically, or commit retailer databases. The [small reviewed seed](../examples/attica-reviewed-product-groups.json) is committed so the API can serve these explicit groups without a separate local decision file.

## Initial two groups

Two packaged products were selected after a manual review of saved manufacturer, title, explicit pack, retailer SKU, and source URL. The normalized manufacturer-plus-title was unique in the AB snapshot and the corresponding normalized title was unique in the Sklavenitis Attica snapshot for each pair.

| Product in saved metadata | AB SKU | Sklavenitis Attica SKU | Saved AB / Sklavenitis price |
| --- | ---: | ---: | ---: |
| DE CECCO spaghetti No12 500g | 7083768 | 5130331 | €2.76 / €2.65 |
| ΓΙΩΤΗΣ millefeuille mix 532g | 7065486 | 4086682 | €7.19 / €6.98 |

The saved source URLs were checked for the recorded SKUs. Both product pages for these two groups were subsequently opened on 2026-12-01 and still showed the expected brand, title, explicit pack, and retailer SKU. No shared GTIN was available. These are reviewed examples, not a statistically validated cross-retailer match rate or proof that arbitrary exact titles denote the same product. Price agreement was not required and is not identity evidence.

The initial two-group API smoke test used `--product-groups` without a PosoKanei audit and returned each retailer's own quote and snapshot. The server checks each member's saved name, manufacturer, and URL on every group read; a changed identity field makes that group unavailable until reviewed. A price-only change does not change the group.

## Retailer-only review queue

The `review-groups` CLI compares the latest saved full AB snapshot (15,301 quotes) with the latest saved Sklavenitis Attica snapshot (7,681 quotes). It requires a unique normalized AB manufacturer-plus-name match to a unique normalized Sklavenitis name, plus the same explicit mass or volume pack. This produced **228 candidate pairs** from these snapshots. The initial two groups left **226 unconfirmed pairs**. The first live-page batch brought the committed seed to 14 and left 214. A [stratified second batch](ATTICA_STRATIFIED_GROUP_REVIEW_2026-12-01.md) added 24 decisions to a **local 38-group extension**, leaving **190 unconfirmed pairs** in the local queue. The committed seed remains 14 groups. No PosoKanei data or price similarity enters this candidate selection.

The CSV contains the source IDs, SKUs, names, pack signature, prices, and source URLs needed to check each pair. A reviewer can record a false match in a separate rejection CSV with `ab_source_product_id,skl_source_product_id,note` and rerun the command. An accepted pair must be entered into the explicit group JSON with its own evidence note and exact member metadata. The CLI never accepts a candidate itself. These counts describe the particular saved snapshots, not catalog coverage or match precision; unrecognized equivalent titles and products without explicit packs are outside this narrow queue.

The API can now page through accepted groups with `GET /v1/product-groups?limit=50&cursor=`. It returns an item state for each group. If saved identity evidence has changed, that item says `needs_review` and omits current quote members; other groups remain available on the same page. This allows clients to discover accepted groups without knowing their IDs in advance.

## First live-page review batch

On 2026-12-01, both current public product pages were checked for each of the first 12 pending queue pairs. Each AB page showed the saved title and manufacturer under its own product URL; each Sklavenitis page exposed the saved SKU and title. The explicit pack, product variant words, and brand agreed across each pair. The reviewer inspected each result before adding it to the seed. The two earlier groups were also rechecked live. All **14 groups** resolve against the saved snapshots; no pair was rejected in this batch.

| Product on both current pages | AB SKU | Sklavenitis Attica SKU |
| --- | ---: | ---: |
| ΜΥΛΟΙ ΑΓΙΟΥ ΓΕΩΡΓΙΟΥ αλεύρι ζυμωτό 1kg | 7063998 | 1774330 |
| LACTA σοκολάτα γάλακτος 200g | 7067463 | 4177200 |
| LACTA σοκολάτα γάλακτος 85g | 7067464 | 4176780 |
| ΠΑΥΛΙΔΗΣ σοκολάτα υγείας 100g | 7067910 | 4177390 |
| ΓΙΩΤΗΣ μείγμα για λουκουμάδες 255g | 7068518 | 4087078 |
| ΜΥΛΟΙ ΑΓΙΟΥ ΓΕΩΡΓΙΟΥ αλεύρι καλαμποκιού 500g | 7070970 | 6822662 |
| ΤΖΙΦΡΗΣ ρυζόγαλο χωρίς γλουτένη 180g | 7071286 | 1287189 |
| KANAKI φρέσκο φύλλο κρούστας 450g | 7073308 | 8504870 |
| ΟΛΥΜΠΟΣ γιαούρτι στραγγιστό 2% 1kg | 7076659 | 2398113 |
| BECEL PRO ACTIV ρόφημα γιαουρτιού φράουλα 4x75g | 7078460 | 1515396 |
| ΓΙΩΤΗΣ κρέμα καραμελέ 4x100g | 7079172 | 2136182 |
| ΟΛΥΜΠΟΣ φυσικός χυμός μήλο πορτοκάλι καρότο 1lt | 7082674 | 5317466 |

Each group record holds the source IDs, retailer URLs, and limits of this review. A matching title and pack across current retailer pages is strong candidate evidence but still cannot establish a shared GTIN or prove that formulations and packaging revisions are identical. These 12 were deliberately selected as a small first batch; the result is not a precision estimate for the remaining pairs.

## Next matching work

Expand only through retailer-provided GTINs or crosswalks, or product-by-product review with documented source evidence. Review distinct pack sizes and variants separately. Measure precision on a representative sample before making groups central to a consumer comparison. Keep ungrouped retailer products searchable and priced rather than forcing a match.
