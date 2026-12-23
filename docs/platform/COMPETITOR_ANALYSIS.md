# Competitor and alternative analysis

Sources are as recorded in the project's due-diligence research (Nov 2026). Claims marked [REPORTED] come from press or
company sources and were not independently verified. No partnership with any company below exists or is implied.

| Company / alternative | What it does (evidenced) | Overlap with SuryaSetu | Source |
|---|---|---|---|
| AutoGrid Flex (Uplight) at Tata Power | Behavioural DR by SMS/email with incentives; TPDDL FY24: 101k enrolled, 16 events, ~35 MW per event | High (DR orchestration, M&V) | Tata Power press release Feb 2023; TPDDL DSM deck (SEforALL, 2024) |
| TPDDL in-house DR and M&V; Tata Power Mumbai UPI-reward DR | Utility-run DR on its own AMI, instant UPI rewards | High: shows capable DISCOMs build in-house | Free Press Journal, Dec 2025 [REPORTED]; Tata Power-DDL data-analytics page |
| Bidgely UtilityAI | AMI analytics: theft and tamper detection, appliance insights, feeder forecasting, peak alerts | High for analytics; DT overload and DR not mentioned | BusinessWire, Feb 2025; T&D India, Nov 2025 |
| Oracle Opower | Home energy reports, behavioural DR; ~0.32 % saving at BRPL | Low–medium | BRPL DSM deck |
| Schneider EcoStruxure ADMS with embedded DERMS | Grid operations with DERMS | Medium; also a possible channel (`suryasetu/api.py` is shaped for ADMS/DERMS) | Schneider blog, Jul 2026 |
| DT monitoring units (Genus and others) | DT voltage, current and oil temperature; overload alerts | Medium (visibility; they do not move load) | Genus, Mar 2025 |
| AMISPs (IntelliSmart, Genus and others) | Smart metering under TOTEX (₹60–79 per meter-month per Prayas), HES/MDM. Data IP may vest in the AMISP (APDCL contract). | High: gatekeeper of data and channel | Prayas, Aug 2025; APDCL AMISP contract 2021 |
| RDSS DT smart meters | Direct DT measurement: 18.5 lakh installed of 52.5 lakh sanctioned (Jun 2026) | High: replaces "virtual DT metering" where installed | Ministry of Power progress report |
| Home automation (Schneider Wiser, Tata Power EZ Home, OEM AC apps) | Smart switches, IR AC control, geyser scheduling | Device layer: integrate, do not build | se.com/in |
| DR-ready room ACs (BIS standard in development) | AC-native DR, market-ready ~2028 (CLASP) | Future substitute for the AC module | CLASP, Jun 2025 |
| Utility BESS | Tata Power Mumbai 60 of 200 MWh live | High substitute for the solar-to-evening shift | Tata Power, Nov 2026 |
| Network augmentation (RDSS) | New or upgraded DTs; ₹1.4–6.2 lakh per DT (MSEDCL rates) | High substitute for DT relief | Power Line, Feb 2026; MSEDCL material rates |
| Do nothing | Load-shedding, reactive DT replacement | Default | — |

## Where SuryaSetu differs (claims we can support with this build)

1. **One optimiser for homes, buildings and plants**, with settlement modelled exactly inside the MILP. This is
   demonstrated, not market-tested.
2. **Safety chain as product logic.** Eight gates, refusal of critical loads, fail-safe release, emergency stop, a full
   audit. These are tested.
3. **Honest accounting.** Estimates are kept apart from verified results; there is no spread pricing of shifted kWh;
   capacity value is NOT_COMPUTED without a plan; comfort is shown beside cost. These are tested.

## Claims we do not make

- "First" or "only": the prior-art search was incomplete. AMISP roadmaps, Kalkitech, Secure, Itron and Landis+Gyr were
  not verified.
- Any deployment, partnership, certification or measured field result.
