# Stage 11 source discovery: research notes

Retrieval date: 2026-12-03. Source IDs refer to `DATA_SOURCE_REGISTER.csv` (S11-R01 to S11-R32).

Every value below was read from the cited page with WebFetch. In some cases a summarising model extracted the value from a long PDF, so check the key values against the PDF before the final citation.

Suitability tags:
- **[P]** can be used as a synthetic scenario parameter labelled "from-literature".
- **[C]** context only.
- **[U]** unsuitable.

---

## 1. Distribution reliability benchmarks (SAIDI/SAIFI) and definitions

### Framework
- **Electricity (Rights of Consumers) Rules 2020** (GSR 818(E), 31 Dec 2020) [R01]
  - Rule 10 requires 24x7 supply.
  - SERCs must specify SAIDI/SAIFI and "the minimum outage time (in minutes)" to be counted. The Rules set no numeric targets or threshold.
  - Rules 12–13 cover standards of performance (SoP) and automatic compensation, with details left to the SERCs. **[C]**

### Interruption threshold
- **Maharashtra, MERC SoP 2014** [R02]: momentary interruptions of ≤5 min are excluded, and interruptions >5 min count as sustained. **[P]**
- **Delhi:** outages <5 min and planned outages are excluded [R09].
- **Haryana:** outages <3 min are excluded, and planned outages are included [R09].
- **CEA 2018-19 report** [R08]: the format allows a 3, 5 or 10 min threshold, varying by utility.
- **IEEE 1366** (as summarised by LBL in 2018) [R12]: sustained means >5 min and momentary means <5 min.
- **IEEE 1366-2003** [R11]: a Major Event Day (MED) threshold is T_MED = exp(α + 2.5β), computed from about 5 years of daily SAIDI. **[P]** for the method.
- **Recommendation:** use 5 min as the synthetic sustained-interruption threshold. It is consistent across MERC, Delhi and IEEE.

### Published values (all measured; units often unstated)
- **Tata Power Mumbai, YTD Apr–Sep 2025** [R06]
  - SAIDI 1.95, SAIFI 0.178, CAIDI 10.99.
  - Sep-25: SAIDI 0.26, SAIFI 0.02.
  - Units are not stated. Momentary interruptions are defined as <5 min.
  - **[C]**: an extreme best-case benchmark.
- **MSEDCL, Jan–Mar 2024** [R07]
  - Monthly SAIDI 78–108 and SAIFI 0.80–1.12.
  - Quarter: SAIDI 91.46, SAIFI 0.93.
  - Units are not stated. **[C]**
- **CEA Reliability Indices 2018-19** [R08], 11 DISCOMs in 6 states, SAIDI in min/consumer/month for Apr-18:
  - Adani Mumbai: 12.57
  - BEST: 8.38
  - Torrent Ahmedabad: 6.874
  - CESC Kolkata: 20.56
  - Data quality is poor (e.g. a PSPCL row shows SAIFI 4350). **[C]**
- **MoP Lok Sabha reply, 5 Feb 2026** [R10]: average supply in 2025 was 23.4 h/day urban and 22.6 h/day rural. **[C]**. This is a weak sanity bound, and the method is not described.
- **International (USA, EIA 2015)** [R12]
  - SAIDI 136–159 min/yr and SAIFI 1.2–2.1 excluding MEDs (investor-owned and cooperative utilities).
  - **[C]** only.
- **Quality:** Indian reporting is voluntary and heterogeneous. Of 72 DISCOMs, 36 publish outage data and 17 of those use SAIFI/SAIDI [R09].

### NOT FOUND
- Any SERC numeric SAIDI/SAIFI target. The MERC 2014, DERC 2017 and UERC draft regulations all leave targets unset or to ARR filings.
- A national, CEA- or PFC-compiled annual SAIDI/SAIFI dataset after 2018-19.
- Urban/rural-split annual SAIDI for a typical (non-metro-private) city DISCOM with stated units.
- MERC SoP Regulations 2021 (not read).
- PFC reliability-related indicators (not searched successfully).

---

## 2. Distribution transformer (DT) failure and restoration limits

### Failure rates
- **CEA Guidelines for O&M of DTs** [R13], 2020-21 data:
  - DISCOM-wide annual failure rates range from 1.90% (KSEBL) to 27.14% (KPDCL).
  - UP DISCOMs: 13–19%.
  - Rajasthan: about 10%.
  - Haryana UHBVNL: 8.96%.
  - National assumption: about 10%, which corresponds to about 1.3 million failures per year.
  - Well-maintained utilities reach <2%; developed countries <1%.
  - About 80% of failed DTs are repaired.
