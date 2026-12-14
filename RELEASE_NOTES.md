# Release notes — SuryaSetu final submission version

**Version:** submission candidate 1 (8 December 2026)
**Branch:** `feature/suryasetu-product-experience`
**Base commit:** `394f44d`
**Public copy:** published on 14 December 2026 to `github.com/Mav-e-r-ick/suryasetu` as a single-commit snapshot (see `docs/submission/PUBLICATION_REVIEW.md`).
**State of the development repository:** release changes are **not committed** and **not pushed**, pending review of this change list and
`docs/submission/SUBMISSION_READINESS_REPORT.md`.

**Nature of the release:** a simulation and decision-support prototype on a historical-data-driven representative
distribution-network simulation. No live control, physical twin, real customers or utility deployment.

## 1. What the submission contains

| Area | Content |
|---|---|
| Product | Website with seven areas over two separate datasets; FastAPI backend; joint LP in standard and feasibility-first modes |
| Demonstration | Stage 13 plan, the modelled customer's decision, feasibility, procurement, rewards, carbon, non-delivery; run `2bdbb2a7df23e367` |
| Evidence | Stage reports 1–14, results files, independent review records, backend-generated demonstration values |
| Documentation | README and nine top-level documents, business case, judge pack, status register, publication review, readiness report |
| Presentation | `docs/submission/SuryaSetu_Final_Submission_Deck.pptx` (a new draft; the original deck is unmodified) |

## 2. Commits on this line (most recent first)

| Commit | Date | Content |
|---|---|---|
| `394f44d` | 2026-12-06 | Customer scheduling and feasibility experience (Stage 13 website) |
| `3c0a0d4` | 2026-12-06 | Feasibility-first customer flexibility planning (Stage 13 backend) |
| `8f3b37f` | 2026-12-06 | Renewable & market website area, `/api/re` endpoints |
| `0510fb3` | 2026-12-06 | Stage 12 renewable and market layer |
| `b92bcac`, `93f9318` | 2026-12-06 | Simulation Studio |
| `7dde788` … `449ea6c` | 2026-12-05/06 | Product website |
| `718d2bc`, `34ed5fc` | 2026-12-05 | Full-site demonstrator |
| `998d83f`, `b0ef67c` | earlier | Stage 11E and its review conditions |

## 3. Uncommitted changes in this release (for review)

**Product fixes (no change to the engine, optimiser or stored results):**

| File | Change |
|---|---|
| `suryasetu/experiments/fullsite/studio.py` | New status AT LIMIT for an asset exactly at its limit. OVERLOAD only above it. New `exceed_blocks` counts intervals above the limit by more than 0.001 kW. |
| `web/suryasetu/sim.js` | Map and legend use AT LIMIT; the reliability page counts overloaded intervals with `exceed_blocks` |
| `web/suryasetu/stage13.js` | Air conditioner advice note made consistent with the displayed schedule |
| `data/fetch_data.sh` | Each data repository pinned to the exact commit used (upstream had removed the weather files) |
| `tools/results_md.py`, `RESULTS.md` | Scope note at the top of the generated prototype ledger |

**New tools and tests:**

| File | Purpose |
|---|---|
| `tools/judge_demo.py` | Reproduces the judge demonstration through the backend and writes `results/submission/demo_results.json` and `docs/judge/DEMO_RESULTS.md` |
| `tools/judge_screenshots.py` | Captures the judge screenshots from a running server |
| `tools/build_submission_deck.js` | Builds the submission deck from the backend files |
| `tests/test_submission.py` | At-limit labelling; judge run reproducibility; one run across views |
| `suryasetu/provenance.py`, `tools/history_manifest.py`, `results/provenance/history_manifest.json` | History checks (results unchanged since reviewed commits) work in a copy without git history, using recorded blob hashes; with history they use git as before |

**Documentation:**

| File | Change |
|---|---|
| `README.md` | Rewritten |
| `docs/PROTOTYPE_README_OCT2026.md` | The previous README, moved and marked historical |
| `docs/PROJECT_OVERVIEW.md`, `DATA_AND_PROVENANCE.md`, `METHODOLOGY.md`, `RESULTS_AND_FINDINGS.md`, `ASSUMPTIONS_AND_LIMITATIONS.md`, `USER_GUIDE.md`, `API_AND_ARCHITECTURE.md`, `BUSINESS_CASE.md` | New |
| `docs/judge/` | `JUDGE_DEMO_SCRIPT.md`, `DEMO_SCENARIO.json`, `DEMO_RESULTS.md`, `DEMO_LIMITATIONS.md`, `SCREENSHOT_INDEX.md`, `screenshots/` |
| `docs/submission/` | `PROJECT_STATUS_REGISTER.md`, `PUBLICATION_REVIEW.md`, `SUBMISSION_READINESS_REPORT.md`, the deck |
| `RELEASE_NOTES.md` | This file |

**Carried over, uncommitted from earlier stages:**

| Stage | Files |
|---|---|
| Stage 14 historical transformer evidence | `suryasetu/experiments/stage14/`, `tests/test_stage14.py`, `results/stage14/`, `docs/STAGE14_TRANSFORMER_EVIDENCE.md`, `docs/stage14_figures/`, `.gitignore` entry for `results/stage14_cache/` |
| Stage 14B metadata extract | `research/stage14b/raw_public/neem_survey_appliances.json` |

**Suggested commits** (not yet made):
1. `fix: label binding network limits separately from overloads; pin data sources`
2. `feat: add historical transformer evidence audit (Stage 14)`
3. `docs: submission documentation, judge demonstration pack and deck`

## 4. Tests

| Run | Result |
|---|---|
| Full regression suite (`python -m pytest -q tests`) | **614 passed, 0 failed, 0 skipped**, 15 min 22 s |
| Submission tests (`tests/test_submission.py`) | 4 passed |
| Website, Stage 13, market and browser subset after the final front-end changes | 95 passed, 0 failed |
| Every website page, desktop 1,360 px and mobile 390 px | 33 of 33 pages at each width: no errors, no overflow, no empty cards |
| Clean copy of the release tree with freshly fetched pinned data | Judge run reproduced; 789 of 789 values identical; website starts; Stage 13 backend tests 20 passed |
| `git diff --check` | clean |
| Historical results | unchanged (no tracked file under `results/` modified) |

## 5. Known limitations

See `docs/ASSUMPTIONS_AND_LIMITATIONS.md`. In brief:
- the network is synthetic;
- appliances are modelled;
- participation (88 %) and delivery are assumed;
- one reference day, with non-contemporaneous prices;
- no AC power flow;
- carbon estimates are not marginal;
- no trading profit, NPV or annual value;
- no physical transformer, live control or deployment.

The repository history contains restricted data and must not be published publicly as it stands
(`docs/submission/PUBLICATION_REVIEW.md`).
