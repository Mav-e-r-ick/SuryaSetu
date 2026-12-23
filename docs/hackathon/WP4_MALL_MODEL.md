# WP4 — Mall HVAC and flexibility model

**Labels.**
- Sites: SYNTHETIC (Surya300 malls SITE-281 … SITE-290).
- Weather: REAL_PUBLIC (NASA POWER reanalysis grid cells for Mumbai, not a station).
- Building parameters: published benchmarks where a source is named, ASSUMED otherwise.

No real mall was measured, so nothing here is evidence of how a real mall would respond.

## What changed

| Piece | Where |
|---|---|
| Mall zone and plant model | `suryasetu/sites/mall.py` |
| The planner's mall chiller plant is that model: the zone temperature rows, the plant curve and optional chilled-water storage | `suryasetu/product/planner.py`: `_mall_plant`, `mall_usual` |
| End-of-day rule for every chiller asset: the zone ends no warmer than usual (nothing borrowed from tomorrow) | `suryasetu/product/planner.py` |
| Business workspace: one "chiller plant" asset per mall, with chilled-water pumps and tower fans folded in | `suryasetu/s300/business_plan.py`: `mall_assets` |
| Irradiance and humidity reach the planner from the forecast | `suryasetu/core/site_optimiser.py`: `context()` |
| Mumbai weather: the fetch tool, the fetch script and the loader | `tools/fetch_nasa_power.py`, `data/fetch_data.sh`, `suryasetu/realdata.py`: `mumbai_weather()` |
| Assumptions A-MALL-01 … 15 | `data/catalogue/ASSUMPTIONS_REGISTER.csv` |
| Sources WP4-W01, W02 and WP4-R01 … R04 | `data/catalogue/DATA_SOURCE_REGISTER.csv` |
| Tests (15) | `tests/test_mall_model.py` |

## The model

**Zone.** One first-order RC zone per mall, stepped exactly every 15 minutes:

$T_{t+1} = a_t T_t + c_t - d_t\,Q^{s}_t$, with $a_t = e^{-UA_t\,\Delta t / C}$.

This is the exponential form of $T_{t+1} = \alpha T_t + (1-\alpha)(T^{out}_t + R\,Q^{int}_t - R\,\mathrm{COP}_t P_t)$, with $R = 1/UA_t$.

| Symbol | Meaning | Value | Source |
|---|---|---|---|
| C | Effective heat capacity | 165 kJ/(m² K) × floor area | ISO/FDIS 13790:2007 Table 12, class Medium (A-MALL-03) |
| UA | Envelope conductance | calibrated per mall, 141–250 kW/K | fitted to the Surya300 package load (A-MALL-13, SYNTHETIC) |
| UA (outdoor air) | Ventilation while open | 3.8 L/s per person + 0.3 L/s per m² | ASHRAE 62.1 Table 6-1, mall common areas (A-MALL-05) |
| Q<sup>int</sup> | Occupant gains | 73 W sensible per person | HVAC Systems Design Handbook, after ASHRAE (A-MALL-04) |
| Q<sup>int</sup> | Occupancy profile | 30 % at opening rising to 100 % in the evening, 50 % at closing | ASSUMED (A-MALL-08) |
| Q<sup>int</sup> | Non-HVAC electric load released into the zone | 80 % | ASSUMED (A-MALL-09) |
| Q<sup>int</sup> | Solar gains | 0.01 m² effective aperture per m² of floor, on GHI | ASSUMED (A-MALL-10) |
| — | Comfort band while open | 23.0–25.5 °C | ASSUMED (A-MALL-01) |
| — | Usual set-point | 24 °C, from opening to closing | BEE default set-point for room ACs, used as a reference (A-MALL-02) |

The occupancy profile's points lie on an 11-hour day and are stretched to each mall's opening hours.

**Latent load.**
- Sources: occupants at 59 W each, plus outdoor-air moisture above 24 °C and 55 % RH (A-MALL-04, A-MALL-11).
- The plant removes it whenever the mall is open. It is not flexible.
- It needs humidity data, so the package days, which have none, carry only the occupant part.

**Plant.**
- Rated cooling = the Surya300 chiller rating × COP 5.4. This COP is ASSUMED and has not been checked against ECBC 2017 (A-MALL-06).
- Part-load COP / rated COP is 1.20 at 25 % load, 1.18 at 50 %, 1.10 at 75 % and 1.00 at 100 % (A-MALL-07).
- The electric curve is convex and piecewise linear, so the optimiser holds it exactly as "power ≥ each line". A test checks that the maximum of the lines equals the curve.
- Chilled-water pumps and tower fans are folded into the plant in proportion to it.

**Storage.** Chilled-water storage is optional:
- capacity in kWh and charge or discharge rate in kW;
- a standing loss of 0.5 % per hour (A-MALL-14);
- it must end the day at least as full as it began.

None of the Surya300 malls has storage, so it is tested on a generated mall.

