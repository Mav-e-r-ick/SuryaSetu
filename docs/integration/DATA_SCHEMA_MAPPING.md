# Surya300 → SuryaSetu data-schema mapping

Every table is read read-only from `S300-28-balanced/suryasetu.duckdb`, which has a single `run_id`, `S300-28-balanced`.

- **Timestamps.** `ts` is the IST interval start (inclusive); the interval ends 15 minutes later.
- **Units.** Power is mean kW, kvar or kVA over the interval. Energy in kWh = kW × 0.25.

## Masters

| Application field | Source | Notes |
|---|---|---|
| Site ID, display, category | `site_master.site_id, display, category` | Home 280, Mall 10, Office 9, Fertiliser 1 |
| Consumer, meter | `site_master.consumer_id, meter_id` | Simulated 15-min interval meter |
| Network path | `site_master.bank_id, feeder_id` + `supply_points.substation_id, receiving_id, division_id, circle_id, discom_id, region, city` | Parent links are `network.parent_id`. No connection is invented |
| Fictional coordinates | `site_master.x_km, y_km, bank_x, bank_y` | Local plane. Drawn on a square-root radial scale in the Explorer |
| Consent / participation | `site_master.approved` | ASSUMED. Run inputs can opt out or mark equipment unavailable |
| Tariff, demand charge, contract | `site_master.tariff_inr_kwh, monthly_inr_kw, limit_kw` | ASSUMED |
| Battery | `site_master.battery_kwh` | Simulated storage, separate from moved job energy |
| PV system | `pv_installations.dc_kwp, ac_kw, export_limit_kw, modules, tilt_deg, azimuth_deg` | 112 rows. A missing row means no PV |
| Equipment and eligible job | `operating_envelope` (`equipment` + availability, safety rule, cost) | Exactly one eligible job per site: duration, usual start (`baseline_hour`), kW |
| Nodes | `network` (39 rows: 24 banks, 11 feeders, 3 stations, GRID-001) | Firm kVA, units, rating, design peak |
| Asset units, line screen, condition | `asset_register`, `line_review`, `work_orders` | Condition and work orders are simulated |
| Plant transformers and costs | `plant_transformers`, `plant_costs` | ASSUMED / MODELLED |

## Interval facts used by the engine and views

| Application series | Source column | Engine use |
|---|---|---|
| Demand (simulated actual) | `meter_intervals.load_kw` | Base demand |
| PV available AC (before curtailment) | `meter_intervals.pv_kw` | Generation (× stress factor) |
| Theoretical flexible block | `flexibility.theoretical_kw` | `b` |
| Day-ahead demand d50 | `day_ahead.d50` | Scheduling forecast `q` |
| Day-ahead PV pv50 | `day_ahead.pv50` | Scheduling forecast |
| d10/d90, pv10/pv90, reserves | `day_ahead` | Recomputed with the package rules for each run (equal to stored for the reference run) |
| Weather, forecast issue | `weather` | Thermal proxy ambient, replay labels |
| Node series | `node_intervals`, `forecast_totals`, `thermal_screen` | Reproduced by the engine (tests compare them) |
| SLDC aggregate | view `sldc` (GRID-001) | Reproduced by the engine. No site detail |
| Plant process | `process_balance` / `plant_schedule`, `plant_circuits`, `equipment_schedule` | Process balance is recomputed from the packing schedule |

## Results reproduced from the data (not read as constants)

| Quantity | Stored | Engine (reference run) |
|---|---|---|
| Shifted / recovered energy | 44,111.1 kWh | 44,111.1 kWh |
| Grid peak change | 674.90 kW | 674.90 kW |
| DISCOM net cash (28 d, base) | −₹45,711.42 | −₹45,711.42 |
| DISCOM break-even need | ₹660,979.21 / yr | ₹660,979.21 / yr |
| 36 stored batch rows | `batch-*/comparison.csv` | max abs difference about 1e-11 |
| Thermal proxy | `thermal_screen` | max abs difference about 1e-11 °C |

## Internal contract

- **Units.** Power is in kW, kvar or kVA, and energy in kWh or MWh. The two are never mixed.
- **Flexibility stages.** Theoretical ≥ technical ≥ approved ≥ selected ≥ scheduled ≥ delivered. The stages are never summed. Rebound is the same energy consumed elsewhere in the day.
- **Verified delivery.** Always `null` / "not available", because the package has no independent execution evidence.
- **Money.** Amounts are INR. Incentives and fees are transfers. The SLDC value is illustrative.
