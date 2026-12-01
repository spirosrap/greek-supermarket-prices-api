# Sklavenitis regional read API and gap follow-up — 2026-12-01

This pass adds an opt-in read path for the five previously saved eMarket hub snapshots. It also examines PosoKanei listings without a suggestion in the earlier [five-hub review](SKLAVENITIS_REGIONAL_REVIEW_2026-12-01.md). The API reads local SQLite files only. No retailer request occurs while serving a consumer query, and no raw catalogue or PosoKanei capture is committed.

## Explicit hub reads

Run the API with a main database and one or more hub databases:

```bash
pricefeed serve --db .local/combined.db --host 127.0.0.1 --port 8765 \
  --region-db attica=.local/skl-attica.db \
  --region-db thessaloniki=.local/skl-thessaloniki.db \
  --region-db patras=.local/skl-patras.db \
  --region-db larissa=.local/skl-larissa.db \
  --region-db ioannina=.local/skl-ioannina.db
```

When region databases are configured, `GET /v1/status` reports their snapshots separately in `regional_snapshots`. `GET /v1/quotes`, `GET /v1/quotes/sklavenitis/<sku>`, and `GET /v1/snapshots` require `region=<hub>` for Sklavenitis. A missing or invalid region returns HTTP 400. Each response names its hub in `snapshot.region` and retains the retailer quote's original `context`. Snapshot IDs are interpreted within the selected hub database. A database with the wrong hub selection key fails validation; the API never silently substitutes another hub.

A local read-only smoke check used all five actual hub databases. `/v1/status` returned their saved quote counts: Attica 7,681, Thessaloniki 9,844, Patras 13,900, Larissa 13,126, and Ioannina 14,755. SKU `8078495` returned HTTP 404 in Attica and a Thessaloniki quote at 290 cents. Saved MARATA title search worked separately in Attica, Thessaloniki, and Patras. Synthetic route tests also verified that the same SKU can return distinct prices from two hub databases, without merging them.

The API still binds to localhost unless explicitly configured otherwise. Responses no longer grant wildcard browser cross-origin reads; an operator may supply one exact `--cors-origin`. This keeps a private local read service from making its data available to arbitrary web pages opened on the same machine. The service has no authentication and is not configured for public deployment.

## What “no suggestion” means

The prior five-hub review confirmed **3,328 / 6,111** priced baseline IDs and produced suggestions for 2,256 of the 2,783 unresolved IDs, leaving 527 without a suggestion. The per-hub queue previously withheld SKUs already claimed by a confirmed link. A bounded diagnostic found that 21 of 22 strong same-lead-word and same-pack candidates in this withheld group pointed to an already-claimed SKU. Some titles plausibly describe the same item, while others are different variants despite shared brand and pack size. For example, a cow's-milk baseline must not be linked to a goat's-milk quote merely because both say 1 litre.

The combined audit now **adds already-claimed SKUs as flagged review leads**. It retains all 5,837 prior candidate ID–SKU pairs and adds 1,823 more, giving 7,660 candidate pairs. This makes 53 more baseline IDs reviewable and leaves **474** without a suggestion. All 53 newly reviewable IDs have a candidate claimed by another baseline ID in the same hub. The confirmed count remains **3,328** and the unresolved count remains **2,783**. These figures measure review opportunities, not verified product coverage.

The 474 remaining listings are the next discovery target. In the previous 527-row diagnostic, the largest PosoKanei categories were eggs (24), mineral water (17), seafood/fish (17), shaving products (16), fresh milk (15), and insect control (15). Some may be physical-store products absent from these eMarket hubs; others may have title or pack differences. The current evidence cannot separate those causes. A representative product-level check, plus an independent retailer identifier or direct feed where possible, is needed before declaring a true catalogue gap.

This regional read path is still a local diagnostic. It does not select a consumer's delivery postcode, reconcile different regional SKUs into one product, schedule refreshes, or make the feed fit for a Kalathi Timon cutover. The existing PosoKanei-backed refresh stays in place during further shadow comparison.