**Base load.** Lighting, escalators and tenants form a non-flexible 96-interval profile: the package's mean load minus the model's usual plant power. It is clipped at zero.

**Weather (A-MALL-15).** NASA POWER hourly data, converted UTC → IST and interpolated in time to 15 minutes. Mumbai (Santacruz, 72.85 E) sits on the boundary between two MERRA-2 cells, so the loader takes an equal mix of them.

| Weather | Monthly-mean RMSE against JMA Santacruz normals | Mean daily range | April mean daily max |
|---|---|---|---|
| Inland cell (19.0 N 73.125 E, 97 m) | 2.26 °C | 10.7 °C | 40.5 °C |
| Coastal cell (19.0 N 72.5 E, sea) | 0.47 °C | 1.7 °C | 29.2 °C |
| Equal mix (used) | 1.23 °C | 6.1 °C | 34.8 °C |

The coastal cell fits monthly means best, but its daily range is that of open sea. The JMA page does not state its normal period, and 2024–26 are single years, not normals.

**Solar.** `platform/solar.py` (pvlib path) runs with the mall's PV size from Surya300, clipped at the inverter. In the Business workspace the zone's solar gains use the irradiance implied by the solar P50 forecast, because the package has no irradiance forecast.

## Calibration to the Surya300 malls (SYNTHETIC)

For each mall, UA is found by bisection: the usual plant's response to outdoor temperature during opening hours must equal the package load's response. The non-HVAC profile then absorbs the rest. The fit uses package days 2026-03-02 … 03-29.

| Mall | Area m² | Open | Chiller kWe | Plant kWe | UA kW/K | τ closed h | Slope (package / model), kW/K | Residual RMSE, kW | Base load min–max, kW |
|---|---|---|---|---|---|---|---|---|---|
| SITE-281 | 28,673 | 11–22 | 975 | 1,176 | 172 | 7.6 | 42.2 / 42.2 | 134.6 | 266–1,012 |
| SITE-282 | 27,680 | 10–21 | 941 | 1,135 | 217 | 5.8 | 50.8 / 50.8 | 129.7 | 465–1,001 |
| SITE-283 | 23,604 | 9–23 | 803 | 968 | 187 | 5.8 | 44.7 / 44.7 | 120.2 | 397–833 |
| SITE-284 | 32,926 | 9–21 | 1,119 | 1,350 | 221 | 6.8 | 55.5 / 55.5 | 173.5 | 557–1,223 |
| SITE-285 | 33,293 | 10–23 | 1,132 | 1,365 | 250 | 6.1 | 57.0 / 57.0 | 167.1 | 567–1,168 |
| SITE-286 | 33,526 | 9–22 | 1,140 | 1,375 | 244 | 6.3 | 60.8 / 60.8 | 149.9 | 550–1,187 |
| SITE-287 | 32,915 | 11–22 | 1,119 | 1,350 | 247 | 6.1 | 59.1 / 59.1 | 162.8 | 358–1,163 |
| SITE-288 | 20,805 | 9–22 | 707 | 853 | 180 | 5.3 | 44.7 / 44.7 | 102.3 | 349–714 |
| SITE-289 | 18,337 | 9–23 | 623 | 752 | 141 | 6.0 | 33.6 / 33.6 | 90.1 | 303–627 |
| SITE-290 | 30,470 | 10–21 | 1,036 | 1,249 | 236 | 5.9 | 54.8 / 54.8 | 133.3 | 512–1,071 |

The residual RMSE is the day-to-day variation of the package load around the fitted model, and the mean residual is below 0.25 kW. The fit only says the model can reproduce the synthetic package. It is not a validation against a real building.

## In the optimiser

- **Exact zone.** The plant's cooling output, its electric power and the zone temperature are MILP variables. Each temperature step is the model's own step, and a test re-simulates the plan with the model to within 0.02 °C.
- **Comfort.** While the mall is open, the zone stays in the band. Where usual operation itself leaves the band, the plan may be no worse than usual at that interval.
- **Comfort-neutral by default.** Over opening hours the plan's mean temperature may not exceed usual operation's, so flexibility comes from timing (pre-cooling, coasting) and not from a set-point change. The policy `comfort_band` lets the plan run anywhere in the band; the energy that saves is reported as avoided and labelled "a set-point change".
- **Nothing borrowed.** At midnight the zone is no warmer than under usual operation. This rule now applies to every chiller asset in the planner (split ACs keep their 0.5 °C allowance).
- **Energy accounting.** Shifted = min(energy added, energy removed). Avoided = what was removed beyond what was added. They are reported separately: shifted energy is never called saved, and CO₂ (WP5) is counted on avoided energy only.
- **Flexibility envelope.** The constraint the optimiser sees is the zone itself, not a fixed kW figure. The envelope table shows how many kW can be cut, for how long, from the hottest settled interval before the band binds, with and without 3 h of pre-cooling:

  | SITE-281, 2026-03-20, from 16:45 | 10 % (68 kW) | 25 % (171 kW) | 50 % (341 kW) | 75 % (512 kW) | 100 % (682 kW) |
  |---|---|---|---|---|---|
  | as is | 315 min (to closing) | 180 min | 75 min | 45 min | 30 min |
  | pre-cooled | 315 min (to closing) | 255 min | 120 min | 75 min | 60 min |

