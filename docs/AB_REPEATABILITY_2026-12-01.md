# AB full-collection repeatability — 2026-12-01

Two local full-sitemap collections ran on the same day. The SQLite database and raw retailer catalogue remain outside the repository. This measures short-term repeatability of the anonymous storefront result, not daily freshness, in-store coverage, or permission to publish a full price feed.

| Measure | First snapshot | Second snapshot |
| --- | ---: | ---: |
| Snapshot ID in local database | 1 | 2 |
| Sitemap IDs discovered and requested | 15,304 | 15,304 |
| Priced quotes | 15,301 | 15,301 |
| Quotes marked available | 11,879 | 11,879 |
| IDs without a listed price | 3 | 3 |

The first collection began at **09:14 Athens time** and published at **09:39**. The second priced-product requests ran from **09:56 to 10:17 Athens time** and published at **10:17**. In the first stored snapshot all quote timestamps equal the collection start; the second has per-batch timestamps. Both used the same `ab:sitemap-all` selection scope and anonymous default storefront context.

The new read-only `compare-snapshots` command found **15,301 retained SKUs (100%)**, with no added or removed priced SKUs. All 15,301 had comparable price units and context: **0 listed-price increases, 0 decreases, 0 price-unit changes, and 0 availability changes**. The same three sitemap IDs lacked a listed price in both runs. These are observations over roughly one hour; they do not prove that the source updates daily or that the anonymous result is applicable to every store or postcode.

Reproduce the aggregate comparison against the local database with:

```bash
pricefeed compare-snapshots --retailer ab --db /path/to/ab-full.db --older-id 1 --newer-id 2
```

Next measure collections on different days, investigate postcode and promotion context, and validate product identity against a representative manual sample before using these prices for consumer comparisons. The [first PosoKanei comparison](AB_COMPARISON_2026-12-01.md) remains a separate, tentative name-matching diagnostic.
