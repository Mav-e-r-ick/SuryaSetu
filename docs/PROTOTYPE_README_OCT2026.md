# SuryaSetu prototype README (October 2026, historical)

> Superseded as the project front page by `README.md` (December 2026). Kept unchanged below for the record of the October 2026 DT #4417 prototype; links are relative to the repository root.

# SuryaSetu: a neighbourhood virtual battery, prototype on real data

**Yuva Yodha Energy Tech Hackathon 2026 (Schneider Electric) · Challenge 03, Grid reliability · Team Aura, IIT Mandi**

SuryaSetu turns a distribution transformer's homes into a neighbourhood virtual battery: EV charging, pumps/geysers
and AC pre-cooling are re-timed so the DT stays under its rating and more load lands in solar hours.

One data layer (CEEW smart meters, NASA POWER weather, IEX DAM prices, Grid-India 15-min carbon), one API
(`suryasetu/api.py`, FastAPI, OpenAPI in `results/openapi.json`), one console (`dashboard/`), one claims ledger.
**All numbers are in [RESULTS.md](RESULTS.md)**, regenerated from `results/*.json`.

## Status vocabulary (red-team review, Oct 2026)

Nothing is called "proven" until a field pilot measures it. **VERIFIED**: checked directly against real data.
**MODELLED**: reached in simulation on real meters, weather and prices, resting on modelled parts.
**DIFFERENT**, **CORRECTED**, **DESIGN RULE**, **BUILT**, **PARTIAL**, **SOURCED**, **UPDATE**, **NOT BUILT**: see
`claims.py`.

## What is real

| Input | Status | Source |
|---|---|---|
| Every home's 15-min load | **Real**, unscaled | CEEW smart meters, 84 homes, Mathura and Bareilly, 2020. Dead meter-days (< 0.2 kWh, 32% of them) replaced by the same meter's nearest earlier live day within 14 days, or, if there is none, the nearest later live day within 14 days (2.99% of meter-days; corrected 30 Nov 2026, see `docs/STAGE4D_AUDIT_AND_PLAN.md`). 79% of feeder homes are copies of a real meter on an earlier day, so they are not independent households |
| Weather | **Real** | NASA POWER, 2020 |
| Exchange prices | **Real** | IEX DAM 15-min 2023–Sep 2025 + 24 May 2026 snapshot |
| Grid carbon | **Real** | Grid-India 15-min generation mix, Oct 2025–Oct 2026 |
| EV charging, rooftop PV | Modelled | stochastic EVs (hidden from the planner), PV from real irradiance |
| Which loads may move; stores; outage rules; costs | Assumed, tagged | `suryasetu/config.py`, `realdt.py` |

Loads, prices and carbon are joined **by calendar date**: each is real, they are not jointly real. Full list and
caveats: [data/DATA_SOURCES.md](data/DATA_SOURCES.md).

## Run it

```bash
pip install -r requirements.txt
bash data/fetch_data.sh             # public data into data/external/ (not redistributed)
python run_prototype.py             # all stages (~2-3 h on 2 cores) -> results/p_*.json
python tools/openadr_live.py        # live OpenADR 2.0b exchange (TZ=Asia/Kolkata)
python tools/api_demo.py            # DERMS API calls
python claims.py
python tools/results_md.py          # RESULTS.md
python dashboard/build.py           # the console -> dashboard/index.html (works offline)
python -m pytest -q tests
uvicorn suryasetu.api:app --port 8090
```

## Stages

| Stage | What it does |
|---|---|
| data | What the real data says: homes, shiftable load, IEX spreads, DT #4417's real year, forecast backtest (forecast weather) |
| demo | A real heatwave night (19 Jun 2020): baseline / SuryaSetu re-planned every 15 min / local rules / + shared battery; overrides; M&V; load growth; Meena's app; DLMS → lake; lineman orders; relay schedules (pre-run share only); OCPP charging profiles |
| ev | EV hosting on the six heaviest real days: 0/5/15/30/45% EV homes; two-wheeler-only and deterministic-EV sensitivities |
| annual | 52 real days of 2020 (one a week, hourly re-plans, 4 chained warm-up days each) |
| pilot | 10 more transformers sized by the same homes-per-kVA rule (not tuned), every home a real meter |
| explorer | Investor what-if: EV share × full kit vs EV-only kit |

How the engine treats a real home:
- The meter reading is the baseline. Pumps and geysers may run **earlier**, never later. An AC is adjusted only while
  the household runs it; a pre-cool never exceeds the AC's rating; cooling borrowed in the 1 °C comfort band must be
  paid back afterwards (it does not decay away).
- The planner never sees a household's actual use or an EV's actual plug-in in advance: it plans on each home's last
  7 days and each EV's usual pattern, re-planning as vehicles plug in.
- Every household's ToD bill is in the objective; a no-loss credit refunds any home whose bill still rises, and the
  DISCOM economics are one waterfall: gross → ToD revenue given up → credits → fee → incentives and cloud → net.
- The DERMS API offers **firm** kW (EV deferral per block plus energy-limited stores spread over the window) and a
  best-effort upper bound. Household plans need an API token bound to a purpose.

**Edge.** `firmware/relay_esp32/`: the relay is wired **in parallel** with the household's own switch, so it can only
add a pre-run; default open; with no clock it does nothing. MQTT with credentials, optional TLS and DS3231 RTC.
Host-compiled against stubs here; flash and bench-test before the demo, **mains wiring by an electrician**. EV
chargers are controlled with OCPP 1.6J smart-charging profiles (`suryasetu/ocpp.py`), not a plug relay.

## Not proven yet

- That a real DT meter matches the sum of its homes' meters; real EV charge sessions; that EV owners enrol; that a
  DISCOM pays per verified kW; DLMS on a physical meter; a certified EcoStruxure connector.
- Measurement and verification is validated **only in simulation**. Transformer-level M&V is eligible only for events
  committed day-ahead with a recorded forecast; intraday-triggered or realised-peak-selected events are not presented
  as certified reductions; same-day adjustments are not used for settlement; household holdout is a proposed pilot
  method. See [docs/MV_OPERATING_POLICY.md](docs/MV_OPERATING_POLICY.md) and
  [docs/CLAIMS_REVISION_LOG.md](docs/CLAIMS_REVISION_LOG.md).
- Real shiftable household load: the real meters show about 0.076 kW per home against the 0.3 kW first assumed, and
  most of the modelled peak cut comes from EVs (see the EV sensitivity in RESULTS.md and the claims ledger).
