# SuryaSetu V3: handover

**Move flexible demand. Protect the transformer. Make better use of renewable energy.**
SuryaSetu turns distributed customer flexibility into measurable, coordinated value for consumers and the distribution network. V3 is a demonstration environment: modelled networks and facilities, simulated execution, demonstration adapters, no live utility connection.

## 1. Product improvements
- One product (`python -m suryasetu.v3` → http://127.0.0.1:8097) in the earlier SuryaSetu design system (forest green, solar orange, blue for modelled data, purple for assumptions, red only for violations), with its charts, city & grid map, planner and market pages retained, and the V2 platform underneath.
- **Customer & Plant**: residential, 6 commercial buildings (office, hotel, hospital, mall, warehouse, cold-chain warehouse) and 6 industrial plants (steel melt shop, cement grinding, fertiliser utilities, textile mill, dairy, potato cold store), each built from the equipment library and scheduled by the site MILP. Per facility: 24-hour import, flexibility funnel (kWh and kW apart), strategies A–E plus a network-aware plan, equipment table with approve / reject / fail and live re-planning, load breakdown, constraint checks, financials.
- **Equipment & process library**: 54 entries with class, limits, control path, evidence and confidence.
- **Operations → Network**: two substations, three feeders, six transformers; coincident feeder load; risk ranking; the remaining F-2 constraint shown as a reinforcement question.
- **Simulation Studio**: guided journeys A–F (F is an interactive stress run), operating day step by step (eight-gate simulated automation).
- **Impact → Facility economics**: NPV / IRR / payback per facility, incentive needed for network-aware scheduling, DISCOM value kept separate.
- **Verification & Evidence**: source register, forecast benchmark, integration registry.
- Removed from the product surface: "LIVE BACKEND" chips (now "MODELLED"), run IDs (tooltips only), judge-journey bar, developer footer.

## 2–7. Documents
| Item | Document |
|---|---|
| Research report and source register (22 sources), dataset inventory, suitability matrix | [V3_RESEARCH_REPORT.md](V3_RESEARCH_REPORT.md) |
| Equipment and flexibility knowledge base | [V3_EQUIPMENT_LIBRARY.md](V3_EQUIPMENT_LIBRARY.md) |
| Architecture | [V3_ARCHITECTURE.md](V3_ARCHITECTURE.md) |
| Forecasting, flexibility, optimisation, financial model, M&V | [V3_METHODS.md](V3_METHODS.md) |
| Engineering audit and plan | [V3_AUDIT_AND_PLAN.md](V3_AUDIT_AND_PLAN.md) |

## 8. Screenshots
`figures/`: overview, residential, commercial, industrial, network, renewable, stress, operating day, library, economics, sources, forecast, integration.

![overview](figures/00_overview.png)

## 9. Demonstration
```
python -m suryasetu.v3                     # http://127.0.0.1:8097
python tools/v3_cases.py                   # optional: recompute facility cases (≈ 4 min)
python -m suryasetu.v3.forecast_bench      # optional: recompute the forecast benchmark (needs local meter data)
node tools/v3_journeys.js                  # click through the six journeys (Playwright)
```
Script: Overview (KPIs, 24-hour SS-1 chart) → A Residential (untick the EV, re-run) → B Commercial (office: pre-cooling, demand charge; hospital: clinical load untouched) → C Industrial (cement: site plan raises evening import, network-aware plan cuts it at ₹2,924/day) → D Network (F-2 still over its head limit) → E Renewable & Market → F Stress (cloud + chiller comms failure + withheld approval: delivered saving ₹0, nothing unapproved controlled).

## 10. Test results
Full suite `pytest tests experiments`: **715 passed, 5 skipped, 0 failed** (V2: 695; +20 V3 tests). V3 tests cover library completeness, critical-load handling, energy balance, contract demand, comfort, unit separation, funnel order, approvals, failures, network signal, PV scaling, forecast leakage and imputation, metric arithmetic, selection rule, source register, server routes, input validation and UI artefacts. Two tolerances are relative 1e-3 because stored series are rounded to 3 decimals. Playwright: six journeys, no page errors, no API errors, 400 px phone width without sideways scrolling.

## 11. Known material limitations
- Real interval data: 84 household meters (UP, 2020). Commercial and industrial facilities are engineering models calibrated to BEE EPI (commercial 1.1–1.3× after an assumed seasonal factor) and PAT sector knowledge, not metered sites. Forecasts for those segments are not evaluated.
- Transformer and feeder loads are sums of real or modelled homes; F-2 repeats the same meters. No voltage, losses or reactive power.
- Weather is 2020 observations; day-ahead solar uses no NWP. IEX prices are 2025 on a 2020 load day.
- Tariff rates for C&I are assumed (ToD windows reported). Capex, O&M and equivalent days per year are assumptions; savings are design-day values, and commercial savings are dominated by demand charges and better-than-thermostat control.
- Execution is simulated; all integrations are demo or mock adapters; nothing is field-verified.
- Not done: data downloads for eMARC and I-BLEND (need your permission and licence checks); separate commercial forecast models; organisation/user management UI.

## 12. Next steps for real-world validation
1. Approve downloading Prayas eMARC and I-BLEND; extend the benchmark to a second state and one real commercial campus.
2. One C&I shadow pilot (8 weeks, no control hardware): reproduce three bills, then measure savings on the site's own meter.
3. A DISCOM data agreement for 3–5 DTs with DT meters: validate the coincident-load model and the risk ranking.
4. Hardware-in-the-loop bench for one controller class (OCPP charger or BMS) before any live control.
5. Replace assumed tariff rates with the commission's order; obtain a licensed weather forecast.
