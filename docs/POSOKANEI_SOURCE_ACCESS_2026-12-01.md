# How PosoKanei gets retailer prices — 2026-12-01

This records published statements and our observations as of 2026-12-01. It is not a legal opinion, a description of a private integration, or a grant of data-reuse rights.

## Published source model

- The [Ministry of Development's launch announcement](https://www.mindev.gov.gr/takis-theodorikakos-enisxyoume-ti-diafaneia-kai-ton-igyi-antagonismo-pros-ofelos-ton-noikokyrion/) says PosoKanei combines direct data provision by supermarket chains with automated collection from their online stores. It names Keyvoto as the developer.
- The [launch FAQ published by the Athens Professional Chamber](https://www.eea.gr/arthra-eea/se-leitoyrgia-i-platforma-posokanei-gia-sygkrisi-timon-se-soyper-market-kai-stis-eyropaikes-agores/) specifically lists AB Vasilopoulos, Galaxias, SYNKA, Masoutis, Market In, and Lidl as direct-data suppliers. It lists Sklavenitis, Chalkiadakis, My Market, and Kritikos under automated collection from their e-shops using product SKUs. The FAQ says prices are updated daily. The chamber credits APE-MPE as the FAQ's source; this is a published description, not an integration specification.
- In the live [PosoKanei site's About → Information page](https://posokanei.gov.gr/), the platform says prices and measurement units are updated daily from supermarket systems. It says retailer price data is gathered under specific terms of use, that the platform does not own it, and that it presents it for consumer price transparency. It also says its catalogue is selected rather than a complete supermarket catalogue, and excludes fresh produce at present.

None of these sources publishes the current feed format, transport, credentials, contracts, or the terms granted to PosoKanei for AB's direct supply. A historical e-Katanalotis submission mechanism should not be assumed to be PosoKanei's current integration.

## What we could access

On 2026-12-01, the consumer-facing `api.posokanei.gov.gr` read endpoints returned search and statistics data without credentials in our local comparison, although some request methods or clients received HTTP 403. The [AB comparison](AB_COMPARISON_2026-12-01.md) records the returned counts and capture times. These endpoints expose the selected products displayed by PosoKanei; they do not expose AB's upstream feed or a full AB catalogue. We found no published bulk feed, documented third-party API, or explicit licence to cache and republish PosoKanei's retailer data. This is a finding from the sources checked, not proof that no such arrangement exists.

## Access and reuse decision

Public readability is not, by itself, permission to copy a catalogue into this project's public API. PosoKanei's statement about specific retailer terms makes an access agreement or explicit reuse licence the relevant next step. It does not establish that merely viewing or querying its public app is forbidden, nor does it settle the legal status of individual price facts. The [EU open-data directive](https://eur-lex.europa.eu/eli/dir/2019/1024/oj/eng) does not automatically make material subject to third-party intellectual-property rights reusable merely because a public body presents it.

For an independent source, ask **AB Vasilopoulos** for a direct feed agreement covering catalogue fields, location and promotion context, update frequency, storage, and public API redistribution. Separately ask the **Ministry/PosoKanei or Keyvoto** whether a documented third-party API or bulk export exists, what licence covers it, and whether caching and republication are allowed. Continue using the public PosoKanei response only for bounded comparison research while those questions are unresolved; its stability and republication rights have not been established for this replacement API.
