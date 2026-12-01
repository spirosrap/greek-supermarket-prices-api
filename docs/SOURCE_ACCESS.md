# Second retailer source review

Checked 2026-12-01. This is a source-selection record, not a legal determination or an access grant.

| Candidate | Published source condition | Decision for this pilot |
| --- | --- | --- |
| AB Vasilopoulos | Its [general terms](https://www.ab.gr/el/termsConditions) restrict copying and reuse of site content beyond stated site uses. The [e-shop terms](https://www.ab.gr/termsConditions-shop) incorporate the general terms and note that product availability and prices can vary by location and time. | Treat full collection as a local coverage experiment. Review reuse rights or seek a feed agreement before publishing a full public price feed. |
| Sklavenitis eMarket | [Site terms](https://www.sklavenitis.gr/oroi-hrisis/) say collection, storage, copying, and transfer of e-shop content or data require prior written consent. | The local category collector and coverage audit are technical experiments. Seek written reuse terms or a direct feed before public data publication. |
| Masoutis e-shop | [E-shop terms](https://scanandshopapp.masoutis.gr/Info/Home/eshopterms) describe personal use and require prior written permission for reproduction or publication of site content. | Seek a direct feed and written reuse terms before building an adapter. |

No retailer catalogue from this pilot is deployed as a public replacement feed. Publicly visible prices alone do not establish permission to collect a complete catalogue and republish it through this API. A feed agreement should specify permitted storage and public API reuse, update frequency, request limits, coverage, and whether product names may be published.

[The PosoKanei source-access review](POSOKANEI_SOURCE_ACCESS_2026-12-01.md) documents the published distinction between direct retailer supply and e-shop collection. Its launch FAQ names AB as a direct supplier, but no current AB feed specification or third-party reuse licence was found.

For a useful independent source, request CSV or JSON with stable retailer SKU and optional GTIN/EAN, product name, listed price and currency, price unit, pack quantity, availability, promotion type and validity, store or delivery-area context, observation time, and source URL. The current CSV importer supports only a subset, so the schema and importer need to be extended before production use of such a feed.
