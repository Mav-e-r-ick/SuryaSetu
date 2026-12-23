# Implementation backlog (V2)

Status as of 17 Dec 2026. P0 = needed for a credible pilot; P3 = optional. Complexity S/M/L.

| ID | Workstream | Feature | Existing | Change | Dependencies | Priority | Complexity | Acceptance | Tests | Status | Files |
|---|---|---|---|---|---|---|---|---|---|---|---|
| V2-001 | Studio | Demo Studio engine | V1 demo script, fixed day | controls → engine inputs; sandbox DB; 10-step day | service, scheduler, automation | P0 | L | every control changes results; outage blocks; manual = 0 | test_studio_controls_drive_results; test_studio_outage_blocks_every_command | Done | studio.py |
| V2-002 | Studio | Demo Studio UI | none | /demo-studio page; timeline, play/pause/reset/run-complete; guided text; event log; KPIs | V2-001 | P0 | M | Playwright: 5 segments, stress, manual, play/pause | tools/v2_uiflow.js | Done | web/platform/studio.html, studio.js |
| V2-003 | Studio | DISCOM/SLDC studio day | stored V1 runs | selector over stored runs + DISCOM KPIs | V2-010 | P1 | S | participation 25 vs 100 differ; KPIs match V1 | test_studio_discom_selects_stored_runs | Done | studio.py, studio.js |
| V2-004 | Consumer | Tomorrow chart | strategy chart only | PV P10–P90, demand A/E, import, export, battery | scheduler.compare series | P0 | S | 96-point series; P10 ≤ P90 | test_plan_tomorrow_series_modify_bounds_and_no_action | Done | service.py, app.js |
| V2-005 | Consumer | Recommendation fields | text, window, saving | condition, data, export cost, risk, approval, plan contribution | recommend.py | P0 | M | fields rendered; battery included via plan contribution | Playwright m01 | Done | recommend.py, app.js |
| V2-006 | Consumer | Modify time | none | re-bill inside device window; 422 outside | service.py | P1 | S | 12:00 accepted; 20:00 refused | test_plan_tomorrow_series_modify_bounds_and_no_action | Done | service.py, app.py, app.js |
| V2-007 | Consumer | No-action answer | empty list | explicit 'no change' record and card | recommend.py | P1 | S | status no_action, saving 0 | same test | Done | recommend.py |
| V2-008 | Consumer | Overnight standing permissions | window from < to only | wrap-around windows; profile-based coverage | automation.py | P0 | S | 22–06 covers overnight EV; not 18–20 | test_overnight_standing_permission_covers_overnight_ev_only | Done | automation.py |
| V2-009 | Consumer | Automation history | text step list | gate pipeline with failure colouring | V1 commands | P2 | S | visible in automation view | Playwright m03 | Done | app.js, app.css |
| V2-010 | DISCOM | Feeder F-2 run | Stage 4B engine, no platform link | offline tool → feeder_fdr2.json | feeder engine (unchanged) | P0 | M | stored result matches Stage 4B | manual comparison | Done | tools/platform_feeder.py |
| V2-011 | DISCOM | Hierarchy, risk ranking, compare | DT-01 only | network.py; tree; ranked DTs; multi-select | V2-010 | P0 | M | ranks monotone; meena 403 | test_network_head_is_coincident_not_sum_of_peaks | Done | network.py, app.js |
| V2-012 | DISCOM | Feeder head view + what-if | none | coincident head, diversity, verdict, what-if | V2-010 | P0 | M | head peak = max(series); sum of peaks ≥ head | same test | Done | network.py |
| V2-013 | DISCOM | Auditable report | report view | Markdown + SHA-256 + audit | V2-011 | P1 | S | hash verifies; audit entry | test_network_report_is_hashed_and_audited | Done | network.py |
| V2-014 | DISCOM | Events for F-2 DTs | DT-01 only | event planner accepts dt_f2_* | V2-010 | P2 | S | event accepted (simulated) | smoke test | Done | app.py |
| V2-015 | Integration | MDMS adapter (mode B) | CSV import | contract, mapping, VEE, processing history, health | quality.py, db migration | P0 | M | mapping error reported; SYNTHETIC; processing stored | test_mdms_ingest_mapping_vee_and_synthetic_label | Done | ami.py |
| V2-016 | Integration | API keys | none | hashed, scoped, revocable keys | db api_keys | P0 | S | valid 200; wrong/revoked 403 | test_api_key_scope_and_revocation | Done | app.py, db.py |
| V2-017 | Integration | Mode A connector | none | authenticated pull from a DISCOM test MDMS | data agreement (B01) | P0 | L | one week ingested, < 2 % missing | to write | Blocked | ami.py |
| V2-018 | Data | Provenance classes | 4 labels | 12 classes; catalogue route | none | P1 | S | 9 required classes present | test_provenance_classes_complete_and_classify | Done | provenance.py |
| V2-019 | Data | Reported UP tariffs; wrapped ToD | assumed tariffs | two REPORTED tariffs; midnight-wrapping ToD | balance.py | P1 | S | 19:00 and 01:00 peak; 02:00 normal | test_tod_window_wraps_midnight | Done | config/tariffs.json, balance.py |
| V2-020 | Admin | Admin views | platform, connectors, audit | AMI, keys, models, data quality, consents, support, simulation config | V2-015, V2-016 | P1 | M | all views render; no 5xx | Playwright a01–a06 | Done | app.js, app.py |
| V2-021 | Business | Pricing calculator | none | inputs-only unit economics with sensitivity | none | P1 | S | missing input 422; hand-checked case | test_pricing_* | Done | pricing.py, app.js |
| V2-022 | Business | Organisation & user management UI | seeded users only | create organisations, users, role changes | security.py | P2 | M | admin creates a DISCOM user who sees only its scope | to write | Open | app.py, app.js |
| V2-023 | Automation | HIL bench | SimulatedDevice | real controller on a bench behind `hil` mode | B02 partner | P0 | L | 100 commands, 0 unsafe states | to write | Open | automation.py, integrations.py |
| V2-024 | Forecasting | Live weather forecast | persistence of 2020 data | licensed NWP feed with source labels | licence | P1 | M | coverage report per site | to write | Open | forecasting.py |
| V2-025 | Network | Power-flow check | active power only | voltage check for pilot DTs | GIS data | P2 | L | voltage within limits reported | to write | Open | new module |
| V2-026 | Platform | Production stack | SQLite, one process | PostgreSQL, containers, backups, monitoring | hosting approval | P2 | L | restore drill passes | to write | Open | deploy/ |
| V2-027 | Engine | Two-tier engine fix | proposed, not applied | apply only with owner approval, behind a flag | owner approval | P3 | M | existing results byte-identical with flag off | regression | Not approved | engine modules |

Done: 20 of 27. Open or blocked items depend on partners, approvals or data, listed in the risk register.
