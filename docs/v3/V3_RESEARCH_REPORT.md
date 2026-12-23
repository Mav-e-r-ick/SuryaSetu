# SuryaSetu V3 research report: Indian data for distributed flexibility

Compiled 17 Dec 2026. Every source below was located by web search on that date; nothing was downloaded in this round (downloads need the owner's permission). Status IN USE = data already held and used; CANDIDATE = identified and suitable, not yet obtained; REFERENCE = context only.

## 1. Smart-meter and distribution data: what actually exists

- **Installed base is large, public interval data is not.** India had installed roughly 6 to 8 crore smart meters by late 2026 (PIB: 6.13 crore across schemes; NSGM: about 70 million consumer meters by May 2026; CEEW/Prayas: ~79 million by November 2026). Programme dashboards (RDSS MIS, NSGM, AIKosh open data) publish counts and progress, not readings. Installed meters must not be confused with available interval records.
- **Consumer interval data sits with DISCOMs and AMISPs.** The CEA architecture (meter → HES → MDMS) keeps the MDM at AMISP or utility level, and some AMISP contracts vest data IP in the AMISP. Access needs a data-sharing agreement and consumer consent (see the V2 AMI integration document).
- **Public research datasets are few and small.** The strongest Indian residential sets are the CEEW Mathura/Bareilly meters (held, 84 usable homes, 2020) and the Prayas eMARC data (about 115 homes in Maharashtra and Uttar Pradesh, 15-min blocks on Harvard Dataverse). I-BLEND (IIIT-Delhi) is the best public Indian commercial/institutional set (52 months, 1-min). A Hyderabad AC dataset (11 homes, 19 days) and a Delhi system-load series (hourly 2018-2025) are useful for narrow checks.
- **No public Indian DT-meter or feeder-meter interval dataset was found.** Transformer and feeder loads in SuryaSetu are therefore sums of real (or modelled) homes, labelled as such.

## 2. Commercial buildings

BEE's star-rating programme publishes Energy Performance Index (EPI) benchmarks by building type and climate zone (offices, BPOs, hospitals, malls; hotels in the indicative tables). Offices are rated on EPI in kWh/m²/yr with bands that depend on the air-conditioned share (e.g. composite, >50 % AC: 179 kWh/m²/yr indicative). These give annual energy, not intraday shapes or end-use splits. V3 commercial cases are sized from engineering ranges and checked against the EPI: the modelled summer design day, annualised with an assumed seasonal factor, falls at 1.1-1.3× the benchmark (reported per case).

## 3. Industry

BEE's PAT scheme defines sector boundaries and specific energy consumption (gate-to-gate) for aluminium, cement, chlor-alkali, fertiliser, iron & steel, pulp & paper, textiles and thermal power (later refineries, railways, DISCOMs). Plant-level Form-1 data is not public. Flexibility evidence comes from Indian practice reported in trade press (cement 'grind-at-night'), the IGEF/KPMG study on industrial DSM in India, and peer-reviewed MILP studies of cement and steel scheduling. The V3 library classifies each process (shiftable, curtailable, modulating, thermal, storage, production buffer, non-flexible) with the engineering reason; process-critical cores (kiln, ammonia loop, paper machine, pasteuriser, continuous spinning) are never flexible.

## 4. Tariffs, markets and renewables

- UP tariffs: reported ToD windows for C&I (−15 % 07-16 h, +15 % 19-02 h in summer); rates ASSUMED until the commission order is checked.
- IEX day-ahead prices (held; 15-min internal, hourly published). Prices from 2025 meet loads from 2020: always flagged non-contemporaneous.
- NASA POWER irradiance/temperature for Mathura 2020 drives the PV model; no archived numerical weather forecast is held, so day-ahead solar is forecast without NWP.

## 5. Privacy and access

Consumer-level data is personal data under the DPDP Act 2023: purpose-specific consent, data-sharing agreements naming purposes and retention, pseudonymous aggregation for DISCOM views. Household-level CEEW-derived series stay in `var/` (git-ignored).

## 6. Data gaps and practical alternatives

| Gap | Alternative used now | Next step |
|---|---|---|
| Consumer interval data beyond 84 homes | 84 real meters; no duplication to inflate counts | obtain eMARC (Prayas) with permission; DISCOM pilot data under agreement |
| Commercial interval data | BEE EPI calibration + engineering end-use models | I-BLEND campus data (permission) for one real commercial benchmark |
| Industrial load profiles | PAT boundaries + process engineering ranges | plant energy-audit data under NDA in a pilot |
| DT and feeder meters | sums of real/modelled homes | DT meter data from a DISCOM (RDSS DT metering exists) |
| Day-ahead weather forecasts | persistence of observed weather | licensed NWP feed |

## 7. Dataset suitability matrix

| Dataset | Independent real observations | Diversity | Resolution | Seasons | Geography | Documentation | Permission | Verdict |
|---|---|---|---|---|---|---|---|---|
| CEEW Mathura/Bareilly (SR01) | 84 homes | residential only | 15-min | full year 2020 | 2 UP cities | report | research use | in use (baseline) |
| Prayas eMARC (SR02) | ~115 homes, appliance sub-meters | rural/urban | 1-min / 15-min | multi-year | MH + UP | good | Dataverse terms | **best next residential** |
| I-BLEND (SR03) | campus buildings | commercial/institutional | 1-min | 52 months | Delhi | peer-reviewed | open | **best commercial** |
| Hyderabad AC (SR04) | 11 homes | AC only | 1-min | 19 days | Hyderabad | paper | per paper | calibration only |
| Delhi system load (SR05) | 1 series | system | hourly | 7 years | Delhi | DataPort | DataPort terms | seasonal context |
| Telangana net-meter (SR06) | area aggregates | solar homes | monthly | multi-year | Telangana | portal | OGL India | export shares only |

## 8. Source register

| # | Source | Coverage | Resolution | Raw data | Licence | Nature | Status |
|---|---|---|---|---|---|---|---|
| SR01 | [What Smart Meters Can Tell Us: Mathura and Bareilly households (report + meter data)](https://www.ceew.in/publications/what-smart-meters-can-tell-us) (CEEW, 2020-02) | Mathura and Bareilly, Uttar Pradesh; nearly 100 smart meters (84 usable in this repo) | 3-min collected; 15-min in repo | yes (already held locally, git-ignored) | research use; redistribution not verified | REAL_MEASURED | IN USE |
| SR02 | [eMARC processed data: daily and 15-min block load (Harvard Dataverse doi:10.7910/DVN/YJ5SP1)](https://doi.org/10.7910/DVN/YJ5SP1) (Prayas (Energy Group), dataset on Dataverse) | Maharashtra and Uttar Pradesh: urban, semi-urban, rural; about 200 meters in 115 households (final analysed sample) | 1-min raw; 15-min blocks published | yes (Dataverse) | Dataverse terms; to be checked | REAL_MEASURED | CANDIDATE - download needs owner permission and licence check |
| SR03 | [I-BLEND: 52 months of 1-min electricity data from commercial and residential buildings of an academic campus](https://www.nature.com/articles/sdata201915) (IIIT-Delhi (Scientific Data 2019), 2019) | New Delhi campus; campus buildings (academic, lecture, library, dining, hostels, faculty housing) | 1-min; occupancy 10-min | yes (figshare) | open (paper's data citation) | REAL_MEASURED | CANDIDATE - download needs owner permission |
| SR04 | [Indian AC ground-truth dataset: 11 homes, Hyderabad, May 2019](https://link.springer.com/article/10.1186/s42162-022-00225-4) (Energy Informatics (2022), 2022) | Hyderabad; 11 homes, 450 AC cycles | 1-min current, 5-min indoor T/RH | yes (per paper) | per paper | REAL_MEASURED | CANDIDATE |
| SR05 | [Multi-year hourly electricity demand and weather, Delhi, Jan 2018 - Mar 2025](https://ieee-dataport.org/documents/multi-year-hourly-electricity-demand-and-weather-dataset-probabilistic-load-forecasting) (IEEE DataPort, 2025) | Delhi (system level); 1 system series | hourly | DataPort access terms | IEEE DataPort terms (may need subscription) | REAL_OFFICIAL_STATISTICS (system aggregate) | CANDIDATE |
| SR06 | [TGSPDCL solar net-meter data; TGNPDCL domestic consumption (monthly)](https://aikosh.indiaai.gov.in/home/datasets/details/telangana_tgspdcl_electricity_consumption_by_solar_net_meter_dataset.html) (Open Data Telangana / AIKosh, updated 2025-07) | Telangana; area-level billed services | monthly | yes | Open Government License, India | REAL_OFFICIAL_STATISTICS | CANDIDATE |
| SR07 | [Smart metering under RDSS: consumer, DT, feeder and boundary metering progress](https://aikosh.indiaai.gov.in/home/datasets/details/smart_metering_kerala.html) (AIKosh / RDSS MIS, monthly) | India, by state; sanctioned and installed counts | monthly | yes | Open Government License, India | REAL_OFFICIAL_STATISTICS | REFERENCE |
| SR08 | [How are Indian consumers and DISCOMs benefitting from smart meters?](https://www.ceew.in/sites/default/files/ceew-smart-meters-india-consumer-discom-benefits.pdf) (CEEW and Prayas, 2026-12) | India; ~79 million smart meters installed by Nov 2026 | n/a | report | report | REAL_OFFICIAL_STATISTICS (secondary) | REFERENCE |
| SR09 | [Smart meter installation statistics (RDSS and other schemes)](https://pib.gov.in/PressReleasePage.aspx?PRID=2246897) (Ministry of Power / PIB; Power Line (NSGM), 2025-2026) | India; 6.13 crore installed (PIB); ~70 million consumer meters by May 2026 (NSGM) | n/a | no interval data | public | REAL_OFFICIAL_STATISTICS | REFERENCE |
| SR10 | [AMI functional requirements (2016); Smart meter/HES/MDM interoperability guidelines (Jan 2025)](https://cea.nic.in) (CEA, 2016; 2025) | India; n/a | n/a | n/a | public | OFFICIAL | REFERENCE |
| SR11 | [Star rating of commercial buildings: EPI benchmarks (office, BPO, hospital, mall)](https://beeindia.gov.in/en/node/39597) (Bureau of Energy Efficiency, 2009-2022 (office/BPO revised Jan 2022)) | India, by climate zone; about 150 rated buildings (programme) | annual EPI kWh/m2/yr | benchmark tables | public | REAL_INDUSTRY_BENCHMARK | IN USE |
| SR12 | [Office building star-rating schedule (July 2023)](https://beeindia.gov.in/sites/default/files/Schedule%20for%20Office%20Building%20July%202023%20(1).pdf) (Bureau of Energy Efficiency, 2023-07) | India; n/a | annual EPI | schedule | public | REAL_INDUSTRY_BENCHMARK | IN USE |
| SR13 | [PAT scheme: sectors, designated consumers and SEC method](https://beeindia.gov.in/en/pat-cycle) (Bureau of Energy Efficiency, 2012-) | India: aluminium, cement, chlor-alkali, fertiliser, iron & steel, pulp & paper, textile, thermal power, later refineries, railways, DISCOMs; 478 DCs in cycle I | annual SEC (gate-to-gate) | sector-level reports; plant Form-1 data not public | public reports | REAL_INDUSTRY_BENCHMARK | IN USE |
| SR14 | [Potential for demand-side management in industry (India)](https://energyforum.in/fileadmin/india/media_elements/publications/20230130_Potential_for_Demand_Side_Management_in_Industry/20230203_mn_KPMG_Rep.pdf) (IGEF / KPMG India, 2023-01) | India; energy-intensive sectors | n/a | report | public | secondary study | IN USE |
| SR15 | [Comparative analysis of electricity consumption flexibility in cement and steel plant configurations (MILP)](https://arxiv.org/html/2411.09279v2) (arXiv 2411.09279, 2024) | Europe (method); plant models | hourly | paper | arXiv | MODELLED (peer literature) | IN USE |
| SR16 | [Two-stage MILP for market-responsive cement scheduling, Spanish plant with PV and BESS](https://www.mdpi.com/1996-1073/18/24/6585) (MDPI Energies 18(24):6585, 2025) | Spain; 1 real plant | hourly | paper | open access | case study | IN USE |
| SR17 | [Grind-at-night, burn-by-day; cement as India's second-largest industrial power consumer](https://indiancementreview.com/2025/09/10/microgrids-can-transform-cement-plant-energy-sourcing/amp) (Indian Cement Review, 2025-09) | India; sector commentary | n/a | article | public | trade press | IN USE |
| SR18 | [Demand response in Bangalore (production-cost model with LBNL load-shifting potential)](https://www.nrel.gov/docs/fy20osti/72054.pdf) (NREL, 2020) | Karnataka; system | hourly | report | public | MODELLED | REFERENCE |
| SR19 | [Day-ahead market prices (P-DAM) 15-min, used as hourly means](https://www.iexindia.com) (IEX, 2025) | India; market | 15-min (internal); hourly published | held locally | IEX terms: internal use; hourly means published | REAL_OFFICIAL_STATISTICS | IN USE |
| SR20 | [CO2 baseline database v21 (v22 user guide Aug 2026, values not retrieved)](https://cea.nic.in) (CEA, 2025) | India grid; n/a | annual | yes | public | REAL_OFFICIAL_STATISTICS | IN USE |
| SR21 | [Irradiance and temperature, Mathura 2020](https://power.larc.nasa.gov) (Mathura 2020 weather (IEMS dataset) / NASA POWER, 2020) | Mathura; 1 site | 15-min / hourly | held locally | public | REAL_WEATHER | IN USE |
| SR22 | [UP LMV-1 domestic and C&I ToD tariffs (reported; FY26/FY27 unchanged per press)](https://www.uperc.org) (PVVNL / UPERC (press), FY2023-24 notice; 2026 press) | Uttar Pradesh; n/a | n/a | public notice | public | REPORTED | IN USE |
