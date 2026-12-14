# Stage 11: implementation status

**Branch:** `stage11`, started at audit commit `44e137f`. `city-poc-for-review` is untouched at `b9cf91e`, and every historical tag is unchanged.

| Stage | Status |
|---|---|
| 11A | Audit and plan: done (`44e137f`) |
| **11B** | **Grid reliability and resilience: implemented; closure audit done (4 Dec 2026); submitted for acceptance (not formally accepted)** |
| **11C** | **Customer choice, consent, feasibility: original submission `d2e9e73` reviewed NOT READY; corrected revision `6a4f32d` reviewed B with conditions; final-fix revision `1dec8f4` independently reviewed B (accept with conditions); documentation conditions closed on `stage11c-closeout`; READY FOR FORMAL PROJECT-OWNER ACCEPTANCE, not formally accepted** (`docs/STAGE11C_ACCEPTANCE_AND_LIMITATIONS_RECORD.md`) |
| 11D–11H | **Not authorised, not started** |
| Stage 4D | For review |
| Stage 4E | Deferred (`docs/STAGE4E_DEFERRED_ITEMS.md`) |

## Stage 11B definition of done

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | City PoC remains reproducible | DONE | City PoC files and results untouched; `tests/test_city*.py` pass |
| 2 | Existing 217 tests pass | DONE | Full suite **257 passed** (217 existing + 8 supply + 32 reliability), 563 s |
| 3 | New reliability tests pass | DONE | `tests/test_grid_reliability.py` 32/32; `tests/test_supply_availability.py` 8/8 |
| 4 | FDR-01 adapter bit-identical | DONE | `tests/test_city_adapter.py` passes in the full suite |
| 5 | Component availability represented | DONE | `grid_reliability.Component`: six states, validated transitions, history |
| 6 | Fault tracing identifies the correct customers | DONE | Tracing tests (DT, feeder, branch/lateral, dedicated HT, substation) |
| 7 | PF-1/PF-2 tie under declared capacity | DONE | R2b: hospital transferred after 45 min, depot rejected (675 kW > 360 kW tie); upstream-limit test; no parallel operation |
| 8 | Hospital DG within declared assumptions | DONE | Rating, 15 s start (momentary record), fuel curve and tank; exhaustion at 17:00 in R6 |
| 9 | Battery backup follows grid-forming restrictions | DONE | BESS-1 grid-following: no backup (reported). BESS-H1 (hypothetical, R6b only) within power, energy and reserve |
| 10 | Engine 2 supply availability affects service | DONE | R3/R4: no draw while unsupplied; AC comfort debt, unserved metered service and base energy recorded; coordinated re-plans at restoration |
| 11 | Default path bit-identical | DONE | Supply absent / `None` / all-True tests; 217 existing tests |
| 12 | Restoration follows explicit rules | DONE | Event sequence per scenario; rule tests |
| 13 | Interruption records auditable | DONE | Records with every required field, written to `results/stage11/reliability/*.json` |
| 14 | Metrics independently recalculated | DONE | `tools/audit_reliability.py`: **14/14 runs clean**; `reliability_metrics.audit` in tests |
| 15 | R1–R4, R6 execute reproducibly | DONE | **All 14 scenario/method runs re-executed and identical** (canonical hashes); Engine 2 reuse validated bit for bit (`results/stage11/closure/reproducibility.json`). The 3 Dec check covered 8 of 14 (`results/stage11/audit/reproducibility.json`). |
| 16 | Real data sources and assumptions registered | DONE | 35 sources and 30 assumptions (`data/catalogue/`) |
| 17 | Limitations report complete | DONE | `docs/STAGE11_LIMITATIONS.md` |
| 18 | No unsupported reliability or protection claims | DONE | Metrics labelled scenario-level; EENS not computed; no protection or switching validation claimed |

## Scope notes

