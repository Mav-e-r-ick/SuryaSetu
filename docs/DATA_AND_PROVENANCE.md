# Data and provenance

This document lists every dataset the submission relies on, where it comes from, what period and units it covers, how
it may be used, and how strongly it supports the results. Detailed registers remain in `data/DATA_SOURCES.md`,
`data/catalogue/DATA_SOURCE_REGISTER.csv`, `data/catalogue/ASSUMPTIONS_REGISTER.csv`,
`docs/STAGE11_DATA_PROVENANCE_AND_LICENSING.md` and the Stage 12 source register (`GET /api/re/national`).

**No third-party raw data are committed to git.** `bash data/fetch_data.sh` fetches the public copies, each pinned to the exact upstream commit the results were produced with, into
`data/external/` (git-ignored). The repository can be inspected without them, but the website and most tests need them.

## 1. Evidence classes

| Class | Meaning |
|---|---|
| REAL — MEASURED | Meter readings or recorded market or grid data |
| REAL — OFFICIAL STATISTICS | Government, regulator or system-operator publications |
| MODELLED FROM REAL INPUTS | Computed from real inputs with a stated model |
| SYNTHETIC / ASSUMED | Constructed or assumed values, labelled in the configuration |
| NOT AVAILABLE | Needed, but no source exists in the project |

## 2. Datasets used by the product

| Dataset | Source and copy used | Reference period | Resolution and units | Used for | Class | Licence and handling |
|---|---|---|---|---|---|---|
| Household smart meters, Mathura (38) and Bareilly (46), Uttar Pradesh | CEEW, *High frequency smart meter data from two districts in India*, Harvard Dataverse doi:10.7910/DVN/GOCHJH; used through the third-party 15-minute resample `MYTH-09/IEMS_CC data/processed/meters_15min.parquet` | 2020 (the year used); the source covers 2019–2021 | 15 min (resampled from 3 min); `energy_kwh` per interval, `power_kw` = energy × 4; voltage, current, frequency | Household base load on DT #4417 (251 homes) and on the 408-home network; Stage 14 audit | REAL — MEASURED at household level only | **CC0 1.0 (public domain)**, verified on Harvard Dataverse on 14 Dec 2026; meter IDs are anonymised. Outputs still carry aggregates or pseudonyms, and single-household views are withheld in public-safe mode as a privacy courtesy. 24.9 % of rows are outage-flagged zeros and 28.6 % of meter-days are dead; dead days are replaced by the same meter's nearest live day within 14 days. 2020 includes the COVID-19 lockdown. |
| Weather: temperature and global horizontal irradiance | NASA POWER, via the same repository (`data/solar/<City>_<year>.parquet`) | 2020 | Hourly, interpolated to 15 min; °C, W/m² | Transformer ambient, rooftop PV output, forecaster features | REAL (reanalysis) | NASA open data |
| IEX DAM, G-DAM and RTM clearing prices and volumes | Indian Energy Exchange, compiled in `divyeshBhartiya/IEXInsiderMCP` (`IEX_Market_Data.csv`) | 1 Jan 2023 – 1 Oct 2025; demonstration days 19 and 20 June 2025 | 15 min; ₹/MWh, MW | Procurement cost, market position, price replays | REAL — MEASURED (market) | The compiling repository states "Internal POC – Not for public distribution". **Price curves stay internal.** The website shows hourly means or derived totals only; `results/*/internal/` is git-ignored. Re-download from IEX for any publication. |
| IEX DAM snapshot | `rohaniyer27/iex-dam-market-analysis` | 24 May 2026 | one day | Price context in the claims check | REAL — MEASURED | No licence file; context only |
| All-India generation by source | Grid-India daily PSP reports, archived by `krish-exe/Indian-Energy-Generation-Observatory` (`grid_15min.parquet`) | 13 Oct 2025 – 12 Oct 2026 | 15 min; MW by source | Time-specific carbon intensity (same calendar date, different year); solar delivered for the curtailment share indicator | REAL — OFFICIAL STATISTICS (archive) | Public reports; archive licence not re-verified. Re-source from Grid-India before publication. |
| CEA CO₂ baseline database v21 | Central Electricity Authority | FY reference of v21 | 0.710 tCO₂/MWh weighted average | Average-factor carbon estimate | REAL — OFFICIAL STATISTICS | Public document; value cited |
| Solar and wind curtailment, India | CREA, *Quarterly energy snapshot for India: Q2 2026-27* (verified 6 Dec 2026) | July–August 2026 | Two-month total: 1,462 MU solar, 373 MU wind | National context on page A only; never inserted into the city model | REAL — OFFICIAL STATISTICS (period total) | Cited; nothing redistributed |
| Market rules and price ceiling | IEX product pages; CERC order reported by Power Line | current rules; ceiling from 4 Apr 2023 | ₹10/kWh DAM and RTM ceiling | Price-stress limits | Cited | Cited |
| Original pitch deck | Team submission, `docs/original_pitch/SuryaSetu_YuvaYodha_2026.pptx` | October 2026 | — | Business-case hypothesis (unmodified) | Team document | Team's own; its market-context statements are historical and not re-verified |

