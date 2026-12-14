# Methodology

This document explains how SuryaSetu represents households, the network, flexible equipment, the optimisation,
procurement, renewable energy, customer participation, incentives and carbon. Each section names the code that
implements it. Detailed stage reports in `docs/` keep the full derivations; this document is the entry point.

All results come from one of two contexts, which are never merged:

- **DT #4417 recorded replay.** 251 modelled homes on one 250 kVA transformer, 19 June 2020, built from 84 CEEW meters.
  It is a recorded prototype run (`results/p_demo.json`) shown in the Operations area.
- **Full-site planning network.** A representative synthetic distribution network with 408 homes and five facilities,
  reference load day 20 June 2020. Every configuration is optimised live by the backend.

---

## 1. Household modelling

**Base load.** Each modelled home's demand is a recorded 15-minute CEEW smart-meter profile from 2020. The 84 distinct
meters are repeated to populate 251 homes (DT #4417) or 408 homes (full site). A repeated home uses the same meter's
reading from an earlier day, so repeats are correlated, not independent. Meter-days below 0.2 kWh are treated as dead
and replaced by the same meter's nearest live day within 14 days (`suryasetu/realdt.py`).

**Flexible equipment is modelled, not measured.** The meters record whole-home energy only. Appliance ownership,
ratings and timing are assigned by the Engine 2 device model with a seeded random generator, so the population is
reproducible but not observed. On the full-site network: 173 air conditioners, 185 water pumps, 61 EVs and 61 rooftop
PV systems in 234 eligible homes. Geysers are not modelled on the full-site network.

**Privacy.** The CEEW dataset is released under CC0 1.0 (public domain) with anonymised meter identifiers. As a privacy
courtesy, the full-site customer app still shows modelled appliance figures only, not a home's whole-home series or bill.

## 2. Transformer and network representation

The full-site network (`cities/reference_city.json`, `suryasetu/experiments/stage11e/network.py`) is a radial hierarchy:
grid supply → primary substation transformer SS-1 (2,250 kW proxy limit) → primary feeders PF-1, PF-2, PF-3 → the
residential feeder FDR-01 (265.2 kW) → transformers DT-01 (200 homes), DT-02 (128) and DT-03 (80), plus facility
transformers, an HT industrial connection, BESS-1's transformer and a normally open tie TIE-12 for hospital restoration.

- **Limits.** Each rated asset's limit is its kVA rating × an assumed power factor. It applies to the 15-minute average
  active-power flow in both directions.
- **Flow.** The flow through an asset is the sum of fixed loads and controllable components below it, minus generation.
- **Not modelled.** AC power flow, voltage, reactive power, I²R losses, phase balance, protection and fault current.

The network is a planning proxy. It is representative, not a model of any real DISCOM network.

## 3. Appliance flexibility

| Equipment | Model | Flexibility | Hard limits |
|---|---|---|---|
| Air conditioner | Thermal store with a 1 K comfort band and decay | Pre-cool before the evening; borrow inside the band | Never switched on when the household's AC is off; borrowed cooling must be repaid; end state no lower than start |
| Water pump | Tank buffer (about 1 kWh-equivalent) with 0.1 % standing loss per 15 minutes | Run earlier (pre-pump) | Never later than the water is needed; tank never runs dry |
| EV (household) | Same daily energy within availability windows | Move charging within the window | Departure energy met |
| Hospital HOS-1 | Non-critical HVAC, laundry, water heating | Within declared inventories | Critical 150 kW and critical HVAC 60 kW fixed |
| Industrial IND-1 | Pumps and tanks, compressors and receivers, motors with quotas | Within inventories and quotas | Process-critical 420 kW fixed |
| Commercial COM-1, water WTR-1, EV depot DEP-1 | Facility stores | Within declared inventories | Lighting and plug loads fixed; depot departures met |
| BESS-1 | 600 kWh, 250 kW at PF-1 | Charge and discharge | Power, state of charge and end state |

Shifting moves energy in time. Stores add losses, so a shift usually **adds** a small amount of energy.

## 4. Optimisation

**Standard mode (Stage 11E, `stage11e/cityopt.py`).** A joint linear programme over 96 intervals for all controllable
groups. Its lexicographic objective is:
1. minimise network violation (slack on network limits only);
2. minimise procurement cost at the selected price plus battery wear (or SS-1 peak, or cost with a peak cap);
3. apply energy tie-breaks.

Service constraints have no slack. The planning model has perfect foresight within the day.

**Feasibility-first mode (Stage 13, `stage13/feasible.py`).** A subclass of the reviewed Stage 11E problem. Each stage
is solved and locked before the next:
1. **Network:** minimise total overload above every rated limit.
2. **Service:** device and store hard constraints.
3. **Energy:** minimise total site energy, then allow at most a stated allowance above the minimum (1 kWh in the
   demonstration).
4. **Cost:** minimise procurement cost.

**Plan status (`stage13/plan.py`).** A plan is **FEASIBLE** only if all ten hard checks pass. The checks cover
essential loads, stores, durations, comfort, facility limits, EV departure energy, BESS limits, every asset in every
interval (tolerance 0.001 kW), duplicate operation and energy reconciliation. Otherwise the result is **NO FEASIBLE
PLAN** and is shown as a diagnostic, never as an operating schedule.

**Customer decisions.** Accept, decline, no response and "another permitted window" are run settings
(`customer_decisions`). The backend applies them (`engine.apply_decisions`) and re-optimises the whole site. Decline
and no response leave the device on its normal schedule.

## 5. Procurement calculations

Two figures are computed and never added together.

| Figure | Definition | Code |
|---|---|---|
| **Gross procurement-cost reduction** | Σ over 96 intervals of (unmanaged site import − optimised site import) × run price × 0.25 h. Every kWh at SS-1 is valued at the run's price series (IEX DAM 20 June 2025 by default). No contracts. | `engine.economics_block` |
| **Market-position benefit** | (Unmanaged − optimised) cost of the market position only: DAM + G-DAM + RTM purchases minus sales, each at its own clearing price. An ASSUMED contracted portfolio covers part of demand first. Its cost is the same in both cases, so it is excluded. | `remarket/ledger.procurement` |

**Supply stack per interval** (`remarket/ledger.py`):
1. Contracted solar is used first (must-take).
2. The conventional block is dispatched between its technical minimum and the full block. It is take-or-pay; its
   energy charge is treated as **sunk**, so a change in conventional energy taken is shown next to the benefit and
   valued at zero.
3. G-DAM covers the green-target gap in 09:00–17:00.
4. DAM covers the rest of the day-ahead requirement.
5. RTM covers only real-time deviation.

The reconciliation holds in every interval to about 1e-13 kW.

**Perspectives reported separately:**
- operating benefit net of battery wear;
- a society upper bound after annualised residential programme and BESS costs;
- a DISCOM upper bound after retail bill changes.

Facility programme costs, trading profit, NPV, IRR and annual payback are NOT COMPUTED.

## 6. Renewable energy

| Level | Content | Treatment |
|---|---|---|
| A national | CREA curtailment total, July–August 2026 | Context only; never inserted into the model |
| B contracted and market | Assumed contracted solar and G-DAM | Absorption of contracted surplus by added demand, counted only in intervals with no overload |
| C local | Rooftop PV from NASA irradiance (1,928 kWh on the reference day) | Local utilisation and reverse flow at SS-1 |

"Renewable-aligned demand" (energy moved into solar hours) is a timing metric. **Avoided curtailment is NOT COMPUTED**,
because no interval curtailment data exist.

## 7. Customer participation

- **Participation share.** A configuration sets the percentage of the 234 eligible homes enrolled. Homes enrol in a
  seeded order, which keeps runs reproducible.
- **88 % in the Stage 13 demonstration.** This is an **ASSUMED SCENARIO**: the smallest modelled participation at which
  the optimiser finds zero overload on FDR-01. It is not observed or forecast adoption.
- **Delivery.** Delivery is handled separately from enrolment. Eleven non-delivery scenarios re-check the network and
  the market position under explicit assumptions:
  - R100, R75, R50, R25 and R0 (customer delivery shares);
  - households decline;
  - accept but fail;
  - run later in the evening;
  - operate twice;
  - industrial equipment unavailable;
  - meter failure.

## 8. Incentives

**Reward formula** (`remarket/adoption.py`). Reward = verified evening kWh × delivery reward (₹2/kWh, assumed) ×
programme pro-rata factor.

**Budget.** The budget is capped at 60 % of the customer-attributable net system value. That value is the market-position
benefit minus BESS-only value, residential programme cost and transaction costs.

**What earns no reward:** enrolment, notification and pressing Accept.

**Flex Credits** are programme bill-credit points. They are not carbon credits or RECs.

## 9. Carbon

Two methods are reported side by side. Neither is a marginal-emissions estimate.

| Method | Factor | Reference | What it measures |
|---|---|---|---|
| Average factor | CEA CO₂ baseline database v21, 0.710 tCO₂/MWh, one annual value | National weighted average | ΔCO₂ = Δ net energy × 0.710. A pure shift changes only through net energy, so it usually shows a small **increase**. |
| Time-specific grid factor | 15-minute generation-mix intensity from Grid-India data × ASSUMED per-source factors | 20 June 2026: the same calendar date as the 2020 load day, in a different year | Weights each interval by that interval's average mix, so moving load into solar hours shows a **decrease**. |

ΔCO₂ = Σ P_import,optimised · Δt · EF_t − Σ P_import,base · Δt · EF_t.

**Not computed or not available:**
- Marginal emissions: NOT COMPUTED.
- Measured emissions: NOT AVAILABLE.
- Avoided curtailment: NOT COMPUTED.

The two methods can give opposite signs, and the website shows both with that explanation.

## 10. Energy accounting vocabulary

| Term | Meaning |
|---|---|
| Energy shifted | The smaller of total interval decreases and total interval increases in site import over the day (energy moved in time) |
| Evening energy removed | Import reduction in 18:00–23:00 |
| Daytime energy added | Import increase in 09:00–17:00 |
| Net energy change | Optimised daily import − unmanaged daily import |
| Equipment losses | Store standing losses and AC decay |
| Battery losses | BESS charge − discharge − change in state of charge |

Shifted energy is never described as saved energy.
