# V3.1 route and feature audit (before editing)

Audited on 17 Dec 2026 at commit `30bb2e2` (branch `platform/demonstrator`), V3 server `python -m suryasetu.v3`
with the public data present. Method: every navigation page opened in a headless browser by
`tools/v31_route_audit.js` (records render errors, failed API calls, page size, charts, red notes); the API routes
listed from the FastAPI app; the household-app, SLDC and network code read directly. Labels were not trusted:
each finding below comes from the page, the route or the code.

## API

* 122 routes in the combined server: full-site backend (`/api/run`, `/api/re/*`, ...), platform API (`/api/discom/*`,
  `/api/network/*`, `/api/sldc/report`, ...) and 18 V3 routes (`/api/v3/*`).
* `GET /api/sldc/report` exists (platform, V2 SLDC persona) and summarises DT-01 evening blocks from
  `results/platform/demo_summary.json`. **No V3 page called it.**
* No route connected the Tomorrow site plans to any network, DISCOM or SLDC figure. There was **no common run ID**:
  Tomorrow plans (`/api/v3/tomorrow/{site}`), the full-site LP run (`/api/run`), the platform demo (DT-01) and the
  feeder engine (`results/platform/feeder_fdr2.json`) were four separate calculations.

## Pages (46, all rendered; 0 page errors; 0 failed API calls)

| Page | Label | Text chars | Charts | Red notes | Page errors | Failed API |
|---|---|---|---|---|---|---|
| `ops/overview` | Overview | 4512 | 1 | 0 | 0 | 0 |
| `ops/network` | Network | 2299 | 1 | 1 | 0 | 0 |
| `ops/transformer` | Transformer | 1828 | 1 | 0 | 0 | 0 |
| `ops/customer` | Customer | 1567 | 0 | 0 | 0 | 0 |
| `ops/discom` | DISCOM | 3462 | 1 | 0 | 0 | 0 |
| `ops/field` | Field team | 2178 | 0 | 0 | 0 | 0 |
| `sim/journeys` | Guided journeys | 1976 | 0 | 0 | 0 | 0 |
| `sim/batch` | Run batch | 1056 | 0 | 0 | 0 | 0 |
| `sim/day` | Operating day | 804 | 0 | 0 | 0 | 0 |
| `sim/city` | City & grid | 1884 | 1 | 0 | 0 | 0 |
| `sim/prices` | Price & load | 2597 | 3 | 0 | 0 | 0 |
| `sim/studio` | Scenario studio | 5159 | 1 | 1 | 0 | 0 |
| `sim/market` | Market & financial value | 3003 | 0 | 0 | 0 | 0 |
| `sim/reliability` | Grid reliability | 4282 | 5 | 0 | 0 | 0 |
| `plan/overview` | 1 · Site overview | 3353 | 1 | 0 | 0 | 0 |
| `plan/config` | 2 · Flexibility configuration | 3641 | 0 | 0 | 0 | 0 |
| `plan/run` | 3 · Run optimisation | 1889 | 0 | 0 | 0 | 0 |
| `plan/results` | 4 · Results & economics | 6924 | 2 | 0 | 0 | 0 |
| `plan/compare` | 5 · Scenario comparison | 1287 | 1 | 0 | 0 | 0 |
| `impact/energy` | Energy impact | 2648 | 1 | 0 | 0 | 0 |
| `impact/network` | Network impact | 1683 | 1 | 0 | 0 | 0 |
| `impact/economic` | Economic impact | 2177 | 2 | 0 | 0 | 0 |
| `impact/finance` | Facility economics | 3281 | 0 | 0 | 0 | 0 |
| `impact/customer` | Customer impact | 1185 | 1 | 0 | 0 | 0 |
| `impact/carbon` | Carbon & renewables | 2027 | 0 | 0 | 0 | 0 |
| `impact/pitch` | Claims vs evidence | 8039 | 0 | 0 | 0 | 0 |
| `customer/tomorrow` | Tomorrow's Energy Plan | 3413 | 3 | 0 | 0 | 0 |
| `customer/home` | Residential | 5199 | 1 | 0 | 0 | 0 |
| `customer/commercial` | Commercial buildings | 5459 | 1 | 0 | 0 | 0 |
| `customer/industrial` | Industrial plants | 5361 | 1 | 0 | 0 | 0 |
| `customer/library` | Equipment & process library | 10368 | 0 | 0 | 0 | 0 |
| `customer/app` | Household app | 75 | 0 | 0 | 0 | 0 |
| `customer/plan` | Feasibility & plan | 1922 | 1 | 0 | 0 | 0 |
| `customer/discom` | DISCOM view | 1930 | 0 | 1 | 0 | 0 |
| `re/utilisation` | A · Renewable energy utilisation | 7127 | 2 | 0 | 0 | 0 |
| `re/procurement` | B · Market procurement strategy | 5159 | 2 | 0 | 0 | 0 |
| `re/flexbess` | C · Flexibility vs BESS | 677 | 0 | 0 | 0 | 0 |
| `re/adoption` | D · Customer adoption & incentives | 8007 | 0 | 0 | 0 | 0 |
| `re/risk` | E · Demand response & procurement risk | 4191 | 2 | 0 | 0 | 0 |
| `ev/verification` | Verification | 2518 | 0 | 0 | 0 | 0 |
| `ev/sources` | Sources & datasets | 8547 | 0 | 0 | 0 | 0 |
| `ev/forecast` | Forecast benchmark | 4336 | 4 | 0 | 0 | 0 |
| `ev/integration` | Integration registry | 3201 | 0 | 0 | 0 | 0 |
| `ev/data` | Data & provenance | 4532 | 0 | 0 | 0 | 0 |
| `ev/limits` | Assumptions & limitations | 2488 | 0 | 0 | 0 | 0 |
| `ev/protocols` | Protocols | 2612 | 0 | 0 | 0 | 0 |
The three red notes are correct model outcomes (head limit still exceeded on the synthetic feeder; network limits not
fully met in one studio configuration; FDR-01 overloaded in one delivery scenario), not failures.