**Business plans, 2026-03-20 (package day; SYNTHETIC; MERC TPC-D tariff).** All ten are FEASIBLE and the mean open-hours temperature is unchanged.

| Mall | Plant kWh, usual → plan | Shifted kWh | Avoided kWh | Site plan saving, P50 |
|---|---|---|---|---|
| SITE-281 | 6,896 → 6,767 | 1,314 | 129 | ₹2,554 |
| SITE-282 | 7,661 → 7,558 | 1,295 | 103 | ₹2,143 |
| SITE-283 | 7,203 → 7,152 | 901 | 50 | ₹2,155 |
| SITE-284 | 8,669 → 8,618 | 863 | 52 | ₹2,060 |
| SITE-285 | 9,597 → 9,471 | 1,478 | 126 | ₹3,398 |
| SITE-286 | 9,458 → 9,414 | 1,220 | 44 | ₹2,587 |
| SITE-287 | 8,859 → 8,711 | 1,409 | 148 | ₹3,208 |
| SITE-288 | 6,464 → 6,418 | 756 | 46 | ₹1,772 |
| SITE-289 | 5,452 → 5,421 | 723 | 30 | ₹1,648 |
| SITE-290 | 8,323 → 8,212 | 1,391 | 112 | ₹2,327 |

The saving covers all of the site's flexible assets. In these package replays it is indicative only: the avoided plant energy comes mostly from pre-cooling replacing the morning pull-down, which exists in the model and not in the package load (see the limits below).

## Usual operation on Mumbai weather, Apr 2025 – Mar 2026

This is a model run, not a measurement: usual control, NASA POWER equal-mix weather, the zone carried over from day to day.

| Mall | Above 25.5 °C in the first 2 h after opening | Above 25.5 °C later in the day | Hottest settled temperature | Plant energy, MWh/yr |
|---|---|---|---|---|
| SITE-281 | 45.2 % | 0.55 % | 26.9 °C | 2,309 |
| SITE-282 | 41.8 % | 0.69 % | 27.0 °C | 2,430 |
| SITE-283 | 30.9 % | 0.01 % | 25.7 °C | 2,419 |
| SITE-284 | 33.1 % | 0 | 25.5 °C | 2,935 |
| SITE-285 | 39.3 % | 0.29 % | 26.7 °C | 3,180 |
| SITE-286 | 31.0 % | 0 | 25.5 °C | 3,178 |
| SITE-287 | 46.7 % | 1.32 % | 27.7 °C | 2,812 |
| SITE-288 | 33.6 % | 0.05 % | 26.0 °C | 2,087 |
| SITE-289 | 29.6 % | 0.01 % | 25.5 °C | 1,842 |
| SITE-290 | 41.7 % | 0.62 % | 26.9 °C | 2,647 |

Once settled, the plants hold the band except on the hottest pre-monsoon afternoons at the five malls with the least spare capacity. The morning exceedance is the pull-down described below.

## Limits (state these with any number above)

1. **Opening pull-down.**
   - The model's usual control starts at opening, as the package load does.
   - Overnight, 80 % of the closed-hours load (about 250–570 kW) warms the zone to about 27 °C, so the plant runs flat out for 1–2 h after opening.
   - The package load has no such surge. The calibration absorbs it as a dip in the fitted base load at opening.
   - So in package replays, part of the plan's avoided energy and saving comes from pre-cooling a spike that exists only in the model.
   - In the WP5 backtest the model is the truth on both sides, so the comparison is consistent. Still, a usual baseline with an early start (for example 1 h) should be reported as a sensitivity, so the savings are not measured against a weak baseline.
2. **Comfort is averaged.** Comfort-neutral means the same mean open-hours temperature. A plan can pre-cool the hot morning and run warmer, though inside the band, later in the day.
3. **COP not verified.** The chiller COP (5.4) and the part-load curve are ASSUMED. ECBC 2017 Table 5-1 was not read because the BEE manual PDF was too large to fetch, and a copy supplied by the user would settle it.
4. **No humidity on package days.** Outdoor-air latent load is absent on package days and present on Mumbai weather days.
5. **Weather is grid-cell reanalysis.** It is not a station record. The equal mix is a choice, and its sensitivities (coastal only, inland only) are registered.
6. **No shape check against a real building.** The optional check against Building Data Genome 2 needs a download that is not on the approved list. It has not been done and needs permission first.
7. **Re-plan uses the modelled zone.** It does not ingest a measured zone temperature. That arrives with the BMS simulators in WP7.
8. **Pumps and fans** are proportional to the chiller plant and have no separate curve.
9. **One zone per mall.** There is no separate common-area and tenant zone, and the occupancy profile is the same every day.