## 3. Constructed inputs

| Input | Where defined | Class |
|---|---|---|
| Transformer DT #4417: 251 homes = the 84 CEEW meters once each + 167 reuses of the same meters 1–7 days earlier (readings not scaled or edited); 38 EV and 38 rooftop-PV homes assigned | `suryasetu/realdt.py` `build(assignment="cycle")`; counts in `results/p_annual.json` `meta.provenance` | SYNTHETIC assignment of REAL profiles |
| Town Surya Nagar 300: 300 sites, 24 transformers, 11 feeders, 3 substations; demand, PV and weather profiles | the Surya300 package generator (seed 1729), read through `suryasetu/s300/` | SYNTHETIC (not derived from the CEEW meters) |
| Mall and fertiliser plant | Surya300 sites; mall cooling model `suryasetu/sites/mall.py` on NASA POWER weather; 12-month backtest `suryasetu/backtest/` on the MERC tariff | SYNTHETIC sites, REAL_PUBLIC inputs |
| Full-site network: SS-1, PF-1/2/3, FDR-01, transformers, HT connection, tie TIE-12, ratings | `cities/reference_city.json`, `feeders/s4b_head_tight.json` | SYNTHETIC / ASSUMED |
| 408 homes on DT-01/02/03 (84 CEEW profiles repeated), 234 eligible | `feeders/s4b_head_tight.json` | SYNTHETIC assignment of REAL profiles |
| Household devices: 173 AC, 185 pumps, 61 EVs, 61 rooftop PV systems (480 devices) | Engine 2 device models | SYNTHETIC / ASSUMED |
| Facilities: hospital HOS-1, industrial IND-1, commercial COM-1, water pumping WTR-1, EV depot DEP-1 | `suryasetu/experiments/stage11e/` sector models | SYNTHETIC / ASSUMED |
| BESS-1: 600 kWh, 250 kW, at PF-1 | `cities/reference_city.json` | SYNTHETIC / ASSUMED |
| Contracted portfolio: conventional block, contracted solar, 40 % green target, no sale | `remarket/ledger.py` `PORTFOLIO_DEFAULT` | ASSUMED SCENARIO |
| Retail ToD tariff for bill effects | engine configuration | ASSUMED |
| Delivery reward ₹2/kWh, 60 % budget cap, programme costs | `remarket/adoption.py`, engine economics | ASSUMED |
| Per-source emission factors for the time-specific method | `suryasetu/gridfeeds.py` | ASSUMED |
| Participation shares (for example 40 %, 88 %) | run configuration | ASSUMED SCENARIO |

### How the synthetic town Surya Nagar 300 was generated

