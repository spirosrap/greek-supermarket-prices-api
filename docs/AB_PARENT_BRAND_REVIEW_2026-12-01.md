# AB parent-brand matching and wider review — 2026-12-01

This follow-up audits the same locally saved 15,301-quote AB snapshot and 3,631 priced PosoKanei AB listings as the [full manufacturer audit](AB_FULL_MANUFACTURER_2026-12-01.md). It makes no new retailer requests. The raw snapshot, comparison capture, and candidate queue remain outside Git.

## Parent brand and sub-brand

Some PosoKanei titles begin with their `brand` field and then a product-line name, while AB reports that product-line name as `manufacturerName` and omits the parent brand from its title. Examples in the local captures include `ΔΕΛΤΑ Advance` versus AB manufacturer `ADVANCE`, and `ΦΑΓΕ Total` versus `TOTAL`.

The audit now accepts a link only when the PosoKanei brand exactly prefixes its title, the remaining title matches AB's manufacturer plus title exactly or as the same reordered words, the AB SKU is unique, and no stronger identity claim owns that SKU. The price is checked afterward. This rule added **18** links, all with the same saved cent price. It did not link a `BALI` rice listing to a `WORLD'S MARKET` SKU with the same generic rice title.

| AB identity audit | Earlier | This follow-up |
| --- | ---: | ---: |
| Confirmed priced PosoKanei listings | 1,001 / 3,631 | **1,019 / 3,631** |
| Same saved cent price among confirmed | 977 | **995** |
| Different saved cent price among confirmed | 24 | **24** |
| Unresolved priced listings | 2,630 | **2,612** |

All previous 1,001 ID/SKU pairs, including the 488 separately reviewed manufacturer/title pairs, remained confirmed with the same SKUs. The 271 PosoKanei products without an AB price remain a separate group.

## Guarded review fallback

The previous review queue required the leading substantial PosoKanei title word to occur in AB's manufacturer or title. A diagnostic without that filter found 396 more baseline IDs, but also surfaced wrong-brand alternatives with very similar generic titles. The new fallback runs **only if** the original search found no suggestion. It requires a nonempty AB manufacturer, the same saved cent price, equal explicit pack or numeric tokens, and a title score of at least 0.65. Its suggestions carry `lead_token_present: false` in the local review CSV; they are **never** automatic identity links.

| Review queue | Earlier | This follow-up |
| --- | ---: | ---: |
| Unconfirmed candidate pairs | 4,877 | **4,986** |
| Unresolved baseline IDs with suggestions | 2,045 | **2,144** |
| Unresolved baseline IDs without suggestions | 585 | **468** |

The fallback supplies suggestions for 102 of the remaining IDs after the 18 newly confirmed links. It retained every earlier suggestion. Reviewers must check source pages, brand, variant, pack, and competing SKU claims before recording a local `--links` decision. A matching price alone is not proof of identity.

The next high-value work is to review these flagged parent-brand and sub-brand suggestions and the globally ambiguous product names, then investigate the 468 listings with no suggestion. Later-day freshness and location/promotion semantics still need separate validation before consumer use.

A later [focused review](AB_FOCUSED_REVIEW_2026-12-01.md) accepted 15 additional links locally, bringing the reviewed audit to 1,034 confirmed priced listings. The automatic rule remains at 1,019.
