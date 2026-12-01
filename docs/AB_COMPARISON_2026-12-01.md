# AB full-catalogue comparison — 2026-12-01

This is a one-day local experiment, not a coverage or cutover approval. Raw retailer data and the SQLite database are not in the repository.

## Direct source measurements

| Source | Measurement | Result |
| --- | --- | ---: |
| AB public Greek sitemap and storefront | Unique sitemap product IDs | 15,304 |
| AB storefront | IDs returning a valid listed price | 15,301 |
| AB storefront | Priced quotes marked available | 11,879 |
| AB storefront | IDs omitted from the product response | 3 |
| [PosoKanei AB-filtered product search](https://api.posokanei.gov.gr/products/search) | Distinct returned products across six root categories | 3,902 |
| PosoKanei AB-filtered product search | Returned products with an AB price entry | 3,631 |
| [PosoKanei stats](https://api.posokanei.gov.gr/meta/stats) | Products across all retailers | 10,084 |

AB was collected from 09:14 to 09:39 Athens time. The PosoKanei AB subset was captured around 09:15 Athens time. The PosoKanei category totals reported on their first pages summed to 3,889, while the finished capture had 3,902 distinct products: the food category grew by 13 during pagination. These are point-in-time observations, not stable catalogue-size guarantees.

The AB storefront yielded about **4.2 times as many priced quotes** as PosoKanei returned AB price entries, or **3.3 times as many when restricting AB to available quotes**. The sets have different inclusion rules. AB's sitemap includes storefront products that PosoKanei may not list, and a PosoKanei product can represent a normalized item sold by several retailers. The count gap does not by itself establish which source is more complete for consumer comparisons.

## Price spot check

The PosoKanei search response did not expose a shared AB SKU or GTIN. As a diagnostic only, we paired unique names where the full AB storefront name occurred inside a unique PosoKanei product name, commonly after a brand prefix. Of **675 tentative pairs**, **628 had the same listed price** and **47 differed**. These pairs are not verified product identity matches. Location, pack interpretation, promotions, and collection time can explain some differences. Of the 3,631 PosoKanei AB price entries, 3,455 had `last_updated` on November 30, 174 on December 1, and 2 on November 29; AB prices were requested on December 1.

## Next validation gates

1. Obtain a shared stable identifier or manually verify a representative product sample, including pack quantity and unit-price semantics. Do not join catalogues by name in consumer-facing code.
2. Resolve [AB's site-content reuse terms](https://www.ab.gr/el/termsConditions) or obtain a direct feed agreement before publishing the full dataset through a public API.
3. Measure daily availability, price differences, and coverage over repeated runs, including location and promotion context. Keep Kalathi Timon's current source during the shadow comparison.
