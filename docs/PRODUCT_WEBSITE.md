# SuryaSetu product website: operations, planner, impact and evidence

**Branch** `feature/suryasetu-product-experience`. It was created from `experiment/suryasetu-full-site-demo` at `718d2bc`;
the full-site code is commit `34ed5fc`.

**Status.** This is a simulation and decision-support prototype. It has no live data, no live control, no field pilot and
no utility deployment.

## 1. Run it

```bash
python tools/fullsite_serve.py                 # http://127.0.0.1:8095   (local team view)
python tools/fullsite_serve.py --public-safe   # withholds Meena's single-household series and bill
```

- The earlier five-step page stays available at `/legacy`.
- Local data is required: `data/external` must hold the CEEW meters, the NASA weather and the IEX copy.

## 2. One website, three areas, two separate datasets

| Area | Pages | DT #4417 replay | Full-site planning network |
|---|---|---|---|
| **Operations** | Overview | recorded run: baseline vs SuryaSetu / local rules / + battery; forecast band; modelled thermal | active backend run; SS-1; no forecast or thermal (labelled NOT MODELLED) |
| | Transformer | DT #4417 with a time scrubber, forecast band and IEC 60076-7 hot-spot | any rated asset (15) with a time scrubber; no thermal model |
| | Customer | **Meena** (real meter BR24): recorded vs planned AC and pump, rule checks, bill effect, override buttons (**non-executing**, labelled) | no persona; aggregate bill distribution and comfort; device and enrolment controls that **re-run the backend** |
| | DISCOM | DT #4417 flexibility vs dispatch; growth what-if; 40-transformer fleet (**39 synthetic**, labelled) | hierarchy tree with loading bars, hourly heat map, asset filter, thresholds, binding limits, flexibility vs dispatch by segment, cost and customer summaries |
| | Field team | 4 recorded demonstration work orders (simulated-event origin labelled) | suggested inspections from documented rules R1–R4 on the run's recomputed network |
| **Flexibility planner** (full-site only) | 1 Site overview · 2 Configuration · 3 Run · 4 Results & economics · 5 Comparison | — | the existing workflow kept: presets, sliders, device toggles, price, objective, downloads and comparison. Added: backend-reported run steps, an explanatory results page, a reconciled accounting bridge, and investment strategies A/B/C/D |
| **Verification & evidence** | Verification · Data & provenance · Assumptions & limitations · Protocols & integration | provenance table, rule checks, source commit and caveat | run verification, reconciliation identities, evidence-pack manifest, limitations, protocol status |

Rules that hold on every page:

- The site selector in the header switches the Operations pages between the two contexts.
- The two contexts are never merged.
- The planner always runs on the full-site network. If DT #4417 is selected, the planner says so.

### Population and dates of the two contexts

| | DT #4417 replay | Full-site network |
|---|---|---|
| Homes | 251 (84 real CEEW meters + 167 repeats) | 408 (84 real CEEW profiles repeated; 234 eligible; 480 = devices) |
| Load day | 19 Jun 2020 | 20 Jun 2020 |
| Prices | IEX DAM 19 Jun 2025 (hourly means shown) | IEX DAM / G-DAM / RTM 20 Jun 2025 (never plotted), or the assumed ToD / flat tariff |
| Transformer | one 250 kVA DT (pf 0.8 assumed); load = sum of meters | synthetic hierarchy: SS-1, 3 primary feeders, FDR-01, 10 transformers, HT connection |
| Results | recorded run (`results/p_demo.json`, commit `c47fc52`) | a live joint LP per configuration (`POST /api/run`) |

## 3. Architecture

