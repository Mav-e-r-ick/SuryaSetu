# Competitor analysis (V2)

Extends `docs/platform/COMPETITOR_ANALYSIS.md` (AutoGrid/Uplight, Bidgely, Opower, AMISPs, DT monitoring, utility
BESS, network augmentation). V2 adds the large grid-software vendors. No partnership with any company exists or is
implied. Facts were checked on 17 Dec 2026 with web search; links are in the sources list.

| Vendor / product | What the public material says | Where it sits | Overlap with SuryaSetu |
|---|---|---|---|
| Siemens Gridscale X | Cloud platform that unifies grid planning, operations, asset management and metering; open to third-party and utility-built applications (Alliander first to integrate its own apps, May 2026) | utility control room / enterprise | Medium: grid-side DER visibility and planning. Possible host for a SuryaSetu app rather than only a rival |
| Schneider Electric EcoStruxure ADMS + DERMS | ADMS and DERMS used by Indian utilities to manage solar, batteries and EVs; partnerships with South Bihar DISCOM and Tata Power Western Odisha for distribution digitalisation; cloud DERMS shown at DistribuElec 2024; BESS with EMS + DERMS launched India 2026 | utility control room; also home devices (Wiser) | Medium–high at the utility layer; SuryaSetu's API is shaped to feed ADMS/DERMS |
| Hitachi Energy Network Manager DERMS (ABB's former power-grids business) | DERMS as a module of Network Manager ADMS sharing the as-operated network model; asset-agnostic | utility control room | Medium |
| GE Vernova GridOS DERMS | Named a Leader in IDC MarketScape Grid DERMS 2026 (vendor-published); GridOS events with CEA and Grid-India in India | utility control room | Medium |
| ABB (current group) | Building automation, EV chargers, industrial drives; grid software now sits with Hitachi Energy | device and building layer | Low: devices SuryaSetu would integrate, not replace |

## How SuryaSetu differs, honestly

1. **Customer side first.** Grid DERMS products enforce dispatch under network constraints from the control room;
   SuryaSetu plans each customer's day under their tariff, comfort and process limits and asks permission. The two
   are complementary: SuryaSetu can be a source of consented, verified flexibility for a DERMS.
2. **Small-utility economics.** The demonstrator runs on one host with SQLite; an ADMS/DERMS programme is a large
   capital project. Unproven: whether DISCOMs buy a light tool or wait for their ADMS vendor.
3. **Explicit honesty rules** (no spread pricing, no CO₂ from shifting alone, losses reported). These are product
   behaviour, tested; competitors' equivalents were not assessed.

## Threats
- ADMS/DERMS vendors add customer-side apps; AMISPs add analytics on data they control; DISCOMs build in-house
  (TPDDL precedent in V1 doc).

## Not claimed
"First" or "only"; any vendor certification or integration.

Sources: Siemens Gridscale X product page and press release (5 May 2026); T&D India (May 2026); Energetica India
interview with Schneider Electric India (2026); ThePrint / pv-magazine India on Schneider–SBPDCL and the India 2026
BESS launch; Lokmat Times on Schneider–TPWODL (Mar 2026); Hitachi Energy Network Manager DERMS page; GE Vernova IDC
MarketScape page; Power Line on GridOS Engage (Feb 2026).
