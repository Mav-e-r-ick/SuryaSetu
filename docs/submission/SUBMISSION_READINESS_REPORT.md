# Submission readiness report

**Date:** 8 December 2026
**Reference state:** branch `feature/suryasetu-product-experience`, HEAD `394f44d`, plus the uncommitted changes listed in
`RELEASE_NOTES.md` §3.
**Pushed:** nothing. **Committed in this task:** nothing. Commits wait for review of the change list and this report.

## Verdict: READY WITH MINOR CONDITIONS

The product, the evidence and the documentation are consistent and reproducible. The judge demonstration was reproduced
from a clean copy of the release tree with identical results. Two conditions remain before submission (§M); the third, the publication route, was resolved on 14 December 2026.
None of them needs new features, new models or new analysis.

---

## A. Project status

SuryaSetu is a working decision-support prototype. It runs a joint optimisation on a **historical-data-driven
representative distribution-network simulation** and shows the consequences on consistent pages for:
- the network;
- procurement;
- customers;
- carbon.

The authoritative capability register (18 items) is `PROJECT_STATUS_REGISTER.md`:

| Status | Items |
|---|---|
| Implemented and tested | 4, 5, 6, 7, 14 |
| Implemented — modelled | 3, 8–13, 15, 16 |
| Synthetic / assumed | 1 |
| Historical replay | 2 |
| Partially implemented | 17 (digital twin) and 18 (hardware) |

Stage 13 is committed (`3c0a0d4`, `394f44d`). Stage 14 is complete but uncommitted. Stage 14B stopped at the metadata stage
and downloaded nothing.

## B. Product functionality

| Check | Result |
|---|---|
| Every page renders, desktop 1,360 px | 33 of 33 pages; no JavaScript errors; no empty cards or blank charts; no "undefined" or "NaN" text; no horizontal overflow |
| Every page renders, mobile 390 px | 33 of 33 pages; no overflow or errors |
| One run drives every page | The household, DISCOM, procurement and impact endpoints all return the judge run `2bdbb2a7df23e367`; the browser context bar shows it on every area |
| Judge flow, steps 1–18 | Completed in the browser; screenshots in `docs/judge/screenshots/` |
| Customer decision changes the backend run | Accept moves the active run from `435bc0ee21aaf4c7` to `2bdbb2a7df23e367` |
| DT #4417 recorded replay kept separate | Yes; labelled on every page; withheld in public-safe mode |

**Defects found and fixed in this task** (both materially affected comprehension of the demonstration):

| Defect | Fix |
|---|---|
| In the feasible plan, FDR-01 sits exactly at its limit (a binding constraint). The City map, asset panel and Grid Reliability page labelled it "OVERLOAD" in red and counted 23 "overloaded intervals", contradicting the FEASIBLE status and the 0 kWh overload. | `studio.status` and `sim.js` now distinguish **AT LIMIT** (within 0.0001 % of the limit; the plan tolerance is 0.001 kW) from **OVERLOAD**. The reliability page counts intervals above the limit separately (`exceed_blocks`) and still reports the at-or-above count. The engine and optimiser are unchanged. New tests in `tests/test_submission.py`. |
| The customer app said "no beneficial move … your normal schedule stays" for the air conditioner, while showing a recommended schedule that differs slightly | The note now explains that only small adjustments within the comfort band remain and evening energy is unchanged |

## C. Technical evidence

- **Full regression suite:** **614 passed, 0 failed, 0 skipped** (15 min 22 s), run after the studio label fix. It covers the product website, Stage 13, the renewable and market layer, Stage 14 and the desktop (1,360 px) and mobile (390 px) browser journeys.
- **New submission tests:** `tests/test_submission.py`, **4 passed**. After the final colour and label changes in `core.js`, `sim.js`, `impact.js` and `ops.js`, the website, Stage 13, market and browser subset was rerun: **95 passed, 0 failed**. One intermediate failure of `test_historical_results_untouched` was caused by temporary index entries from the whitespace check; it passed once they were removed.
- `git diff --check`: clean on tracked changes; no trailing whitespace in new text files.
- **Historical results:** unchanged. `git status` shows no modified or deleted tracked file under `results/`. The engine, optimiser, Stage 11E and remarket code are unchanged. The standard-mode run ID `482bb8275807a2ff` and its 29.35 kWh overload are reproduced (tested).