- **[P]**: annual DT failure probability with a central value of 10% and a range of 2–27%. Label it as DISCOM-wide (urban and rural combined).
- Mercom (Nov 2025) [R14] repeats the 1.3 million failures per year and states moisture causes 90% of failures. **[C]**

### SoP restoration time limits (from receipt of complaint)

| Regulator | DT failure | OH line breakdown | UG cable fault | Source |
|---|---|---|---|---|
| MERC 2014 (Class-I city / urban / rural) | 18 / 24 / 48 h | 4 / 6 / 24 h | 8 / 18 / 48 h | R02 |
| UPERC 2019 (Class-I / urban / rural) | 6 / 8 / 48 h | 2 / 3 / 24 h | 12 / 12 / 48 h | R04 |
| DERC 2017 (Delhi) | DT replacement 6 h. Supply failure 2–6 h, depending on AT&C band and number of consumers | – | – | R03 |
| UERC 2022 draft | ≤24 h urban/rural, 48 h hilly (M), 72 h hilly (NM) | – | – | R05 |

- Overall standard: at least 95% of cases within the time limits (DERC [R03] and UERC [R05]).
- Compensation:
  - DERC 2017: Rs 10/kW/h, capped at Rs 200/h [R03].
  - DERC 2018 amendment: Rs 50/h for the first 2 h, then Rs 100/h [R21, secondary].
  - UP: Rs 150/day for DT failure (rural) [R04].
  - MERC: Rs 50/h for fuse-off [R02].
- **[P]**: use the SoP deadlines as upper bounds or deadline parameters for restoration times. They are regulatory limits, not observed durations.

### NOT FOUND
- Measured DT repair or replacement duration distributions.
- Urban-only DT failure rates.
- Feeder-level breakdown rates (per 100 km per year) for India.
- Compliance rates against the SoP deadlines.

---

## 3. Value of lost load (VoLL) and outage cost