```
web/suryasetu/index.html   shell: header (site selector, status chip, context bar), area and page navigation
web/suryasetu/core.js      state, hash routing, API client, evidence labels, chart plugins (windows, cursor), components
web/suryasetu/adapters.js  SS.adapt.dt4417 / SS.adapt.fullsite: reshape backend values for the shared pages
web/suryasetu/ops.js       Overview, Transformer, Customer, DISCOM, Field team
web/suryasetu/planner.js   the five-step full-site workflow plus investment strategies
web/suryasetu/evidence.js  Verification, Data & provenance, Limitations, Protocols
web/suryasetu/app.css      dark operations theme, responsive down to 390 px
suryasetu/experiments/fullsite/replay4417.py  read-only adapter for the recorded DT #4417 run (+ Meena rule checks)
suryasetu/experiments/fullsite/engine.py      canonical engine (unchanged optimiser); new outputs listed below
suryasetu/experiments/fullsite/server.py      FastAPI: new endpoints listed below
```

**New engine outputs.** All of them are computed on the backend from the same run:

- `series.asset_kw` for each rated asset: unmanaged and optimised kW plus the limit.
- Network block additions: daytime peaks, evening removed, daytime added, net change.
- `stages`: the backend steps with their timings.
- `reconciliation`: nine accounting identities and their residuals.
- `field_alerts`: rules R1–R4.
- Household `unchanged` and `homes_without_flexible_devices`.
- `strategy_configs`.

**The optimiser is unchanged.** Test 20 reproduces the Stage 11E S6 peak.

### API used by the website

| Method | Path | Returns |
|---|---|---|
| GET | `/api/datasets` | the two contexts (never merged) and the public-safe flag |
| GET | `/api/dt4417` | recorded replay: scenarios, series (hourly price means), forecast, thermal, provenance, fleet, work orders, Meena (withheld when public-safe) |
| GET | `/api/registry` | full-site registry, presets, objectives, price bases |
| POST | `/api/run` | joint LP result for a configuration; 422 on invalid input |
| GET | `/api/runs`, `/api/runs/{id}`, `/api/runs/{id}/download/{json,csv,summary,report}` | stored runs and downloads |
| GET | `/api/compare?ids=`, `/api/compare.csv` | side-by-side summary rows |
| POST | `/api/strategies` | REF / A flexibility alone / B BESS alone / C both, each a separate joint LP; interaction C − (A + B); D reinforcement NOT_COMPUTED |
| GET | `/api/evidence`, `/api/limitations`, `/api/protocols` | manifest and field rules; limitations; integration status |

## 4. What is implemented, simulated, or missing

**Implemented and backed by data or a backend run**
- Both datasets, the site switch and separation (tested).
- All five Operations pages.
- The planner and its five steps.
- Strategy comparison A/B/C.
- The reconciled accounting bridge.
- Deterministic field rules.
- Downloads.
- Evidence labels on every data-bearing panel.
- Public-safe privacy mode.

**Simulated or demonstration only (labelled on the page)**
- Meena's override buttons are **non-executing**: the DT #4417 replay cannot be re-optimised.
- The DT #4417 work orders come from the recorded prototype; two derive from simulated events.
- Every plan is a recommendation or simulation; nothing is issued to an asset.
- Protocols:

| Protocol | What exists |
|---|---|
| DLMS | simulated meter |
| OpenADR | local openleadr exchange |
| OCPP | messages generated only |
| ESP32 firmware | code only |
| DERMS | API shape on recorded runs |

**Not available: new source data or a new engineering model would be needed**
- An interactive re-optimisation endpoint for DT #4417. It would need a fast-path wrapper around `run_prototype.py`'s demo stage; today a run is batch-only.
- A thermal model and a forecast for the full-site network.
- Network reinforcement costs, ratings and asset lives for option D. Lifecycle costs, NPV and payback are NOT_COMPUTED.
- Facility programme costs and incentives, so society and DISCOM figures stay upper bounds.
- Marginal emission factors and curtailment data. Only an average-factor CO₂ figure is shown.
- LP shadow prices. "Constraints that limited dispatch" is inferred from loading at or above 99.9 %.
- Geographic asset locations. Field cards show asset paths only.
- Regeneration of `p_demo.json` after the Stage 4D dead-meter-day correction. The caveat is shown on the page.

## 5. Tests

