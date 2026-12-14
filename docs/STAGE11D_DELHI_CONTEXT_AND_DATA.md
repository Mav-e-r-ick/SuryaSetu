# Stage 11D: Delhi context and data

> **This is a Delhi-contextualised synthetic city simulation.** It is not a validated digital twin of Delhi's, or TPDDL's, actual distribution network. The substations, feeders, transformers, facilities and their connections are synthetic. No TPDDL feeder name, rating, coordinate or asset connection is used or implied.

The structured evidence pack is in `results/stage11d/context/`:
- `delhi_context.json`;
- `delhi_data_alignment.json`;
- `delhi_source_coverage.json`.

It is built by `suryasetu/econ/city_context.py` from `data/catalogue/CITY_CONTEXT_DATA_REGISTER.csv` and audited by `tools/city_context_audit.py`.

## Boundaries

| Layer | Used |
|---|---|
| Geographic context | Delhi NCT |
| Utility context | Tata Power Delhi Distribution Ltd (TPDDL), North/North-West Delhi |
| City-wide statistics | Grid-India PSP (official; third-party copy), IEEFA-Ember compilation of CEA/ICED data |
| Electrical topology | The existing SuryaSetu synthetic city, unchanged |
| Residential input | The existing 84 CEEW meters from Mathura and Bareilly in Uttar Pradesh (2020), unchanged |
| Weather input | The existing NASA POWER Mathura/Bareilly hourly 2020 data, unchanged |

## Acquisition outcome

| Evidence | Status | What was actually obtained |
|---|---|---|
| **Delhi smart-meter data** | **ACCESS CONTROLLED — APPROVAL REQUIRED** | The IGC Energy Insights and Innovation Lab (Tata Power; launched 19 Dec 2025) offers 30 de-identified datasets to approved researchers through the IGC Research Dataset Store. The public page lists no variables and does not confirm Delhi coverage or a licence. Nothing was obtained and no access control was bypassed. **Future pathway:** apply through the Lab's researcher contact, then confirm TPDDL coverage, variables (15-minute load, voltage, outages, feeder/DT) and licence before any use. |
| Smart-meter data used | **EXISTING PROJECT DATA ONLY** | The CEEW Mathura/Bareilly dataset (Harvard Dataverse doi:10.7910/DVN/GOCHJH; local third-party 15-minute copy, May 2019 – Oct 2021, 84 meters, checksum verified). It is **Uttar Pradesh data, not Delhi data.** It is not an independent benchmark, because the Stage 11C population is built from it. Its licence is still unverified, because the Dataverse page is not reachable from here. |
| Delhi electricity statistics | Local copy verified | Grid-India PSP Delhi daily rows, 13 Oct 2025 – 12 Oct 2026 (364 days), checksum verified. The FY2024 consumption and category shares come from IEEFA-Ember (Aug 2026, secondary compilation). |
| TPDDL tariff | Read online (primary) | DERC Electricity Tariff Schedule FY2020-21 (BRPL, BYPL, TPDDL, NDMC), plus the DERC PPAC order for TPDDL dated 30.01.2026. See the tariff section below. |
| Delhi weather | Partial | IMD Safdarjung 1991–2020 monthly normals (official). The MoES June 2020 summary (monsoon covered Delhi on 25 June 2020). WeatherSpark observation codes for 20 June 2020 at IGI airport (secondary, proprietary). **No numeric Delhi observation for the reference day:** the IMD API, ERA5/Open-Meteo and NASA POWER hosts are blocked from this environment. Humidity was not obtained. |
| Traffic | Metadata only | IIT Delhi / TRIPP observed counts and speeds: 72 locations, 2018, 08:00–14:00, 8 vehicle classes. ESSD model estimates: more than 12,000 links, hourly. Licences: article CC BY, data CC BY-NC-ND. IIT Delhi intersection density: 40 days, Sep–Dec 2020, one intersection, no licence stated. **Not downloaded:** the hosts are blocked by the proxy and the licences are restrictive. |
| OpenStreetMap | Not used | Road geometry is not traffic volume and not electrical topology (ODbL). |

## TPDDL tariff case (DERC FY2020-21 schedule)

