# Data dictionary (V2 additions)

The full V1 dictionary is `docs/platform/DATA_DICTIONARY.md`; this file lists what V2 adds or changes.

## Tables

| Table / column | Type | Meaning | Rule |
|---|---|---|---|
| `measurements.processing` | TEXT (JSON list) | ordered processing steps for a stored row (e.g. `mdms:<source>:<batch hash>`, `vee:ESTIMATED`, `kWh/interval -> kW`, `quality:GOOD`) | additive migration applied idempotently at start-up; NULL for V1 rows |
| `api_keys.id` | TEXT | key id | |
| `api_keys.name` | TEXT | label chosen by the admin | |
| `api_keys.org_id` | TEXT | owning organisation | optional |
| `api_keys.scope` | TEXT | permitted action, e.g. `mdms:ingest` | checked on every use |
| `api_keys.key_hash` | TEXT UNIQUE | SHA-256 of the key | plaintext never stored or listed |
| `api_keys.created_by / created_at` | TEXT / REAL | admin and time | |
| `api_keys.revoked_at / last_used` | REAL | revocation and last use | revoked keys → 403 |
| `connectors` row `con_mdms` | | MDMS adapter state; `json.health` holds last batch, latency, missing %, mapping errors | mode `mock` in mode B |
| `network_units`, `feeders`, `transformers` rows `fd_f2`, `dt_f2_01..03` | | feeder F-2 and its DTs; `json.engine_id` = DT id in the feeder engine | seeded by `network.seed_feeder2` |

## MDMS export fields (contract)

| Field | Unit | Required | Notes |
|---|---|---|---|
| consumer_id | – | optional | pseudonymous in mode B |
| meter_id | – | yes | must map to a `meters` row |
| interval_start | ISO 8601 local | yes | stored as `%Y-%m-%dT%H:%M:%S` |
| interval_min | min | yes | only 15 accepted |
| import_kwh | kWh per interval | yes | net (import − export) × 4 → kW |
| export_kwh | kWh per interval | optional | |
| voltage_v, current_a, demand_kw, power_factor | V, A, kW, – | optional | stored only when present |
| vee_status | VALID / ESTIMATED / EDITED / MISSING | yes | ESTIMATED and EDITED become quality ESTIMATED |
| event_code | – | optional | kept in processing history |

## Recommendation JSON (new keys)

`plan_contribution_rs`, `export_given_up_kwh`, `export_opportunity_cost_rs`, `identified_condition`,
`supporting_data`, `risk`, `approval_required`, `usual_window` (now readable; "all day" when the device runs in every
block), `alternative` ("a fixed timer at …" or "keep the usual time"), `modified_by_customer`.
No-action record: `status = no_action`, `model = none`, `expected_saving_rs = 0`.

## Plan response `tomorrow` block

`pv_p10, pv_p50, pv_p90, demand_baseline, demand_optimised, import_optimised, export_optimised, battery_optimised`
(96 values each, kW) and `labels`.

## Tariffs added (`config/tariffs.json`)

| Id | Category | Content | Class |
|---|---|---|---|
| UP-LMV1-REPORTED | residential | fixed ₹110/kW/month; ₹5.50 ≤150 kWh, ₹6.00 151–300, ₹6.50 >300; no ToD; net metering 2.5 ASSUMED | REPORTED (PVVNL FY2023-24 notice; UPERC kept tariffs unchanged for FY2025-26 and FY2026-27 per press) |
| UP-CI-TOD-REPORTED | industrial | ToD ×0.85 07–16 h, ×1.15 19–02 h; energy 7.3 and demand 300 ASSUMED; gross metering 3.0 | ToD REPORTED, rates ASSUMED |
