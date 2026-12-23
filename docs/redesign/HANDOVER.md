# SuryaSetu: end-to-end product experience redesign (handover, 18 Dec 2026)

Branch `platform/demonstrator` (local only; nothing pushed or deployed; `main` untouched).
Rollback point: tag `recovery/pre-redesign-2026-12-18` at `fca11d2` and bundle `/home/claude/recovery/suryasetu_pre_redesign.bundle`.
The earlier tag `recovery/pre-surya300-2026-12-18` and its bundle are kept.

This is a **demonstration environment**: a hypothetical 300-site network, synthetic data and simulated execution.
It is not production-ready, and it is not connected to any utility, SLDC, generator or device.

## 1. Executive summary

SuryaSetu now opens on a product landing page with three portals:
- **Consumer Portal**, with four facility workspaces: Home, Industry, Commercial mall and Office.
- **DISCOM Operations.**
- **SLDC System View.**

It also has an **Integration Centre** and a **12-step guided demonstration**.

How a consumer decision works:
1. A consumer approves, modifies or rejects a recommendation in the approval centre.
2. That decision becomes an engine input.
3. All 300 sites are re-run, which gives a **new run ID**.
4. The transformer, feeder, substation, DISCOM economics and SLDC aggregate views all show that same run.

The Energy Assistant is deterministic: every answer is built from the computed plan and impact. No language model is used.

Earlier functionality is kept:
- graphs, forecasting, simulations, the thermal screen, financial calculations, Run Batch and the City & Grid Explorer;
- the legacy network selector, with every earlier network experience.

Test results:
- pytest: **857 passed, 5 skipped** (824 before, plus 33 new).
- Browser journeys: redesign **91/91**; Surya300 **46/46**, updated for the new routes; legacy V3.2 **all passed**.
- Surya300 package checksum: unchanged (`fac23dc4…`).

## 2. New and changed pages (routes, `#area/page`)

| Area | Routes |
|---|---|
| Landing | `start/welcome` (default for Surya Nagar 300; the brand logo returns here) |
| Consumer Portal | `customer/home`, `customer/industry`, `customer/commercial`, `customer/office` |
| DISCOM Operations | `ops/overview`, `ops/explorer`, `ops/transformer`, `ops/feeder`, **`ops/flex`** (new), **`ops/demand`** (new), `ops/discom` (Financial performance), `ops/portfolio` (all 300 sites) |
| SLDC System View | **`sldc/system`**, **`sldc/supply`**, **`sldc/flex`**, **`sldc/compare`** (all new) |
| Integration Centre | **`integ/centre`** (new) |
| Planning & analysis | `sim`, `plan`, `batch`, `impact`, `re`: unchanged, now grouped under a "Planning & analysis ▾" toggle |
| Verification & Evidence | `ev/*`: unchanged |

**Facility tabs.** Each facility workspace has these tabs:
- Overview, Energy, Solar (the Industry workspace has Plant operations here instead), Equipment / Process & equipment, Tomorrow's plan, Recommendations, Cost & savings, History, Settings.

Two panels stay on the right of every tab: the **Energy Assistant** and **System Impact**.

**Old routes still work.** They redirect as follows:
- `customer/sites` → `ops/portfolio`
- `customer/industrial` → `customer/industry`
- `customer/tomorrow` → Home › Tomorrow's plan
- `ops/sldc` → `sldc/system`

**Legacy networks.** Choosing a legacy network hides the new buttons and restores the earlier labels and navigation.

## 3. Architecture and data flow

```
Consumer decision (approve | modify hour | reject | undo)
  → POST /api/s300/decision → Params.decisions (+ uncertainty) → engine.execute (all 300 sites, coincident 15-min)
  → new run S300R-<hash> becomes active (var/s300/active.json)
  → every portal reads the active run: site / bank / feeder / station / GRID, DISCOM economics, SLDC aggregate
```

**Engine (`engine.py`).** Decisions are applied after the package's greedy schedule.
- Approve overrides the holdback or rotation for that site-day.
- Modify uses `Model.day_option`, which checks the following:
  - the job finishes within the day;
  - opening hours;
  - the contract margin on the stressed forecast;
  - the plant's product buffer (0–1000 t).
- Reject keeps the usual time.
- Infeasible decisions are reported with their reasons and are not executed.
- With no decisions, the reference run `S300R-reference` still reproduces the stored package exactly. A test checks this.

**Forecast uncertainty.** Two run inputs, `demand_pct` and `pv_pct`, scale the forecast.

**New modules.** All are deterministic:
- `recommend.py`: recommendations, decisions, impact, the assistant and preferences.
- `system.py`: the SLDC supply mix (**ASSUMED** portfolio, labelled), scenario comparison, DISCOM flexibility and demand.
- `integrations.py`: Integration Centre checks. It runs real DLMS, OCPP and OpenADR encoders and does not send anything.

**Frontend.** `web/v3/portal.js` is loaded after `s300.js` and reuses its charts and helpers. `app.css` gains a design-system block:
- green: identity and positive values;
- solar orange;
- blue: measured values and the network;
- purple: assumptions and scenarios;
- neutral backgrounds and semantic status chips.

