# Sklavenitis coverage review — 2026-12-01

This follow-up used the local 7,681-quote Sklavenitis snapshot and the previously captured 6,111 priced PosoKanei listings. It did not alter the retailer snapshot, collect a new PosoKanei baseline, or publish a public feed. The local review decisions and full audit remain outside the repository.

## Identity decisions

The title matcher now treats a quantity multiplier written as Greek `Χ`, Latin `x`, or `×` alike and corrects a standalone mixed-script `Mε`. These narrowly scoped normalizations added four one-to-one links without using price to assign identity. The automatic count rose from 2,388 to **2,392**.

We then reviewed 21 more one-to-one candidates against brand, distinctive variant wording, pack quantity, category, and their live Sklavenitis product pages. Their accepted ID-to-SKU links and evidence notes are stored in a local CSV that the audit reads via `--links`. One suggested pair was explicitly rejected: the PosoKanei name says DETTOL **lime** and the retailer title says **lemon**, despite equal prices. Similarity and price alone would have produced a false link.

| Audit result | Count |
| --- | ---: |
| PosoKanei listings with a current Sklavenitis price | 6,111 |
| One-to-one conservative title links | 2,392 |
| Additional manually reviewed links | 21 |
| Total confirmed links | **2,413** |
| Unresolved priced listings | **3,698** |
| Rejected candidate pairs | 1 |
| Confirmed links with the same cent price | 2,405 |
| Confirmed links with a different cent price | 8 |

The completeness gate still exits 2. A corrected review queue has 3,099 unconfirmed suggestions for 1,653 unresolved IDs. The other 2,045 unresolved IDs have no suggestion from this deliberately conservative queue. Neither group is proof that a product is absent from eMarket. The 118 PosoKanei entries that list Sklavenitis but have no current price remain separate.

## Price differences and duplicate baseline records

We revisited all eight linked products with different prices on their live retailer product pages. Each page displayed the same price as the saved eMarket snapshot. Four PosoKanei entries mark the Sklavenitis price as discounted; four do not. This confirms a real difference between the two observed feeds at the checked times, but it does not identify whether location, a promotion, upstream feed timing, or another factor explains it. The audit keeps price agreement separate from identity linkage.

The baseline also has 82 unresolved IDs in 41 pairs claiming the same retailer SKU by title. Thirty-four pairs have identical displayed names, 39 have the same baseline unit quantity, and 25 have the same PosoKanei price. Some may be duplicate government records, but title and price agreement do not prove that two IDs are the same product. The audit keeps these pairs unresolved until product-level evidence distinguishes or equates them.

## Bounded storefront search check

We queried the anonymous storefront for six brands: MAGGI, COLGATE, PANTENE, DETTOL, MILKO, and ΚΑΤΩΓΙ. The search pages listed 97 products in total; every listed product URL was already in the saved category snapshot, including the second pages for the three brands with more than 24 results. Six narrower searches for named unmatched variants returned no results. This bounded check found no search-only product URL to add to the collector. It is not proof that the storefront has no other products or that all unmatched PosoKanei products are absent.

## Next investigation

Review the highest-ranked candidates with explicit accept/reject notes, then use an independent identifier such as GTIN/EAN or a retailer-provided crosswalk where available. Investigate the 2,045 rows without a plausible title suggestion against additional permitted product sources; a larger eMarket total cannot close the subset gap. Recheck the eight price differences with location and promotion context before treating either feed as the consumer price.
