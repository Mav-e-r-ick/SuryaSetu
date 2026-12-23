# SuryaSetu Home & Business — component inventory (19 Dec 2026)

Audit of what the consumer/business product layer reuses, modifies or adds. Nothing listed as reused was replaced.

| Area | Existing component | Decision |
|---|---|---|
| Interval data, forecasts (q10/q50/q90), weather, ToD prices | `suryasetu.s300.service.site_day` (Surya300 package, read-only) | **Reused** for the demonstration accounts |
| Plant packing re-timing (product buffer 0–1,000 t) | `suryasetu.s300.recommend.recommendation` | **Reused** for SITE-300; added to plan totals once |
| OCPP charging-profile encoding | `suryasetu.platform.integrations.OCPPAdapter` | **Reused** (sandbox encoder) |
| LP feeder optimiser | `suryasetu/optimiser.py` (`linprog`) | Kept; the site planner needs binaries (start times, on/off), so a new MILP was added beside it |
| Platform shell, router, charts, icons, toasts | `web/v3/core.js`, `s300.js`, `portal.js` | **Reused**; product registers its own areas (`home`, `biz`) and hides the platform header in product mode |
| Platform economics, DISCOM finance | `finance.js`, `suryasetu.s300.finance` | **Untouched** (financial-layer presentation to be discussed separately) |
| Equipment catalogue (47 types, common 32-field schema, classes A–F, 15 states) | — | **New** `suryasetu/product/catalogue.py` |
| Tariff model (flat, ToD, slab, custom; fixed, demand kW/kVA, PF, export schemes) | — | **New** `suryasetu/product/tariff.py` |
| Site MILP planner (96 × 15 min, per-asset physics) | — | **New** `suryasetu/product/planner.py` |
| Accounts, sites, onboarding, consent, audit, metrics | — | **New** `suryasetu/product/store.py` (JSON per account, atomic writes) |
| Command service (11-step sequence, adapters, policy) | — | **New** `suryasetu/product/commands.py` |
| Screens, recommendations, savings, reports, assistant | — | **New** `suryasetu/product/service.py` |
| REST API `/api/product/*` | `suryasetu/v3/server.py` | **Modified**: one `include_router` line |
| Home and Business front end, onboarding, design system | `web/v3/index.html`, `app.css` | **Modified**: one script tag; product CSS appended (`.p*` classes) |
| Tests | — | **New** `tests/test_product_engine.py` (42), `tests/test_product_api.py` (27), `tools/product_journeys.js` (57 checks) |
