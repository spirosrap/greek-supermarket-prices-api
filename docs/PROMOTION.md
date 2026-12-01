# Promotion plan

The new source runs beside Kalathi Timon. It must not replace the existing PosoKanei refresh merely because a pilot endpoint answers HTTP 200.

The replacement catalogue is built from retailer observations and its own source product IDs. PosoKanei's selected catalogue is a useful shadow comparison, not the authority for what products this API may contain or a requirement for ongoing operation. Its ID bridge is optional and should be removed from the consumer path after migration to independent IDs. An optional reviewed-group API can join independently sourced quotes, but the 14 committed groups and 24 further local page-field decisions do not satisfy the representative matching gate: no shared GTIN or independent package/formulation check has established their cross-retailer identity precision.

## Next source work

1. Confirm AB access and reuse conditions for a complete price feed. Prefer a direct retailer feed if available. Map location, availability, promotions, package quantity, and unit price explicitly.
2. Add at least one independently sourced second retailer. [The source review](SOURCE_ACCESS.md) records two candidates whose published terms call for written permission before reuse. Prefer a direct feed with explicit terms. Each adapter needs its own provenance, request budget, quality gates, and failure record. Stop on access denials or rate limits.
3. Add GTIN/EAN matching where a retailer supplies it. Keep retailer SKU and unmatched products; never merge products solely by similar names.
4. Schedule daily collection, record validation failures, and measure the 24-hour freshness target per source. Published snapshots and historical reads are implemented; successful manual runs alone do not satisfy this gate.
5. Run a shadow comparison against the current Kalathi Timon experience without changing its source. Investigate large price and coverage differences, while measuring independent source discovery, retention, search usefulness, and cross-retailer matches separately from PosoKanei overlap.

## Gates before consumer use

- Two or more independently collected retailers with documented source access and provenance.
- At least 14 consecutive days of scheduled runs, with 99% or better successful validated runs per source.
- At least 95% of each source's established product baseline retained on every successful run; failed runs keep the previous snapshot.
- Freshness under 24 hours for each retailer's published current prices, with a visible stale state when missed.
- Product matches verified by stable identifiers or manual checks for a representative sample. No name-only automatic joins.
- Location, pack size, unit price, availability, and promotions represented separately where the source provides them.
- API load, source request budget, error telemetry, backups, and recovery tested on the intended host.
- A reviewed shadow comparison and an explicit cutover decision for Kalathi Timon. The decision is based on consumer functionality, independently measured source coverage, matching quality, and operations; exact PosoKanei catalogue parity is not a gate. Existing refresh stays enabled during shadow operation.

These are acceptance criteria, not claims about the current pilot. The default AB collection remains a 24-product sample; the full-catalogue mode has been used for a one-off local comparison. There is no production deployment or scheduled collection.
