# Sklavenitis versus PosoKanei cross-check — 2026-12-01

This local comparison tests whether the anonymous Sklavenitis eMarket surface covers the products for which PosoKanei shows a Sklavenitis price. It does **not** establish that every such product is present or priced. Raw retailer and PosoKanei catalogues remain local; they are not committed or served by this project.

## Direct observations

| Source | Observation | Result |
| --- | --- | ---: |
| [PosoKanei product search](https://api.posokanei.gov.gr/products/search), filtered to `sklavenitis` across six root categories | Distinct returned product IDs | 6,229 |
| Same response | Products with a Sklavenitis `retailer_prices` entry | 6,111 |
| Same response | Products listing Sklavenitis in `retailers` but lacking its current price entry | 118 |
| [Sklavenitis product sitemap index](https://www.sklavenitis.gr/sitemap/Products/sitemap_index.xml) and eight child XML files | Raw URL entries in a later read | 7,680 |
| Same read | Distinct URLs after deduplication | 7,677 |
| Same read | URLs with a numeric-only final slug rather than a product title | 386 |
| Sklavenitis top-level category pages | Pages across 26 categories | 333 |
| Same pages | Product rows, before SKU deduplication | 7,684 |
| Same pages | Distinct SKUs with a visible sale price | 7,681 |
| Same pages | Distinct SKUs marked available | 7,521 |

The PosoKanei capture used its public product-search response with `page_size=100` and one second between pages. Its six reported category totals summed to 6,229, matching the distinct returned IDs. All 6,111 Sklavenitis price entries reported `last_updated` as 2026-12-01. The 118 unpriced products remain a separate identity/availability question; the `retailers` list alone is not a current price.

The sitemaps changed between reads on the same day. An earlier read found 7,680 unique URLs. A subsequent read returned 7,681 raw entries before deduplication; the later completed read returned 7,680 raw entries and 7,677 distinct URLs. Child pages can shift while they are being fetched, so none of these numbers is a stable all-site product count.

We then read the 26 top-level category paths named by the sitemap URLs, following the storefront's `?pg=N` pagination. The 333 pages were fetched from 08:48 to 08:57 UTC, at a one-second minimum request interval after checking robots. Each visible product card supplied a SKU, title, URL, displayed sale price and unit, stock flag, and separate analytics price. Three SKU rows repeated across pages with the same product facts. After deduplication, all 7,677 sitemap URLs appeared in the category pass, along with four category URLs absent from that sitemap read. The 7,681 SKU count describes this anonymous eMarket pass, not every physical-store product or delivery area. The sale units were 6,976 per piece, 645 per package, and 60 per kilo; 51 displayed prices differed from their analytics amount, all on per-kilo products. The 160 SKUs marked unavailable still displayed a price in their category cards.

The category pass is larger than PosoKanei's 6,111 priced listings, but **a larger count is not a subset test**. PosoKanei selects products and may include items outside this anonymous eMarket selection; the retailer's offers can also depend on service area.

## Product identity and price checks

The PosoKanei search response and an inspected product-detail response did not expose a Sklavenitis SKU or GTIN. An initial Greeklish title-to-sitemap-slug comparison produced 408 one-to-one exact-token candidates. Its recall was limited by numeric-only slugs and transliteration differences, so the category-page names became the stronger comparison surface.

From those 408 candidates, we chose the first 24 by SHA-256 of PosoKanei product ID and inspected their public product pages. All 24 parsed and all 24 displayed prices matched PosoKanei to the cent. This separate spot check supports the parser and exact-token linkage on packaged goods; it is not an all-product coverage estimate.

We linked PosoKanei names to category-page names using conservative stages: case/accent/punctuation and spacing normalization, the same words in a different order, then common pack-unit abbreviations. Price was **not** used to assign identity. This linked 2,387 PosoKanei rows to one SKU by title; 82 rows competed for the same SKU, leaving **2,305 one-to-one title/pack links**. Of these, **2,297 had the same displayed price to the cent** and eight differed. Collection happened roughly 13–22 minutes after the PosoKanei capture, so the differences need investigation for timing, promotions, area, or variant errors before they are interpreted as source mistakes.

The other **3,806 PosoKanei priced listings are unresolved**: 3,708 had no conservative title match, 82 had competing claims, and 16 titles matched multiple eMarket SKUs. This is not a count of products proven absent. In 1,201 unresolved cases, no eMarket product in this pass even had the same cent price; that is a useful review priority, but prices can change or vary by context. Looser name matching produced clear false positives between brands, flavours, and pack variants, so it was not promoted to confirmed coverage.

Three PosoKanei examples with a Sklavenitis price on December 1 were not located in the category capture or a targeted keyword search: [MAGGI Air Fryer Cheesy Crispy Chicken Seasoning Mix 70g](https://api.posokanei.gov.gr/products/e894ccb5c9f14618931c8bccb1cd6dee), [COLGATE Advanced White Volcanic Ash 75ml](https://api.posokanei.gov.gr/products/04cc2e17bdaf424cb13c515ebe463f81), and [PANTENE Pro-V Moisture Recharge 220ml](https://api.posokanei.gov.gr/products/46b0cd5e01ea42a2b00cbe95c0e73a42). These are examples of a failed *anonymous eMarket* lookup, not proof that the retailer never sells them. Conversely, an apparent slug gap was [ΔΑΣΚΑΛΑΚΗ Μέλι 930g](https://www.sklavenitis.gr/eidi-proinoy-rofimata/melia-siropia-marmelades/meli-konoforon-votanon-loipes-poikilies-meliou/-4678918/), whose opaque URL concealed an exact page-title and EUR 8.60 price match. This is why unresolved records require review rather than automatic omission.

## Coverage gate

The desired gate is **each of the 6,111 currently priced PosoKanei Sklavenitis products linked to a confirmed Sklavenitis SKU and a correctly interpreted price observation**, with the 118 unpriced records reported separately. The local eMarket category pass does **not** pass this gate: 2,305 conservative title links are one-to-one, while 3,806 need further identity or coverage review. Product identity must account for brand, pack quantity, and variants; price comparison must keep sale unit, promotion, observation time, and delivery area. A stable retailer-SKU crosswalk or manual review is needed before claiming that this independent source has at least PosoKanei's Sklavenitis products.

A [repeatable local collector and read-only coverage audit](SKLAVENITIS_COLLECTOR.md) now preserve this gate in code. The audit can accept individually reviewed links, but it does not turn loose name or price similarity into an automatic product match.

A follow-up audit of the same captured rows added a narrow rule for Sklavenitis titles with a vetted extra manufacturer word at the start. The remainder of the title must match exactly after case, accent, and punctuation normalization; pack size is retained and price is not used to establish identity. This added 83 one-to-one links: **2,388 of 6,111** priced baseline products now link, **2,380** have the same price, eight differ, and **3,723 remain unresolved**. It did not change the underlying 7,681-SKU eMarket capture or turn the identity gate green.

The repeatable collector then completed a fresh local category pass at 09:33:31 UTC. It saved the same 7,681 SKU identities, names, prices, units, and URLs as the earlier one-off capture; 26 availability flags changed. The audit returned the same 2,388 linked and 3,723 unresolved counts, and its `--require-complete` command exited 2. A separate ranked review queue found title candidates for 1,679 unresolved PosoKanei IDs. The queue is deliberately excluded from confirmed coverage. [Collector details](SKLAVENITIS_COLLECTOR.md) record the live run and API smoke check.

Sklavenitis's [published terms](https://www.sklavenitis.gr/oroi-hrisis/) require prior written consent for collection, storage, copying, or transfer of e-shop content/data. This local comparison is not a basis to publish a copied catalogue through this API. Its [eMarket FAQ](https://www.sklavenitis.gr/voitheia-agoron/apantiseis-se-sychnes-erotiseis/) says offers can depend on the served area, so anonymous prices should not be treated as every store's checkout prices.

A later [coverage review](SKLAVENITIS_COVERAGE_REVIEW_2026-12-01.md) increased confirmed links to 2,413 through narrow title normalization and 21 individually reviewed links. The 3,698 remaining identities keep the complete-coverage gate failing.
