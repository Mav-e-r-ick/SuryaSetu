# Handover report: SuryaSetu platform demonstrator

Date 17 Dec 2026 · branch `platform/demonstrator` (local checkpoint commits, author Buddharatna Hingole, **not pushed**)

## A. What existed

A research-grade transformer-flexibility engine:

- the real-data DT #4417 built from 84 CEEW meters;
- the LightGBM DT forecaster;
- the rolling-horizon optimiser and the six-mode simulator;
- the IEC 60076-7 thermal model;
- approved M&V;
- feeder and city models;
- the economics layer;
- protocol encoders;
- a product website and a full-site demonstrator.

The regression stood at 613 tests passing and 5 skipped. It had no users, no database, no site onboarding, no
approvals or automation chain, and no commercial or industrial site scheduling. Details are in
`AUDIT_EXISTING_SYSTEM.md`.

## B. What was reused (unchanged)

The following are imported, not edited:

- `realdata`, `realdt`, `scenario` (`original_dt4417` scaled to 150 homes on a 160 kVA DT);
- `twin`, `simulate.run_day` (strategies A–E map to its modes);
- `forecast.DTForecaster`, `thermal.day_cycle`, `mv.verify`;
- `dlms`, `openadr`, `ocpp`, `gridfeeds`;
- the CEA v21 emission factors.

The judge run `2bdbb2a7df23e367`, all stored results and the original pitch deck are untouched.

## C. What was modified

- `.gitignore` adds `var/` (the local database and household-level demo data).
- The root `README.md` gains a "Platform demonstrator" section; nothing was removed.
- `experiments/reliability_economic_frontier/test_reliability_economic_frontier.py`: the isolation test now checks
  protected paths instead of requiring the folder to be untracked. This was done before the platform work, so that the
  experiment could be checkpointed.
- **No production-engine file was modified.** The two-tier network fix is still unapplied and awaits approval.

## D. What is new

Platform package `suryasetu/platform/`:

- `db`, `security`, `quality`;
- `balance` (three settlement modes), `solar`, `forecasting`;
- `scheduler` (settlement-exact MILP, strategies A–E, rebound guard, food-safety bands, infeasibility explanation);
- `assets` (19 templates), `flexibility`, `recommend`;
- `triggers` (24), `automation` (eight steps);
- `integrations`, `aggregation`, `economics`, `scenarios` (42);
- `demo` (DT-01, 22 steps), `seed` (personas), `service`, `app` (FastAPI).

Also new:

- `web/platform/`: the persona UI;
- `tests/test_platform.py`: 39 tests;
- `tools/platform_reports.py`;
- `results/platform/` (aggregates only);
- `docs/platform/` (31 documents, 5 diagrams, 7 figures);
- `run_platform.bat` / `.sh`.

## E. What works end to end

Residential → transformer → DISCOM:

1. Register a home and its equipment, and import meter data with quality checks.
2. Forecast tomorrow and plan A–E.
3. Review the recommendations and approve, reject or grant a standing permission.
4. Run the eight-step simulated execution; override or emergency-stop.
5. Run 42 scenarios and the investment appraisal.

At DT-01: 150 modelled homes are forecast, planned and executed with injected failures, then aggregated (peak,
rebound, hot-spot), verified (M&V) and reported to the DISCOM (events with OpenADR, programme economics) and the SLDC
(informational).

Commercial (shopping complex + clinic with critical loads) and industrial (food plant, contract demand, cold chain)
sites plan and appraise through the same API. A Playwright click-through of every persona and action button gave
**0 page errors and 0 API responses ≥ 400**.

## F. Tests run and results

- **Platform tests:** 39 passed (`tests/test_platform.py`, about 3 s), covering:
  - energy balance, settlement, bills and tariffs;
  - data quality;
  - forecasting (leakage, chronology, baselines, missing data, bands);
  - optimisation (windows, runtime, EV, battery, comfort, winter, contract demand, infeasibility, rebound);
  - automation (approval, standing boundaries, expiry, critical refusal, retries, failure, override, emergency stop,
    consent);
  - triggers (hysteresis, cooldown, permission);
  - aggregation (rebound, thermal, band propagation);
  - security (passwords, sessions, isolation, API roles, unauthorised commands, validation);
  - finance (NPV, IRR, payback, CFA, affordability, DISCOM value lines);
  - scenario fixes;
  - demo-summary integrity.
- **Full regression (tests + experiments)** on the clean committed tree: **676 passed, 0 failed, 5 skipped** (624 s).
  The skips are the baseline's Stage 4B cache tests. Two git-status guard tests fail while regenerated
  `results/platform` files are uncommitted. They passed once those files were committed. Details in `TEST_REPORT.md`.
- **UI click-through (Playwright, headless Chromium):** 6 personas, all action buttons. 0 page errors, 0 API errors;
  no horizontal scroll at 400 px.

## G. Forecasting and optimisation validation

**Forecasting** (test split Oct–Dec 2020, 84 real meters):

- Household MAE: median7 0.102 kW is best. The ridge model scored 0.111 and **did not beat the baselines**; the
  product uses validation-selected baselines.
- DT WAPE 16.5–16.6 % (persistence / mean7).
- Coverage: household P10–P90 0.81; transformer band 0.76 empirical vs 0.52 with independent summation (the latter
  is over-confident and is not used).
- PV daily WAPE 11.4–13.7 % against modelled truth.

**Optimisation:**

