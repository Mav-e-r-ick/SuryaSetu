# Stage 11D: accounting rules

## Flows

Every economic effect is recorded once, as a `Flow`:

- an ID and the scenario and counterfactual it belongs to;
- the payer and the payee;
- the category;
- the **kind**;
- an amount with low, base and high values (INR);
- the physical basis (key, quantity, unit, source path);
- the parameter IDs;
- the evidence class: DEMONSTRATED, MODELLED, CONDITIONAL or HYPOTHETICAL;
- the temporal basis: SCENARIO_DAY, ANNUALISED_COST, REPRESENTATIVE_YEAR, MULTI_YEAR or ONE_OFF_CAPEX;
- notes.

Two rules apply to the kind:

| Kind | Meaning | Rule |
|---|---|---|
| RESOURCE | A real use of resources: energy from generators or the exchange, battery capex and O&M, devices, labour, IT, diesel excluding tax. HYPOTHETICAL household outage damage is also recorded this way. | Paid to `EXTERNAL`. Counted by society. |
| TRANSFER | Money between two parties inside the economy: bills, incentives, capacity payments, fuel tax, subsidies | Payer and payee are both inside the economy. Never counted by society. |

The amount is the *extra cost to the payer* compared with the counterfactual. Summaries also report benefit, which is the negative of that net cost.

**Parties:**
- `CUSTOMER_HOUSEHOLDS`
- `CUSTOMER_SITES`
- `DISCOM`
- `BESS_OWNER`
- `PROGRAMME_OPERATOR`
- `GOVERNMENT`
- `EXTERNAL`

**Ledgers:**
- Customer ledgers and the DISCOM ledger are the flows in which that party is payer or payee.
- The society ledger is RESOURCE flows only.

## The 15 checks (`suryasetu/econ/reconcile.py`)

| # | Check | How |
|---|---|---|
| 1 | Transfer conservation | The sum, over internal parties, of all transfer amounts is 0. No transfer leaves the economy. |
| 2 | No transfers in the society ledger | The society total equals the sum of RESOURCE flows. No transfer category appears in it. |
| 3 | DISCOM revenue equals customer bills | Revenue is the retail-bill line of the DISCOM projection. It is compared with an independent sum of household revenue (export) and site bills. |
| 4 | A retail tariff cannot price procurement | `require_procurement` / `TypeMismatch` |
| 5 | A physical quantity is monetised once per ledger | Physical-basis keys are unique per party and temporal basis. |
| 6 | One grid emission factor per run | `GridEmissions` locks the factor. The legacy 0.92 is rejected. |
| 7 | DG CO₂ is computed from fuel | litres × 2.65 kg/L (Stage 11B factor) |
| 8 | Energy balance per 15-minute block | City import = residential head + Σ sites, within 1e-3 kW. The decomposition residual is reported. |
| 9 | Zero participation | Residential energy components and the household bill change are exactly 0 (C1_p00 vs E3). |
| 10 | BESS-1 is not a customer | It is excluded from site bills. Its Stage 11C `bill_rs` is never used. |
| 11 | No scenario-day annualisation | No REPRESENTATIVE_YEAR or MULTI_YEAR flows. `annualise_scenario_day` raises. |
| 12 | NPV / BCR / payback gated | `appraisal.gate` returns `NOT_COMPUTED` with reasons. |
| 13 | Every parameter has a unit, currency and reference year | Validated on load |
| 14 | No silent inflation conversion | `convert_year` raises across years. The years used are listed. |
| 15 | No per-home data leakage | `schema.scan_public`: no forbidden keys, no array with one value per home (234 or 408), no internal price curve |

A failing check is reported with its value. **Nothing is adjusted to make a check pass.**

## Energy: shifted versus saved

Let Δ_b be the scenario import minus the counterfactual import in block b (city import at GRID-33).

**Quantities:**

| Term | Definition |
|---|---|
| Decrease D | Σ max(−Δ_b, 0) · 0.25 h |
| Increase I | Σ max(Δ_b, 0) · 0.25 h |
| Shifted S | min(D, I) |
| Net change N | I − D |
| Inventory-adjusted net change N_adj | N minus the difference in energy left in stores at 24:00 |

The stores counted in N_adj are site reservoirs, thermal mass, EV batteries, household storage and the battery's state of charge. A store's energy equivalent is its change in inventory divided by its units per kWh.

**Labels:**

| Label | Condition |
|---|---|
| `TIMING SHIFT WITH LOSSES` | N_adj > 0.5 kWh |
| `NET ENERGY REDUCTION` | Both N and N_adj below −0.5 kWh. This is the only route to a claim that energy was saved. |
| `TIMING SHIFT (ENERGY NEUTRAL)` | Neither of the above, and energy was shifted |
| `NO MATERIAL CHANGE` | Neither of the above, and nothing was shifted |

**Why the inventory adjustment matters.** Without coordination, the water utility ends the day with its reservoir 273 m³ fuller. A commercial building also ends the day with less stored cooling. Lower import caused by an emptier store at midnight is deferred consumption, not a saving.

**Components.** N is attributed to residential device kinds, residential own load, each site and the battery. The battery's losses are charge − discharge − ΔSOC. Whatever is not attributed is reported as an unexplained residual.

## Procurement versus tariff

| Basis | Series | Status |
|---|---|---|
| P-FLAT | CERC FY2024-25 IEX DAM average, ₹4.25/kWh (low 4.22, high 4.63) | Public. Values timing at zero. |
| P-TOD | ASSUMED: evening 18–23 ×(1+s), solar 09–17 ×(1−s), rescaled to the same daily mean; s = 0.10 / 0.25 / 0.40 | Public. Scenario assumption. |
| P-IEX | IEX DAM 15-minute prices for 2025-06-20, the same calendar date | INTERNAL ONLY |

Retail tariffs set only customer bills and DISCOM revenue. Exchange prices are a short-term marginal proxy; they are not DISCOM average cost. Used as a resource cost, an exchange price includes producer surplus.

## Temporal bases

- **SCENARIO_DAY:** the 2020-06-20 day.
- **ANNUALISED_COST:** annual costs of making the battery or the programme available. Capex is annualised with the CRF; O&M is annual.

The two bases are never summed. Their only link is the break-even threshold below, which is a condition, not a forecast:

> annual cost ÷ scenario-day net benefit = equivalent days per year needed

## Ownership cases

- **Devices.** DISCOM-funded is the base case. In the customer-funded case, the households pay for devices and installation.
- **Battery, route A.** The DISCOM owns it and pays the annualised capex and O&M.
- **Battery, route B.** The DISCOM pays a capacity charge, which is a transfer to `BESS_OWNER`. The owner bears the same resource costs. VGF is a GOVERNMENT → owner transfer for tendered utility-scale projects; it is not applicable to a 600 kWh distribution battery and is not modelled.