- `tests/test_product_site.py`, 13 tests:
  - dataset separation;
  - the replay matches its source;
  - hourly-mean prices only;
  - Meena's rules hold, and public-safe withholds her data;
  - asset series match the network block;
  - stages, reconciliation and field rules;
  - strategies are separate runs;
  - static file safety;
  - no hard-coded results in the frontend;
  - browser end-to-end: displayed values equal the API, contexts stay separate, a custom configuration reaches the backend, and there is no horizontal scroll at 390 px.
- `tests/test_fullsite.py` is unchanged except test 18, which now also ignores the wall-clock `stages` timings.

## 6. Screenshots

`docs/product_screenshots/` (white theme, Dec 2026 update) has 33 PNGs, including the nine Impact & Performance pages; the original 23 dark-theme captures remain in git history at `fe9aee3`. They comprise:

- desktop 1360 px for every main page in both contexts;
- the strategy comparison after a run;
- four mobile 390 px pages.

They were captured with `--public-safe`, so no single-household series is committed.

## 7. Renewable-energy theme and Impact & Performance (Dec 2026 update)

### Colour system (`web/suryasetu/app.css`, `SS.COL` in `core.js`)

The site is white whatever the operating-system theme: `color-scheme: light`, and there is no dark media query.

| Role | Token | Hex |
|---|---|---|
| Background, cards | `--bg`, `--panel` | `#FFFFFF` |
| Secondary panels | `--bg2` / `--pale-green` | `#F4F8F4` / `#E8F2E9` |
| Brand, flexibility, primary actions, optimised series | `--green` / `--emerald` | `#176B45` / `#23845B` |
| Solar windows, highlights, daytime rebound marker | `--sun` / `--sun-deep` / `--pale-sun` | `#E98A2B` / `#D97922` / `#FFF1E2` |
| Baseline (unmanaged) series, market, technical data | `--blue` | `#3279B8` |
| Text | `--fg` / `--muted` / `--faint` | `#1B2A35` / `#566574` / `#77838C` |
| Overloads, losses, negative economics, emission increases | `--bad` | `#BE3E3E` |
| Warnings | `--warn` | `#B87516` |

**Chart conventions**
- Charts use a white canvas with `#E9EEEA` grid lines.
- The solar window is shaded light saffron; the evening window light blue.
- Limits are drawn as dashed red lines; the forecast band is translucent blue.
- Heat maps run from pale sage (low load), through saffron (at or above 95 %), to red (at or above 100 %).

**Colour rule.** Colour follows meaning: added consumption, a rising whole-day peak, negative society or DISCOM results and emission increases are amber or red, even when flexibility was dispatched.

### Impact & Performance area (new navigation area)

| Page | DT #4417 replay | Full-site run |
|---|---|---|
| Energy impact | recorded M&V energy (18–23 / 09–17 windows reconcile exactly with `mv.evening_kwh_shifted` and `mv.solar_hours_kwh_added`); flow by device class; net +19.3 kWh | import before/after, shifted, removed, added, net, losses (BESS + household stores), seven segments, Sankey-style flow, window accounting with reconciliation |
| Network impact | evening, whole-day and daytime peaks; blocks ≥ 80/90/100 %; modelled hot-spot | the same three peaks in kW and %, overload before/after, assets whose peak rose, heat map, thresholds; thermal NOT MODELLED |
| Economic impact | procurement bridge; DISCOM bridge after ToD transfer and no-loss credit; recorded strategies | procurement bridge, operating bridge (wear), society/DISCOM bridge (facility cost NOT COMPUTED; wear not deducted twice); portfolios A–D via `/api/strategies`; E reinforcement NOT COMPUTED |
| Customer impact | better/worse/unchanged, maximum loss, no-loss credit (modelled); distribution not recorded | bill-change distribution (aggregate counts) for ToD vs flat; maximum loss; credit NOT MODELLED |
| Carbon & renewables | time-specific estimate (Grid-India mix) +2.2 kg/day, matching the recorded figure; average-factor indicative estimate | average-factor estimate **+41.3 kg CO₂/day** (verified equal to the engine); time-specific estimate −146.9 kg/day (opposite sign, labelled); marginal and curtailment NOT COMPUTED |
| Original pitch vs evidence | three independent layers, claims matrix (12 rows), per-transformer case, national scaling, market context from slides 2–4 | — |

