# Optimisation methodology

There are two optimisers, each at its own level.

1. **Site scheduler (new).** `platform/scheduler.py` is a mixed-integer linear programme for one home, building or
   plant over 96 blocks, solved with HiGHS (`scipy.optimize.milp`). It drives the customer plan, recommendations,
   scenarios and investments.
2. **Transformer engine (existing, unchanged).** `simulate.run_day(mode=...)` with the rolling-horizon optimiser in
   `optimiser.py`. It drives the DT-01 demonstration with 150 homes, failures and the M&V.

## Site scheduler

### Decision variables per device kind

| Kind | Variables | Hard constraints | Soft |
|---|---|---|---|
| run (washing, batch process) | on[t] binary (or start binaries if non-interruptible) | n blocks inside the window; one contiguous run; min run | outside the preferred window |
| store (pump + tank, geyser, process heat, compressor buffer) | power[t] (on/off or continuous), level[t] | level bounds; demand drawn from the store; ready-by targets | preference |
| ev | power[t] | only while plugged in; energy by departure; charger limit | — |
| thermal (AC, HVAC zone, cold room) | power[t], T[t], slack[t] | RC dynamics T[t+1] = T[t] + a·UA·(T_amb − T[t]) − a·COP·P[t] | comfort band while occupied (slack × ₹50/K per block); wider limit when unoccupied; over-cooling counted only when ambient ≥ band minimum. Cold rooms carry a **food-safety band** at 100× the penalty, so they leave it only if the equipment physically cannot hold it, never to save money. |
| battery | charge[t], discharge[t], SoC[t] | SoC bounds; end SoC ≥ start; power limits; no grid charging if disallowed | degradation ₹/kWh discharged |
| fixed (critical or non-flexible) | none | part of the base load | — |

### Site balance and settlement (exact)

- import[t] − export[t] = base[t] + Σ devices[t] − PV[t], with export[t] ≤ PV[t]. No binary is needed: the bill is
  always re-evaluated from the net flow of each interval (`evaluate` → `balance.balance`), so a schedule can never
  earn money by importing and exporting at the same time.
- **Net metering (residential).** Within each ToD zone, positive net energy is billed at the zone price and surplus is
  credited at the export rate (variables `pos`/`sur` per zone). The MILP's energy cost is therefore the same function the
  bill uses (`balance.settle_day`).
- **Net billing.** Imports are paid at the ToD price; exports earn the export rate.
- **Gross metering.** All PV is sold at the export rate; all load is bought at the ToD price.
- **Demand charge.** ₹/kVA-month ÷ 0.9 pf ÷ 30 days, applied to the day's peak-import variable.
- **Contract demand.** A hard cap on import (C&I).

### Objective by strategy

| Strategy | Sees | Objective |
|---|---|---|
| A | — | No optimisation: the habitual schedule and thermostat |
| B | ToD tariff only (PV not forecast) | Minimise ToD energy cost without PV |
| C | PV only | Maximise own-solar use (flat price, no export value) |
| D | — | Static timers: pumps, geysers and washing at 11:00, EV from 23:00, AC as today |
| E | Everything | Settlement-exact energy cost + demand charge + battery wear + comfort penalty + preference penalty + rebound penalty + optional congestion signal, with a 0.05 ₹/kW tie-breaker on the peak |

All five schedules are then re-evaluated with the **same** physics and the **same** bill (`evaluate`). A battery that
ends below its starting SoC is charged back at the mean import price (`battery_terminal_adjustment_rs`), so that no
strategy gets free energy.

### Rebound guard

No interval may exceed **today's habitual peak import + 0.25 kW** without a penalty of ₹4 per kW per hour. This stops
the optimiser creating a new peak by stacking loads into the cheapest hour, which is the failure strategy B shows at
DT level (it creates a new peak and leaves 11.2 kWh of EV charging undelivered).

### Infeasibility

If the hard constraints cannot all hold, `diagnose` lists the reasons and the API returns HTTP 409. Examples: a pump
whose pumping time exceeds its window, or a contract demand below the fixed load. Tested in
`test_contract_demand_is_hard_and_infeasibility_is_explained`.

### Typical results (showcase sites, 19 Jun 2020, day-equivalent bill, MODELLED)

| Site | A (habit) | D (timers) | E (SuryaSetu) | Peak import A → E |
|---|---|---|---|---|
| Meena's home | ₹148.4 | ₹126.4 | ₹115.7 | 6.2 → 1.7 kW |
| Ganga Foods | ₹31,939 | ₹30,293 | ₹26,902 | 369 → 169 kW |

Comfort is shown beside every bill. Meena's habitual AC use leaves 14.2 K·h outside her stated band on this day;
strategy E keeps her inside it. Over a year (12 representative days), static timers come out ₹40 a year cheaper than E,
but only because they keep today's uncomfortable AC use (1,105 K·h a year outside the band). This is reported, not
hidden.

## Transformer engine (DT-01 demonstration)

The engine's `suryasetu` mode plans each home's pumps, geysers, inverter batteries, EVs and AC pre-cooling against the
DT forecast and operating threshold. It runs with:

- enrolment masks (approved devices only);
- acknowledgement masks (failed devices);
- overrides;
- the injected actual day (cloud, evening surge).

Strategies B, C and D map to the engine's `tariff`, `offline` and `static_guarded` modes. The engine is unchanged; see
`docs/STAGE2_STRATEGY_REPORT.md` and `docs/STAGE4B_FEEDER_OPTIMISATION_ARCHITECTURE.md`.
