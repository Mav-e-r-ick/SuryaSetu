# Economic model

All costs, tariffs and incentives in this build are **ASSUMED** unless a source is given. Every assumption lives in one
editable registry: `platform/economics.py` (`CONSUMER`, `DISCOM`) and `platform/config/tariffs.json`.

## 1. Customer bill

`balance.settle_day` and `monthly_bill`:

- **Energy.** Slab rates for residential tariffs, flat rates for C&I, times the ToD multiplier:
  - UP-IL-RES: solar 09–17 h × 0.9, peak 18–22 h × 1.1;
  - UP-IL-COM and UP-IL-IND: × 0.8 and × 1.2.
- **Settlement.**
  - Net metering: per-ToD-zone netting; surplus credited at ₹2.5/kWh.
  - Net billing: imports at the ToD price, exports at the export rate.
  - Gross metering: all PV sold at ₹3.0, all load bought.
- **Fixed charge** (₹/kW-month of sanctioned load) and **demand charge** (₹/kVA-month on the peak, at 0.9 pf).
- The tariffs follow the structure of the Electricity (Rights of Consumers) Amendment Rules 2023 ToD framework. The
  rupee values are placeholders and **must be replaced by the applicable SERC tariff order** before any customer use.

## 2. Customer savings

- **Daily saving** = bill(A, habitual) − bill(E, SuryaSetu) on the same day, physics and tariff.
- **Per recommendation** = the day re-billed with only that device changed (minimum ₹0.50, otherwise not shown).
- **Annual saving** = sum over 12 representative days (the 15th of each month, real 2020 weather) × days in the month.
- Comfort is reported beside every bill. An option that is cheaper because it leaves rooms hotter is flagged:
  static timers at Meena's home are ₹40 a year cheaper than SuryaSetu but leave 1,105 K·h a year outside her band.

## 3. Investment appraisal (`economics.appraise`)

- **Cash flows.** Year 0 = −capex + subsidy. Years 1..life = saving × (1 + escalation)^(y−1) × (1 − degradation)^(y−1)
  − O&M.
- **Outputs.** NPV at 10 %, IRR (bisection), simple and discounted payback.
- **Verdicts.**
  - RECOMMENDED: NPV > 0, payback < life, and it fits the budget.
  - NOT AFFORDABLE: NPV > 0 but over the budget.
  - NOT FINANCIALLY JUSTIFIED: otherwise.
- **Incremental credit only.** Hardware options are credited only with the saving they add on top of optimising the
  existing system, so the optimisation saving is never counted twice.
- **Sensitivity.** One-at-a-time on capex ±30 %, saving ±30 %, escalation 0–6 % and discount rate 8–14 %, using the
  same subsidy, O&M, degradation and escalation as the appraisal.

| Consumer assumption | Value | Source / status |
|---|---|---|
| Solar capex | ₹55,000 per kWp | ASSUMED, typical residential quote level |
| PM Surya Ghar CFA | ₹30,000/kW for the first 2 kW, ₹18,000 for the 3rd kW, cap ₹78,000 | FACT (pmsuryaghar.gov.in, state portals). Applied only if the customer confirms eligibility. |
| Solar life / O&M / degradation | 25 y / ₹500 per kWp-year / 0.5 % a year | ASSUMED |
| Battery capex / life / O&M | ₹22,000 per kWh / 10 y / ₹500 a year | ASSUMED |
| Controller per device / life | ₹2,000 / 7 y | ASSUMED |
| Discount rate / tariff escalation | 10 % / 3 % a year | ASSUMED |

### Showcase results (MODELLED, ASSUMED costs)

The full table is in `results/platform/showcase_investments.json`.

- **Meena's home.** Optimisation alone saves about ₹7,600 a year against habit. Adding 2 kWp of solar with the CFA:
  NPV about +₹32,500, recommended. A 5 kWh battery: NPV about −₹97,000, not financially justified. Solar + battery:
  not justified.
- **Battery verdict.** At ₹22,000 per kWh and ₹2.5/kWh export, a household battery does not pay back on bill savings.
  This matches the earlier reliability-economics experiment (BESS-1 not justified).

## 4. DISCOM programme (`economics.discom_case`)

| DISCOM assumption | Low | Base | High |
|---|---|---|---|
| Qualifying days a year | 60 | 120 | 180 |
| Incentive per verified kWh | ₹1 | ₹2 | ₹3 |
| Hardware per enrolled home | ₹1,500 | ₹2,500 | ₹4,000 |
| Platform fee per DT-month | ₹500 | ₹1,000 | ₹2,000 |
| Integration per DT | ₹20,000 | ₹40,000 | ₹80,000 |
| O&M per home-year | ₹100 | ₹200 | ₹400 |
| M&V per DT-year | ₹2,000 | ₹5,000 | ₹10,000 |
| Discount rate / horizon | 11 % / 5 y | 11 % / 5 y | 11 % / 5 y |

The value lines are kept separate. See `DISCOM_INTEGRATION_GUIDE.md`.

- **Energy value** uses the procurement change at the IEX DAM 2025 hourly mean. It is not shifted kWh × a spread.
- **Capacity deferral** is credited only from a stated augmentation plan: present value = cost × (1 − 1/(1+r)^N).

DT-01 base case: energy ₹5,611 a year; incentives −₹4,615; retail revenue −₹1,447; operating cost −₹30,600; capex
₹2.1 lakh; **NPV −₹3.25 lakh**. Operating cost alone is about 5.5 times the energy value, so the programme cannot pay
for itself on one DT's energy value.

**Break-even check (arithmetic on the stated formula).** Deferring an augmentation costing ₹5 lakh by 3 years at 11 %
is worth ₹5 lakh × (1 − 1/1.11³) ≈ ₹1.34 lakh. That still leaves the base case negative. Positive cases need several
of these together:

- much lower per-home costs;
- devices that are already connected (zero hardware);
- regulatory payments for verified flexibility.

## 5. Emissions

- **Flat factor.** CEA CO₂ baseline v21 (FY2024-25) weighted average 0.710 tCO₂/MWh, with build margin 0.512 and
  operating margin 0.961 as the range. A flat factor gives a pure time shift **zero** benefit; only the net energy change
  counts. DT-01: −0.50 kWh → −0.35 kg CO₂ on the day.
- **Time-varying estimate.** The Grid-India hourly average mix gives −3.3 kg. That is an average intensity, not a
  marginal factor, and is labelled so.
- CEA has since published v22 (Aug 2026); updating the factors is listed as a remaining task.