- The MILP's energy cost equals the bill (exact settlement).
- E is never dearer than habit and creates no new peak.
- Hard constraints are verified by tests.
- At Meena's home: A ₹148.4 → E ₹115.7 on the day, comfort kept in band.
- At Ganga Foods: peak import 369 → 169 kW with the cold room inside its food-safety band.
- DT-01 (engine): peak 109.1 → 105.3 kW as executed with failures, and 102.7 kW ideal. Intervals above the threshold
  fall 7 → 2. Part of the relief uses the AC comfort band households allow (about 2.4 K·h per AC; disclosed).

## H. Demo credentials and launch

- `python -m suryasetu.platform.app` serves `http://127.0.0.1:8096`. On Windows use `run_platform.bat`.
- **Personas** (click on the start page; no password needed in the demo environment): `meena`, `orchid.manager`,
  `ganga.energy`, `discom.operator`, `sldc.analyst`, `platform.admin`.
- Demo accounts get random passwords on every install, never stored or shown. Persona switching works only for
  demo-flagged accounts while `SURYASETU_DEMO` is not `0`.
- `SURYASETU_PUBLIC_SAFE=1` withholds single-household views.

## I. Reproduce the demonstration

```
pip install -r requirements.txt
python -m suryasetu.platform.demo                 # DT-01, ~104 s, needs data/external (CEEW, NASA POWER, IEX)
python -c "from suryasetu.platform import forecasting as F; F.run_validation()"   # forecast validation
python tools/platform_reports.py                  # showcase scenarios, investments, figures, scenario matrix
python -m pytest tests/test_platform.py -q
python -m suryasetu.platform.app
```

A checkout without `data/external` still runs the app. It rebuilds from `results/platform/demo_summary.json` and
`showcase_inputs.json` (public weather and a 150-home average).

## J. Simulated vs real

| Real (MEASURED) | Modelled | Assumed | Simulated / mock |
|---|---|---|---|
| 84 CEEW meters (2020); NASA POWER weather; IEX DAM 2025 prices (hourly means published); CEA v21 factors; PM Surya Ghar CFA rules | 150 households (66 reuse a meter); EVs, PV, AC models; DT profiles; schedules; bills; thermal; scenarios | Tariffs; equipment parameters; costs; incentives; production volume; behaviour script | Every device execution; every integration (DLMS / OCPP / OpenADR encoders, inverter / BMS / Modbus mocks); DISCOM and SLDC organisations; delivery and M&V "actuals" |

## K. Limitations

See `KNOWN_LIMITATIONS.md` (23 items). The most important:

- no real device, utility or OEM connection;
- illustrative tariffs;
- the ridge forecaster lost to baselines;
- the DT programme NPV is negative on energy value alone;
- one DT in the UI;
- no overnight permission windows;
- demonstrator-grade security.

## L. Remaining tasks

1. Wire the Stage 4B feeder engine into the DISCOM views (multi-DT).
2. Support overnight standing-permission windows.
3. Replace illustrative tariffs with real SERC orders (UP, Rajasthan).
4. Update emission factors to CEA v22.
5. Add a seasonal site load model for investments.
6. Production security: TLS, OIDC, MFA, rate limits, PII encryption, penetration test.
7. Deliver SMS / WhatsApp notifications through a provider.
8. Decide on the two-tier engine fix (opt-in flag).
9. A bench HIL rig, with written authorisation and safety sign-off, before any physical test.
10. Decide whether and when to push `platform/demonstrator` (owner's approval needed).

## M. Hackathon next steps

1. **C&I pilot data.** Obtain three plants' bills and 15-minute data, replace the ASSUMED templates, and re-run the
   appraisal.
2. **One DISCOM DF/DSM cell.** Validate the M&V method and the event flow against their verification rules.
3. **One rooftop installer.** Test whether the investment appraisal changes customers' decisions.
4. **Measure the approval rate** (scripted at 84 %) and the delivery ratio (simulated at 0.60) in a small field trial.

## N. Judge demonstration script

The 12-minute script is in `STAGE_2_DEMONSTRATION_GUIDE.md`: frame, household, failure handling, C&I, DISCOM,
SLDC, close. It also lists the likely questions with honest answers.

## O. How this differs from the PPT

| Original pitch | This build |
|---|---|
| "≈25 % lower evening peak per transformer" | DT-01 daily peak −3.5 % as executed with failures (−5.9 % ideal); intervals above the 80 % threshold 7 → 2. Different DT and day, so it is not a like-for-like test of the pitch figure. Part of the relief uses the AC comfort band. |
| "DT #4417 forecast at 92 % at 19:30" | DT-01 forecast P50 80 % / P90 86 % of rating; the peak is at night (00:15) on this heatwave day |
| "Relays execute; one-tap override" | The eight-step pipeline and one-tap override exist; execution is **SIMULATED**; no relay is connected |
| "SLDC: dispatchable neighbourhood megawatts over OpenADR" | Informational report only, labelled not dispatchable; the OpenADR message is encoded, not sent |
| "Savings verified" | M&V runs on a simulated actual day: 19.2 kWh household-verified; one home unverifiable |
| "Audit-ready savings report to billing" | DISCOM report keeps estimates and verified results apart; programme NPV negative under assumed costs |
| Households only | Households, commercial (including a hospital with critical loads) and industrial sites |
| — | New: settlement-exact optimisation, standing permissions, emergency stop, consent, RBAC, audit, 42 scenarios, investment appraisal |
