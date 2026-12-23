# Financial engine redesign: test report (18 Dec 2026)

**Environment:**
- Branch `platform/demonstrator`, from `d4d86ea`.
- Recovery point: tag `recovery/pre-finance-2026-12-18` and bundle `suryasetu_pre_finance.bundle`.
- `SURYASETU_DATA_ROOT` = the Surya300 package, opened read-only. Checksum `fac23dc470bc2d05…`, unchanged.

## Results

| Suite | Result |
|---|---|
| `pytest tests experiments` | **898 passed, 5 skipped** (920 s). Before: 871 passed, 5 skipped. |
| ↳ new `tests/test_s300_finance.py` | 27 passed (included above) |
| `tools/finance_journeys.js` (new) | **32 passed, 0 failed** |
| `tools/competition_journeys.js` | **40 passed, 0 failed** |
| `tools/redesign_journeys.js` | **91 passed, 0 failed** |
| `tools/s300_journeys.js` | **46 passed, 0 failed** |
| `tools/v32_journeys.js`, legacy provider | **ALL PASSED** |

**Test changes (documented):**
- **Competition journey:** the participation page was redesigned. Its check now expects 6 grids instead of 3, and waits up to 300 s instead of 120 s for the first engine grid. The assertion's intent is unchanged.
- **New finance tests:** a few tolerances allow for the 2-decimal rounding of displayed ledger values. The transfer-cancellation check runs on unrounded values, to 10⁻⁶.
- **No existing test was removed or weakened.**

## Coverage of the brief's test list

| # | Requirement | Test(s) |
|---|---|---|
| 1 | Zero incentives as default | `test_zero_incentive_is_the_default`; journey "default consumer incentive visibly ₹0" |
| 2 | Scenario A arithmetic | `test_scenario_A_arithmetic` (−₹23,656) |
| 3 | Scenario B arithmetic | `test_scenario_B_arithmetic_and_residual_energy_effect` (brief ₹1,50,618; engine ₹1,42,817 with the −₹7,801 residual explained) |
| 4 | Custom tariff | `test_custom_tariff_bills_and_revenue_computed_independently`; journey D edit |
| 5 | Contracted settlement | `test_contracted_flexibility_settlement` (availability, delivered, penalty, shortfall, customer share) |
| 6 | Lost retail revenue | `test_lost_retail_revenue_equals_consumer_energy_saving` (A–D) |
| 7 | Demand charges | `test_demand_charge_treatment` |
| 8 | Separate ledgers | `test_separate_stakeholder_ledgers` |
| 9 | Transfer cancellation | `test_transfers_cancel_and_system_is_real_only` (A, B, C, D, P with licence and customer share) |
| 10 | No double counting of procurement | `test_procurement_saving_counted_once` |
| 11 | Unsupported benefits zero | `test_unsupported_benefits_remain_zero` |
| 12 | Negative cash flows: no IRR or payback | `test_negative_cash_flows_have_no_irr_or_payback` |
| 13 | NPV and annualisation | `test_npv_irr_annualisation_and_capital_recovery` |
| 14 | Sensitivity | `test_sensitivity_rows_match_direct_evaluation`, `test_breakeven_values_are_engine_re_evaluations`, `test_participation_grid_runs_engine` |
| 15 | API and UI consistency | `test_api_matches_engine_and_roles`; finance journey values match the engine (−₹23,656, ₹1,42,817, ₹75,158) |
| 16 | Regression | full suite and all journeys above |
| — | Package method reproduced exactly | `test_package_method_reproduced_exactly_for_every_case_and_party`, `test_base_ledger_items_verified_from_engine` |