- **Domestic.**
  - Fixed charges by sanctioned load: ₹20 / 50 / 100 / 200 / 250 per kW per month.
  - Energy slabs per month: 0–200 units ₹3.00, 201–400 ₹4.50, 401–800 ₹6.50, 801–1200 ₹7.00, above 1200 ₹8.00 per kWh.
  - **No ToD for single-phase homes.** ToD is optional for three-phase connections.
- **Non-domestic (above 3 kVA):** ₹250/kVA/month fixed; ₹8.50/kVAh. **Industrial:** ₹250/kVA/month; ₹7.75/kVAh.
- **ToD** (mandatory at 10 kW / 11 kVA and above, May–September):
  - peak 14:00–17:00 and 22:00–01:00, +20 %;
  - off-peak 04:00–10:00, −20 %.
- **Surcharges:** pension trust 5 % plus accumulated deficit 8 %. PPAC 7.24 % was approved for 01.02.2026 – 30.04.2026 only.
- **Verification gap.**
  - The last comprehensive DERC order was in Sept 2021, and the DERC site lists tariff orders only up to FY2020-21.
  - That this schedule still applies in 2025-26 is **not verified** from a primary order.
  - The rates are not generalised to BRPL, BYPL or NDMC.
  - Mapping the synthetic sites to categories is an assumption (A11-57). Special categories for hospitals, the water board and EV charging were not transcribed.
  - kVAh is converted with an ASSUMED power factor.

## Contextual checks (computed in `delhi_context.json`)

1. **Sector representation.** On its reference day the synthetic city is industry-heavy, because one large factory takes about half of its energy. Delhi is domestic-led (about 56 % domestic, 26 % commercial, 9 % industrial, FY2024). The synthetic city is about 0.03 % of a mean Delhi day. No scaling is applied.
2. **Household load shape.** The June 2020 weekday profile of the 84 Uttar Pradesh meters is compared with the synthetic feeder head. The check is circular, so it shows internal consistency only.
3. **Weather.** The simulation day's Mathura/Bareilly reanalysis Tmax is compared with Delhi's June normal (39.0 °C max, 27.7 °C min). Delhi on 20 June 2020 had thunderstorm, light-rain and dust codes, five days before the monsoon onset. No causal relationship to demand is inferred.
4. **EV and depot versus mobility.** The depot e-bus windows are 21:30–23:00 arrival and 05:30–06:30 departure; e-vans arrive 18:30–20:30 and depart 08:00–09:00. Residential EVs arrive 18:00–21:30 and depart at 07:30. The observed traffic hours (08:00–14:00) touch only the e-van departures and cover none of the charging windows. Traffic is used for vehicle-class context only; there is no kWh conversion and no inference about charging demand.
5. **Year mismatches.** These are listed in `delhi_data_alignment.json`. Only the CEEW meters and the NASA POWER weather overlap 20 June 2020, and both are from another geography.
6. **Plausibility.** The reference day is a pre-monsoon June day, Delhi's hottest and highest-cooling season, so a cooling-heavy evening peak is plausible in shape. Absolute magnitudes and the sector mix are not Delhi's.
7. **Transferability.** Transferable:
   - the accounting method;
   - the direction of the effects (storage losses raise energy; a flat price gives shifting no value);
   - the need for a time-varying purchase spread;
   - the contrast between tariff structures.

   Not transferable:
   - rupee magnitudes;
   - the sector mix;
   - overload magnitudes;
   - behaviour;
   - reliability values;
   - applicability of the TPDDL categories to the synthetic sites.

## Data classes and redistribution

All of these use the five project classes:
- the Grid-India copy, the IEEFA-Ember study and the DERC documents are REAL - OFFICIAL STATISTICS;
- the TRIPP counts are REAL - MEASURED; the ESSD estimates are MODELLED FROM REAL INPUTS;
- the NASA POWER weather is MODELLED FROM REAL INPUTS;
- the synthetic network is SYNTHETIC / ASSUMED.

**Redistribution and licence handling:**
- The CEEW meters, the IEX prices, the Grid-India copy and the traffic datasets are **not** redistributed.
- Only values from public documents are cited.
- Hashes are recorded for every dataset used locally.
- External datasets are not committed to Git.
