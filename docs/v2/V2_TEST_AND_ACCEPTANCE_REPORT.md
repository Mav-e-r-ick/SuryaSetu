# Test and acceptance report (V2)

Run on 17 Dec 2026 at commit `6b0d634` (clean working tree), Python 3, Linux, 2 CPU cores.

## Full regression
`python -m pytest tests experiments -q` → **695 passed, 5 skipped, 0 failed** in 13 min 08 s.
Baseline before V2 (Phase 0): 675 passed, 1 failed, 5 skipped. The one failure was the git-status guard
`test_only_experiment_folder_changed`, tripped because the new feeder result was being written while the suite ran;
the tree was clean when the run began. Rerun after V2 on a clean tree: the guard passes.
The 5 skips are the same data-dependent skips as V1 (unchanged reason text). No test was removed, skipped or relaxed
to obtain this result. One existing assertion was updated with a documented reason:
`test_tariff_selection_and_tod` now expects the new `UP-LMV1-REPORTED` residential tariff in the UP list.

## New tests (`tests/test_platform_v2.py`, 19)
| Area | Tests |
|---|---|
| Windows | daytime / overnight `in_window`; profile-based `rec_inside_window`; overnight standing permission covers an overnight EV and not an evening one; empty window refused |
| Tariffs | ToD wraps midnight (19:00 and 01:00 peak, 02:00 normal, 10:00 solar); reported residential tariff has no ToD and a PVVNL source |
| Provenance | nine required classes present; legacy labels classify |
| Pricing | every input required; churn bounds; negative refused; hand-checked case; warning when the customer is worse off; route returns 422 / label |
| Studio | controls change results; manual = 0; cloudy lowers PV; invalid control and segment → 422; outage blocks every command; DISCOM selector returns different stored runs |
| Network | head peak = max of coincident series; sum of peaks ≥ head; over-limit count (±1 for 3-dp rounding); honest verdict; what-if 1000 kVA clears; ranking monotone; customer 403 |
| Report | SHA-256 verifies over the body; audit entry written |
| MDMS | mapping error reported; ESTIMATED flags; mode B stored as SYNTHETIC with processing; DISCOM user 403 |
| API keys | valid key 200; wrong key 403; plaintext never listed; revoked key 403 |
| Plan | Tomorrow series 96 points, P10 ≤ P90; modify to 12:00 accepted, 20:00 refused with window message; no-action record |

Platform suites alone: `tests/test_platform.py` + `tests/test_platform_v2.py` → 58 passed.

## Browser acceptance (Playwright, `tools/v2_uiflow.js`)
| Check | Result |
|---|---|
| Studio, 5 segments, step / complete / reset | 10 steps (sites), 9 (DISCOM/SLDC); KPIs as in the spec |
| Studio stress, play/pause, manual | −₹1.25 measured; pause stops on the current step; manual 0 executed |
| Meena Tomorrow + modify | chart drawn; 12:00 accepted ("₹3.49 for this device"); 20:00 refused |
| DISCOM network, compare, what-if, report | charts drawn; what-if 400 kVA → 0 intervals; report hash shown |
| Pricing | empty → refused with list of missing inputs; filled → KPIs |
| Admin AMI, keys, models, DQ, support, audit | ingest report; key shown once (36 chars) and revoked |
| Page errors | none |
| API ≥ 400 | two, both deliberate validation checks (modify outside window; empty pricing) |

The V1 click-through (`tools/v1_uiflow.js`) was re-run against the V2 app: every persona view and action button,
0 page errors, 0 API responses ≥ 400, mobile width 400 px with no horizontal scroll.

## Acceptance against the brief
| Phase | Status |
|---|---|
| 0 Baseline | done (above) |
| 1 Audit + backlog | `V2_IMPLEMENTATION_BACKLOG.md` (27 items, 20 done) |
| 2 Demo Studio | done; all controls drive the engines; DISCOM uses stored runs (stated) |
| 3 Consumer | done except a separate onboarding wizard (V1 onboarding reused) |
| 4 DISCOM multi-DT | done with the feeder engine; SLDC informational |
| 5 AMI/HES/MDMS | mode B done; mode A blocked on a data agreement |
| 6 C&I workflows | V1 C&I flows plus studio commercial and industrial cases |
| 7 Business | GTM, pricing calculator (no invented prices), competitors |
| 8 Quality and release | this report; handover A–O |
| Admin functions | integration health, API credentials, data-quality alerts, consent records, audit logs, model versions, simulation configuration, customer support: done. Organisation, site and user-permission management: read-only / seeded; no create UI (backlog V2-022) |
