# SuryaSetu V3.1 — full product integration, SLDC, City & Grid Explorer, stakeholder economics

Branch `platform/demonstrator` (local only: not pushed, not deployed). Final (`main`) untouched. Start:
`run_v3.bat` (Windows) or `python -m suryasetu.v3` → http://127.0.0.1:8097. The route audit that preceded the work is
`docs/v31/ROUTE_AUDIT.md`.

## 1. One integrated run

`suryasetu/v3/integrated.py`, API `/api/v3/run`. One calculation, one run ID (`R-` + 12 hex, a hash of the inputs
and the weather used), stored in `var/runs/` with an active-run pointer:

```
site inputs (home, mall, cement) → Tomorrow plan per site (pvlib + site MILP, same engine and cache as Tomorrow)
  → DT-R1 / DT-C1 / DT-I1 → feeders F-URB, F-IND → substation SS-A
  → flexibility funnel (theoretical → technical → approved → scheduled → delivered (simulated) → measured → verified)
  → DISCOM assessment → SLDC aggregate → stakeholder economics × 3 cases → checks
```

| Element | What it is | Provenance |
|---|---|---|
| Network | 1 substation (2 × 5 MVA), 2 × 11 kV feeders (200 A, 300 A), 3 DTs | MODELLED demonstration network, ASSUMED ratings, illustrative positions near Mathura; connectors schematic, not routes |
| DT-R1 | 150 households, 22 with 3 kWp PV, 160 kVA | DT-01 load from 84 real CEEW 2020 meters (measured-derived); PV homes follow the home's solar forecast; response = DT-01 platform response × participants/68 × (home plan evening shift / reference home shift) — SCALED |
| DT-C1, DT-I1 | dedicated transformers of the mall and cement unit | load = the site plan's import |
| Delivery | delivery factor 0.6 / 0.8 / 0.95 | SIMULATED |
| Measured, verified | `None`, shown as "not available" | never 0, never labelled verified |
| Prices | IEX DAM 2025 hourly means | MEASURED price shape, procurement-cost proxy |

Run checks (15 in the default run, all pass): energy balance and contract demand per site, cement production met,
no simulated value labelled verified, substation = sum of feeders, bill savings = DISCOM lost revenue, aggregator fees
= DISCOM fee cost (each case).

## 2. Pages

| Area | Page | Reads |
|---|---|---|
| Operations | Overview, **City & Grid Explorer**, Transformer, **Feeder**, DISCOM, **SLDC** | the active run |
| Renewable & Market | **SLDC flexibility view** (same page as Operations › SLDC) | the active run |
| Impact & Performance | **Stakeholder economics** | the active run; editable inputs recalculate it |
| Customer & Plan | Tomorrow's Energy Plan → writes the site's inputs into the active run and shows DT / feeder / substation / DISCOM / economics impact with the new run ID | `/api/v3/tomorrow/{site}` then `/api/v3/run` |
| Simulation Studio | Run batch: optional "propagate through the network" stores one run per scenario (DT, feeder, substation peak, DISCOM and site net) | `/api/v3/batch` |
| Verification & Evidence | **Integrated run & checks**: inputs, provenance, checks, run history (make any earlier run active) | `/api/v3/run`, `/api/v3/runs` |

The header strip of every run page shows the run ID, economic case, participation, weather, "modelled demonstration
network", "delivery simulated · verified not available". The earlier operations pages (full-site overview, feeder
engine, transformer operations, customer operations, DISCOM asset view, DISCOM programme, field team) moved unchanged
to Simulation Studio; their links were repointed.

**City & Grid Explorer**: Leaflet 1.9.4 (vendored in `web/v3/vendor/leaflet`, BSD-2), OpenStreetMap basemap when
online, plain SVG if the library fails. Layers: substations, feeders, transformers, residential, commercial,
industrial, rooftop solar, loading colour, aggregated flexibility, schematic connections. Filter by feeder; time
slider (15-min blocks) and series (unmanaged / plan / simulated / stress). Drill-down: SS-A → feeder → DT → site →
"Open this site's Tomorrow plan".

**SLDC view**: area demand forecast vs simulated realisation vs unmanaged vs stress day; peak, 15-min and 1-h ramps;
forecast error (simulated shortfall); solar P10/P50/P90 and variability; wind "not applicable" (no wind in the area);
local export and market-surplus windows; funnel; flexibility by site over time and by DT/feeder; balancing support
(indicative); DR opportunities (top-quartile IEX hours with delivered reduction); congestion. Status banner: an
informational aggregate, no authority over equipment, no dispatch or market bids, needs qualification, contracts,
telemetry and SLDC authorisation.

**Household app (Rewards)**: forecast → scheduled (accepted devices) → delivered (simulated) → would pass verification
(simulated M&V) → actually measured (not available) → independently verified (not available); reward as expected
(modelled), simulated, verified (not available). Zeros are explained (e.g. "no device has been accepted yet").

