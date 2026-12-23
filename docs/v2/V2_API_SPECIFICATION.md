# API specification (V2)

Base URL `http://127.0.0.1:8096`. JSON in and out. Authentication: `Authorization: Bearer <token>` from `/api/auth/login` or `/api/auth/demo-login`; machine clients use `X-API-Key` where stated. Errors: 403 access denied (audited), 422 validation, 409 infeasible plan. OpenAPI is served by FastAPI at `/docs` and `/openapi.json`.

Total routes: 64; added in V2: 23.

## V2 routes

| Method | Path | Who | Purpose |
|---|---|---|---|
| GET | `/demo-studio` | none | Demo Studio page |
| POST | `/api/recommendations/{rid}/modify` | site owner | {start_h} → re-billed recommendation inside the device window (422 outside) |
| GET | `/api/network/tree` | discom (scope) | hierarchy circle → division → subdivision → feeder → DT with risk |
| GET | `/api/network/transformers` | discom | DTs ranked by risk; ?series=1 adds 96-point series |
| GET | `/api/network/feeders/{fid}` | discom | coincident head series, sum of peaks, diversity, verdict; ?head_kva= what-if |
| POST | `/api/network/compare` | discom | {ids} → selected DTs side by side |
| GET | `/api/business/pricing` | any signed-in user | GET fields; POST all inputs → unit economics (422 if any missing) |
| POST | `/api/business/pricing` | any signed-in user | GET fields; POST all inputs → unit economics (422 if any missing) |
| POST | `/api/network/report` | report:discom | {scope} → Markdown + SHA-256, audited |
| GET | `/api/studio/controls` | none in demo mode | control catalogue with options, defaults and help |
| POST | `/api/studio/run` | none in demo mode | run one day: {segment, controls} → steps, series, KPIs, provenance (422 on unknown control/option) |
| GET | `/api/integrations/status` | admin | mode, AMI health, adapters, connectors |
| GET | `/api/integrations/mdms/sample` | admin | labelled mode B demo export (CSV) |
| POST | `/api/integrations/mdms/ingest` | admin bearer or X-API-Key (mdms:ingest) | {csv} → per-meter report, mapping errors |
| GET | `/api/admin/api-keys` | admin | GET list (no secrets); POST {name, scope} → key shown once |
| POST | `/api/admin/api-keys` | admin | GET list (no secrets); POST {name, scope} → key shown once |
| POST | `/api/admin/api-keys/{kid}/revoke` | admin | revoke |
| GET | `/api/admin/models` | admin | model files with SHA-256 versions |
| GET | `/api/admin/simulation-config` | admin | demo day, DT-01, F-2 config, studio controls, provenance |
| GET | `/api/admin/data-quality` | admin | flags by site and alerts |
| GET | `/api/admin/consents` | admin | consent records (pseudonymous) |
| GET | `/api/admin/support/{site_id}` | admin | commands, permissions, connectors for one site |
| GET | `/api/provenance` | any signed-in user | provenance class catalogue |

## V1 routes (unchanged contract)

| Method | Path |
|---|---|
| GET | `/` |
| GET | `/static/{name}` |
| GET | `/api/demo/personas` |
| POST | `/api/auth/demo-login` |
| POST | `/api/auth/login` |
| POST | `/api/auth/logout` |
| GET | `/api/me` |
| GET | `/api/sites` |
| POST | `/api/sites` |
| GET | `/api/sites/{sid}` |
| GET | `/api/catalogue/{segment}` |
| POST | `/api/sites/{sid}/assets` |
| POST | `/api/assets/{aid}/status` |
| POST | `/api/sites/{sid}/import` |
| GET | `/api/sites/{sid}/dashboard` |
| POST | `/api/sites/{sid}/plan` |
| GET | `/api/sites/{sid}/recommendations` |
| POST | `/api/recommendations/{rid}/decision` |
| POST | `/api/recommendations/{rid}/execute` |
| GET | `/api/sites/{sid}/automation` |
| POST | `/api/sites/{sid}/rules` |
| POST | `/api/rules/{rule_id}/revoke` |
| POST | `/api/sites/{sid}/emergency-stop` |
| POST | `/api/commands/{cid}/override` |
| POST | `/api/sites/{sid}/scenarios` |
| GET | `/api/scenarios` |
| POST | `/api/sites/{sid}/economics` |
| GET | `/api/consents` |
| POST | `/api/consents` |
| GET | `/api/discom/overview` |
| GET | `/api/discom/transformers/{tid}` |
| GET | `/api/discom/report` |
| GET | `/api/discom/participation` |
| GET | `/api/discom/events` |
| POST | `/api/discom/events` |
| GET | `/api/sldc/report` |
| GET | `/api/admin/overview` |
| GET | `/api/admin/audit` |
| POST | `/api/admin/connectors/{cid}` |
| POST | `/api/admin/device-faults` |
| GET | `/api/health` |

## Example: Demo Studio

```json
POST /api/studio/run
{"segment": "residential", "controls": {"weather": "cloudy", "comms": "degraded"}}
```

Response keys: `status, segment, site, day, tariff, controls, steps[], series{hours, pv_forecast, pv_actual, pv_p10, pv_p90, load_p10, load_p50, load_p90, import_today_schedule, import_plan, import_actual, export_actual, battery}, strategies, kpis{saving_planned_rs, saving_measured_rs, evening_reduction_kwh, recommendations, executed, failed}, discom_record, provenance, notes, runtime_s`.