## 4. API and database changes

There are no database changes. The Surya300 package is opened read-only, and its checksum is verified by a test.

New endpoints under `/api/s300`:

| Method | Endpoint | Body / query |
|---|---|---|
| GET | `/directory` | — |
| GET | `/recommendation/{site}` | `?date=` |
| POST | `/decision` | `{site, date, action: approve\|modify\|reject\|undo, hour}` |
| POST | `/assistant` | `{site, date, intent \| text}` |
| GET | `/impact/{site}` | `?date=` |
| GET / POST | `/prefs/{site}` | `{latest_finish_hour}` |
| POST | `/demo/reset` | — |
| GET | `/system/supply` | `?date&must_run_mw&utility_solar_mwp&thermal_min_mw` |
| GET | `/system/compare` | `?date=` |
| GET | `/discom/flex` | `?date=` |
| GET | `/discom/demand` | `?date=` |
| GET | `/integrations` | — |
| GET | `/site/{site}/history` | — |

**Role scoping.** The role is set with `role=consumer|discom|sldc` (query) or the `X-SuryaSetu-Role` header; the consumer's site is set with `as_site`.
- **Consumer:** only its own site (the plant only as SITE-300).
- **DISCOM:** network and portfolio, without appliance detail.
- **SLDC:** aggregates only (no site, bank or portfolio data).
- **No role:** the planner role (full access), which keeps earlier clients working.

Demonstration state is kept in `var/s300/`:
- `active.json`
- `runs/`
- `preferences.json` (cleared by `/demo/reset`)

## 5. Walkthrough (about 10 minutes)

1. Double-click `run_surya300.bat`. The browser opens on the landing page.
2. Click **Start the guided demonstration** and use **Next** through these 12 steps:
   1. Landing page.
   2. Consumer Portal.
   3. Household SITE-001.
   4. Tomorrow's forecast.
   5. Assistant.
   6. **Approve now.** A new run ID appears, and the tour labels it "new run generated in this session".
   7. Household impact.
   8. DISCOM BANK-001.
   9. SLDC.
   10. Scenario comparison.
   11. Economics (the base case is negative).
   12. Integration Centre.
3. Click **Reset demo** to return to `S300R-reference` (stored-equivalent results).

Other things to try:
- **Office › History:** working-week profile.
- **Commercial › Recommendations:** hours when the mall is closed are marked infeasible.
- **SLDC › Supply-mix scenario:** edit the assumptions.
- **Industry › Settings:** plant participation (DISCOM net moves from −₹45,711 to −₹53,311).

## 6. Test results (actual)

See `TEST_REPORT.md`.
- pytest `tests` + `experiments`: 857 passed, 5 skipped.
- `tools/redesign_journeys.js`: 91/91.
- `tools/s300_journeys.js`: 46/46.
- `tools/v32_journeys.js` with `SURYASETU_PROVIDER=legacy`: all passed (24 checks).

## 7. Screenshots

`docs/redesign/screenshots/` contains:
- the landing page;
- each facility's overview, equipment and recommendations;
- the assistant and an approved decision;
- the DISCOM overview, flexibility, demand, finance and explorer pages;
- the SLDC system, supply, flex and compare pages;
- the Integration Centre;
- the tour at DISCOM;
- the tablet (820 px) home view.

## 8. Limitations (honest)

- **Data:** hypothetical network and synthetic data. Execution is simulated. Physical delivery is not connected, and verified physical delivery is unavailable everywhere.
- **Supply mix:** the SLDC supply mix is an ASSUMED portfolio, an estimated residual requirement. It is not dispatch or measured generation, and there is no real-time generation data.
- **Assistant:** answers fixed intents plus keyword routing. Unknown questions get a help reply, never a made-up answer.
- **Decisions:** apply to one site-day. A modification may choose any whole start hour that passes the feasibility gates. Battery behaviour is the package's simple daily cycle.
- **Roles:** demonstration scoping only, with no authentication. `security.py` from the platform is not wired into the S300 API.
- **Weather feed:** the Open-Meteo feed shows UNREACHABLE when there is no internet. Day-ahead plans then say they are scenarios.
- **Readiness:** not production-ready.

## 9. Windows startup

`run_surya300.bat` is unchanged. It finds the Surya300 folder, installs the requirements and opens http://127.0.0.1:8097, which lands on the new landing page. `run_v3.bat` still opens the legacy networks.

## 10. Recovery and rollback

```
git checkout platform/demonstrator
git reset --hard recovery/pre-redesign-2026-12-18     # back to fca11d2 (Surya300 integration)
# or from the bundle:
git clone /home/claude/recovery/suryasetu_pre_redesign.bundle restored && cd restored && git checkout platform/demonstrator
```

To reset only the demonstration state, call `POST /api/s300/demo/reset`, or delete `var/s300/active.json` and `var/s300/preferences.json`.

## 11. Local git

The redesign is committed on `platform/demonstrator` on top of `fca11d2`. See the commit list in the session notes and `git log`. Nothing was pushed or deployed.
