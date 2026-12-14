# PPT-BCE-01 limitations

**Status:** IMPLEMENTED — EXPERIMENTAL RESULTS GENERATED — NOT A VALIDATED COMMERCIAL DEPLOYMENT

## Evidence limits
1. **One load day.** The household load is Engine 2's 2020-06-20 day (84 CEEW meters from Mathura and Bareilly,
   Uttar Pradesh), assigned to 150 homes. No representative year, so annual results are NOT_COMPUTED.
2. **Not Delhi data.** The framing is Delhi/TPDDL; the meters are from Uttar Pradesh.
3. **Non-contemporaneous prices.** IEX prices are from 2023-25 (the local copy starts 2023-01-01; G-DAM began in Oct
   2021); the load is from 2020. Prices are replayed by calendar date and season, never joined by row number.
4. **Non-contemporaneous generation mix.** Grid-India data covers 2025-10-13..2026-10-12 and does not overlap the
   price period; the solar windows and the price–mix relationship are climatological.
5. **Synthetic normalisation.** The NORMALISED_150_HOME_BENCHMARK scales non-flexible load to reach the deck's 180 kW
   evening peak; it is not a physical transformer.
6. **Modelled devices.** AC, pump and EV parameters come from Engine 2's assumptions, not field measurement. No
   customer behaviour or opt-out is modelled.
7. **No network model.** No voltage, phase or feeder constraint other than the 200 kW (250 kVA × 0.8 pf ASSUMED)
   rating. No OpenDSS.
8. **Exchange prices are not DISCOM cost.** DAM/RTM are marginal exchange prices for a small share of DISCOM
   purchases; G-DAM is a green-market reference; long-term PPA costs are not modelled.
9. **Retail tariffs.** The household ToD tariff is ASSUMED (Stage 11D registry); the TPDDL domestic slab is from DERC
   FY2020-21 and its currency in 2025-26 is not verified.
10. **Costs.** Capex ₹1,20,000 and software ₹12,000/yr are the deck's figures, unevidenced. Battery costs come from the
    Stage 11D registry (ASSUMED).
11. **National factors.** All seven derating factors are ASSUMED; no national evidence was used.
12. **Emissions.** Only an average factor (CEA v21 0.710 tCO₂/MWh); marginal emissions NOT_COMPUTED; 0.92 rejected.

## Data access
- Accessed and checksum-verified: IEX DAM/G-DAM/RTM copy; Grid-India 15-minute mix copy.
- Read online only: CERC Market Monitoring reports 2023-24 and 2024-25.
- Not accessed: 2020 IEX prices; Grid-India mix for 2023-25; a notified Delhi solar-hour window.

## Licence and privacy
- IEX data: internal only; public outputs hold period aggregates; 15-minute curves and replay series are in the
  gitignored `results/renewable_flexibility_experiment/internal/`.
- CEEW meters: licence unverified; no per-home or meter-derived arrays are saved; bills are reported as distributions.

## Scope
- Not a validated commercial deployment. No live integration and no control of real TPDDL equipment; the modelled DT
  is not a deployed TPDDL transformer.
- Stage 11B, 11C and 11D are not formally accepted; nothing here changes their status.
