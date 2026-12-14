# Renewable Energy & Market Opportunity layer (Stage 12)

SuryaSetu is a **market-position planning and decision-support system**. It is not an exchange trading member, places no bids and computes no trading profit. This layer adds the area **Renewable & market**, with five pages A–E. It sits on top of the full-site demonstrator and does not change the optimiser, the engine, the DT #4417 replay or any Stage 11B–11E result. The data audit that came before this build is in `RENEWABLE_MARKET_DATA_READINESS.md`.

## 1. Three levels, never merged

| Level | What it is | Evidence | Where it is used |
|---|---|---|---|
| A national / state | CREA Q2 FY2026-27: 1,462 MU solar and 373 MU wind curtailed, Jul–Aug 2026 | REAL — OFFICIAL STATISTICS (period total only) | Page A context only. **Never** inserted into the city simulation (tested). |
| B contracted / market | Contracted solar, a conventional block, G-DAM, DAM and RTM positions | ASSUMED SCENARIO portfolio; IEX 2025-06-20 prices (real, non-contemporaneous) | Pages A, B, C, E |
| C local | Rooftop PV on the synthetic full-site network | MODELLED FROM REAL INPUTS (NASA irradiance) | Page A, C |

The page displays this exact sentence: *"Approximately 23.6 MU/day of solar curtailment on average during July–August 2026, based on the reported two-month total."* It is always labelled India-wide, July–August 2026, a daily figure calculated from the period total, not specific to the synthetic network, and not an hourly series.

As an extra indicator, SuryaSetu combines the CREA curtailed total with 32,627 MU of solar delivered (from the Grid-India 15-min archive). That gives about **4.3 %** of available solar curtailed. This figure is labelled MODELLED FROM REAL INPUTS, because it joins two sources and CREA does not publish it. **Interval curtailment profile: NOT AVAILABLE.**

## 2. Modules (`suryasetu/experiments/remarket/`)

| Module | Content |
|---|---|
| `sources.py` | CREA record (verified 6 Dec 2026), national context, source register (publisher, title, URL, date, period, region, source, resolution, unit, licence, preprocessing, limitations), data-readiness matrix, market rules |
| `ledger.py` | `solve_raw` repeats the engine's own steps to get leaf-level schedules. Tests check it reproduces the stored site import. Also: renewable absorption ledger, 12-step DAM / G-DAM / RTM position with per-interval reconciliation, the seven value items, and 11 non-delivery scenarios with network re-checks |
| `flexbess.py` | Reference / flexibility only / BESS only / flexibility + BESS on an identical basis; BESS metrics; cost bands; least-cost feasible rule |
| `adoption.py` | STP segments, COM-B, EAST, 7Ps, ethics, truthful messages, A/B test designs, funnel, and the incentive budget rule |

API (additive, in `fullsite/server.py`): `GET /api/re/national`, `/api/re/absorption`, `/api/re/procurement`, `/api/re/risk`, `/api/re/adoption`, and `POST /api/re/flexbess`. Portfolio and incentive parameters are passed as query parameters; out-of-range values return 422.

## 3. Key accounting rules

- **Supply stack per interval.** Contracted RE is used first. The conventional block is dispatched between its technical minimum and the full block. Contracted RE the load cannot take is surplus: it is spilled, or sold if sale is allowed. The rest is the market requirement.
- **G-DAM and DAM.** G-DAM covers the green-target gap, placed in 09:00–17:00 and categorised as "solar" (ASSUMED, because the exchange data have no category split). DAM covers the remaining requirement, so DAM + G-DAM = requirement exactly.
- **RTM** covers only the real-time deviation. RTM purchases and sales never occur in the same interval.
- **Per-interval reconciliation.** In every interval: used RE + dispatched conventional + DAM + G-DAM + RTM buy − RTM sell − unresolved over-schedule = drawal. The maximum error is about 1e-13 kW. *Unresolved over-schedule* is day-ahead energy that was bought but neither consumed nor sold (sale disabled). It is shown openly on page E; its deviation-settlement cost is value item 6, which is NOT COMPUTED.
- **Contracted energy.** Contracted solar is must-take. The conventional block is take-or-pay and is dispatched between its technical minimum and the full block; its energy charge is treated as sunk (avoidable share 0). Contracted cost is therefore never counted as a saving. The change in conventional energy taken is shown next to the benefit: +401 kWh in the base case, worth about ₹185 at DAM prices. That treatment is valid only if the charge really is sunk. If the avoidable share is set above zero, the benefit is marked conditional and the cost of that energy is NOT COMPUTED.
- **Seven value items** are reported separately and sum exactly to the *modelled procurement and market-position benefit*. Items 5–7 (avoided curtailment value, avoided deviation costs, contractual compensation) are NOT COMPUTED. Trading profit is NOT COMPUTED.
- **G-DAM purchases** are green procurement accounting. They are not additional generation and are not counted as avoided emissions.
- **Absorption** is attributed in sequence: customer demand first, then the BESS. Absorption is counted as network-feasible only in intervals with no overload on any rated asset.
- **Renewable-aligned demand** (a timing metric) and **avoided renewable curtailment** are kept apart. Avoided curtailment is NOT COMPUTED as evidence. A conditional value is shown, labelled ASSUMED SCENARIO.

