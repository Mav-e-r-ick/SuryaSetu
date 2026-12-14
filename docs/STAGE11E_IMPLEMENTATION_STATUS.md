# Stage 11E — implementation status

**Status:** IMPLEMENTED — REVIEW CONDITIONS ADDRESSED — READY FOR PROJECT-OWNER ACCEPTANCE

**REPRESENTATIVE SYNTHETIC DISTRIBUTION NETWORK — NOT AN ACTUAL TPDDL NETWORK OR FIELD-VALIDATED UTILITY MODEL**

Branches: review `review/stage11e-citywide` (baseline `829e96b` + review `cac5dac`); implementation `experiment/stage11e-citywide-optimisation` (from `cac5dac`). The experiment is additive: package `suryasetu/experiments/stage11e/`, tools `tools/s11e_*.py`, tests `tests/test_stage11e_*.py`, results `results/stage11e/`, docs `docs/STAGE11E_*.md`, one `.gitignore` line.

Cases verified: 318. Input hashes: `cities/reference_city.json` 0d0a7c563fd0…, `cities/reference_city_reliability.json` 85b15b0a1933…, `feeders/s4b_head_tight.json` b9ecc363fcc7…, `iex_csv` e27d6f291bf8….

## Phase record

| Phase | What was inspected / changed | Files | Result |
|---|---|---|---|
| A review | baseline, branches, tags, city/feeder/sector/reliability/econ/PPT-BCE-01 code | docs/STAGE11E_INDEPENDENT_REVIEW.md | 1 documentation discrepancy (ac26780 is the 11C closeout); 8 findings, none blocking |
| B inventory | every node, transformer, facility, DER and switching object | suryasetu/experiments/stage11e/network.py, inputs.py; results/stage11e/*inventory*.json | 10 transformers, 1 primary substation, 1 consumer substation |
| C hierarchy | added SS-1-BUS, IND-1-SS, IND-1-TX1, 11 buses (SYNTHETIC, A11E-01…06) | network.py, assumptions.py | every facility load has a transformer and a feeder path |
| D transformer model | kVA x pf proxy, IEC 60076-7 thermal (ONAN, A11E-08), losses NOT_MODELLED | accounting.py (thermal), transformer_inventory.json | SS-1 thermal NOT_COMPUTED |
| E accounting | leaf -> transformer -> feeder -> SS-1 aggregation; limits at every rated asset, both directions | network.py, cityopt.py | no double counting (leaf-only) |
| F stop gate | 23 topology items + 12 mutation classes | tests/test_stage11e_topology.py | 30 tests pass; gate PASSED before any city optimisation was reported |
| G sector inventory | 408 homes by DT, 5 facilities, PV, BESS | results/stage11e/city_inventory*.json | 234 homes with 419 controllable devices; 0 depot vehicles present 09-17 |
| H-L optimisation | individual, sector, 14 pairs, groups A-G, S0-S8 (P-DAM, P-TOD, P-FLAT, congested S1_head), Shapley (128 LPs), Pareto, replay, sensitivity | cityopt.py, tools/s11e_run.py | every case re-checked by the project verifier for stores, terminal >= unmanaged, EV, SoC and protected loads; network loading computed and reported (not asserted by `verify`) |
| M commercial | wholesale / retail / society ledgers; programme and BESS daily equivalents | commercial.py | NPV/BCR/payback/annual NOT_COMPUTED |
| N reliability | outage scope of every transformer/feeder; TIE-12 transfer under S0/S6/S8 | network.py; full_city.json | outage scope matches the Stage 11B GridModel; S6 makes the hospital tie transfer infeasible |
| O national | residential component per DT, ASSUMED derating | national_scaling.json | conditional illustration only |
| P-Q outputs/tests | envelopes, privacy scan, 23 + 22 tests | tests/test_stage11e_city.py | see below |

## Review-condition corrections (branch `fix/stage11e-review-conditions`, parent `b0ef67c`)

The independent review S11E-D10 of `b0ef67c` returned **B — ACCEPT WITH CONDITIONS** (0 critical, 1 major, 7
moderate, 4 minor, 6 observations). This branch addresses the conditions; it has **not** been re-reviewed, and the
stage is **not formally accepted**. Resolution of every finding: `docs/STAGE11E_INDEPENDENT_REVIEW_RESOLUTION.md`.

- The reviewed outputs in `results/stage11e/` are unchanged (hashes recorded in `results/stage11e_corrected/manifest.json`).
- Corrections are separate, versioned outputs in `results/stage11e_corrected/` (`tools/s11e_correct.py`): commercial
  perspectives without the BESS double count, restoration reserve detail (TIE-12 and PF-1), coordination conventions,
  zero-margin assets, national costs, energy decomposition.
- `tools/s11e_run.py` now uses the corrected commercial calculation and refuses to overwrite `results/stage11e`
  unless an explicit `--out` directory is given.
- **The full-city economic schedule is not automatically restoration-feasible.** No resilience or restoration claim is
  made; a transferable-load reserve or post-fault recourse is a prerequisite for any pilot.
- Corrected S6 figures: operating benefit net of wear ₹7,815/day; society resource-value upper bound ₹2,361/day-eq.;
  DISCOM position upper bound −₹744/day-eq. (facility programme costs NOT_COMPUTED). None is profit.

## Tests and verification (5 Dec 2026)

**Command:** `python -m pytest -q tests` (Python 3, scipy HiGHS; `data/external` and Engine 2 caches present).
**Result:** **495 passed**, 0 failed, 0 skipped, 722.9 s — 442 existing + 30 topology (`tests/test_stage11e_topology.py`) + 23 city (`tests/test_stage11e_city.py`).

| Check | Result |
|---|---|
| Topology stop gate (61 structural checks) | PASSED before any city optimisation was reported |
| Cases re-checked by the project verifier (`accounting.verify`) | 318, all passed for stores re-simulated, terminal ≥ unmanaged, EV energy, BESS SoC and protected loads. **Network limits are not asserted by `verify`** (its network item is recorded as passed and only reports overloads, `accounting.py` L127–130); network loading and overloads are computed and reported by `metrics`/`check_limits`. The independent review (S11E-D10) rebuilt the aggregation and checked all 318 cases, including the network, with 0 issues |
| Reproducibility | two full runs: all 114 public result files byte-identical (wall-clock timings kept internal) |
| Historical outputs | `test_23_historical_outputs_unchanged` runs `git diff --quiet 829e96b` on the listed result directories only (stage11c, stage11c_corrected, stage11, stage11d, city, renewable_flexibility_experiment) against the working tree; it is not a commit-level proof for every historical file. Separately (and in the independent review's git comparison): all 438 pre-11E tracked files under results/, suryasetu/, tests/, tools/, cities/, docs/ unchanged (plus one appended `.gitignore` block); tags and other branches unchanged |
| Privacy | every public JSON passes the scan (no per-home arrays, no residential 15-min series, no IEX curves) |

**Brief items → tests.** Topology 1–23: `test_01`…`test_23` in the topology file (1 homes, 2 populations, 3 DT paths, 4–7 facility transformers and paths, 8 duplicate IDs, 9 relationships, 10–12 aggregation, 13 loading, 14 pf, 15–17 transformer/feeder/substation enforcement, 18–19 outage scope incl. agreement with the Stage 11B GridModel, 20 tie, 21 rebound, 22 no silent overload, 23 history). Phase Q 1–24: `test_01`…`test_23` in the city file plus the topology file.

**Planted faults detected** (by the listed tests; this is not a claim that every topology fault is detected — see the stop-gate limitations in `docs/STAGE11E_TOPOLOGY_VALIDATION.md`): missing transformer; duplicate transformer ID; disconnected facility; missing feeder relationship; facility load directly on the SS-1 busbar; transformer / feeder / substation overload; incorrect pf; outage affecting an unrelated asset; illegal tie transfers (undeclared tie, node outside the section, onto the faulted feeder, over capacity); new daytime rebound; omitted residential DT; duplicated household; omitted facility; shifted hospital critical load; violated water service; EV charged after departure; exceeded BESS SoC; depleted stored energy counted as saving; retail and wholesale prices mixed; transformer/feeder/substation constraints bypassed (network switched off).

## Remaining blockers

None for the experiment. Open engineering items are listed in `docs/STAGE11E_LIMITATIONS.md` (notably: no restoration-reserve constraint; facility programme costs unknown; IND-1 supply arrangement unresolved).


## Review-condition correction checks (branch `fix/stage11e-review-conditions`)

| Check | Result |
|---|---|
| Targeted tests `tests/test_stage11e_review_conditions.py` | 14 passed (society upper bound; no wear/annualised BESS double count; DISCOM bridge; facility NOT_COMPUTED; restoration warning; tie and PF-1 blocks; coordination labelled convention-dependent; both zero-margin assets; national costs; test-scope wording; reviewed outputs unchanged; runner refuses to overwrite `results/stage11e`; F01–F18 register) |
| Stage 11E suite (`tests/test_stage11e_*.py`) | 67 passed (14 + 30 + 23), 27 s |
| Full project suite | not re-run: changes are confined to Stage 11E files (the runner, the Stage 11E commercial module, a new correction tool, docs); the reviewed 495-test result (independently reproduced by S11E-D10) is unaffected |
| Focused commercial audit | plain-arithmetic recomputation of all 7 commercial cases from the reviewed `commercial_results.json`: society, DISCOM and operating figures match `results/stage11e_corrected/commercial_reconciliation.json` to ≤ 1e-4 ₹; original net + double-counted wear = corrected society figure |
| Reproduction | S6 and S8 re-solved by `tools/s11e_correct.py` reproduce the committed SS-1 peaks (checked to 1e-3 kW) before any corrected figure is written |
| Reviewed outputs | all `results/stage11e/` hashes unchanged (recorded in the corrected manifest; `git diff b0ef67c -- results/stage11e` empty) |
