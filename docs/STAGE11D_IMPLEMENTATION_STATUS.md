# Stage 11D: implementation status

**Status: IMPLEMENTED — READY FOR INDEPENDENT REVIEW — NOT YET FORMALLY ACCEPTED**

| | |
|---|---|
| Branch | `stage11d` |
| Parent | `stage11c-closeout` @ `ac26780` |
| Scope | D0–D8. D9 (representative days) is deferred. Stages 11E–11H have not been started. |
| Reference geography | Delhi NCT. Utility context: TPDDL, North/North-West Delhi. Delhi-contextualised synthetic city simulation. |
| Upstream | Stage 11B is closure-audited and not formally accepted. Stage 11C had an independent review with verdict B (accept with conditions); formal acceptance by the owner has not been recorded. Both are used as provisional, reviewed scenario-level inputs. |
| Independent review of 11D | **Not yet performed** |

## Owner decisions applied

| Decision | Applied as |
|---|---|
| Q1 | Delhi NCT, with TPDDL context |
| Q2 | P-IEX is internal only (`results/stage11d/internal/`, gitignored) |
| Q3 | Aggregates, cohorts (n ≥ 5) and counts only |
| Q4 | DISCOM-funded devices in the base case; customer-funded as a variant |
| Q5 | Utility-owned battery (route A) in the base case; contracted battery (route B) as a variant |
| Q6 | No carbon price; tCO₂ only |
| Q7 | D9 is deferred |
| Q8 | Stage 11C is not recorded as accepted |

## Deliverables

| Area | Files |
|---|---|
| Registers (D0) | `data/catalogue/ECONOMIC_PARAMETERS.csv` (42 parameters)<br>`data/catalogue/CITY_CONTEXT_DATA_REGISTER.csv` (17 sources)<br>Rows appended to `DATA_SOURCE_REGISTER.csv` (S11-D01..D13, DCX-*) and `ASSUMPTIONS_REGISTER.csv` (A11-50..58)<br>`cities/economic_scenarios.json` |
| Package (D1–D7) | `suryasetu/econ/`: `params`, `tariffs`, `inputs`, `physical`, `flows`, `ledgers`, `bess`, `programme`, `emissions`, `reliability_value`, `capacity`, `appraisal`, `sensitivity`, `reconcile`, `schema`, `city_context` |
| Tools | `tools/econ_export.py`, `econ_run.py`, `econ_audit.py`, `city_context_audit.py`, `econ_report.py` |
| Tests | `tests/test_stage11d_econ.py`, `test_stage11d_context.py`, `test_stage11d_mutations.py` |
| Results | `results/stage11d/` with `manifest.json`, `econ_11g.json`, `inputs/`, `context/`, `scenarios/` (29 public JSON: 11 normal-operation cases × P-FLAT/P-TOD + 7 reliability; 11 P-IEX files internal and uncommitted), `reports/summary.json`, `audits/` |
| Docs | `STAGE11D_ECONOMIC_ARCHITECTURE.md`, `STAGE11D_ACCOUNTING_RULES.md`, `STAGE11D_DELHI_CONTEXT_AND_DATA.md`, `STAGE11D_LIMITATIONS.md`, `STAGE11D_ECONOMIC_REPORT.md` (generated), and this file |

No existing source, test, configuration or result file was modified. The changes to existing files are:
- appended rows in two catalogue registers;
- one `.gitignore` entry.

## Verification

See "Verification results" below. Note: the results commit message `ccd424e` says "41 scenario files"; the correct count is 29 public files plus 11 internal ones.

## Verification results (5 Dec 2026)

**Environment:** `data/external` and the git-ignored historical caches were present.

| Check | Result |
|---|---|
| New Stage 11D tests | 49 passed: 30 econ, 12 context and 7 mutation tests (one mutation test covers two planted faults) |
| Full suite `python -m pytest -q tests` | **404 passed** (355 existing + 49 new), 0 failed, 0 skipped, 678 s |
| Export hash gate | All 7 Stage 11C cases reproduce the committed canonical hashes, and both attribution rows match `comparison.json` |
| Export reproducibility | Two independent export runs: the 10 aggregate files are byte-identical |
| Economic run reproducibility | Two runs at the same clean commit: canonical outputs hash and every per-file hash identical |
| Independent economic audit (`tools/econ_audit.py`) | 163 recomputations, 0 findings |
| City-context audit | 17 sources; 3 local datasets checksum-verified; 0 findings |
| Reconciliation | All 15 checks pass in every scenario file. The zero-participation identity holds exactly (0.0). |
| Historical integrity | `results/stage11c*`, `results/stage11/` and all Stage 11B/11C source and test files are unchanged. 15 tags and 8 earlier branches are unchanged. |

**Mutation checks** (each fault is planted, then detected):
1. one side of a transfer removed;
2. an incentive counted as a societal benefit;
3. a retail tariff used as a procurement price;
4. a scenario day multiplied by 365;
5. the legacy 0.92 emission factor;
6. a per-home record written;
7. an IEX curve in a public output;
8. Mathura/Bareilly meters labelled as Delhi data;
9. estimated traffic classed as measured;
10. synthetic topology labelled as TPDDL;
11. a verified claim made without a checksum.

**Test failures:** none.

## Remaining material defects

None known.

## Non-blocking limitations

See `docs/STAGE11D_LIMITATIONS.md`.