The judge values are produced by the backend (`tools/judge_demo.py` → `results/submission/demo_results.json` →
`docs/judge/DEMO_RESULTS.md`); none is typed by hand. Independent reviews from earlier stages (Stage 11E, Stage 12,
Stage 13) are recorded in their reports.

## D. Business-case evidence

`docs/BUSINESS_CASE.md` preserves every original figure:
- per transformer: 45 kW, 110.25 kWh/day, ₹1,65,375 gross, ≈9.4 months;
- ten-transformer pilot: ₹12 lakh, ₹16.5 lakh;
- national: 4.5 GW, 3.3075 TWh, ₹1,653.75 crore, ₹1,200 crore, ₹120 crore, 3.04 Mt.

All are labelled as pitch hypotheses. The deck-sized engine experiment (PPT-BCE-01) is set beside them; it is a separate
experiment, not the city simulation. **Finding:** the direction of the case holds, but its size does not at the deck's
assumptions. Flexible kW per home, the effective spread and the payback are all less favourable. The original PowerPoint
is unmodified (SHA-256 `ec5824dc…dcd69`, verified).

## E. Digital-twin classification

The system is a **historical-data-driven representative distribution-network simulation** (Stage 14: class 3 of 4).

**Disclosed throughout:**
- no physical transformer identification;
- no verified household-to-transformer mapping;
- no measured transformer-side validation;
- no live connection;
- no physical relay;
- no utility deployment.

The digital-twin objective is kept as a development goal. Its next requirement is transformer-side measurement.

## F. Data-source and licence review

See `DATA_AND_PROVENANCE.md` and `PUBLICATION_REVIEW.md`.

**Restrictions:**
- **CEEW meters:** CC0 1.0, verified on Harvard Dataverse on 14 December 2026. Single-household views stay withheld in public-safe mode as a privacy courtesy.
- **IEX prices:** the compiling repository forbids public distribution; curves stay internal.
- **Grid-India archive:** licence not re-verified.

**Fixed in this task:** the data fetch script now pins each upstream repository to the exact commit used. Upstream
`MYTH-09/IEMS_CC` had removed the NASA POWER weather files, so an unpinned clean checkout failed. With pinning it
reproduces exactly.

**Material finding:** the baseline commit `c47fc52` already contains one recorded household's meter series and bills, a
96-interval IEX price curve and an IEX snapshot (in `results/p_demo.json`, `results/relay_schedules_meena.json`,
`dashboard/console.html` and `results/p_data.json`). The repository history must therefore not be published publicly as
it stands (§L).

## G. Customer adoption and procurement risk

- **88 % participation** is an ASSUMED SCENARIO, the smallest at which FDR-01 has zero overload.
  - Only AC and EV flexibility reaches the late-evening overload. Pumps do not.
  - BESS-1 sits on PF-1, beside FDR-01, so it cannot relieve it.
- **Lower delivery:**
  - at R25 the overload returns to 65.6 kWh;
  - with accept-but-fail it returns to 93.3 kWh, and the market-position benefit becomes −₹395/day with 1,607 kWh
    bought in the RTM.

The product states that it cannot guarantee participation and invents no reserve.

## H. Carbon and environmental claims

Two methods are reported side by side, with their methodologies and reference dates:
- **Average factor:** CEA v21, 0.710 tCO₂/MWh, giving +1.2 kg/day.
- **Time-specific grid mix:** Grid-India, 20 June 2026, giving −147 kg/day.

Neither is called marginal. Avoided curtailment is not claimed (NOT COMPUTED). The pitch's 3 Mt figure is labelled an
upper bound on a rejected method.

## I. Website quality

- **Theme:** the white, green and saffron theme is preserved.
- **Scope:** no redesign.
- **Labels:** units, reference dates and "non-contemporaneous" labels are present on every market page.
- **Screenshots:** stage screenshots in `docs/product_screenshots/` are dated records from earlier stages. Some of them
  (Stage 13 numbers 70, 71, 76, 78) predate the AT LIMIT fix. The current judge set is `docs/judge/screenshots/`.

