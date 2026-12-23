# SuryaSetu V3.2 — product integration audit (before any code change)

Audited 17 Dec 2026 on branch `platform/demonstrator`. **The working head is `b0f85a2` (V3.1), not `30bb2e2`** as the
brief states: `30bb2e2` is the recovery commit; V3.1 (integrated run, Explorer, SLDC, stakeholder economics) was
committed on top of it the same day. `main` (Final) is untouched. Working tree clean. Recovery points: tag
`recovery/pre-consolidation-2026-12-17`, bundles in `/home/claude/backups/` (latest `suryasetu_v31_b0f85a2.bundle`).

Method: the code paths were read and executed, not inferred from labels. The V3 server (`python -m suryasetu.v3`)
combines three backends; every page was opened in a browser for the V3.1 audit (`docs/v31/ROUTE_AUDIT.md`, 46 pages,
0 errors), and the engines below were run directly for this audit.

## 1. What runs behind the product today

| Engine | Code | What it computes | Run identifier | Needs downloaded data |
|---|---|---|---|---|
| **A. Integrated run (V3.1)** | `suryasetu/v3/integrated.py`, `/api/v3/run` | 3 site plans → 3 DTs → 2 feeders → SS-A → DISCOM → SLDC → economics | `R-xxxxxxxxxxxx` | no |
| **B. Site plan (V3)** | `suryasetu/v3/tomorrow.py` (+ `cases.py`, `platform/scheduler.py` MILP) | pvlib solar, demand bands, device MILP per site | none (inputs hash cached in A) | no |
| **C. Full-site city LP (Final)** | `experiments/fullsite/engine.py` → `experiments/stage11e/cityopt.py` | one joint LP over **408 modelled households on DT-01/02/03 (FDR-01)** + hospital, fertiliser plant, commercial, water, depot, BESS on SS-1 (2.5 MVA) | 16-hex run id (`/api/run`) | **yes** (CEEW meters, IEX) |
| **D. Platform demo DT-01 (V2)** | `platform/demo.py` → `results/platform/demo_summary.json` | 150 households from 84 meters, approvals, simulated M&V | stored summary | no (stored) |
| **E. Feeder engine (Stage 4)** | `tools/platform_feeder.py` → `results/platform/feeder_fdr2.json` | feeder with 4 DTs, thermal, risk | stored | no (stored) |
| F. Facility cases (V3) | `suryasetu/v3/cases.py` | 13 facility cases, strategies A–E | none | no |
| G. Run batch (V3) | `suryasetu/v3/batch.py` | many site plans; optional propagation through A | `B…` + run ids | no |

Engine C is, in substance, **the original transformer-level coordinator**: participation of households is applied per
home, AC / pump / EV devices are dispatched in one LP with DT and feeder limits as hard constraints (minimum overload
first, then the objective). Run for this audit with residential participation only: 0.08 s unmanaged, 7.0 s coordinated
(57,985 variables), FDR-01 peak 315.4 → 273.1 kW against a 265.2 kW limit (12.5 kWh of overload left), DT-01
145.0 → 130.6 kW, DT-02 126.2 → 112.7 kW (limit 128), DT-03 60.8 → 58.1 kW. The V3.1 integrated run (A) does **not**
use it: its residential transformer is DT-01 of engine D, scaled linearly.

## 2. Feature classification

Legend: **OP** fully operational · **NAV** implemented, not accessible · **DATA** implemented, not connected to common data ·
**PART** partially implemented · **MISS** missing · **FAIL** failing.

