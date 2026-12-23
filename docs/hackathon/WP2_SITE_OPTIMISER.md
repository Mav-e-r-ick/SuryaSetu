# WP2: one site optimiser with a demand guard

## One implementation

There is one site optimiser. Its mixed-integer programme lives in `suryasetu/product/planner.py` and is solved with HiGHS through `scipy.optimize.milp`.

`suryasetu/core/site_optimiser.py` is the entry point for sites billed under an official tariff order. It does not hold a second programme; a test checks this. It provides:

- `Site`, the site description;
- `optimise(site, day, forecast, state)`, which plans one day;
- `replan(site, from_ts, actuals, forecast=…, previous=…)`, the rolling re-plan;
- `compare(...)`, which runs strategies A–C;
- `run_id(...)`, which gives each plan a deterministic ID.

Customer-entered product tariffs still use the original path, which charges a daily peak proxy. That path is unchanged, apart from two things:

- it now reports a plan status;
- it fixes the AHU and lighting site balance (see "Behaviour changes" below).

## Objective under an official tariff

All terms are taken from the bill engine (`suryasetu/tariff`), so the plan and the bill cannot disagree.

- **Energy.** Each slot is priced from `slot_prices`: (base + ToD + wheeling) per kVAh ÷ PF. The P50 import is priced.
- **Demand charge.** `B ≥ pct × MD_j` for every 30-minute block j in the 06:00–22:00 window, and `B ≥ B⁰`.
  - `B⁰ = billing_demand(month-to-date MD, contract floor, history floor)`. This is the amount the month already owes.
  - The cost is `rate × (B − B⁰)`. A new peak costs its full monthly increase, not a daily share.
- **Contract excess.** `E ≥ MD_j − CD` at any hour (A-TAR-03). The cost is `rate × 1.5 × (E − E⁰)` (p.332).
- **Demand guard.** `MD_j` is computed on the P90 demand − P10 solar import.
  - The plan therefore pays for, and commits to, a demand level `M* = B / pct` that holds even in the stressed case.
  - `guard_kw` gives the same level in kW, for real-time demand limiting.
- **Other terms:**
  - export, credited only if the order credits it (TPC-D: none, A-TAR-04);
  - diesel, in outage slots, with its capacity checked at P90;
  - battery wear.
- **Check against the bill engine.** `money.objective_check` compares the MILP's tariff cost with the bill engine's cost of the same schedule. On the test site and on SITE-281 the difference is ₹0.00.

## Hard caps and plan status

Contract demand is a hard cap by default. A demand target `md_target` can be added. Both apply to the P90 case in blocks that end after the re-plan time.

If the caps cannot be met:

- the plan is **NO FEASIBLE PLAN** (`suryasetu/core/plan_status.py`);
- every asset keeps its usual schedule, and nothing is dispatched;
- a diagnostic, labelled "DIAGNOSTIC — NOT AN APPROVED OPERATING SCHEDULE", reports the lowest P90 demand any schedule of these assets could reach. It comes from a separate solve that minimises the peak.

Nothing is relaxed to make a plan pass.

Every plan carries a checklist, verified on the returned schedule rather than taken from the solver:

1. solver solution
2. power balance
3. asset ratings
4. EV energy by departure
5. tank levels
6. temperature bands
7. battery state of charge
8. demand guard
9. caps
10. executed intervals unchanged (re-plans only)
11. energy accounting: shifted ≠ saved

The checks come from Stage 13, generalised. Stage 13 now uses the same module.

## Re-planning

`replan` fixes the intervals already executed:

- **Assets:** each asset's measured power, or else the previous plan's power, within ±0.001 kW (the rounding of reported plans).
- **Site load and solar:** what was measured.
- **States:** temperatures and tank levels before `from_ts` are treated as facts, not limits.
- **Demand:** the month's demand variable sees the executed peak. If the morning ran hot, the plan owns that peak.

## Business (mall) wiring

`suryasetu/s300/business_plan.py` connects the Surya300 malls SITE-281…290 (SYNTHETIC) to the optimiser. They are billed under MERC TPC-D HT II Commercial FY2025-26 (REAL_PUBLIC).

Routes, which need a business account:

- `GET /api/product/business/malls`
- `GET /api/product/business/plan`
- `GET /api/product/business/compare`
- `POST /api/product/business/replan`

Results carry the banner "SYNTHETIC SITE · REAL TARIFF · SIMULATED EXECUTION".

The adapter's assumptions are registered in `data/catalogue/ASSUMPTIONS_REGISTER.csv`:

| ID | Assumption |
|---|---|
| A-OPT-01 | Average power factor 0.98. |
| A-OPT-02 | Contract demand is 110 % of the highest unmanaged 30-minute kVA, rounded up to 50 kVA. The package's sanctioned limit is about 1.8× each mall's peak; used as contract demand, its 75 % floor would set every bill. |
| A-OPT-03 | Month-to-date demand comes from the package's earlier days. There are no preceding months, so the 11-month history floor is not applied. |

## Known limitation

The chiller model allows the building to end the day up to 0.5 °C warmer than usual. This predates WP2. The plan then uses less chiller energy, which is borrowed from the next day; the energy accounting labels it "shift with reduced energy", not "avoided". WP4 (the mall HVAC model) must close the day at the usual thermal state before any WP5 saving claim.

## Behaviour changes

- **AHU and lighting site balance.** The planner left the usual power of curtailable assets (AHU, non-essential lighting) out of the site import it optimised. The peak proxy and site limit were therefore understated by that power. It now enters the balance as a constant. Customer-tariff plans that include an AHU can change slightly as a result.
- **Plan status on customer-tariff plans.** These plans now carry `plan_status`. If the stressed import would exceed the contract limit, the plan is reported as NO FEASIBLE PLAN. Previously this case was handled by the documented "max(contract, unmanaged stressed)" rule without being flagged.
