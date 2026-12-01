# AB focused product-identity review — 2026-12-01

This review uses the same local AB full snapshot and PosoKanei capture as the [parent-brand follow-up](AB_PARENT_BRAND_REVIEW_2026-12-01.md). It makes no new bulk collection and does not add government data to the API. The reviewed ID/SKU decisions, comparison capture, database, and full candidate queue remain outside Git.

The manufacturer-aware queue contained 227 candidate pairs with one suggestion for the baseline ID, one queue claim for the AB SKU, equal normalized brand, explicit pack, numeric tokens, and saved cent price. Those mechanical checks formed a **review set**, not automatic identity proof. We inspected 15 of its highest-ranked pairs individually for brand, product wording, variant, pack, source URL, and competing claims. Three representative AB pages were also checked directly: [FITNESS Protein cocoa cereal](https://www.ab.gr/el/eshop/Proino-snacking-and-rofimata/Dimitriaka/Dimitriaka-gia-Enilikes/Dimitriaka-Protein-Kakao-Choris-Prosthiki-Zacharis-310g/p/7717162), [ΚΑΡΑΜΟΛΕΓΚΟΣ Παξαμάς oil rusk](https://www.ab.gr/el/eshop/Artos-Zacharoplasteio/Paximadia/Kritharenia-Paximadia/Paxamas-Ladioy-typoy-Kythiron-500g/p/7649120), and [ELLO ERMOL sugar-free cream](https://www.ab.gr/el/eshop/Vasika-typopoiimena-trofima/Eidi-zacharoplastikis/Koyvertoyra-and-Garnirismata/Santigi-Fytiki-Krema-Ermol-Creamy-Choris-Zachari-250g/p/7492115). The other 12 decisions use the saved source manufacturer, title, URL, and price; their product pages were not individually opened. The local CSV records a product-specific reason for each acceptance.

The 15 accepted pairs differ by a connector, word order, a generic descriptor, a unit spelling, or a clear Greek spelling variant. None relies on price alone. We left the other 212 mechanically filtered pairs unreviewed, along with all lower-ranked or competing suggestions.

| Audit against 3,631 priced PosoKanei AB listings | Count |
| --- | ---: |
| Confirmed automatically by current code | 1,019 |
| Additional individually reviewed links | 15 |
| **Confirmed with local reviewed links** | **1,034** |
| Same saved cent price among confirmed | 1,010 |
| Different saved cent price among confirmed | 24 |
| **Unresolved priced listings** | **2,597** |
| Baseline listings without an AB price | 271 |

The combined local crosswalk has 503 reviewed decisions: the earlier 488 manufacturer/title links plus these 15. The audit validated all source URLs and unique IDs/SKUs against the latest full AB snapshot. The 1,019 automatic links and all prior reviewed pairs retained their same ID/SKU mappings. This is a conservative identity count, not a measured absence rate for the remaining listings.

Reproduce the local audit with the separately saved files:

```bash
pricefeed audit-posokanei .local/posokanei-ab.json \
  --retailer ab --baseline-retailer ab_vasilopoulos \
  --db .local/ab-manufacturer-full.db \
  --links .local/ab-reviewed-links.csv \
  --report .local/ab-focused-audit.json
```

The next review should prioritize the remaining unique brand/pack candidates and explicitly reject wrong-brand, flavor, or pack alternatives. Later-day freshness and location/promotion checks remain separate gates before consumer use.

A [subsequent focused review](AB_REVIEW_CONTINUATION_2026-12-01.md) accepted 96 more pairs against the same saved captures. The figures above describe this earlier review stage.
