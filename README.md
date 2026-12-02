# Greek Supermarket Prices API

An independent, source-attributed Greek supermarket price service. This repository is a **pilot**, not a complete supermarket catalogue or a replacement for [Kalathi Timon](https://kalathitimon.com/).

The AB collector reads product IDs from its public sitemap and requests a bounded sample or a complete sitemap pass of prices from the storefront endpoint used by its site. The Sklavenitis collector reads its public product sitemap and paginated category pages in one explicit full pass. A separate command imports a retailer-provided CSV feed when one is available. Validated observations go into a local SQLite database. The read API serves only that database; requests to this API never contact a retailer.

The existing Kalathi Timon refresh and PosoKanei-backed catalogue continue independently. No integration or automatic switch is installed.

Retailer snapshots and `/v1/quotes` form this project's own source catalogue. Collection and quote serving do not need PosoKanei IDs or data. PosoKanei captures are optional comparison evidence during migration; their selected product list is not the definition of this catalogue's completeness.

## Current coverage

| Source | Method | Scope | Status |
| --- | --- | --- | --- |
| AB Vasilopoulos | Public product sitemap and storefront request | 24-product sample by default; explicit full sitemap pass | Third same-day full local run saved 15,301 priced SKUs with manufacturer; 1,019 of 3,631 priced PosoKanei AB listings linked before the later review batches, 2,085 with 1,066 additional local reviews, 1,546 unresolved; multi-day freshness and completeness remain unverified |
| Sklavenitis | Public product sitemap, category pages, and public region previews | Explicit full local passes; no production schedule | Five eMarket hubs saved 17,157 distinct priced SKUs in separate local databases; 3,328 of 6,111 PosoKanei priced listings conservatively linked in at least one hub after a focused review, 2,783 unresolved |
| My Market | Public product-page structured offers | Three fixed packages | Local pilot |
| Retailer feeds | Explicit CSV import | Supplied file only; completeness unverified | Import path ready, no partner feed connected |

AB's own [robots file](https://www.ab.gr/robots.txt) currently permits the sitemap and storefront request used here. The [AB Eshop terms](https://www.ab.gr/termsConditions-shop) describe product and price presentation and AB's rights in its site content. This project stores price facts, product names, source links, and observation times; it does not copy retailer images or descriptions. The collector identifies itself, has a minimum request interval, stops on 403/429, and does not use accounts, rotating proxies, or browser fingerprint spoofing. Source access and reuse conditions need review before expanding collection or publishing a full data feed.

Prices are the anonymous storefront result, without a chosen delivery postcode; regional Sklavenitis diagnostics explicitly select a public eMarket hub. Availability is recorded separately. A listed price may not apply to a particular store, location, promotion, or time of purchase. The snapshot `coverage_mode` describes collection scope, not verified retailer completeness.

## Run locally

Python 3.11 or newer is required. Runtime dependencies are limited to the standard library. Use a supported executable such as `python3.12` for the virtual environment.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
pricefeed collect-mymarket
pricefeed collect-ab --max-products 24 --batch-size 12
pricefeed collect-ab --full --batch-size 25
pricefeed collect-sklavenitis --full
pricefeed collect-sklavenitis --full --hub thessaloniki --db .local/skl-thessaloniki.db
pricefeed status
pricefeed serve --host 127.0.0.1 --port 8765
pricefeed serve --db .local/combined.db --region-db attica=.local/skl-attica.db \
  --region-db thessaloniki=.local/skl-thessaloniki.db
```

`collect-ab` is an explicit one-shot operation. It makes five requests for the default sample: robots, sitemap index, sitemap, and two product batches. Sample mode accepts at most 200 products. `--full` requests every product ID in the current sitemap (with a 25,000-ID safety limit). Both modes batch at most 25 products, wait at least half a second between source requests, and stop on access denials or rate limits. New AB quotes also retain the retailer's `manufacturerName`; existing SQLite files gain that nullable column when next opened for writing. Full mode is marked `storefront_sitemap_unverified`; a sitemap listing is not proof of every in-store product or every location's price. No scheduler is installed. A failed or incomplete collection leaves the last validated snapshot in place.

After two collections with the same selection scope, compare retained SKUs, listed-price changes, unit changes, and availability without modifying the database:

```bash
pricefeed compare-snapshots --retailer ab --db .local/prices.db
```

Pass `--older-id` and `--newer-id` together to compare a particular pair. Price movement excludes products whose price unit or collection context changed.

For bounded second-source inspection, `probe-sklavenitis` reads robots and one explicitly supplied public product URL, then prints SKU, the visible sale price and unit when present, a separate analytics price, selection step, and availability. A weighed product's analytics price can represent an estimated initial quantity rather than its per-kilo price; an unavailable page may expose only the analytics price. The diagnostic does not write to SQLite or serve the result through this API:

```bash
pricefeed probe-sklavenitis 'https://www.sklavenitis.gr/path/to/product/'
```

`collect-sklavenitis --full` is an explicit one-shot operation. It reads product sitemap URLs, then every page of the listed top-level categories with at least one second between requests. It uses the visible sale price and unit, deduplicates identical repeated SKUs, rejects conflicting duplicates or missing sitemap URLs, and publishes only after the complete candidate passes validation. Its snapshot is marked `storefront_categories_unverified`; a category pass does not prove every store or delivery-area price. No PosoKanei data is used to produce this snapshot. [The collector note](docs/SKLAVENITIS_COLLECTOR.md) explains the checks and limits.

`--hub` explicitly selects one of the storefront's public region previews: `attica`, `thessaloniki`, `patras`, `larissa`, or `ioannina`. It uses that region's category menu and preserves the hub in each quote's `context` and the snapshot's `selection_key`. The regional category pass does not use the product sitemap as a coverage gate, so `discovered_count` is `null`. Use a separate database for each region; the CLI rejects switching an existing Sklavenitis database to a different hub. The read API can route to saved regional snapshots when explicitly configured with `--region-db HUB=DB`. It does not combine regions or choose a delivery location. Regional captures are local coverage diagnostics, not a location-aware replacement feed.

To audit a saved snapshot against a **separately captured local** PosoKanei baseline, without adding government data to this API:

```bash
pricefeed audit-posokanei /path/to/posokanei-skl.json --retailer sklavenitis --report .local/skl-coverage.json --review-queue .local/skl-review.csv --require-complete
```

The command reports one-to-one conservative title/pack links, price agreements, and unresolved identities. Its Sklavenitis matcher also accepts an extra, vetted manufacturer prefix when the remaining title matches exactly. It normalizes a pack multiplier written as Greek `Χ` versus Latin `x` and a mixed-script `Mε` word. `--review-queue` writes ranked, **unconfirmed** title suggestions for human review, including pack-number and price agreement flags. `--require-complete` exits with code 2 while any baseline identity is unresolved. A local review CSV can be supplied with `--links`; it requires `posokanei_id,sku,source_url,note` and an optional `decision` (`accept` or `reject`). Accepted pairs need unique baseline IDs and SKUs. Rejected pairs stay out of automatic links and future review queues. Notes are retained in the local audit report. Neither a fuzzy name nor a matching price is automatically accepted as product identity.

For AB's PosoKanei capture, pass `--retailer ab --baseline-retailer ab_vasilopoulos`. AB snapshots conservatively link a unique source manufacturer-plus-title, including reordered words or unit-normalized tokens with an equal explicit pack. A separate narrow rule handles a PosoKanei parent brand followed by AB's exact manufacturer and title. Price agreement is reported separately. With `--review-queue`, AB suggestions search both the source title and its manufacturer, since the storefront title often omits the brand; the CSV includes `retailer_manufacturer`. A guarded fallback marks suggestions missing the leading title word with `lead_token_present=false`. If the title search finds nothing, `candidate_strategy` distinguishes a unique same-price/pack candidate with an exact manufacturer (`brand_price_pack`) from one with a title score of at least 0.5 (`price_pack_title`). These candidates remain unconfirmed, even when price, pack and brand agree. The [manufacturer cross-check](docs/AB_MANUFACTURER_CROSSCHECK_2026-12-01.md) explains why a brand-blind title match is unsafe. The [full manufacturer audit](docs/AB_FULL_MANUFACTURER_2026-12-01.md), [parent-brand follow-up](docs/AB_PARENT_BRAND_REVIEW_2026-12-01.md), and [fallback review](docs/AB_FALLBACK_REVIEW_2026-12-01.md) record the local results.

For a combined review of separately saved regional snapshots, run `audit-posokanei-regions` with repeated `--region HUB=DB` and optional hub-specific `--links HUB=CSV`. It keeps each hub's observed price separate, deduplicates candidate SKUs across hubs, flags competing baseline IDs and candidates already claimed by another baseline ID in the same hub, and writes a local review queue. Explicit g/kg and ml/l pack equivalence can add suggestions when titles differ; it never confirms a link. The [regional review note](docs/SKLAVENITIS_REGIONAL_REVIEW_2026-12-01.md) gives the five-hub command and measured split.

My Market collection makes four requests, one for the retailer’s [robots file](https://www.mymarket.gr/robots.txt) and one per package. The sample includes a 500 g pasta package, a single 200 g yogurt and a three-pack of lactose-free yogurt. The collector checks the SKU, canonical product URL, currency, offer validity and stock status. If any package fails validation, the API keeps the previous My Market snapshot.

For a retailer-supplied feed, use UTF-8 CSV with `sku,name,price_eur,price_unit,observed_at,source_url` columns. `currency` (EUR) and `available` (`true` or `false`) are optional. Each observation needs a timezone-aware timestamp and a public HTTPS source URL:

```bash
pricefeed import-feed /path/to/retailer.csv --retailer partner --minimum-rows 100
```

Imported feeds remain marked `feed_unverified` until a coverage agreement and checks are added. Do not put private feeds or local SQLite files in the public repository.

## Read API

The server binds to localhost by default and opens existing SQLite databases in read-only mode. Its responses include source provenance, observed and published times, coverage mode, selection key, discovered and requested counts, and a 24-hour staleness flag. A missing database returns HTTP 503; it is never created by a read request. Optional `--region-db HUB=DB` values route Sklavenitis reads to the matching saved hub database. When configured, Sklavenitis quotes and history require `region=<hub>`; a missing region returns HTTP 400. `/v1/status` lists those hubs separately as `regional_snapshots`.

Every served quote has a `source_product_id` derived only from its retailer, configured region (if any), and retailer SKU. It stays the same when price or snapshot changes. The value is an opaque `pf1` identifier; for example `pf1:ab:_:10000` or `pf1:sklavenitis:patras:12345`. A SKU is URL-escaped inside the identifier; pass the entire ID URL-encoded as the `id` parameter to `/v1/source-products` for a latest-snapshot lookup. The same SKU in two Sklavenitis hubs gets different source IDs because hub equivalence has not been established. These IDs identify source records, not a verified common product across retailers; retailer SKU reassignment would require an identity review. Consumers can use `/v1/quotes` and `/v1/source-products` without configuring any PosoKanei audit.

For a private shadow service, declare each required main-database scope with `--require-snapshot RETAILER=SELECTION_KEY`. Every configured regional database is required automatically. `GET /readyz` returns HTTP 200 only while all required snapshots exist, have the expected selection key, and were observed within 24 hours. Missing, mismatched, or stale snapshots return HTTP 503 with per-source states; storage errors return HTTP 503 with `storage_unavailable`. Without any declared requirement, it returns 503. This is a snapshot availability check, not a claim that the source is complete, licensed for public reuse, or ready to replace PosoKanei. `GET /healthz` only checks that the process is responding.

```bash
pricefeed serve --db .local/ab-full.db --require-snapshot ab=ab:sitemap-all \
  --region-db attica=.local/skl-attica.db --host 127.0.0.1
curl -fsS 'http://127.0.0.1:8765/readyz'
```

Optional local identity audits provide a temporary comparison and migration bridge from PosoKanei IDs. Supply an `audit-posokanei` JSON report for each main-database retailer with `--identity-audit RETAILER=JSON`, and a separate report for each configured Sklavenitis hub with `--region-identity-audit HUB=JSON`. The server validates every link against the saved quote, including SKU, name, price, price unit, and source URL. Links are pinned to the audited snapshot; after a new snapshot is published, identity reads return 503 and `/readyz` fails until the audit is rerun and the server restarted. Raw quote reads remain available. Audit JSON and reviewed decision files stay local.

```bash
pricefeed serve --db .local/ab-full.db --require-snapshot ab=ab:sitemap-all \
  --identity-audit ab=.local/ab-audit.json \
  --region-db attica=.local/skl-attica.db \
  --region-identity-audit attica=.local/skl-attica-audit.json
curl -fsS 'http://127.0.0.1:8765/v1/identity-links?retailer=ab&limit=10'
```

For **PosoKanei-independent cross-retailer comparison**, `serve --product-groups examples/attica-reviewed-product-groups.json` accepts only explicitly reviewed groups of this API's `source_product_id` values. Each group has a stable `pg1_` ID, an evidence note, and at least two members from different retailers. Each member records the exact saved name, optional manufacturer, and source URL at review time. Group reads recheck those identity fields against the latest saved quotes while allowing price changes. A missing or changed member returns HTTP 503 for that group, and `/readyz` reports a `product_groups` check with `needs_review` state; raw quotes remain available. Groups are never inferred from similar names or prices. Group prices retain each retailer's own unit and context; consumers must compare compatible packs and units. The [14-group committed Attica pilot](docs/INDEPENDENT_PRODUCT_GROUPS_2026-12-01.md) records its limited evidence; it does not establish a shared GTIN or catalog-wide match rate. A further 24-pair review remains a local artifact pending source-reuse review.

```json
{"groups":[{"group_id":"pg1_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "evidence_note":"Describe the manually checked identity evidence and its limits",
  "members":[
    {"source_product_id":"pf1:ab:_:7083768","name":"Σπαγγέτι Νο12 500g",
     "manufacturer":"DE CECCO","source_url":"https://www.ab.gr/el/eshop/Vasika-typopoiimena-trofima/Zymarika/Makaronia/Spaggeti-No12-500g/p/7083768"},
    {"source_product_id":"pf1:sklavenitis:attica:5130331","name":"DE CECCO Σπαγγέτι Νο12 500g",
     "manufacturer":null,"source_url":"https://www.sklavenitis.gr/trofima-pantopoleioy/zymarika/makaronia/de-cecco-spaghetti-makaronia-spaggeti-n12-500gr-221018/"}
  ]}]}
```

```bash
pricefeed serve --db .local/ab-full.db --require-snapshot ab=ab:sitemap-all \
  --region-db attica=.local/skl-attica.db \
  --product-groups examples/attica-reviewed-product-groups.json
```

Generate a retailer-only, **unconfirmed** AB/Sklavenitis review queue from saved snapshots:

```bash
pricefeed review-groups --ab-db .local/ab-full.db \
  --skl-db .local/skl-attica.db --region attica \
  --groups examples/attica-reviewed-product-groups.json \
  --rejections .local/group-rejections.csv \
  --output .local/group-review-queue.csv
```

`--groups` and `--rejections` are optional. A rejection CSV has columns `ab_source_product_id,skl_source_product_id,note`; its note records why a person rejected that pair. The queue includes only one-to-one normalized manufacturer/title matches with an equal explicit mass or volume pack, and excludes accepted or rejected pairs. These checks select work for review; they never create a product group. Each row has both retailer URLs, names, SKUs, prices, and source product IDs. Review the current product pages and pack/variant evidence before adding a group to the local JSON file. The command reads the databases without updating them or contacting a retailer.

Inspect a bounded sample of current public pages and save evidence without accepting any pairs:

```bash
pricefeed check-group-pages --queue .local/group-review-queue.csv \
  --sample-size 24 --seed 20261201 \
  --output .local/group-page-evidence.json
```

The command selects across single and multipack mass/volume products, prefers distinct brands, checks robots rules, and uses the same polite source client as the collectors. It reads at most 50 pairs per invocation and stops on HTTP 403/429. A `fields_agree` result verifies only current page fields against saved names, pack, and retailer SKUs; `decision` stays `unreviewed`. Check product variants and package evidence before adding a group. Explicit GTIN field values, when present and checksum-valid, are reported as review leads rather than automatic identity links. The [sample review](docs/ATTICA_STRATIFIED_GROUP_REVIEW_2026-12-01.md) records the first run and its limits.

| Endpoint | Purpose |
| --- | --- |
| `GET /healthz` | Process health |
| `GET /readyz` | Required snapshot scope and 24-hour freshness; HTTP 503 when unavailable |
| `GET /v1/status` | Latest validated snapshot per retailer |
| `GET /v1/snapshots?retailer=ab&limit=50&before_id=` | Newest-first snapshot history, up to 100 per page |
| `GET /v1/quotes?retailer=ab&limit=50&cursor=` | Paginated quotes, up to 100 per page |
| `GET /v1/quotes?retailer=sklavenitis&q=μαρατ%20φραουλ&limit=50&cursor=` | Search one saved retailer snapshot by accent-insensitive title prefixes |
| `GET /v1/quotes/ab/<sku>` | One product quote |
| `GET /v1/source-products?id=pf1%3Aab%3A_%3A10000` | One latest saved quote by this API's own source product ID |
| `GET /v1/quotes?retailer=sklavenitis&region=patras&limit=50` | Quotes from one saved Sklavenitis hub, when configured |
| `GET /v1/quotes/sklavenitis/<sku>?region=patras` | One quote in a named Sklavenitis hub |
| `GET /v1/identity-links?retailer=ab&limit=50&cursor=` | Audit-confirmed PosoKanei IDs and latest saved retailer quotes, paginated by ID |
| `GET /v1/identity-links/ab/<posokanei_id>` | One confirmed ID-to-quote link; unconfirmed IDs return 404 |
| `GET /v1/identity-links?retailer=sklavenitis&region=patras` | Confirmed links for one audited hub |
| `GET /v1/product-groups?id=pg1_<hex>` | Current retailer quotes in one explicitly reviewed group |
| `GET /v1/product-groups?source_product_id=<encoded ID>` | Find the reviewed group containing one source product |
| `GET /v1/product-groups?limit=50&cursor=` | Page through reviewed groups by group ID, up to 100 per page; each item reports `ready` or `needs_review` |
Add `snapshot_id=<id>` to either quotes endpoint to read a past snapshot. The ID must belong to the requested retailer. History pagination returns `next_before_id`; `null` ends the list. Historical quotes retain their original observation time and can be stale.

Identity-link responses include the audit method and a `reviewed` flag, plus the retailer quote from the pinned snapshot. Algorithmic conservative links remain distinguishable from manually reviewed links. `identity_coverage` reports linked and unresolved priced PosoKanei IDs; it does not imply that unresolved products are absent from the retailer. Identity links are intentionally current-snapshot only and are not an automatic merge of AB and Sklavenitis products.

`price_cents` is the retailer's listed price in integer EUR cents **for `price_unit`** (for example, piece or kilo). It is not a normalized per-kg or per-litre price. `available: false` means the storefront reported the product unavailable even if it supplied a price. A `next_cursor` of `null` ends pagination. Responses are marked for private caching and send no cross-origin read permission by default. `serve --cors-origin https://your-app.example` allows browser reads from one exact origin. The write operations are CLI-only.

Optional `q` on `/v1/quotes` searches the selected saved snapshot; it never requests a retailer site. All query words must match the beginning of a title word after case and accent normalization; AB quotes also search their saved manufacturer name. The query accepts 2–120 characters and up to eight words. Search results retain the normal SKU cursor, source attribution, and snapshot freshness. This is search over individual retailer quotes, not cross-retailer product identity or proof of catalogue completeness. It currently scans the selected snapshot, so a larger deployment will need an index and load testing.

```bash
curl -fsS 'http://127.0.0.1:8765/v1/status'
curl -fsS 'http://127.0.0.1:8765/v1/quotes?retailer=ab&limit=10'
curl -fsS 'http://127.0.0.1:8765/v1/source-products?id=pf1%3Aab%3A_%3A10000'
curl -fsS 'http://127.0.0.1:8765/v1/quotes?retailer=sklavenitis&q=%CE%BC%CE%B1%CF%81%CE%B1%CF%84%20%CF%86%CF%81%CE%B1%CE%BF%CF%85%CE%BB&limit=10'
```

## Validation and promotion

The importer rejects malformed prices, missing source attribution, duplicate product IDs, partial storefront responses, and a candidate whose quote count falls more than 10% below the last snapshot for that retailer. For a repeated selection key it also requires 95% of the previous product IDs to remain. A changed selection key starts a new coverage baseline and needs review before consumer use. Publication is one SQLite transaction; every published snapshot remains available for historical reads. The read API keeps serving the previous snapshot after a failed import and marks data older than 24 hours stale.

Before Kalathi Timon can use this source for consumer price comparisons, the project needs multiple independently sourced retailers, stable product matching, verified location and promotion semantics, measured coverage, and a monitored collection schedule. [The promotion plan](docs/PROMOTION.md) gives concrete acceptance gates. Until those gates pass, Kalathi Timon remains on its existing PosoKanei-backed refresh.

A [dated full AB versus direct PosoKanei comparison](docs/AB_COMPARISON_2026-12-01.md) records the first full local run and its limits; no raw collected catalogue is committed.

The [AB repeatability check](docs/AB_REPEATABILITY_2026-12-01.md) compares two full local runs on the same day, including SKU retention, listed prices, and availability.

[The AB manufacturer cross-check](docs/AB_MANUFACTURER_CROSSCHECK_2026-12-01.md) records a bounded live manufacturer check, rejected false title matches, and the conservative local PosoKanei comparison.

[The full AB manufacturer audit](docs/AB_FULL_MANUFACTURER_2026-12-01.md) records the third local full run, 1,001 confirmed PosoKanei identity links, and the manufacturer-aware review queue.

[The PosoKanei source-access review](docs/POSOKANEI_SOURCE_ACCESS_2026-12-01.md) records the published direct-feed and crawling model, what the consumer-facing API exposed during that comparison, and the unresolved reuse terms.

[The second-source feasibility note](docs/SECOND_SOURCE_FEASIBILITY_2026-12-01.md) records a bounded inspection of Sklavenitis and MyMarket public discovery and pricing surfaces. MyMarket is not connected to this API.

[The Sklavenitis–PosoKanei cross-check](docs/SKLAVENITIS_POSOKANEI_CROSSCHECK_2026-12-01.md) records the current priced-product baseline, exact-title sample, mutable sitemap counts, and unresolved identity matches. A larger URL count does not establish that every PosoKanei product is covered.

[The Sklavenitis coverage review](docs/SKLAVENITIS_COVERAGE_REVIEW_2026-12-01.md) records the next local identity decisions, a rejected near-match, live checks of price differences, and the remaining gap.

[The identifier and search follow-up](docs/IDENTIFIER_AND_SEARCH_2026-12-01.md) records the bounded product-page inspection and the new local title-search endpoint.

[The Sklavenitis regional coverage check](docs/SKLAVENITIS_REGIONAL_COVERAGE_2026-12-01.md) records the public hub-selection path, distinct regional catalogues, and the per-hub PosoKanei identity audit.

[The Sklavenitis regional review](docs/SKLAVENITIS_REGIONAL_REVIEW_2026-12-01.md) combines the five independent audits into one local review queue, records seven verified links, and distinguishes title ambiguity from a lack of suggestions.

[The Sklavenitis regional API and gap follow-up](docs/SKLAVENITIS_REGIONAL_API_2026-12-01.md) records hub-specific read routing, the claimed-SKU review leads, and the remaining no-suggestion set.

[The AB parent-brand follow-up](docs/AB_PARENT_BRAND_REVIEW_2026-12-01.md) records 18 additional conservative identity links and guarded review suggestions for 102 remaining listings.

[The AB focused review](docs/AB_FOCUSED_REVIEW_2026-12-01.md) records the first 15 individually accepted ID/SKU links. [The AB review continuation](docs/AB_REVIEW_CONTINUATION_2026-12-01.md) records 96 more. [The AB fallback review](docs/AB_FALLBACK_REVIEW_2026-12-01.md) records another 117 accepted pairs and one rejected false match. [The pack and image follow-up](docs/AB_PACK_IMAGE_FOLLOWUP_2026-12-01.md) records another 26 accepted pairs and the remaining 2,358-listing priced comparison gap.

[The bounded AB image review](docs/AB_IMAGE_REVIEW_2026-12-01.md) records 113 more individually checked local identity links, the corrected 2,245-listing gap, and why image similarity cannot safely promote matches automatically.

[The AB text and transliteration follow-up](docs/AB_TEXT_TRANSLITERATION_REVIEW_2026-12-01.md) records 46 more reviewed links and a guarded review-queue change that exposes 54 previously hidden candidates without auto-linking them.

[The AB brand and count review](docs/AB_BRAND_COUNT_REVIEW_2026-12-01.md) records 45 additional local identity links, two further review-only suggestion paths, and the remaining 2,154-listing gap.

[The AB title and package follow-up](docs/AB_TITLE_PACKAGE_REVIEW_2026-12-01.md) records 30 more reviewed links, a rejected origin mismatch, and the remaining 2,124-listing gap.

[The AB high-signal title review](docs/AB_HIGH_SIGNAL_TITLE_REVIEW_2026-12-01.md) records 156 more text-reviewed links, the 1,968-listing identity gap, and the variants kept unresolved.

[The AB identity gap follow-up](docs/AB_IDENTITY_GAP_FOLLOWUP_2026-12-01.md) records 232 further reviewed links, including direct catalogue discoveries and separate price-difference identities, leaving 1,736 priced listings unresolved.

[The AB distinctive-title follow-up](docs/AB_DISTINCTIVE_TITLE_FOLLOWUP_2026-12-01.md) records 147 further text-reviewed links, reaching 2,042 confirmed local identities while leaving 1,589 priced listings unresolved.

[The AB visual coverage follow-up](docs/AB_VISUAL_COVERAGE_FOLLOWUP_2026-12-01.md) records 43 more image-reviewed links, three rejected near-matches, and the remaining 1,546-listing identity gap.

Run the offline test suite with:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

The MIT license covers this project's code. It does not grant rights to retailer data, names, marks, images, or feeds. This project is independent of AB Vasilopoulos and the Greek government.