| ID | Study | Sector | Method | Value |
|---|---|---|---|---|
| R15 | Khanna & Rowe 2024, *Resource and Energy Economics* 77, Delhi | Domestic | Revealed preference from backup investment, quasi-random reliability variation, about 1 million customers | **USD 1.50/kWh** of lost consumption (>25x the tariff). **[P]** for domestic |
| R18 | Bigerna et al. 2022, MPRA, India, n=1,043 | Domestic | Contingent valuation | WTP about **INR 30.2 per 2-h outage** to **INR 245.6 per 12-h outage**. **[P]** for a duration-dependent cost curve |
| R19 | Harish 2014, CMU thesis | Rural domestic | Lighting-substitution model | Rs 4.8–8.3/kWh for 0.5–2 h at peak; Rs 20–55/kWh for a full day. **[C]** (rural, old) |
| R16 | Allcott, Collard-Wexler & O'Connell 2016, AER | Industrial (manufacturing) | IV / production function | Shortages reduce plant revenue and producer surplus by **5–10%**. **[C]** (not per kWh) |
| R17 | Bose et al. 2006, *Energy Policy*, Karnataka | Industry and agriculture | Survey | Industry losses 0.04–0.17% of SDP; agriculture 1.9–3.6% of SDP. **[C]**/**[U]** for Rs/kWh |
| R20 | WBES India 2022, variable c9a | Firms | Survey | The national mean of losses as % of sales was not displayed; valid N 1,676. **[U]** until the aggregate is read |
| R21 | DERC compensation | Domestic | Regulatory | Rs 10/kW/h (2017); Rs 50/100 per h (2018). **[C]**. This is a compensation rate, not VoLL |

- TERI's 1998–2001 "Cost of unserved energy" project page gives no values.
- CEA state Resource Adequacy reports (e.g. Punjab) measure unserved energy in MU only and give no VoLL.

### NOT FOUND
India-specific VoLL in Rs/kWh or USD/kWh for:
- commercial;
- industrial (per kWh);
- institutional or hospital;
- municipal (water pumping, street lighting).

Also not found: any CEA or CERC official VoLL, and the WBES aggregate. For those sectors, a scenario must either use a clearly labelled assumption or turn to international customer-damage-function studies (not collected here).

---

## 4. Hospital backup power and diesel parameters

### Standards
- **IS/ISO 8528-12:2022** (BIS, Aug 2024) [R22]
  - The scope names hospitals.
  - Changeover classes: class 1 is 0 s; class 2 is <0.5 s; class 3 is "maximum 15 s"; class 4 is long-break.
  - Fuel autonomy: at least 8 h for class 3 and at least 24 h at rated power for class 4.
  - The service tank must hold at least 2 h at rated power.
  - **[P]**: DG changeover ≤15 s and fuel autonomy of 8–24 h. Verify the fuel-hour values in the PDF, because the extraction was a summary.
- **DGCD hospital fire-safety checklist** [R23]
  - Cites NBC 2016 Part 4, cl. 3.4.6.2.
  - Lists the loads that must be on emergency supply: fire lifts, emergency lighting and the fire pump.
  - Gives no numbers. **[C]**
- **NCDC solar guidelines for health facilities, Feb 2023** [R24]
  - Design assumes 4–5 h/day of power cuts (CHC/SDH/DH).
  - Battery autonomy: 3 days for HWC/PHC and 2 days for CHC/SDH/DH.
  - Vaccine storage needs 8 h of backup.
  - **[P]** for critical-load autonomy. **[C]** for the outage assumption.

### Diesel parameters
- **HOMER fuel curve** [R25, R26]
  - Structure: F = F0·Y_gen + F1·P_gen, in L/h, with coefficients in L/h/kW.
  - Worked example slope: about 0.273 L/h/kW.
  - HOMER's default coefficients were **NOT FOUND** in the pages read. **[U]** to quote a default. Use the structure only, or a manufacturer datasheet.
- **IPCC 2006 default for gas/diesel oil**, via the EU MRR Annex VI table [R27]
  - 74.1 t CO2/TJ; NCV 43.0 TJ/Gg.
  - **[P]**. The IPCC primary PDF could not be fetched.
  - A density value for converting to kg CO2 per litre was not found.
- **Diesel retail price, Delhi**
  - Rs 95.20/L on 3 Dec 2026 (Business Today) [R28]. **[P]**, date-stamped.
  - Price history in 2026: Rs 87.67 (Mar) [R29], Rs 91.58 (19 May, Reuters via Profit), and about 94.2 on average for Jun–Sep (globalpetrolprices; currency not stated).
  - Bulk/industrial diesel was Rs 109.59/L in Mar 2026 [R29]. **[C]**
  - The official PPAC page returned 404.

### NOT FOUND
- NBC 2016 Part 3/4/8 clause text on hospital standby supply.
- IS 732 requirements for hospitals.
- NABH backup-power standard.
- CPWD hospital DG guideline (changeover seconds, fuel-storage hours).
- IEC 60364-7-710 medical-location classes.
- HOMER default fuel-curve coefficients.
- Official PPAC/OMC price page.

---

## 5. CEA CO2 Baseline Database

- **Latest version read: v20.0** (December 2024; FY 2023-24) [R30]. Values below are in tCO2/MWh, include RE, and include cross-border transfers (Table S):

| Measure | Value |
|---|---|
| Weighted average | **0.727** |
| Operating margin (OM) | **0.962** |
| Build margin (BM) | **0.552** |
| Combined margin (CM) | **0.757** |

- Excluding cross-border transfers: 0.729 / 0.964 / 0.552 / 0.758.
- v20 put RE into BM and CM, so it publishes only Table S.
- **Methodology** (from the v19/v16 guides) [R31]:
  - Weighted average = total CO2 / total net generation.
  - Simple OM uses thermal generation only (CDM Tool, ex post).
  - BM = the most recent 20% of generation added.
  - CM = 50:50 OM/BM.
  - Imports use the exporting grid's EF; imports from other countries use zero.
- **v19.0** (Dec 2023; FY 2022-23) [R31]
  - Excluding RE: avg 0.823, OM 0.971, BM 0.867, CM 0.919.
  - Including RE: avg 0.716, recommended as the FY23 grid EF.
- **v22.0**: the URL exists (`.../baseline/2026/09/User_Guide__Version_22.0.pdf`), suggesting September 2026 publication, but it **could not be retrieved** (proxy 403 / client error) [R32]. **v21.0** was also not retrievable.
- **[P]**: use v20 weighted average 0.727 (FY24), labelled as "latest retrieved". Replace it with the v22 values once someone reads them manually. Use CM 0.757 only for marginal-displacement framing.

### NOT FOUND
- v21.0 and v22.0 values, publication dates and reference years.

---

## Overall gaps (priority)
1. Sectoral VoLL for commercial, industrial, hospital and municipal customers in India.
2. CEA v22 emission factors.
3. Measured restoration-time distributions and urban DT failure rates.
4. Hospital-specific Indian standards text (NBC Part 4/8, CPWD, NABH).
5. HOMER default fuel-curve coefficients.
6. A national SAIDI/SAIFI series with stated units.
