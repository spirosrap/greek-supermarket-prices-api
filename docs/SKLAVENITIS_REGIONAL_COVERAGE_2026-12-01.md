# Sklavenitis regional coverage check — 2026-12-01

This local check tested whether the anonymous eMarket catalogue varies by the public region previews on [Sklavenitis's welcome page](https://www.sklavenitis.gr/). The site offers Attica, Thessaloniki, Patras, Larissa, and Ioannina. Selecting one sends a same-origin POST and sets a session cookie; it requires neither an account nor a delivery postcode. A category page then names the selected distribution hub. These are eMarket regions, not every physical supermarket.

The earlier anonymous default catalogue identified itself as the Piraeus hub. Its full saved category pass had **7,681** priced SKUs. A new complete Thessaloniki pass traversed 26 top-level categories and saved **9,844** priced SKUs. The two snapshots share **7,081** SKUs; Piraeus has **600** not in Thessaloniki, and Thessaloniki has **2,763** not in Piraeus, for **10,444** distinct SKUs. On the shared SKUs, five listed prices and 352 availability flags differ. The snapshots were captured about an hour apart, so this check cannot attribute those differences to location rather than time or promotions.

The fruit category provided an initial concrete check: the public page showed 61 products in Piraeus and 59 in Thessaloniki. Thessaloniki listed SKU `8078495` (domestic raspberries, 125g) and SKU `1589741` (Zespri imported kiwifruit), neither of which was in the saved Piraeus snapshot. The full regional pass confirmed both.

A complete Patras pass then traversed 25 top-level categories and saved **13,900** priced SKUs. It adds **4,431** SKUs not present in the Piraeus or Thessaloniki snapshots, bringing the three-hub union to **14,875** distinct SKUs. Patras's cosmetics category alone advertised 2,625 products across 110 pages, which exposed the first collector's 100-page safety limit. A valid wine card on page 28 of the wine category also encoded `³` as an HTML numeric entity in its title and URL; the parser now decodes that entity and stores a valid percent-encoded product URL. Both errors stopped the earlier Patras attempts before publication. The successful run checked each page against the site's cumulative count and published only after all 25 categories completed.

A complete Larissa pass traversed 25 categories and saved **13,126** priced SKUs. It adds **906** SKUs beyond the first three hubs, for **15,781** distinct SKUs across four hubs.

A complete Ioannina pass traversed 25 categories and saved **14,755** priced SKUs. It adds **1,376** SKUs beyond the first four hubs. Across the anonymous default/Piraeus catalogue and all four other public region previews, there are **17,157** distinct retailer SKUs in these local captures.

## Cross-check against PosoKanei

The unchanged local PosoKanei capture has **6,111** listings with a current Sklavenitis price. The conservative identity audit was run separately on each hub, using the same Piraeus review decisions only where their SKU and source URL existed in that regional snapshot. Matching price did not assign identity. One baseline ID counts as covered when it has a one-to-one accepted link in at least one independently audited hub.

| Audit scope | Priced SKUs | Confirmed baseline IDs | Unresolved baseline IDs |
| --- | ---: | ---: | ---: |
| Piraeus default | 7,681 | 2,413 | 3,698 |
| Thessaloniki | 9,844 | 2,807 | 3,304 |
| Piraeus or Thessaloniki | 10,444 distinct | **2,904** | **3,207** |
| Patras | 13,900 | 3,100 | 3,011 |
| Any of three hubs | 14,875 distinct | **3,239** | **2,872** |
| Larissa | 13,126 | 3,100 | 3,011 |
| Any of four hubs | 15,781 distinct | **3,311** | **2,800** |
| Ioannina | 14,755 | 3,105 | 3,006 |
| Any of five hubs | 17,157 distinct | **3,321** | **2,790** |

Thessaloniki confirms **491** baseline IDs that the Piraeus audit did not. All 491 link to Thessaloniki-only SKUs; 406 are exact-title links and 85 use the existing conservative title rules. Their price agreements are a separate observation: 479 match the captured PosoKanei cent price and 12 differ.

A naive union of both SKU tables yields only 2,886 confirmed IDs because 18 previously unambiguous title matches become ambiguous in the combined table. Per-hub audits retain those valid region-specific matches. Fourteen baseline IDs independently match different Piraeus and Thessaloniki SKUs with the same title and price, mostly MARATA juices plus one egg product. This is evidence that SKU is not a universal cross-hub product identifier; it does not prove that the two SKUs are the same packaged item without an independent identifier. The eight price disagreements already documented for Piraeus were not resolved by Thessaloniki: six corresponding quotes have the same differing retailer price there and two products are absent from that hub.

Patras independently confirms **335** more baseline IDs than either previous hub. Each links to a Patras-only SKU relative to those two snapshots. Of these 335, 262 are exact-title links, and 326 have the same captured cent price; price agreement remains a separate check. Patras has 76 differing cent prices across its 3,100 accepted links, compared with eight in Piraeus and 21 in Thessaloniki. Different capture times, hub-specific prices, and promotions have not been separated.

Larissa confirms **72** additional baseline IDs, all linked to Larissa-only SKUs relative to the first three hubs. Sixty-one are exact-title links; 71 have the same captured cent price. Its own audit has 22 differing prices among 3,100 accepted links. The four-hub union still leaves **2,800** priced PosoKanei listings without a confirmed identity link.

Ioannina confirms **10** additional baseline IDs, all exact-title links to Ioannina-only SKUs relative to the first four hubs; eight have the same captured cent price. Its own audit has 25 differing prices among 3,105 accepted links. In total, the regional passes added **908** confirmed baseline identities over the original Piraeus audit. The five-hub confirmed identity count is **3,321 / 6,111 (54.3%)**; **2,790** priced listings remain unresolved. These are counts of conservative links, not a measured absence rate for the unresolved products.

## Collector and API limits

The regional collector verifies the public hub selection, derives top-level categories from that hub's menu, traverses its pagination, and records the hub on each quote and in the snapshot selection key. It uses the displayed sale price, not the analytics price. It compares each regional page's cumulative item count with the site's stated total and publishes only after the full pass succeeds. A regional snapshot has `discovered_count: null` because the default product sitemap is not used as a coverage gate for another hub. Separate SQLite databases keep one hub's prices from silently replacing another's in the current read API.

These counts improve measured coverage but do **not** establish that the government catalogue is a subset of the eMarket data. The remaining unresolved PosoKanei IDs may reflect products absent from these hubs, titles that cannot be linked safely, duplicate baseline records, or another source. The read API still lacks a region selector and cross-retailer product identity. The next coverage step is a combined, per-hub review queue for those 2,790 IDs, with explicit accept/reject evidence; matching by price alone would be unsafe. A later API design must preserve hub-specific prices and availability, and an independent identifier is needed before merging different regional SKUs into one product. [Sklavenitis's published terms](https://www.sklavenitis.gr/oroi-hrisis/) require prior written consent for collection, storage, copying, or transfer of e-shop content/data; these captures are local diagnostics and no raw retailer catalogue is committed or deployed as a public feed.