## 3. Stakeholder economics (default run R-b0d819058bd6, annual net, ₹)

| Stakeholder | Conservative | Base | Optimistic |
|---|---|---|---|
| Household — reference home (3 kWp, EV, AC) | 1,531 | 6,213 | 12,442 |
| Household — average DT-01 participant | −1,760 | −916 | −62 |
| Shopping mall | 22,21,371 | 48,32,094 | 72,53,484 |
| Cement grinding unit | −80,35,649 | −40,86,420 | −10,21,827 |
| SuryaSetu (EBITDA-style contribution, this portfolio) | −1,13,74,327 | −75,73,394 | −57,54,706 |
| DISCOM | −38,29,544 | −69,54,717 | −1,01,86,428 |
| SLDC / system (monetised items only) | −2,00,000 | −1,00,000 | −50,000 |

Read honestly:

* The **mall** is clearly positive (base NPV ₹2.85 crore, payback 0.25 y): demand-charge and ToD energy savings.
* The **reference home** pays back in about a year; the **average DT-01 household** does not — most homes have
  little flexible load, so ₹49/month plus maintenance exceed a saving of ~₹20/yr.
* The **cement unit** is negative in every case: its plan saves demand charges but slightly raises energy cost, and
  the ASSUMED wear (₹8,000 per extra mill start), start energy, rescheduling and inventory costs exceed the saving.
  Production commitments are met. These costs are editable; they are the dominant uncertainty.
* The **DISCOM** loses: customers' bill savings are its lost retail revenue (₹59.9 lakh/yr base) while the change in
  power-purchase cost is small (the IEX hourly shape on 19 Jun is flat in the evening; cement moves mill hours out of
  cheap night hours). More optimistic assumptions make it worse because customers save more. Losses, deferral and
  capacity value are NOT COMPUTED unless supplied. In the conservative case break-even participation exists; in base
  and optimistic each extra household lowers the DISCOM net.
* **SuryaSetu** needs ~38 C&I sites (base) to cover the ASSUMED ₹80 lakh/yr fixed operations; households never cover
  their cost to serve at these test fees. Fees are ASSUMED test values — SuryaSetu has no published price.
* **SLDC**: no revenue is assumed; benefits are indicators unless a deviation or capacity rate is supplied.

Double-counting rules are listed on the page and in `ECONOMIC_RULES`.

## 4. Tests (actual results of this session)

* `tests/test_v31_integration.py`: **22 passed** — determinism and run ID; aggregation; labels; simulated never
  verified; negative results kept; transfers balance; case ordering; cement costs and production; propagation of
  home solar → DT-R1 → F-URB and SLDC solar; mall solar → DT-C1 → F-URB → SS-A → SLDC → mall and DISCOM finance (F-IND
  unchanged); cement maintenance → F-IND (DT-C1 unchanged); participation → DT-R1 and DISCOM; economic override changes
  economics only; delivery factor moves realisation not plan; invalid inputs rejected; API (same run ID, 404/422);
  Tomorrow and run share one calculation; batch scenario stored as a run whose DT peak matches.
* `tools/v31_journeys.js` (browser): same run ID on all nine run pages; Explorer drill-down; Tomorrow mall solar
  0.4 → new run, F-URB energy 39,837 → 41,018 kWh, SLDC and Explorer show the new run; household subscription ₹400 →
  household net 6,213 → 2,001 ₹/yr, new run; household app separates simulated and verified; Explorer fits 400 px;
  no page errors, no failed API calls. **ALL PASSED.** Screenshots in `docs/v31/figures/`.
* Full regression (`pytest tests experiments`): **758 passed, 5 skipped, 0 failed** (25 min 43 s; 736 before V3.1 + 22 new).

## 5. Changed files

New: `suryasetu/v3/integrated.py`, `web/v3/v31.js`, `web/v3/vendor/leaflet/*`, `tests/test_v31_integration.py`,
`tools/v31_journeys.js`, `tools/v31_route_audit.js`, `docs/v31/*`.
Modified: `suryasetu/v3/server.py` (run routes, vendor route, Tomorrow uses the shared plan cache, batch network
option), `suryasetu/v3/tomorrow.py` (plan exposes funnel and the bill's energy / demand split; malformed maintenance
window → clear 422 instead of a crash), `suryasetu/v3/batch.py` (network option), `web/v3/index.html`, `core.js`
(limited mode no longer hides Operations), `tomorrow.js`, `stage13.js`, `ops.js`, `impact.js`, `v3.js` (moved-page
links), `app.css`. No production engine (scheduler, feeder engine, platform) was changed.

## 6. Limits

* The network, ratings and positions are invented for demonstration; feeders are active-power sums (no load-flow,
  no losses); the residential response is linearly scaled.
* One design day (19 Jun 2020 weather, 2025 prices); annualisation uses qualifying-day counts.
* Open-Meteo and OpenStreetMap tiles were not reachable from the build sandbox; the forecast and basemap paths are
  untested here (reference weather and the plain map background were used).
