# Stage 4C — correction addendum (30 November 2026)

**This addendum corrects how one Stage 4C result should be read.** The historical report `docs/STAGE4C_FORECAST_VALIDATION_REPORT.md` (commit `c16faa9`, tag `stage4c-forecast-for-review`) and its results are **not edited**.

## 1. AC "comfort deficit" is band utilisation, not a band breach

Stage 4C reported that the regression and feeder-aware forecasts raise the realised AC "comfort deficit" about 2.6×. It called this a consumer-comfort cost "not acceptable as it stands".

**Correction.** In the simulator (`suryasetu/simulate.py`, `physics`, metered-AC branch) each room's comfort store is clamped at `s ≥ −AC_BORROW_KWH`, which is **1 K above the household's own setting** (`suryasetu/realdt.py`: `AC_BORROW_KWH = 1 × AC_KWH_PER_K`). The AC draws whatever power keeps the room inside that band. The reported quantity `ac_kelvin_blocks` (Stage 4C: "K·h per AC home per day") is therefore **how much of the agreed 1 K band was used**. It is never a breach of the band. Borrowed cooling is not forgiven; it is repaid later by running the AC harder.

What the Stage 4C numbers do show remains true. With the AC device-forecast rescaling, rooms spend more time warmer than the household's setting, still within the agreed 1 K. That is a consumer-experience cost and Stage 4D guards against it explicitly (band-use caps). It is **not** a violation of the comfort band.

## 2. Unchanged

- The EV shortfall reported in Stage 4C (one session, 0.13–0.58 kWh, s4b_local_binding, 23 Sep 2020) **is** a genuine service breach.
- The network results, forecast metrics and detection metrics are unchanged.

## 3. Further context found in the Stage 4D audit (for the Stage 4C results)

1. **Future-data path.** 1.84 % (2.03 % in the test period) of meter-days in 7-day forecast history windows come from the issue day or later, through dead-meter forward fill. This affects every Stage 4C model, including persistence and the accepted Stage 4B persistence forecast.
2. **Copy-home replay.** 79 % of homes (80 % of base energy) replay a real meter's day 1–7 days earlier. DT-level forecast skill in Stage 4C is therefore optimistic relative to a real feeder.

Both are addressed in Stage 4D (`docs/STAGE4D_AUDIT_AND_PLAN.md`, `suryasetu/asof.py`).
