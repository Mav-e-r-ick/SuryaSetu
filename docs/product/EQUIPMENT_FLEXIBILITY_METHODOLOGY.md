# Equipment flexibility methodology

## Classes
| Class | Meaning | Examples |
|---|---|---|
| A Shiftable | Runs at another time, same service | EV charging, tank pumps, washer/dishwasher/dryer, EV charging groups |
| B Thermally flexible | Uses a temperature band for a while | Split AC (pre-cool only by default), geyser, chiller, cold room, VRF |
| C Curtailable | Reduces power for a limited time; reduced energy is **avoided**, not shifted | AHU fan-speed limit, non-essential lighting |
| D Storage | Absorbs/releases energy within reserve and power limits | Home battery, commercial BESS |
| E Process-flexible | Re-timed only inside site process limits | Water treatment, plant packing block |
| F Essential / monitored | Locked: never shifted or interrupted automatically | Refrigerator, medical, emergency lighting, fire, IT, lifts, escalators, critical process, diesel generator |

Rules:
- Essential status comes from the type or from the customer, **never from size**.
- A class F asset rejects `flex_enabled=True`.
- Marking any asset essential disables its flexibility.

## Asset models in the planner
- **EV** (single):
  - Binary on/off with power between min_kw and max_kw, and only inside the plug-in to departure window.
  - Delivered energy equals the departure requirement × efficiency.
  - Bidirectional use is rejected at validation and never inferred.
- **EV group:**
  - Each session's energy is delivered between arrival and departure.
  - Group power stays at or below the distribution limit, which avoids simultaneous full-power starts.
- **Tank pump** (finite storage):
  - Binary pumping at the rated flow.
  - Tank level follows inflow minus the demand profile and stays between the minimum level and capacity.
  - End level must be at or above the level the usual float-switch operation would leave.
- **Appliances:**
  - One start inside [earliest, deadline − cycle], outside quiet hours.
  - A small penalty for moving away from the usual start.
- **Geyser:** energy delivered within the three hours before `ready_by` — earlier, never later.
- **Thermal model** (AC, chiller, cold room):
  - First-order RC: `C·dT/dt = UA·(Tout − T) − COP·q`.
  - Pre-cool only (the default): never warmer than setpoint + 0.25 °C, or the usual thermostat trajectory where that is higher.
  - The comfort band is used only after explicit customer approval of that policy.
  - Cold room: always inside its food-safe band (1–4 °C by default).
  - Chiller: minimum load while open and a limited pre-cool window. Sequencing stays with the BMS.
  - A fixed-speed window AC gets advice only.
- **Curtailment** (AHU, lighting):
  - Reduction at or below the approved % of the usual power, inside the approved window, for at most the maximum duration.
  - AHU recovery energy (rebound) is 0.3 × the reduction and is reported.
- **Battery:**
  - State of charge evolves with √RTE on charge and discharge.
  - State of charge stays at or above the backup reserve and ends the day at least where it started.
  - No export unless permitted.
  - Wear is priced in ₹/kWh throughput.
- **Plant:**
  - Only the packing block moves, through the Surya300 process engine.
  - Synthesis, compressors, steam, utilities and safety stay locked.

## Twelve flexibility metrics (per asset, tomorrow)
1. Connected kW
2. Available kW in the evening
3. Downward kW
4. Upward kW
5. Shiftable kWh
6. Curtailable kWh
7. Storage kWh
8. Duration (h)
9. Response
10. Rebound
11. Confidence
12. State

The site total is the **coincident** evening flexibility (mean and minimum over 17–22 h), capped by the site's
import. It is shown beside — never replaced by — the sum of rated power. kW and kWh are always reported separately.

## Savings accounting
- **Shifted energy** is moved in time and is not counted as saved. **Avoided energy** comes only from curtailment.
- Rows reported:
  - self-consumption
  - imports avoided
  - energy-charge saving
  - demand-charge saving
  - equipment wear
  - subscription (ASSUMED fee)
  - net benefit
- The baseline counterfactual is usual operation. The optimised counterfactual is the plan.
- The metered bill and verified savings are **not available**: no metering or M&V exists in this demonstration.
- SuryaSetu never guarantees a saving.

## Pre-checks and fallback
Infeasible inputs are explained, and the asset keeps its usual schedule:
- EV energy exceeds the window
- tank demand exceeds pump capacity
- no valid appliance start
- geyser cannot reach temperature
- the water-treatment window is too short
- the battery is below its reserve
