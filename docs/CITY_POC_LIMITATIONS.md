# City PoC: limitations

This is a **research-grade synthetic proof of concept**. It is not a production city energy management system. Every point below must accompany any demonstration.

## What the city is

- A **SYNTHETIC** reference city: one 33/11 kV substation, three primary feeders and 12 network nodes, plus FDR-01's own head, branches and three transformers. No real DISCOM network, feeder or facility is represented. The schematic is not a geographic network.
- **Sector sites are SYNTHETIC / ASSUMED** (`cities/reference_city.json`): an illustrative fertilizer/chemical unit, a mall, a 100-bed hospital, a water works, a fleet depot, PV and a battery. None of their parameters is measured.
  - The industrial model is an aggregated operating model, **not a chemical-process digital twin**.
  - The hospital model separates critical from discretionary load; it is **not a clinical engineering assessment**.
- **Residential** is Engine 2 unchanged:
  - REAL CEEW 2020 smart-meter households, repeated: 84 meters stand for 408 homes, and copies carry about 80 % of the energy.
  - EV, PV and devices are MODELLED; the feeder is SYNTHETIC.
- **Weather** is REAL: NASA POWER for the same date as Engine 2. The planner sees the realised weather, as in Engine 2.

## Engineering scope

- **Active-power accounting only.** There is no voltage, no losses, no reactive power, no unbalance, no protection and no AC power flow. **Do not claim voltage feasibility or power-flow validation.**
- Node limits are capacity (kVA) × an ASSUMED power factor (0.9 at city nodes; Engine 2's own 0.8 inside FDR-01). They are checked in both flow directions on **realised** simulated loads.
- **Scenario capacities are chosen** relative to the unmanaged peaks so that constraints bind (stress-test design, documented in each scenario's `capacity_note`). They are not real ratings.
- All models are linear, and discrete equipment is relaxed to continuous: pump counts, compressor stages, laundry batches.
- **One representative day** (2020-06-20, about 43 °C), three scenarios. **No statistical significance or generalisation** is claimed.
- Every day is periodic: fleet sessions crossing midnight sit on a 24 h clock, and inventories are restored by the end of the day.
- Realised deviations are seeded: water demand, building gains, hospital load, fleet late arrivals and energy needs. Weather is not perturbed.

## Control and integration scope

- **Simulated execution only.** There is no live API, SCADA, charger (OCPP), industrial controller, BMS or meter integration.
  - The Engine 1 protocol modules are message generators and demos.
  - The city dashboard is a generated-results page.
- **No field deployment, field validation or live device control.**
- City orchestration is sequential: the sector LP runs first with the residential forecast as background, then Engine 2 runs under the leftover parent capacity. This is not a joint optimum.
- Engine 2 dispatches households. The city never controls homes directly.
- The **charger-side fail-safe is NOT IMPLEMENTED**, for residential EVs (Stage 4D O6) and for the depot. The depot model assumes chargers execute commands.
- Comfort caps (Stage 4D) are **targets, not hard limits**. The City PoC uses Engine 2 without caps or guards.
- Stage 4D is **for review**, not accepted. The Stage 4E programme is **deferred**: see `docs/STAGE4E_DEFERRED_ITEMS.md`.

## Economics

- The C&I time-of-day tariff is ASSUMED (`cities/reference_city.json`). Sector bills are indicative and **not real-world savings**.
- Residential bills use Engine 1/2's household ToD model: normal rate ₹6.50/kWh is ASSUMED, the window structure follows the published standard.
- No demand charges, network-cost savings or incentives are claimed for the city.

## Data rights

- The **CEEW licence is unverified.** Do not publish or redistribute raw meter data.
  - `results/city/*.json` holds only feeder-level aggregates, distributions and synthetic sector series.
  - Share externally only after checking.
- **IEX** price data remains internal POC evidence. The city uses no IEX data; the residential engine uses its own price inputs unchanged.
