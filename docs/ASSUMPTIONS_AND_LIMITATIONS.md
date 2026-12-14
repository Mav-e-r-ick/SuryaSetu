# Assumptions and limitations

This document lists every material assumption and every capability the submission does not support. Parameter-level
registers remain in `data/catalogue/ASSUMPTIONS_REGISTER.csv`, `docs/STAGE11E_ENGINEERING_ASSUMPTIONS_REGISTER.md` and
the website page Verification & evidence → Assumptions & limitations.

## 1. Material assumptions

| Area | Assumption | Effect if wrong |
|---|---|---|
| Network | The full-site topology, ratings, power factors and tie are synthetic | Which asset binds, and how much flexibility is needed, would change on a real network |
| Network | 15-minute average active power is a sufficient loading proxy | Voltage, reactive power, losses and phase imbalance could bind first |
| Households | 84 CEEW profiles repeated across 251 or 408 homes represent a neighbourhood | Repeats are correlated; diversity and peak coincidence may be misstated |
| Households | 2020 load (including the COVID-19 lockdown) represents normal demand | Demand shape and level may differ today |
| Appliances | Ownership, ratings and timings come from a seeded model | Real flexible load per home may be smaller or larger; recorded meters suggest about 0.076 kW shiftable per home |
| Appliances | AC comfort band 1 K; pump tank about 1 kWh-equivalent; EV same energy within its window | Flexibility scales directly with these parameters |
| Participation | 88 % of eligible homes enrol in the demonstration (ASSUMED SCENARIO); 40 % in the base preset | Zero overload is not reached below 88 % in this network |
| Delivery | Delivery shares in non-delivery scenarios are explicit assumptions, not probabilities | Expected performance is unknown until measured |
| Prices | IEX 2025 prices replayed against 2020 load on the same calendar date | Value on a real day could differ in either direction |
| Contracts | Contracted portfolio, take-or-pay conventional block (energy charge treated as sunk), 40 % green target, no sale | The market-position benefit changes with the real portfolio. If the energy charge is not sunk, the benefit is overstated by the cost of the extra 331 kWh taken. |
| RTM | RTM volume at the historical price is available when customers fail to deliver | Shortfall could cost more or be unavailable |
| Tariff | Retail ToD tariff for bill effects | Customer bill effects change with the real tariff |
| Incentives | ₹2 per verified kWh; 60 % budget cap; programme costs | Customer value and programme net value change proportionally |
| Carbon | CEA average factor 0.710; assumed per-source factors on the Grid-India mix | The sign of the estimate depends on the method |
| BESS | 600 kWh / 250 kW at PF-1 | Location determines which assets it can relieve |
| Business case | 150 homes, 0.3 kW per home, 2.45 h, 300 days, ₹5/kWh, ₹1.2 lakh hardware, ₹12,000 software | See `BUSINESS_CASE.md` section 4 |

## 2. Capabilities not supported

| Capability | Status |
|---|---|
| Physical transformer identification, meter-to-transformer mapping, transformer-side validation | NOT AVAILABLE |
| Calibrated digital twin of any real transformer | NOT AVAILABLE. Current maturity: class 3, historical-data-driven representative simulation. |
| Live data connection, live device control, physical relay operation | NOT IMPLEMENTED. Firmware is host-compiled only. |
| Utility deployment, DISCOM integration, ADMS / DERMS certification | NOT IMPLEMENTED |
| Actual customer enrolment, response or delivery | NOT AVAILABLE |
| AC power flow, voltage, losses, protection, fault current | NOT MODELLED |
| Restoration beyond the recorded TIE-12 transfers | NOT MODELLED. The price-optimal Stage 11E schedule makes the hospital-first transfer infeasible. |
| Trading profit, bidding, clearing and settlement | NOT COMPUTED |
| Deviation-settlement costs, contractual compensation | NOT COMPUTED |
| NPV, IRR, annual payback for the city simulation | NOT COMPUTED (one reference day) |
| Facility programme costs, BESS sizing, reinforcement costs | NOT COMPUTED |
| Marginal emissions | NOT COMPUTED |
| Avoided solar curtailment | NOT COMPUTED (no interval curtailment data) |
| Appliance-level measured data for Indian homes | NOT AVAILABLE in the project (candidates identified, not downloaded) |
| Representative-year operation of the full-site network | NOT COMPUTED |
| Household geysers on the full-site network | NOT MODELLED |

## 3. Wording rules used across the project

- "Shifted" energy is moved in time. It is never called saved energy.
- "Procurement-cost reduction" and "market-position benefit" are modelled figures. They are not profit, trading revenue
  or realised savings, and they are never added together.
- "88 %" is always labelled ASSUMED SCENARIO.
- The network is "representative synthetic"; it is never called a real city or a DISCOM network.
- The system is a "historical-data-driven representative distribution-network simulation", not a digital twin of a
  physical asset.
- G-DAM purchases are green procurement accounting, not additional generation or avoided emissions.
- Flex Credits are programme bill-credit points, not carbon credits or RECs.

## 4. Known presentation limitations

- The DT #4417 recorded persona and the full-site modelled persona share the first name "Meena". Both are labelled on
  every page (recorded meter vs modelled household), and the two datasets are never merged.
- `RESULTS.md` is the October 2026 prototype ledger. Its wording ("real homes") reflects that stage; a scope note at the
  top explains it.
- The deck-arithmetic figures and the simulation figures appear together only on the "Original pitch vs evidence" page,
  in separate columns.
