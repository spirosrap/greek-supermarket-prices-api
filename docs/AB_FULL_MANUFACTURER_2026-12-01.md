# AB full manufacturer snapshot and PosoKanei audit — 2026-12-01

This is a local, same-day coverage experiment. The retailer snapshot, PosoKanei capture, reviewed decisions, and candidate queue are outside Git. No consumer cutover or public catalogue feed followed.

## Full snapshot

The collector requested all **15,304** IDs in AB's public product sitemap in batches of at most 25, with at least one second between requests. It published **15,301** priced quotes at 13:39:43 UTC; the other three IDs had no listed price. Every priced quote included a nonempty `manufacturerName`. The snapshot retains the `storefront_sitemap_unverified` scope and anonymous default storefront context.

Compared with the earlier full AB snapshot at 08:17:35 UTC, all **15,301** priced SKUs remained, no listed price or price unit changed, and 12 availability flags changed. This measures only two observations on one day. It does not establish daily freshness, in-store coverage, postcode behavior, or rights to serve a copied catalogue.

## Conservative product identity

The separate PosoKanei capture from 07:15 UTC had **3,631** products with an AB price and 271 without one. The audit uses brand/manufacturer and title evidence, unique source SKUs, and one-to-one baseline claims. Price agreement is measured **after** identity matching. The full snapshot produced:

| Identity method | Confirmed links |
| --- | ---: |
| Existing exact/normalized title rules | 25 |
| AB manufacturer plus exact normalized title | 750 |
| AB manufacturer plus the same title words in a different order | 124 |
| AB manufacturer plus unit-normalized title tokens and an equal explicit pack | 102 |
| **Total confirmed** | **1,001 / 3,631** |

Of the 1,001 confirmed links, 977 had the same saved cent price and 24 differed. All 488 previously reviewed manufacturer/title links reproduced with the same PosoKanei ID and AB SKU automatically. The 11 earlier price-different manufacturer/title pairs are handled as identity links with their price difference reported separately. A deterministic 20-item sample of the new pack-normalized links retained the brand, variant, and pack; the three price differences in that method were small differences on matching named packs.

The stronger exact link wins if a weaker reordered or pack-normalized candidate claims its SKU. Competing claims at the same strength remain unresolved. The pack-normalized rule requires an explicit equal mass or volume pack, so `1.5lt` cannot be linked to `5.1lt` merely because sorted numeric tokens look alike. The offline test suite exercises both cases.

**2,630** priced PosoKanei AB listings remain unresolved. This is not a measured absence count: the retailer may carry some under a different title, brand spelling, SKU, or local context. The manufacturer-aware review queue offers **4,877 unconfirmed candidate pairs** for **2,045** of those IDs; 585 have no suggestion. It exposes the original storefront title, manufacturer, source URL, pack/numeric signals, and saved price agreement. None of these candidates count as confirmed coverage.

## Read API and next checks

The saved-snapshot `q=` search now checks AB's manufacturer as well as its title. A local HTTP smoke check against this full database returned 15,301 quotes in `/v1/status` and found SKU `7618036` through `q=world basmati`, with `manufacturer: "WORLD'S MARKET"`. Search still scans one saved snapshot and needs an index and load testing for larger deployments.

The remaining identity work is to review high-signal candidates with source-page evidence, resolve duplicate claims and brand aliases individually, and measure confirmed coverage again. A later-day full snapshot is needed to test freshness and price movement. The location, availability, promotion, and source-reuse gates in [the promotion plan](PROMOTION.md) still apply before replacing the current consumer source.

A later [parent-brand and review-queue follow-up](AB_PARENT_BRAND_REVIEW_2026-12-01.md) raised the confirmed count to 1,019 and exposed more guarded, unconfirmed suggestions.

Run the local audit with the separately saved files:

```bash
pricefeed audit-posokanei .local/posokanei-ab.json \
  --retailer ab --baseline-retailer ab_vasilopoulos \
  --db .local/ab-manufacturer-full.db \
  --report .local/ab-full-manufacturer-audit.json \
  --review-queue .local/ab-full-manufacturer-review.csv
```
