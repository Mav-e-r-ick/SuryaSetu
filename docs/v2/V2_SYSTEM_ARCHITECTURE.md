# System architecture (V2)

![overall](diagrams/v2_overall.png)

## Components

| Layer | Module(s) | V2 change |
|---|---|---|
| API | `suryasetu/platform/app.py` (FastAPI, 64 routes, port 8096) | +22 routes: studio, network, integrations, admin, pricing, provenance, modify |
| Persistence | `db.py` (SQLite, JSON columns, additive `MIGRATIONS`) | `api_keys` table; `measurements.processing` column |
| Security | `security.py` (PBKDF2 passwords, hashed session tokens, role permissions, consent) | API-key check (SHA-256, scope, audit on denial) in `app._api_key` |
| Quality | `quality.py` | reused by the MDMS adapter |
| Forecasting | `forecasting.py` | unchanged |
| Optimisation | `scheduler.py` (site MILP, HiGHS) | strategy records add export / load / battery series |
| Recommendations | `recommend.py` | plan contribution, export opportunity cost, condition, risk, approval, no-action, readable windows |
| Automation | `automation.py` (eight gates, simulated devices) | overnight windows (`in_window`, `rec_inside_window`) |
| Tariffs | `balance.py`, `config/tariffs.json` | ToD windows wrap midnight; two REPORTED UP tariffs |
| Service | `service.py` | `tomorrow` series, `modify_recommendation`, no-action |
| Studio | `studio.py` | new: controls → inputs, sandbox DB, 10-step day, DISCOM stored-run selector |
| Network | `network.py` | new: hierarchy, F-2 seeding, risk score, feeder view, compare, auditable report |
| AMI | `ami.py` | new: contract, mode B sample, ingest with mapping, VEE, processing history, health |
| Provenance | `provenance.py` | new: 12 classes, legacy mapping |
| Pricing | `pricing.py` | new: user-input-only unit economics |
| UI | `web/platform/` (`index.html`, `app.js`, `charts.js`, `app.css`, `studio.html`, `studio.js`) | studio page; 8 new views; chart gaps |
| Offline tool | `tools/platform_feeder.py` | new: runs the unchanged feeder engine for F-2 → `results/platform/feeder_fdr2.json` |

## Engine boundary

The platform calls the production engines; it never edits them. The feeder run takes about 4 minutes, so the API
serves its stored result and labels it SIMULATED. The proposed two-tier engine fix was **not** applied.

## Modes

`execution_mode` on every command is `simulation`; `hil` and `live` exist in the schema check but have no code path.
Integration mode is B (demonstration) and is shown on every page banner and on `/api/health`.

## Diagrams
- [Physical network](diagrams/v2_physical_network.png) · [AMI/HES/MDMS](diagrams/v2_ami_hes_mdms.png) ·
  [Data flow](diagrams/v2_data_flow.png) · [Consumer to DISCOM](diagrams/v2_consumer_to_discom.png) ·
  [Control plane](diagrams/v2_control_plane.png) · [Security](diagrams/v2_security.png) · [ER](diagrams/v2_er.png) ·
  [Multi-DT](diagrams/v2_multi_dt.png) · [Deployment](diagrams/v2_deployment.png)
