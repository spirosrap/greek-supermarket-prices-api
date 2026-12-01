# Sklavenitis five-hub identity review — 2026-12-01

This follow-up used the same local PosoKanei capture and five saved regional Sklavenitis snapshots described in the [regional coverage check](SKLAVENITIS_REGIONAL_COVERAGE_2026-12-01.md). It made no new full-catalogue collection. Raw snapshots, the PosoKanei capture, reviewed decision CSVs, and full candidate queue remain local and are not committed or served by the API.

## Combined audit

`audit-posokanei-regions` reruns each hub's conservative identity audit against one baseline, then takes the union of **confirmed baseline IDs**. It removes confirmed IDs from the cross-hub review queue but retains each candidate's source URL, SKU, hub, title, and observed price. A SKU is not assumed to be a universal identifier across hubs. The command rejects mismatched baseline sets and a database whose selection key does not match the named hub.

The saved data and existing reviewed decisions reproduced **3,321 / 6,111** confirmed PosoKanei listings. Initially, the combined queue suggested at least one SKU for 2,002 of the 2,790 unresolved IDs; 788 had no suggestion. A review-only g/kg and ml/l pack comparison, with a matching captured price and a minimum title score, added suggestions for another 261 IDs. For example, PosoKanei's `DON SIMON Σαγκρία 1500ml` and the retailer's `DON SIMON Ερυθρός Οίνος Sangria 1,5lt` became a suggestion. The conversion does **not** make an identity link.

Seven high-ranked candidates were checked against their PosoKanei brand and quantity, the saved regional quote, and the live retailer page's SKU and title. Their accepted pairs were recorded with evidence notes in local, hub-specific review CSVs. The accepted pairs cover ELNETT dyed-hair spray 200ml, JUMBO cocoa-cream croissant 70g, DIMELLO hazelnut filter coffee 250g, OLYMPOS smooth peanut butter 350g, TASTY Fountounia 190g, TOBLERONE milk chocolate 100g, and KELLOGG'S Krave Milk Choco 410g. A product absent from the anonymous default eMarket can still have a live page without a displayed sale price; the regional snapshot supplies the observed regional price. Identity decisions did not use price agreement alone.

| Five-hub result after review | Count |
| --- | ---: |
| PosoKanei listings with a current Sklavenitis price | 6,111 |
| Confirmed in at least one saved hub | **3,328** |
| Still unresolved | **2,783** |
| Unresolved IDs with at least one unconfirmed review suggestion | 2,256 |
| Unresolved IDs with no suggestion from this queue | 527 |
| Unresolved IDs sharing an identical normalized title and price with another baseline ID | 102 |

The queue has 5,837 candidate ID–SKU pairs, many of which compete for the same retailer SKU. In particular, 4,362 candidate rows share their suggested SKU with another unresolved baseline ID. This is a review warning, not a count of duplicates in either catalogue. The 102 same-title/same-price PosoKanei IDs form 51 pairs and remain unresolved; the audit does not collapse government records on title or price alone. The 527 with no queue suggestion are **not** proven absent from the retailer catalogue. Some titles use different languages, brand wording, or pack notation; others may genuinely be unavailable in the five eMarket hubs.

## Reproduce locally

The following command needs the five saved databases and their corresponding reviewed-decision CSVs; those files are intentionally outside Git. Omit a hub's `--links` only if no decisions are available for that hub, and expect a different confirmed count.

```bash
pricefeed audit-posokanei-regions .local/posokanei-skl.json \
  --region attica=.local/skl-attica.db \
  --region thessaloniki=.local/skl-thessaloniki.db \
  --region patras=.local/skl-patras.db \
  --region larissa=.local/skl-larissa.db \
  --region ioannina=.local/skl-ioannina.db \
  --links attica=.local/skl-attica-decisions.csv \
  --links thessaloniki=.local/skl-thessaloniki-decisions.csv \
  --links patras=.local/skl-patras-decisions.csv \
  --links larissa=.local/skl-larissa-decisions.csv \
  --links ioannina=.local/skl-ioannina-decisions.csv \
  --report .local/skl-regional-review.json \
  --review-queue .local/skl-regional-review.csv
```

The JSON report and CSV review queue preserve candidate evidence and are local diagnostics. The CLI's `--require-complete` still exits 2 because 2,783 priced baseline IDs remain unresolved. Before using these prices for a consumer comparison, the project still needs verified source access and reuse, stronger cross-retailer identifiers, location and promotion semantics, repeated freshness checks, and a private shadow run against the existing Kalathi Timon feed.
