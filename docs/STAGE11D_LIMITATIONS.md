# Stage 11D: limitations

## Status of the inputs and the stage

- **Stage 11B:** closure-audited, not formally accepted. Its results are used as PROVISIONAL - SCENARIO LEVEL.
- **Stage 11C:** the independent review recommended B, accept with conditions. Formal owner acceptance is not recorded. Its results are used as provisional, reviewed scenario-level inputs.
- **Stage 11D:** IMPLEMENTED — READY FOR INDEPENDENT REVIEW — NOT YET FORMALLY ACCEPTED. No independent review of Stage 11D has taken place.

## City and data

- **This is a Delhi-contextualised synthetic city simulation.** It is not a validated digital twin of Delhi's or TPDDL's network. The substations, feeders, transformers, sites and connections are synthetic. No TPDDL asset name, rating, coordinate or connection is used.
- **No Delhi interval smart-meter data was available.** Access is controlled through the IGC Energy Insights and Innovation Lab and requires approval. Households remain the 84 CEEW Uttar Pradesh meters (Mathura, Bareilly) from 2020, the COVID year. The shape comparison against those meters is circular, because the synthetic population is built from the same meters.
- **No Delhi numeric weather observation for 2020-06-20 was obtained.** IMD, ERA5, Open-Meteo and NASA POWER hosts are not reachable from this environment. The available Delhi weather evidence is:
  - IMD Safdarjung 1991–2020 monthly normals;
  - the MoES June 2020 monsoon onset;
  - the observation codes for the day, from a secondary source.

  Humidity was not obtained. The simulation weather remains Mathura/Bareilly hourly reanalysis interpolated to 15 minutes.
- **Traffic datasets were not downloaded.** The ESSD/Zenodo data is CC BY-NC-ND and the host is blocked; the density dataset has no stated licence and its host is blocked. Only metadata is used. Observed traffic hours (08:00–14:00, 2018) do not cover the charging windows. No vehicle count is converted to kWh.
- **The sources are not contemporaneous:**
  - the 2020 simulation day;
  - 2018 traffic;
  - 2019–2021 meters;
  - the FY2020-21 tariff schedule;
  - 2024–2026 electricity statistics and prices;
  - the 2026 diesel price.

  They are never joined into one observed day. No inflation adjustment is made.
- **The Grid-India Delhi copy has no licence file**, and its period (Oct 2025 – Oct 2026) does not overlap the simulation.

## Economics

- **Scenario-day economics only, for 2020-06-20.** Nothing is annualised from the day. NPV, BCR and payback are `NOT_COMPUTED`. Break-even thresholds are conditions, not forecasts.
- **Tariffs:**
  - The base household and C&I tariffs are ASSUMED; the base household tariff equals the Engine 1 tariff.
  - The TPDDL case uses the DERC FY2020-21 schedule. Its currency in 2025-26 is not verified from a primary order (the last comprehensive DERC order was in Sept 2021).
  - A day cannot fix the monthly slab, so the three domestic slab rates are used as low, base and high.
  - kVAh billing is converted from kWh with an ASSUMED power factor.
  - Mapping the synthetic sites to TPDDL categories is an assumption (A11-57). Special categories for hospitals, the water board and EV charging were not transcribed.
  - Fixed and demand charges are not computed from one day.
- **Procurement:**
  - P-FLAT values timing at zero.
  - P-TOD is an ASSUMED shape.
  - P-IEX is a 2025 curve for the same calendar date as a 2020 load day, and is internal only.
  - Exchange prices are not DISCOM average or marginal cost. Used as a resource cost, they include producer surplus.
  - No network losses are modelled, so no loss-reduction value is claimed.
- **Programme costs** (devices, installation, enrolment, gateway, platform, M&V, communications) are wide ASSUMED ranges; no Indian DR programme cost source was found. Smart meters are excluded as non-attributable under RDSS.
- **The battery:**
  - Its cost benchmarks are utility-scale, so an ASSUMED distribution premium (×1.3 / 1.6 / 2.2) is applied.
  - Degradation is a throughput view against an ASSUMED cycle life (base 6,300 cycles from contract terms).
  - The simulated BESS-1 dispatch is not an economically optimised commercial project.
- **Incentives** are a hypothetical transfer. The base value is 0. The TPDDL ₹50/₹100 per event is an anchor, not evidence of performance.
- **Reliability:**
  - Outages are scenario-level single days.
  - No annual EENS is computed.
  - Only household ENS is valued, using hypothetical WTP-based VoLL from another city and year.
  - Industrial, commercial, institutional, municipal and transport ENS are physical only.
  - Hospital critical unserved energy is never monetised.
  - Utility repair and crew costs are not computed.
- **Emissions** use annual national CEA v21 factors (not time-of-day marginal factors), so shifting has no grid CO₂ effect except through net energy. CEA v22 was not verified from its primary document. There is no carbon price.
- **Capacity deferral is NOT_ASSESSED.** No reinforcement plan exists, and a one-day peak is not a planning peak.
- **Household distributions** are relative to the unmanaged residential run, which equals C1_p00 bit for bit. Cohorts smaller than 5 are merged.

## Known residual items

- **One combined incentive event per scenario day (A11-55).** The participating households are those with at least one ACCEPTED or OVERRIDDEN device.
- **Joint low/high flow columns move a whole parameter group together.** Examples are the household tariff group and the programme-cost group. The one-at-a-time sensitivity in `sensitivity.py` moves single parameters. The exception is household tariffs: per-home data are not kept, so they move as a group.
- **Two upstream Stage 11C limitations remain:** the stale `labels.revision` inside `results/stage11c_final`, and the other residual items in `docs/STAGE11C_ACCEPTANCE_AND_LIMITATIONS_RECORD.md`.
