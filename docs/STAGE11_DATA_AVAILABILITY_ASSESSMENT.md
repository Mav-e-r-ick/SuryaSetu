# Stage 11: data availability assessment (Stage 11B scope)

- **Registers:** `data/catalogue/DATA_SOURCE_REGISTER.csv` (35 rows: S11-R01..R32 plus existing CEEW, NASA POWER and IEX) and `data/catalogue/ASSUMPTIONS_REGISTER.csv` (30 rows).
- **Detailed notes:** `docs/STAGE11B_RELIABILITY_RESEARCH_NOTES.md`.
- **Retrieved:** 3 December 2026.
- Values marked "summary-level" in the notes were read from search or abstract summaries of long PDFs, and should be re-verified against the primary document before they are cited externally.

## 1. What real evidence exists for the reliability model

| Need | Best evidence found | Classification | Use in 11B |
|---|---|---|---|
| Momentary/sustained threshold | 5 min (MERC SoP 2014 S11-R02; IEEE 1366 S11-R12); 3 min in Haryana (S11-R09) | REAL – OFFICIAL / INDUSTRY | Used (5 min) |
| Indian SAIDI/SAIFI | Tata Power Mumbai FY26 H1 SAIDI 1.95 / SAIFI 0.178 (S11-R06); MSEDCL Q4 FY24 SAIDI 91.46 / SAIFI 0.93 (S11-R07, units unstated); CEA 2018-19 urban 6.9–20.6 min/consumer/month (S11-R08) | REAL – MEASURED / OFFICIAL | **Context only.** Not transferred to the reference city |
| National reliability rules | Consumer Rights Rules 2020: no numeric SAIDI/SAIFI targets; SERCs set them (S11-R01) | REAL – OFFICIAL | Context |
| DT failure rate | 1.9–27.1 % per year by DISCOM (2020-21), CEA assumes about 10 % (S11-R13) | REAL – OFFICIAL | Not used (no probability model in 11B); candidate for a labelled synthetic frequency model later |
| DT / line restoration limits | MH 18/24/48 h, UP 6/8/48 h, Delhi 6 h, Uttarakhand 24 h (S11-R02..R05) | REAL – OFFICIAL (limits, not measured durations) | R1 8 h, R3 3 h scenario durations |
| Hospital backup | IS/ISO 8528-12: changeover ≤ 15 s; 8–24 h fuel; service tank ≥ 2 h (S11-R22); NCDC health-facility guidance (S11-R24) | REAL – INDUSTRY / OFFICIAL | Start delay; tank sizing range |
| Generator fuel curve | HOMER method and worked example (S11-R25, R26) | REAL – INDUSTRY (example) | Used, labelled as an example |
| Diesel price, CO₂ | Delhi ₹95.20/L (S11-R28; conflicting bulk price, S11-R29); IPCC 74.1 tCO₂/TJ, 43.0 TJ/Gg (S11-R27) | LITERATURE / REAL – INDUSTRY | Recorded per event (no valuation) |
| Grid CO₂ factor | CEA Baseline v20.0 (FY 2023-24): weighted average 0.727, OM 0.962, BM 0.552, CM 0.757 tCO₂/MWh (S11-R30); **v22.0 not retrieved** | REAL – OFFICIAL | Not used in 11B. For 11D: weighted average for attributional accounting; OM/CM for marginal claims; never 0.92 from the deck |
| VoLL / outage cost | Households only: Delhi USD 1.50/kWh (S11-R15); WTP ₹30–246 per 2–12 h outage (S11-R18); rural ₹4.8–8.3/kWh (S11-R19); industry 5–10 % revenue loss (S11-R16, not per kWh) | LITERATURE ESTIMATE | **Not used in 11B.** Sector-specific values are missing |

## 2. Missing evidence (11B scope)

- **Real feeder topology, switching points and tie locations** for any Indian city. These are not public, so the network stays synthetic and ASSUMED.
- **Measured repair and restoration-time distributions**, and failure rates for urban feeders and laterals.
- **VoLL for commercial, industrial (per kWh), hospital and municipal customers in India**; no CEA or CERC official VoLL.
- **Hospital-specific clauses** of NBC 2016, CPWD, NABH, IS 732 and IEC 60364-7-710 (not read).
- **CEA CO₂ Baseline v21/v22 values.**
- **A national SAIDI/SAIFI series after 2018-19.**

Wherever evidence is missing, the model uses labelled ASSUMED values (assumptions register) or does not compute the quantity. EENS and VoLL valuation are not computed.

## 3. Temporal and geographic compatibility

| Input | Reference period | Geography |
|---|---|---|
| Residential meters (CEEW) | 2020 | UP / Bihar cities |
| Weather (NASA POWER) | 2020-06-20 | Meter locations |
| Restoration limits | Regulations 2014–2025 | MH, UP, DL, UK |
| Reliability statistics | 2018-19 and 2024-25 | Specific DISCOMs |
| Diesel price | 3 Dec 2026 | Delhi |
| CO₂ (CEA v20) | FY 2023-24 | National |

These sources are **not contemporaneous** and are not presented as such. Each keeps its own reference period in the register.

## 4. Reference-city selection

**Preliminary, not locked; approval required.** This was not researched in depth in 11B.

| Candidate | Residential data link | Published reliability data | Restoration rules | Notes |
|---|---|---|---|---|
| UP city (e.g. Lucknow / Bareilly) | **Strong**: CEEW meters are UP/Bihar homes | Limited (DISCOM filings not found in 11B) | UP SoP 6/8/48 h (S11-R04) | Best fit to the residential foundation |
| Mumbai (Tata / Adani / BEST) | Weak | **Strong**: monthly SAIDI/SAIFI (S11-R06, R08) | MERC SoP (S11-R02) | Best reliability evidence; climate and load mix differ from the meters |
| Pune / MSEDCL area | Weak | Quarterly SAIDI/SAIFI (S11-R07) | MERC SoP | Industrial diversity likely good (not assessed) |
| Delhi (BRPL / BYPL / TPDDL) | Weak | Some (S11-R09) | DERC 6 h (S11-R03) | Household VoLL study exists (S11-R15) |
| Ahmedabad (Torrent) | Weak | CEA 2018-19 (S11-R08) | Not assessed | |

Not yet assessed for any candidate: industrial diversity (ASI), commercial buildings (BEE), EV (VAHAN), municipal water, tariffs, solar potential.

**Recommendation for review:** keep the synthetic network. Choose the reference city in 11C/11D between a UP city (data coherence with the meters) and Mumbai (reliability evidence), after a dedicated data search.
