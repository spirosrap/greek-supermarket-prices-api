# Stratified Attica group-page review — 2026-12-01

This follow-up used only the API's saved AB and Sklavenitis Attica snapshots and current public retailer product pages. PosoKanei was not used for candidate selection or decisions.

## Reproducible sample

The queue had 214 unconfirmed pairs after the first 14 groups. `check-group-pages --sample-size 24 --seed 20261201` selected six from each of four explicit-pack strata: single mass, multipack mass, single volume, and multipack volume. It preferred a new manufacturer in each draw; the resulting 24 pairs had 24 distinct manufacturers. The command fetched robots rules once per retailer, then each selected pair's own URLs with a one-second minimum interval per origin. It stopped short of any automatic group acceptance.

For all 24 pairs, the live AB page title, manufacturer field, and own product code matched the saved AB quote. The Sklavenitis product page exposed its own saved SKU and a title matching the saved quote. Brand, variant words, and explicit pack agreed across the pair. The checker found no checksum-valid values under explicit GTIN/EAN/barcode field names in these page responses. This is a bounded observation about those fields, not proof that the products have no GTIN elsewhere.

After inspecting the 24 page-field records, all 24 received explicit accept decisions under the existing descriptive-identity rule. A local decision ledger records each source-ID pair, pack stratum, observation time, and evidence limit. A local extension of the group file contains 38 groups with exact saved identity metadata and both retailer URLs. All 38 resolve against the saved snapshots. Regenerating the queue with this local extension leaves **190 unconfirmed pairs**. The committed [14-group seed](../examples/attica-reviewed-product-groups.json) remains unchanged.

| Check | Result |
| --- | ---: |
| Sampled pairs | 24 |
| Current page fields agreed with saved identity and pack | 24 |
| Explicit, checksum-valid GTIN field leads on either page | 0 |
| Manual accept decisions under the pilot's descriptive-identity rule | 24 |
| Source products in the local 38-group extension | 76 |
| Remaining unconfirmed strict candidates with local extension | 190 |

This sample tests page-field stability among candidates already selected for matching titles and packs. **It does not measure true cross-retailer identity precision.** Package images, ingredients, and formulations were not independently verified, and no shared GTIN was available. The next review should seek product-level identifier or package evidence and deliberately inspect difficult variants and near-matches. Keep ambiguous pairs ungrouped. GS1's [GTIN guidance](https://support.gs1.org/support/solutions/articles/43000734071-how-many-gs1-gtins-do-i-need-for-my-products-) assigns separate identifiers to distinct sizes and variations, which is why equal packaging evidence matters.

## Independent identifier leads

The sampled retailer pages did not expose a checksum-valid value under an explicit GTIN, EAN, or barcode field name. [Verified by GS1](https://support.gs1.org/support/solutions/articles/43000734070/) can check a GTIN once the number is known; its free lookup is limited to 30 queries per day. Because this lookup starts with a GTIN, it does not by itself map the retailer SKUs in our queue. [Open Food Facts](https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/) is a possible source of barcode *review leads*, with search rate limits and an [ODbL data licence](https://github.com/openfoodfacts/openfoodfacts-server/blob/main/docs/api/tutorials/license-be-on-the-legal-side.md) that needs review before combining datasets. A two-query exploratory name search returned one HTTP 503 and one empty result; it did not provide an identity link. Neither source currently supplies a confirmed bulk crosswalk for this API.

## Serving and collection boundary

The local extension can be read by a private API with `serve --product-groups`. A localhost smoke check returned 38 ready items from `/v1/product-groups?limit=50`, and `/readyz` returned ready against the saved snapshots. The new 24-pair evidence and decisions remain local because the [current Sklavenitis terms](https://www.sklavenitis.gr/oroi-hrisis/) require prior written consent for collection and reuse of e-shop content. This work does not install a collection schedule. [Source-access notes](SOURCE_ACCESS.md) call for resolving both retailers' reuse terms before continuous full-catalogue collection or broader publication. The existing [promotion gates](PROMOTION.md) require repeated validated runs, freshness, location semantics, monitoring, and a separate consumer cutover decision.