These are reported as limitations, not hidden:
- Sector plans are **not re-optimised after a fault**; event-driven re-planning is 11E.
- There is **no cold-load pickup**.
- **Momentary grid interruptions** are not resolvable at 15-minute resolution.
- **EENS / annual indices** are not computed: there is no probability model.
- The **reference city is not selected**; a preliminary matrix is in `docs/STAGE11_DATA_AVAILABILITY_ASSESSMENT.md` for approval.
- **CEA CO₂ v22.0 values were not retrieved**; v20.0 is recorded.

## Runs and compute (Stage 11B)

| Item | Value |
|---|---|
| `tools/reliability_run.py` (7 scenarios × 2 methods) | 534 s wall, **527 s process CPU (~0.15 CPU-h)** |
| Engine 2 coordinated runs | 3 runs (no-fault, R3, R4), about 175 s each |
| Other scenarios | Under 1 s each (no-fault Engine 2 run reused: identical inputs, FDR-01 not affected) |
| Reproducibility re-runs | About 6 min |
| Full test suite | 563 s |
| Total simulation and test CPU in 11B | about 0.5 CPU-h, well under the 3.3 CPU-h ceiling |

## Commands

```
python tools/reliability_run.py          # results/stage11/reliability/
python tools/audit_reliability.py        # results/stage11/audit/audit_report.json
python tools/reliability_report.py       # docs/STAGE11B_SCENARIO_RELIABILITY_REPORT.md
python -m pytest -q tests
```

## Documents

- `docs/STAGE11_RELIABILITY_MODEL.md`: network diagram, connectivity table, tie schematic, formulas
- `docs/STAGE11B_SCENARIO_RELIABILITY_REPORT.md`: generated; scenario metrics, fault-tracing example, interruption timeline, hospital backup, service consequences
- `docs/STAGE11_SYSTEM_ARCHITECTURE.md`
- `docs/STAGE11_LIMITATIONS.md`
- `docs/STAGE11_DATA_AVAILABILITY_ASSESSMENT.md`: data-quality matrix and preliminary city-selection matrix
- `docs/STAGE11_DATA_PROVENANCE_AND_LICENSING.md`
- `docs/STAGE11B_RELIABILITY_RESEARCH_NOTES.md`
- `docs/STAGE4E_DEFERRED_ITEMS.md` (updated)

## Closure audit (4 December 2026)

Full detail is in `docs/STAGE11B_CLOSURE_AUDIT.md` (generated) and `results/stage11/closure/`, produced by `tools/stage11b_closure_audit.py`.

| Check | Result |
|---|---|
| Denominator | N_T = 413 = 408 modelled households (DT-01 200, DT-02 128, DT-03 80; synthetic population from 84 meters) + 5 facility sites counted as one connection entity each. Metrics relabelled **modelled connection-entity-weighted scenario indices**; no weights invented. |
| Reproducibility | 14/14 identical; Engine 2 reuse valid for both methods. |
| Depot EVs (R1) | No vehicle on site at 14:00. Vans arrive during the outage and wait 9–12 blocks; all 16 receive their full requirement after 22:00. 16/16 ready because of the scenario timing, with no accounting gap. |
| Hospital | Energy balance closes (error 0). DG power within rating; fuel recomputed equals fuel reported; battery 304 kWh = 320 kWh drawn × 0.95, stops at reserve. 100 % critical availability is energy-based on the essential bus, while discretionary loads breach their service (reported). |
| Comfort | Absolute, no-fault, outage increment, unmanaged, and households over 1 K·h reported per run. Coordination's control-induced 349.6 K·h (48 homes) is reported alongside. |
| Accounting | Every record's ENS recomputed from the counterfactual and backup with no differences; momentary events excluded; tie transfer within tie (261/360 kW) and PF-1 (872/990 kW) on expected loads, no realised PF-1 overload. |
| Defects | No calculation defect found. Documentation corrected: metric weighting label, comfort reporting (control-induced use and increments), changeover energy note, reproducibility scope. An output-neutral audit hook was added to `reliability_sim` (`self.last`). |
| Compute | Closure audit 632 s process CPU. Stage 11B total about 0.7 CPU-h. |