| Feature | Route / code | Class | Evidence and defect |
|---|---|---|---|
| Original City & Grid map | `#sim/city`, `/api/city/layout` (engine C) | **DATA** | Works (SVG schematic of SS-1, zones, rooftop PV, run heat-map), but shows engine C's network only; not linked to the integrated run, Tomorrow sites, DISCOM or SLDC. Reachable only from Simulation Studio. |
| City & Grid Explorer (V3.1) | `#ops/explorer`, `/api/v3/run` | **PART** | Map, layers, time slider, drill-down to site plan work. Missing: thermal risk, active simulation, connected-consumer list, household-level flexibility, substation transformer count / DR summary. Residential cluster is one scaled DT. |
| Operations navigation | `SS.NAV.ops` in `web/v3/v31.js` | **OP** | Overview, City & Grid Explorer, Transformer, Feeder, DISCOM, SLDC — as the brief recommends. |
| Transformer dashboard | `#ops/transformer` | **PART** | Loading vs threshold/rating, stress day, simulated realisation. Missing: per-interval flexibility categories, virtual-battery panel, rebound / recovery, thermal (hot-spot), households. |
| Feeder dashboard | `#ops/feeder` | **PART** | Stacked DT contributions vs limit. Only 2 feeders; residential and mall share one feeder (F-URB); no DR availability per feeder. |
| DISCOM dashboard | `#ops/discom` | **PART** | Peaks, procurement change, lost revenue, economics, congestion. Missing (brief §6): risk ranking, tomorrow's forecast, solar visibility, flexibility by transformer, participation by customer category, coordinated operating plan, M&V, drill-down to customers. |
| SLDC functionality | `#ops/sldc` = `#re/sldc`; `/api/sldc/report` (engine D, unused) | **PART** | Dedicated page exists (demand, ramps, forecast error, solar bands, funnel, by area/time, DR windows, congestion, status banner). Missing: flexibility by DISCOM / geographic area / resource category; evening peak-management potential and constraints limiting DR as explicit sections. |
| Household application | `#customer/app` (engine C, DT-02 home 48) | **DATA** | Rewards separate simulated / measured / verified (fixed in V3.1). Runs on engine C's full-site run id, not the integrated run id. |
| Commercial facility pages | `#customer/commercial` (engine F) | **DATA** | Facility case studio works; not connected to the run (separate inputs, no run id). The mall in Tomorrow / the run is the same case model. |
| Industrial facility pages | `#customer/industrial` (engine F) | **DATA** | As above for cement. |
| Tomorrow's Energy Plan | `#customer/tomorrow`, `/api/v3/tomorrow/{site}` | **OP** | Plans home / mall / cement; writes into the integrated run (V3.1), shows the DT / feeder / DISCOM impact and the new run id. |
| Simulation Studio | `#sim/*` (engine C + V3 batch/day) | **DATA** | Works on engine C's run ids (`/api/run`); independent of the integrated run. Moved V2/Final operations pages live here. |
| Flexibility Planner | `#plan/*` (engine C) | **DATA** | Works on engine C runs; not the integrated run. |
| Run batch | `#sim/batch`, `/api/v3/batch` | **OP** | Scenarios × sites × modes; optional network propagation stores one integrated run per scenario. |
| Network aggregation engine | `integrated._network` | **PART** | Coincident 15-min sums DT → feeder → SS-A, correct; but the residential DT is a linear scaling (not coordinated households), one residential DT only, no DISCOM/circle/division/SLDC levels, no electrical connection types. |
| Transformer-level coordination | engine C (`cityopt`), engine D | **DATA** | Exists and works (engine C) but no V3 page or the integrated run uses it. |
| Virtual-battery representation | — | **MISS** | No panel for available kW, approved kWh, scheduled, delivered, remaining, deferred energy, recovery window, rebound risk. |
| Hierarchy SLDC → DISCOM → circle → division → substation | V2 DB `organisations` (kind sldc/discom), `network_units` (circle/division/subdivision), `feeders`, `transformers`, `sites`, `meters`, `assets`, `forecasts`, `approvals`, `mv_records`, `transactions` | **DATA** | The V2 schema already has every level; the V3.1 run has none above the substation. **No new tables are needed**: the run will carry an entity registry with the same levels and ids. |
| Thermal model | `suryasetu/thermal.py` (IEC 60076-7), `platform/network._risk` | **DATA** | Used by engine E and the V2 DISCOM view; not by the run. |
| Measurement & verification | engine D (`mv`), stage 13 household reward | **PART** | Not computed per integrated run. |
| Financial calculations | `integrated._economics`, `platform/economics.py` (npv, irr, payback) | **PART** | Six stakeholders, three cases, rules against double counting. Missing: cash flows / IRR for every stakeholder, break-even conditions for each negative case, a reconciliation that the transfers net out. |
| Shared run identifiers | `R-…` (A), 16-hex (C), none (F) | **PART** | Ops / SLDC / economics / evidence share `R-…`; planner, studio, household app, facility pages use other ids. |
| Guided end-to-end journey | `#sim/journeys` A–F (V3) | **MISS** | No "From Household Flexibility to System-Level Grid Value" journey; no cloud-cover comparison across levels. |
| 25 % evening peak claim | pitch deck | — | Not computed anywhere as a coincident result for a neighbourhood. |

