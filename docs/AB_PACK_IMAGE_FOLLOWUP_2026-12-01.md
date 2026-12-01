# AB pack claim and image follow-up — 2026-12-01

This continues the [price/pack fallback review](AB_FALLBACK_REVIEW_2026-12-01.md) on the same saved AB and PosoKanei captures. It makes no new bulk collection. The pack signature used for review suggestions now ignores a measured amount immediately followed by `protein` or `πρωτεΐνη`. In `PHILADELPHIA Cottage 22gr Πρωτεΐνη 2.5% Λιπαρά 200gr`, the 22g describes protein per package; the 200g is the explicit package size. The earlier parser interpreted both as packages and hid the candidate. A focused test keeps ordinary pack parsing intact.

The saved AB snapshot contains separate 200g [Cottage Protein](https://www.ab.gr/el/eshop/Tyria-Fytika-Anapliromata-and-Allantika/Tyria/Kremodi-aloifomena-tyria/Tyri-Cottage-Protein-200g/p/7450291) and [regular Cottage](https://www.ab.gr/el/eshop/Tyria-Fytika-Anapliromata-and-Allantika/Tyria/Kremodi-aloifomena-tyria/Tyri-Cottage-200gr/p/7077065) SKUs at the same saved cent price. AB's product page describes 2.5% fat for the Protein variant. We linked the two distinct PosoKanei listings to their corresponding AB SKUs after checking the product names and pages, not by price. The PosoKanei Protein image and AB's first product image visually show the same package; their resolutions and framing differ, so a simple pixel comparison is not yet a validated matching method. Images were used only for this bounded diagnostic and are not committed.

We reviewed 24 further pairs from the local saved-source price/pack and manufacturer candidate pools, checking line, flavor, variant, and pack individually. For example, the higher-scored `PERFECT FIT Junior` suggestion was wrong for a sterilized-cat listing; the lower-ranked sterilized-chicken SKU carried the matching variant. The local crosswalk records a product-specific reason and source URL for every accepted pair. The 24 non-Philadelphia decisions use saved AB manufacturer, title, source URL, and price; their product pages were not individually opened.

| Audit against 3,631 priced PosoKanei AB listings | Count |
| --- | ---: |
| Confirmed automatically by current code, before local reviews | 1,019 |
| Additional individually reviewed links | 254 |
| **Confirmed with local reviewed links** | **1,273** |
| Same saved cent price among confirmed | 1,249 |
| Different saved cent price among confirmed | 24 |
| **Unresolved priced listings** | **2,358** |
| Baseline listings without an AB price | 271 |

The local crosswalk now has 742 accepted decisions and one rejection. All 1,247 previously confirmed ID/SKU pairs retained their exact mapping; the accepted SKUs remain unique. The refreshed queue suggests at least one AB SKU for 1,999 of the unresolved IDs and none for 359. These counts do not prove that the 359 products are absent from AB, nor that all suggested pairs are genuine. The baseline identity gate remains **failed**.

To reproduce the local audit with the separately saved captures:

```bash
pricefeed audit-posokanei .local/posokanei-ab.json \
  --retailer ab --baseline-retailer ab_vasilopoulos \
  --db .local/ab-manufacturer-full.db \
  --links .local/ab-reviewed-links.csv \
  --report .local/ab-reviewed-audit.json \
  --review-queue .local/ab-reviewed-queue.csv --require-complete
```

The next identity work needs review of the still-unconfirmed candidates and separate investigation of the no-suggestion group. A promising image or title similarity must be calibrated against hard negative variants before it can support automated matching. A shared manufacturer or retailer identifier would be stronger evidence. The separate freshness, location, promotion, price-difference, and source-reuse requirements remain open.