**Remaining presentation risk:** the same first name, "Meena", is used for the recorded DT #4417 household and for the
modelled household. Both are labelled clearly on every page.

## J. Documentation completeness

| Required | File |
|---|---|
| README | `README.md` (rewritten; the October README is kept as `docs/PROTOTYPE_README_OCT2026.md`) |
| Project overview | `docs/PROJECT_OVERVIEW.md` |
| Data and provenance | `docs/DATA_AND_PROVENANCE.md` |
| Methodology | `docs/METHODOLOGY.md` |
| Results and findings | `docs/RESULTS_AND_FINDINGS.md` |
| Assumptions and limitations | `docs/ASSUMPTIONS_AND_LIMITATIONS.md` |
| User guide | `docs/USER_GUIDE.md` |
| API and architecture | `docs/API_AND_ARCHITECTURE.md` |
| Release notes | `RELEASE_NOTES.md` |
| Business case | `docs/BUSINESS_CASE.md` |
| Judge pack | `docs/judge/` (script, scenario, results, limitations, screenshot index) |
| Status register, publication review | `docs/submission/` |

Detailed stage reports are unchanged. `RESULTS.md` gained a generated scope note.

## K. Presentation and demonstration readiness

- **Deck:** `docs/submission/SuryaSetu_Final_Submission_Deck.pptx`, 12 slides, following the required narrative. It uses
  real screenshots, carries a source note on every slide and takes its numbers from the backend files.
- **Demonstration:**
  - the script is executable step by step;
  - run IDs and values are reproducible;
  - reset and repeat steps are documented;
  - the backup recording plan is written, but **the recording has not been made**.

## L. GitHub publication readiness

| Route | Status |
|---|---|
| Private repository shared with judges | Ready once the changes are committed |
| Public repository | Published as a curated snapshot without history at `github.com/Mav-e-r-ick/suryasetu` (see the update at the top of `PUBLICATION_REVIEW.md`) |

**Clean-checkout test.** The release tree was copied without caches, run outputs or data, then:
1. `bash data/fetch_data.sh` fetched the pinned public data;
2. `python tools/judge_demo.py` reproduced run `2bdbb2a7df23e367`;
3. all 789 values were identical to the working copy.

The website also started from that copy and served the Stage 13 configuration. The Stage 13 backend tests passed there: 20 passed, with 3 deselected (the browser and git-history tests).

---

## M. Outstanding issues

| # | Issue | Classification |
|---|---|---|
| 1 | Review and commit the release changes (§3 of `RELEASE_NOTES.md`), including the uncommitted Stage 14 work, in logical commits. Nothing is committed yet by instruction. | **Mandatory before submission** |
| 2 | Record the backup demonstration video (`docs/judge/DEMO_LIMITATIONS.md` §3) | **Mandatory before submission** |
| 3 | Publication route. **Done on 14 December 2026:** a curated public snapshot without history was published to `github.com/Mav-e-r-ick/suryasetu` (IEX curves as hourly means; CEEW data confirmed CC0). This working repository's history is still not to be pushed publicly. | Resolved |
| 4 | Same first name for the recorded and the modelled household | Important but acceptable limitation (labelled on every page) |
| 5 | Older stage screenshots predate the AT LIMIT label fix | Important but acceptable limitation (dated records; the judge set is current) |
| 6 | IEX data compiled by a third party marked "not for public distribution" | Important but acceptable limitation (the public repository carries hourly means only) |
| 7 | 88 % participation assumed; delivery simulated | Important but acceptable limitation (disclosed on every relevant page) |
| 8 | One reference day; no annual value, NPV or trading profit | Important but acceptable limitation |
| 9 | No AC power flow, voltage or protection model | Future development |
| 10 | Transformer-side measurement and meter-to-transformer mapping for a calibrated twin | Future development |
| 11 | Appliance-level Indian data (iAWE, RESIDE-AC, IRES identified; downloads not approved) | Future development |
| 12 | Live integration: relays, DLMS meters, OpenADR / ADMS-DERMS with a utility | Future development |
| 13 | Restoration-aware scheduling (the Stage 11E price-optimal schedule compromises the TIE-12 transfer) | Future development |