**Backend**
- `suryasetu/experiments/fullsite/impact.py` is the one canonical place for impact accounting.
- `suryasetu/experiments/fullsite/pitch.py` holds the deck registry, the arithmetic checks and the claims rules.
- Endpoints:
  - `GET /api/impact?dataset=fullsite&run=<id>` or `GET /api/impact?dataset=dt4417&scen=<suryasetu|offline|battery>`;
  - `GET /api/pitch?run=<id>`.
- Engine addition: `customers.household_bills.*.distribution`, which gives aggregate counts in eleven bands using the same per-home definition as Stage 11E.

**Original deck**
- The deck is `docs/original_pitch/SuryaSetu_YuvaYodha_2026.pptx`: a copy of the submitted file, not modified.
- Its sha256 is `ec5824dc…dcd69` and is checked in tests.
- All 31 quoted figures are found verbatim in the deck's slide text and chart values.
- Derived values come from the deck's own assumptions:

| Derived value | Result |
|---|---|
| Theoretical flexibility | 45 kW |
| Energy shifted | 110.25 kWh/day |
| Annual energy shifted | 33,075 kWh |
| Gross procurement value | ₹1,65,375 per year |
| Illustrative net annual value | ₹1,53,375 per year |
| Illustrative payback | 9.4 months |
| National scaling | 4.5 GW, 3.31 TWh, ₹1,654 crore, 3.04 Mt |

**Claims statuses**
- 5 rows are DIFFERENT FROM ORIGINAL (45 kW, 110.25 kWh, 25 %, ₹1.65 lakh, 3 Mt CO₂).
- 2 rows are PARTIALLY SUPPORTED (₹5 spread, 10-transformer pilot in simulation).
- 1 row is CONDITIONAL (4.5 GW).
- 3 rows are NOT VERIFIED (3.3 TWh, ₹1,650 crore, 1-lakh scale-up).
- 1 row is NOT COMPUTED (payback).
- No row is VERIFIED WITHIN MODEL or field validated.

### Tests

`tests/test_impact_site.py` has 13 tests:

- energy identities and segment reconciliation;
- DT #4417 M&V match;
- three distinct peaks;
- waterfall reconciliation without double counting;
- histogram consistency;
- carbon methods: the average factor equals the engine value, and the time-specific formula is recomputed independently;
- the deck is unmodified and every quote is found verbatim;
- claims-matrix rules;
- dataset separation;
- white theme, and no hard-coded results in the frontend;
- browser checks: the impact pages equal the API, the page stays white under OS dark mode, and nothing scrolls sideways at 390 px.

## 8. Simulation Studio area (Dec 2026 update)

A new navigation area, **Simulation Studio**, makes the judge journey work end to end on the real backend. It always runs on the full-site planning network.

### Capability audit

| Feature | Backend before this update | UI before | Action taken |
|---|---|---|---|
| Geographic city map | none: no coordinates exist in the repository | none | schematic layout computed from the real topology (`studio.layout`), clearly labelled as schematic |
| Electrical network | Stage 11E `CityNetwork` tree, ties and ratings | tree list and heat map | interactive single-line view and asset inspector (`/api/asset`) |
| Load simulation | `engine.run` (Stage 11E joint LP) | planner | Simulation Studio (one page: configure → run → results) |
| Electricity prices | P-DAM, P-GDAM, P-RTM (IEX 2025-06-20, internal 15-min), P-TOD, P-FLAT | price used, never plotted | Price & Load Explorer (hourly means; costs at 15-min) |
| Optimisation | cost / peak / balanced; L1 minimum network violation | planner | technical panel; network-capacity setting added to the backend |
| BESS comparison | `/api/strategies` | comparison page | portfolio table with restoration check and least-cost feasible rule |
| Energy economics | perspectives, programme costs | results and impact pages | Market & Financial Value (three views; exposure analysis; trading categories) |
| Grid reliability | Stage 11E `tie_transfer` and `de_energised_by`; Stage 11B fault scenarios (recorded) | none per run | Grid Reliability & Operations |
| Meena interface | recorded DT #4417 persona | Customer page | kept unchanged; added an explanation-only "Ask Meena" panel to Studio |