No **FAIL**: nothing currently errors.

## 3. Data flow today

```
Tomorrow inputs ─▶ B site plan ─┐
                                ├─▶ A integrated run ─▶ DT-R1 (D, scaled) / DT-C1 / DT-I1 ─▶ F-URB, F-IND ─▶ SS-A
D DT-01 summary (stored) ───────┘                     └▶ DISCOM ─▶ SLDC ─▶ economics ─▶ checks      (run R-…)
C city LP (408 homes, own network, own run id) ─▶ planner, studio, impact, renewable & market, household app
F facility cases ─▶ customer pages (no run id)
```

## 4. Defects and planned corrections

| # | Defect | Correction (V3.2) |
|---|---|---|
| 1 | The integrated run's residential DT is a linear scaling of a stored result, not coordinated households. | Reuse engine C's coordination LP for a **residential neighbourhood** (FDR-01: DT-01 200, DT-02 128, DT-03 80 modelled homes) inside the run. The reference home from Tomorrow joins DT-01 as a connected household whose planned import the coordinator must work around. Facilities of engine C are not added (no new industry demonstrations). |
| 2 | No electrical hierarchy above the substation; residential and mall on one feeder. | Entity registry: SLDC → DISCOM → circle → division → SS-A → FDR-01 (residential, LT DTs) / FDR-02 (mall, HT consumer with own transformers) / FDR-03 (cement, HT express feeder, consumer substation) → connections → sites → meters → assets, stable ids and parents; mapped to the V2 schema levels. |
| 3 | No virtual battery. | Per DT and per interval: unmanaged, essential, flexible, technically available, approved, scheduled, simulated delivered, measured (None). Coincident baseline / coordinated peak, energy shifted, solar-hour increase, evening reduction, rebound, headroom, loading, IEC hot-spot; deferred-energy balance with recovery obligation and window. |
| 4 | Explorer and DISCOM / SLDC gaps (§2). | Complete per brief §5–7 from the same run. |
| 5 | Household-level privacy: engine C's household base loads derive from real meters. | Show per-home **modelled device** data and aggregate counts only; whole-home series stay withheld (as in the household app). |
| 6 | M&V not per run. | Simulated M&V block per run: counterfactual baseline, deployable baseline, delivered (simulated), status NOT VERIFIED. |
| 7 | Economics incomplete. | Cash flows, NPV, IRR, payback for all six; break-even lever per negative case; value-flow reconciliation (transfers net to zero; sum of stakeholder nets = resource value − real costs). |
| 8 | No guided proof journey. | "From Household Flexibility to System-Level Grid Value", 7 stages, base vs cloud-cover runs side by side. |
| 9 | Engine C needs downloaded data. | Without data, the run falls back to the V3.1 scaled residential DT, labelled as such; Tomorrow keeps working. |

Price data rule kept: the IEX 15-minute curve stays internal; pages show hourly means.