The town comes from the generator of the Surya300 data package (`scripts/build.py`, method notes in `METHODS.md` and
`DATA.md` inside the package; download link in the [README](../README.md#4-set-up-and-run)). It uses a fixed random
seed (1729), so a rerun gives the same town. Runs start on 2 March 2026 and cover 7, 28 and 365 days; the app uses
the 28-day run. Nothing in it is measured, and it is not derived from the CEEW meters.

| Part | How it is generated | Label |
|---|---|---|
| Sites and network | 280 homes, 10 malls, 9 offices and 1 fertiliser plant with invented codes on a fictional coordinate plane. 132 kV supply, 3 substations, 11 radial feeders, 24 transformers; homes 28 to a transformer. Transformer sizes are chosen by rule from the simulated peak, plus 15 % growth and a 10 % starting and harmonic allowance, rounded up to a standard size (63 or 100 kVA for homes) | HYPOTHETICAL identity, MODELLED ratings |
| Household demand, 15-minute | Household size, appliance ownership, occupancy hours and smooth morning and evening peaks, plus correlated random variation | SYNTHETIC |
| Mall and office demand | Floor area, opening hours, weekends, holidays, cooling response to temperature, plus autocorrelated noise | SYNTHETIC |
| Fertiliser plant | Steady-state utility and inventory model at 1,224 t/day ammonia and 90 t/h urea; energy intensities from public IEA, Fertilizers Europe and German Environment Agency references. Only a 400 kW packing job can move; synthesis, compressors and cooling stay locked | MODELLED |
| Rooftop solar | Panels sized from roof area (500 W each); output from pvlib clear-sky irradiance, cloud attenuation, cell temperature and the PVWatts model | SYNTHETIC |
| Weather and forecast | Paired synthetic draws for a fixed reference climate, so the forecast error is consistent with the weather; no live or archived forecast | SIMULATED |
| Tariffs and money | Assumed scenario rates (+₹3/kWh at 17:00–22:00, −₹1 at 10:00–16:00, export ₹3) | ASSUMED |

Where a result needs real inputs, SuryaSetu replaces the package's: the mall's cooling runs on real NASA POWER
weather, and the mall and plant bills use the real MERC tariff. Transformer DT #4417 does not use the generator: its
251 homes are the 84 CEEW meters plus 167 reuses of the same meters 1–7 days earlier (`suryasetu/realdt.py`).
Equations and proof: [`SYNTHETIC_DATA_METHOD.md`](SYNTHETIC_DATA_METHOD.md).

## 4. How data are joined

Loads, weather, prices and generation mix are matched **by calendar date**: a 2020 load day is priced with 2025 prices
and weighted with a 2026 generation mix on the same month and day. Each input is real; the combination is not jointly
real. Every page that shows a price or a carbon figure carries a "non-contemporaneous" label.

## 5. Data that do not exist in the project

| Missing evidence | Consequence |
|---|---|
| Any transformer-side measurement (loading, oil or hot-spot temperature) | No transformer calibration is possible. The thermal model is generic. |
| Mapping of household meters to a transformer | The 84 meters cannot be treated as one transformer's customers. |
| Appliance-level metering of Indian homes in the project | Appliance models are assumed. Stage 14B identified candidate sources (section 6) but downloaded none. |
| DISCOM contracts, bids, clearing and settlement | Trading profit and contracted-cost savings are NOT COMPUTED. |
| Interval curtailment data | Avoided curtailment is NOT COMPUTED. |
| Observed customer enrolment, response and delivery | All participation and delivery figures are assumed scenarios. |

## 6. Candidate appliance datasets identified in Stage 14B (not downloaded)

The metadata below were read from each publisher's own page or interface on 8 December 2026. No data were downloaded,
because the download request was not approved before the project moved to submission preparation.

| Dataset | Content | Licence and access |
|---|---|---|
| iAWE (Zenodo record 24361973, v1.0.0) | One Delhi house, 2013, 73 days; mains and appliance-level meters | CC BY 4.0; open download |
| RESIDE-AC (figshare, doi 10.6084/m9.figshare.16869439, v3) | 11 homes, 19 days, 10–28 May 2021; appliance-level current for AC event detection | CC0; open download |
| NEEM (CLASP, BEE, EDS) | 200-home metered NILM study and a 5,242-household survey | Dashboard only; raw data by request to the dashboard operators |
| CEEW IRES 2020 (Harvard Dataverse doi:10.7910/DVN/U8NYUP) | Survey of about 15,000 households in 21 states | CC0; unrestricted; survey data only |
| CLASP / BEE 2024 household survey report (May 2026) | Survey of 4,321 households in 20 states | CC BY-SA 4.0; microdata "on request" |
| REFIT, UK-DALE (UK) | Appliance-level metering, 20 and 5 houses | CC BY 4.0; international reference only |

One extract was taken from the NEEM dashboard's public survey interface (`research/stage14b/raw_public/neem_survey_appliances.json`):
reported ownership and use figures, labelled SURVEY-REPORTED. It is not used by any model.