### Pages

| Page | What it does | Backend |
|---|---|---|
| City & Grid Explorer | schematic city map and single-line network (zoom, pan, select), with overlays for unmanaged, optimised and change; the asset panel shows path, feeder, transformer, rating, loading, headroom, homes and facilities supplied, flexible resources, PV and BESS | `/api/city/layout`, `/api/asset/{id}?run=` |
| Price & Load Explorer | "The Economics of Moving Electricity to the Right Hour": chart A price, chart B demand / PV / BESS with rebound markers, chart C hourly procurement cost with an hour inspector, and load-curve accounting with the reconciliation identity | `/api/market`, `/api/impact` |
| Simulation Studio | network capacity (scale 50–150 % for all rated assets or one asset), six participation sliders plus device toggles, PV and BESS availability (BESS energy, efficiency and wear shown fixed), market, objective, and a technical panel; Run Simulation, backend-reported steps, run ID, infeasibility explanation, new load curve, Ask Meena, run history, scenario report | `POST /api/run`, `/api/formulation`, `/api/explain` |
| Market & Financial Value | procurement economics; DISCOM / customer / society views; market price exposure; what is and is not trading; A–D portfolio comparison with least-cost feasible selection | `/api/market`, `/api/strategies` |
| Grid Reliability & Operations | loadings, headroom, overload energy and intervals, ENS (0 by construction), TIE-12 restoration check, BESS role, heat map, before/after charts, overload timeline, critical vs flexible load, recorded Stage 11B ENS | `/api/reliability` |

### New backend pieces

- **`suryasetu/experiments/fullsite/studio.py`**: map layout, asset detail, market view, reliability view, explanations, formulation and scenario report. It runs no optimisation.
- **`engine.py`**:
  - an optional `network.limit_scale_pct` / `scope` setting. It is used by the LP, the verifier and the network check, and is only stored when it differs from 100 %, so earlier run IDs are unchanged.
  - extra series: `pv_generation_kw`, `bess_net_charge_kw` and `facility_kw` (protected vs total).
- **`server.py`**:
  - new endpoints: `/api/city/layout`, `/api/asset/{id}`, `/api/market`, `/api/reliability`, `/api/explain`, `/api/formulation`, and the `scenario_report` download;
  - the strategies endpoint now adds the restoration check, network feasibility and the least-cost feasible rule;
  - runs are reloaded from `results/full_site_demo/runs/` after a server restart.

**Tests.** `tests/test_studio_site.py` has 9 tests:
- topology and layout;
- asset detail;
- market reconciliation and hidden 15-min curves;
- network setting reaches the LP, and invalid settings are rejected;
- reliability checks match the topology;
- the least-cost rule;
- explanations and the report;
- disk reload;
- a full browser judge journey: map → single-line → prices → studio run → market portfolios → reliability → overload on the map → report download.

**Screenshots.** `docs/product_screenshots/40_…` to `50_…` cover the judge journey. `docs/example_scenario_report.md` is an exported report.

## 9. Renewable & market area (Stage 12, Dec 2026)

A sixth top-level area, **Renewable & market**, adds five pages:
- A · Renewable energy utilisation
- B · Market procurement strategy
- C · Flexibility vs BESS
- D · Customer adoption & incentives
- E · Demand response & procurement risk

The front end is `web/suryasetu/remarket.js`. Every page reads the `/api/re/*` endpoints, which are backed by `suryasetu/experiments/remarket/`.

The three levels — national (A), contracted / market (B) and local PV (C) — are never merged. The evidence-label set now includes REAL — INDUSTRY BENCHMARK, NOT COMPUTED, NOT AVAILABLE and NOT APPLICABLE.

See `RENEWABLE_MARKET_LAYER.md` for the method and results, and `RENEWABLE_MARKET_DATA_READINESS.md` for the data audit. Screenshots are 60–66 in `product_screenshots/`.