## 4. Results — base mixed participation (run `482bb8275807a2ff`, default portfolio)

All figures are per synthetic reference day. They use the IEX 2025-06-20 prices replayed against the 2020-06-20 load, and the default portfolio: conventional block 0.45 × mean, technical minimum 0.55, contracted solar 0.30 × daily energy, green target 40 %, no sale.

| Quantity | Value |
|---|---|
| Local PV (level C) | 1,928 kWh generated. Pushed upstream from PV buses: 502 → 242 kWh. **260 kWh now used locally**; none of it was curtailed in either case |
| Contracted solar (level B, assumed) | 10,274 kWh. Surplus 961 → 453 kWh. **505 kWh absorbed by added demand**, 3 kWh stored in BESS, all of it in intervals with no overload |
| Renewable-aligned demand | 1,887 kWh of 2,324 kWh added (437 kWh added outside renewable intervals); net +33 kWh |
| Market purchases (DAM / G-DAM / RTM, kWh) | Unmanaged: 10,856 / 363 / 0. With flexibility: 9,900 / 468 / 0 |
| Market cost | ₹41,846 → ₹36,367 |
| Value items 1 / 2 / 3 | ₹7,450 / −₹1,972 / 507 kWh (the ₹ value of item 3 is already inside items 1–2) |
| Modelled procurement and market-position benefit | **₹5,479**. The engine's figure with every kWh at the DAM price is ₹5,076 |
| Green share of drawal | 28.3 % → 30.0 %. Gap to the 40 % target: 3,901 kWh, of which 3,433 kWh is not met by G-DAM |

### Non-delivery scenarios (explicit assumptions, no probabilities)

| Scenario | Delivered / verified evening kWh | Non-delivery kWh | RTM purchase kWh (₹) | Unresolved over-schedule kWh | Benefit ₹ | Overload kWh (Δ vs unmanaged) |
|---|---|---|---|---|---|---|
| R100 | 690 / 690 | 0 | 0 | 0 | 5,479 | 29.3 (−64.0) |
| R75 | 518 / 518 | 0 | 0 | 0 | 4,526 | 45.3 (−48.0) |
| R50 | 345 / 345 | 0 | 0 | 0 | 3,544 | 61.3 (−32.0) |
| R25 | 173 / 173 | 0 | 0 | 0 | 2,537 | 77.3 (−16.0) |
| R0 (customers) | 0 / 0 | 0 | 0 | 0 | 1,493 (BESS-1 only) | 93.3 (0) |
| Households decline | 645 / 645 | 0 | 0 | 0 | 5,291 | 93.3 (0) |
| Accept but fail | 0 / 0 | 690 | 1,489 (₹4,630) | 287 | 849 | 93.3 (0) |
| Run later in the evening (23:00–24:00) | 718 / 645* | −28 | 203 (₹511) | 50 | 4,968 | **298.9 (+205.6)** |
| Operate twice | 617 / 645* | 73 | 173 (₹512) | 0 | 4,966 | 110.4 (+17.1) |
| Industrial equipment unavailable | 379 / 379 | 311 | 594 (₹1,828) | 10 | 3,650 | 29.3 (−64.0) |
| Household meter failure | 690 / 645 | 0 | 0 | 0 | 5,479 | 29.3 (−64.0) |

