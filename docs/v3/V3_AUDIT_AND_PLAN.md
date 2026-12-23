# V3 internal audit and implementation plan (engineering record)

| Existing capability | Defect or improvement | Evidence / reason | Change | Acceptance test |
|---|---|---|---|---|
| Earlier product site (web/suryasetu, full-site backend) with the target design system | Separate from the V2 platform; "LIVE BACKEND" chips could be read as live data; run IDs and "Judge journey" in the main UI | screenshots of port 8095 | One server; V3 UI copied from it; chips read "MODELLED"; run IDs only in tooltips; journeys A–F | `test_ui_has_no_developer_artefacts`; Playwright |
| V2 platform (customers, automation, studio, network) | Not reachable from the product site | two ports, two UIs | routes merged; operating-day studio and network pages in V3 UI; V2 UI at `/platform` | `test_server_serves_all_layers` |
| Equipment templates (19 kinds) | No process-level industrial knowledge; one generic "process line" | brief §4 | 54-entry library with classes, limits, control, evidence | `test_library_*` |
| C&I personas (2 sites) | Commercial and industrial not differentiated by building type or sector | brief §8 | 13 facility cases (6 commercial, 6 industrial, 1 home) on the existing MILP | `test_case_physics_and_constraints` |
| Flexibility inventory (3 tiers) | Funnel lacked economic, scheduled, delivered, verified stages; kW/kWh mixed risk | brief §4.4 | 7-stage funnel, kWh and kW separate, verified = none without metering | `test_funnel_tiers_monotone_and_units_separate` |
| Site objective | Bill-optimal plans can raise evening import (cement) | case results | DISCOM evening signal variant; cost to the site shown as incentive needed | `test_network_signal_reduces_evening_import_at_a_cost` |
| HVAC comfort penalty (₹50/K·h) | Too weak for large plants: plans traded comfort for money | office plan 83 K·h before fix | penalty scaled with thermal plant size via new optional `weights` pass-through | comfort check in case tests |
| Forecast validation (Stage 4C/4D, platform) | No single benchmark vs simple baselines across series | brief §6 | chronological benchmark, 6 models, 5 series, leakage tests | `test_features_use_only_past_days`, `test_imputation_uses_training_period_only` |
| Source documentation | No register of Indian datasets with access status | brief §3 | 22-source register, suitability matrix, research report | `test_source_register_fields` |
| Phone layout | page scrolled sideways at 400 px | Playwright | tables scroll inside panels | Playwright scrollWidth = 400 |
