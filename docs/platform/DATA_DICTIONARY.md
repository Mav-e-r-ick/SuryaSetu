# Data dictionary

Units: kW (power), kWh (energy), ₹ (rupees), °C, K·h (kelvin-hours outside a comfort band), block = 15 minutes (96 per
day, block 0 = 00:00). Times are local (Asia/Kolkata). JSON columns are listed with their main keys.

## Core tables

| Table.column | Type | Unit / values | Description |
|---|---|---|---|
| transformers.rating_kva | real | kVA | Nameplate rating (DT-01: 160) |
| transformers.power_factor | real | — | Used to convert kVA to kW (DT-01: 0.8 → 128 kW) |
| transformers.operating_threshold_pct | real | % | Loading above which GRD-1 fires (default 80) |
| customers.segment | text | residential / commercial / industrial | |
| customers.tariff_id | text | e.g. UP-IL-RES | Tariff from `config/tariffs.json` (ASSUMED) |
| customer_pii.* | text | — | Legal name, phone, address, consumer number. Never returned to DISCOM or SLDC roles. |
| sites.connection_kw | real | kW | Sanctioned load (fixed charge basis) |
| sites.contract_demand_kva | real | kVA | C&I hard import limit and demand-charge basis |
| sites.solar_status | text | none / existing / planned | |
| sites.json.pv | object | kwp, tilt, azimuth, lat, lon, inverter | PV system |
| sites.json.production | object | units_per_day, unit, shift | Industrial production (ASSUMED in the demo) |
| assets.kind | text | template id | One of 19 templates (`assets.CATALOGUE`) |
| assets.params.values | object | template fields | e.g. power_kw, window_from_h, need_kwh |
| assets.params.data_class | object | field → USER_ENTERED / ESTIMATED | |
| assets.critical | int | 0/1 | 1 = never scheduled or switched |
| assets.controller | text | relay, smart_plug, smart_appliance, ocpp_charger, inverter_bms, ac_controller, bms, plc_gateway, or empty | Empty = recommendation only |
| measurements.quantity | text | consumption_kw, import_kw, export_kw, pv_kw, dt_load_kw | |
| measurements.value | real | kW (average over the interval) | After unit conversion |
| measurements.quality | text | GOOD / ESTIMATED / MISSING / SUSPECT / REJECTED | |
| recommendations.json | object | asset_name, text, reason, window, start_block, end_block, runtime_min, alternative, energy_shifted_kwh, evening_reduction_kwh, expected_saving_rs, saving_basis, customer_impact, confidence, confidence_reason, power_kw, profile_kw[96], options, label | |
| automation_rules.json | object | window_h [from, to], max_runtime_min, conditions[], max_power_kw, text | Standing permission |
| control_commands.json | object | type (start_at / switch_window / charging_profile / battery_schedule / setpoint_schedule), start_block, end_block, power_kw, profile_kw | |
| control_commands.result.steps | list | [step, detail] | recommendation, approval, prepare, permission, compatibility, execute, verify, notify_audit |
| flex_events.status | text | accepted (simulated) / partial (simulated) / declined | |
| transactions.kind | text | bill / reward | `verified` = 1 only for M&V-verified kWh |
| consents.purpose | text | grid_operations, settlement, aggregated_reporting, automation, research | |
| audit_log.outcome | text | ok, denied, executed, blocked_*, failed | |

## Recommendation confidence

| Grade | Rule |
|---|---|
| high | Tariff-only move, or the device's solar-hour energy fits inside the P10 solar surplus |
| medium | Fits the P50 surplus but not P10; or high with ESTIMATED device parameters |
| low | Needs more solar than the P50 surplus |

## Strategy names

| Code | Name |
|---|---|
| A | No optimisation (habitual) |
| B | Tariff-only scheduling (blind to PV) |
| C | Solar-surplus-only (flat price, no export value) |
| D | Static timer schedule |
| E | SuryaSetu intelligent scheduling (full tariff, settlement, PV forecast, rebound guard) |