## Findings

| Area | Finding | Status before V3.1 |
|---|---|---|
| SLDC | No SLDC page anywhere in the UI; "SLDC" appeared only in the evidence integration/protocol text. Backend data existed (`/api/sldc/report`, `demo_summary["sldc"]`). | **Hidden** |
| City map | `sim/city` is the full-site synthetic SVG layout. Not geographic, not linked to the three Tomorrow sites, no layers or filters, no drill-down to a site plan. | **Incomplete** |
| Operations | Overview, Network, Transformer, Customer, DISCOM, Field read the full-site run or DT #4417 replay; none reflected a Tomorrow plan. No Feeder page; no Explorer; no SLDC. | **Disconnected** |
| Common model | Four separate calculations, no run ID shared across pages. A change in a site plan changed nothing outside Tomorrow. | **Missing** |
| Household app | Rewards tab labelled simulated M&V as "Your verified flexibility" and "Verified kWh"; zeros (no device accepted, declined scenario) shown as 0.00 kWh / ₹0.00 with no explanation. | **Misleading** |
| Economics | Facility economics (`impact/finance`, per case), full-site economic impact, platform pricing calculator (every input required) and a DISCOM low/base/high case existed separately. No aggregator, no SLDC/system, no stakeholder view, no break-even, no link to the active scenario. | **Incomplete** |
| Batch | Runs Tomorrow plans per site; results did not reach any network or economics figure. | **Incomplete** |
| Navigation | Customer area mixed customer pages with a DISCOM view; Operations had no sub-pages for Explorer, Feeder or SLDC. | **Incomplete** |
| Limited mode | Without downloaded data the UI redirected every `#ops` link to Tomorrow. | Works, but hid Operations |

## What V3.1 changed in response

See `docs/v31/HANDOVER.md`. In short: one integrated run (`suryasetu/v3/integrated.py`, `/api/v3/run`) with one run ID
feeds new Operations pages (Overview, City & Grid Explorer, Transformer, Feeder, DISCOM, SLDC), the SLDC view in
Renewable & Market, Stakeholder economics and an evidence page; Tomorrow and Run batch write into it; the household
app separates forecast, scheduled, simulated, measured and verified; the earlier operations pages moved, unchanged, to
Simulation Studio.