\* "Verified" covers only the non-household participants, who are meter-verified; households in these scenarios are paid nothing. In "run later", the evening reduction looks larger, but the moved household load creates a new 23:00–24:00 peak and the worst overload of any scenario. This is why the network check matters more than the evening kWh. For scenarios where the network ends up worse than unmanaged ("run later", "operate twice"), the incentive budget carries a warning: network cost is NOT COMPUTED, so the net value is a market-position value only.

With BESS unavailable (strategy A), zero customer response reproduces the unmanaged baseline exactly: evening import, benefit and network loading are all unchanged (tested).

### Flexibility vs BESS (same basis)

| Strategy | Market-position benefit ₹ | Daily cost (market + BESS + programme) ₹ | Overload kWh | BESS discharge kWh |
|---|---|---|---|---|
| Existing | 0 | 41,846 | 93.3 | — |
| Flexibility only | 4,237 | **38,563** | 29.3 | — |
| BESS only | 1,493 | 44,853 | 93.3 | 228 |
| Flexibility + BESS | 5,479 | 41,822 | 29.3 | 228 |

- **No strategy meets every network limit** in this configuration, because the unmanaged baseline already overloads FDR-01. There is therefore **no least-cost feasible portfolio**. The closest option, which is not feasible, is flexibility only.
- At the fixed 600 kWh / 250 kW size, flexibility does **not** reduce BESS throughput (228 kWh in both cases).
- Not computed: remaining storage requirement, capacity deferral, NPV / IRR / payback, BESS market revenue.

### Incentive budget (R100, delivery reward ₹2/verified kWh, assumed)

| Item | Value |
|---|---|
| Customer-attributable benefit | ₹5,479 − ₹1,493 (BESS-1 alone) = ₹3,985 |
| Residential programme cost | −₹954 |
| Transaction costs | −₹207 |
| Net system value | ₹2,824 |
| Budget cap (60 %) | ₹1,694 |
| Paid | ₹1,381 (₹2.00/kWh, ₹10.0 per verified kW) |
| Net remaining benefit | ₹1,443 |

- At R0 and in accept-but-fail, nothing is paid and the net value is −₹954, the programme cost.
- *SuryaSetu Flex Credits* are programme points: bill credit only, not CCC, REC, Green Credits or offsets.

## 5. Tests

`tests/test_remarket.py` has 19 tests. They cover:
- national labelling and reconciliation, and that national figures never reach local outputs;
- source-register fields;
- that the raw re-solve reproduces the engine run;
- absorption reconciliation;
- position reconciliation under four portfolio settings;
- the DAM / G-DAM single split;
- contracted cost cancellation;
- the price ceiling;
- parameter validation;
- zero response reproducing the baseline;
- all 11 non-delivery scenarios;
- rewards following verified delivery and the budget cap;
- adoption content, with no carbon-credit claims;
- the flexibility vs BESS equivalent basis and its NOT COMPUTED items;
- the API.

## 6. Remaining NOT COMPUTED / NOT AVAILABLE

- Interval curtailment.
- Avoided curtailment (as evidence).
- PPA terms and contracted cost.
- The DISCOM's own bids, clearing and settlement, and therefore trading profit.
- Deviation-settlement costs and contractual compensation.
- The G-DAM category split.
- RE forecast error.
- BESS sizing, and with it the remaining storage requirement, capacity deferral and NPV / IRR / payback.
- Facility programme costs.
- Observed customer response, A/B results and the funnel stages after opt-in.

## 7. Independent validation

A separate reviewer, who had not built the layer, recomputed every check with independent scripts. They did not rerun the shipped tests.
- All nine acceptance areas passed:
  - national isolation;
  - DAM / G-DAM / RTM single counting;
  - value-item reconciliation;
  - contracted-cost treatment;
  - zero response reproducing the baseline;
  - verified-delivery rewards;
  - the BESS basis;
  - doc numbers matching the backend;
  - wording.
- Eight defects were found and fixed:
  - the conventional take-or-pay wording, with the kWh change now shown next to the benefit;
  - the unresolved over-schedule term is now visible in the formula and in the table;
  - a network-harm flag in the incentive budget;
  - the network-limit setting is now carried into the flexibility vs BESS comparison;
  - the "run later" window moved to 23:00–24:00;
  - wording for the losses line;
  - the relabelled assumed absorption figure;
  - usable BESS energy is read from the specification instead of being hard-coded.
- The engine and Stage 11E diffs are empty.
