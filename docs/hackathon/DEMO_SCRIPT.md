# Demo script (5 minutes)

**Before you start (once, a few minutes before):**
- Double-click `run_hackathon.bat`, or run `py -3 tools/hackathon_demo.py`. Wait for `[demo] ready`. The browser opens at **SuryaSetu Business › Bill check** for SITE-281.
- Every launch starts with a fresh demo database, so today's recommendations are still *proposed*.
- To rehearse without a browser, run `py -3 tools/hackathon_demo.py --check`. It runs the steps below through the API and finishes with `CHECK PASSED`.

**Say once, at the start:** "The mall is synthetic, the tariff is real and the execution is simulated." The orange banner says the same thing on every screen.

---

### 0:00–1:00 · Bill check: the tariff is real

**Show:**
- **Reference bill:** an HT II mall in July 2025, ₹41,90,508.40. The engine reproduces the hand computation to the paisa.
- **Bill lines:** each line names its clause in MERC Case No. 210 of 2024 (page and table), with an **ORDER** chip.
- **Lines the order does not contain** (electricity duty, tax on sale) are marked **NOT IN ORDER** and left out. Nothing is typed from memory.
- **The mall's 12 baseline months**, billed by the same engine. Flags sit under the months where billing demand or the contract penalty applies.

**Say:** "Every rate here has a URL, an order number and a page. Plan, backtest and bill all use this one engine."

### 1:00–2:00 · Tomorrow's plan: one optimiser, with a demand guard

**Show:**
- **Forecast:** the P10 / P50 / P90 load (chips **SYNTHETIC** for the site, **REAL_PUBLIC** for weather), drawn over the ToD rebate and surcharge bands.
- **Demand guard:** the plan holds the billing-demand level at **P90** demand minus P10 solar, not at the average day.
- **Actions:** each one says why, in the plan's own words. For example, pre-cool during the ToD rebate period so the plant runs lighter later, with the zone inside the comfort band; or hold EV charging during the evening surcharge, with every EV still charged by departure.
- **Energy split:** shifted kWh is kept apart from avoided kWh. Shifted energy is never called saved.
- **Status:** the plan's checklist says FEASIBLE with every check passed. If no plan met the caps, the screen would say NO FEASIBLE PLAN and dispatch nothing.

**Say:** "One optimiser (HiGHS MILP), one tariff engine and the P90 guard: the plan pays for a peak that holds on a bad day."

### 2:00–3:00 · Approve: roles, and the one approval service

**Approvals**, step by step:
1. Set **Viewing as** to **admin**. Every mall is visible, but no Approve buttons appear: admin reads and never controls (WP9).
2. Set **Viewing as** to **mall282** while SITE-281 is selected. The screen says *Refused: site belongs to another customer*.
3. Set **Viewing as** to **mall281**. Approve the **chiller** and **EV charging** recommendations, and optionally *Modify* one window.
4. Press **Dispatch approved actions**. Each command passes the same eight steps of `platform/automation.py` as before:
   1. recommendation;
   2. approval;
   3. command preparation;
   4. permission validation (consent, limits, no emergency stop, nothing safety-critical);
   5. device compatibility;
   6. execution;
   7. response verification (read-back);
   8. failure handling (two retries, then release to baseline and re-plan).

   Every step is written to the audit log.

**Say:** "The operator decides. Nothing reaches a device without an approval or a standing permission the operator granted, and it can be revoked."

### 3:00–3:45 · The device switches: real protocols, local simulators

**Devices:**
- **Adapters:** two, both **online** in mode **CONTROLLED**:
  - `bms`, Modbus TCP, `modbus://127.0.0.1:5020`;
  - `ocpp:SITE-281-EV`, OCPP 1.6J.
- **Live protocol log:**
  - the chiller schedule written to the building controller, acknowledged by sequence number, then read back;
  - `SetChargingProfile` answered `Accepted`, then `GetCompositeSchedule` read back.
- **Schedules held by devices now:** lists the chiller and the EV fleet.
- **Optional: the fail-safe live.** In a second terminal run `py -3 tools/sim/inject_fault.py drop`:
  - the building controller goes off the network;
  - within about 20 s, **Fail-safe events** shows `bms` lost, and the chiller goes back to its own baseline schedule (the simulator's watchdog does this too, on its side);
  - the day is re-optimised with the chiller held;
  - the controller reconnects after 25 s.

**Say:** "These are standard protocols, against simulators. Lose the link and the equipment falls back to what it would have done anyway."

### 3:45–4:30 · Savings statement: verified, not claimed

**Savings (12-month backtest):**
- **Verified saving** P10 / P50 / P90: ₹4.92 / ₹10.44 / ₹15.79 lakh.
- **Simulated true saving:** ₹6.93 lakh. The twin knows it and a pilot never would. It sits inside the range.
- **By bill line:** energy, ToD, wheeling and demand.
- **Energy:** shifted 4.18 lakh kWh (never called saved), net avoided 14,111 kWh.
- **CO₂:** 10.0 t, on avoided energy only.

**Say:** "This is how a pilot would have to prove it: IPMVP-style M&V on the meter, with a weather-adjusted baseline."

### 4:30–5:00 · Backtest range and honesty

On the same screen:
- **Placebo test:** passed. On the baseline year, when nothing was done, the estimator's range includes zero.
- **Months that are NOT VERIFIED or PEAK UP** are listed rather than hidden.
- **Better-run baseline:** ₹3.57 lakh true saving.

Then open **Real vs simulated**: one table of every input and its label.

**Close:** "Real tariff, real weather, real protocols, and a synthetic mall. The next step is one real mall's meter and BMS, in READ_ONLY mode first."

---

### Optional, +2:00 · The home and the plant (WP11)

- **Site menu → SITE-300.** Bill check shows HT I Industry from the same order, including the bulk-consumption rebate. The October reference bill is ₹5,40,41,199.40.
- **Tomorrow's plan.** The packing run moves from 18:00 to 14:00, inside the window the package allows.
- **Approve as `plant300`.** The packing run becomes an operator instruction, because there is no PLC protocol. Nothing is sent to a device.
- **Savings.** The plant saves ₹22.2 lakh on the whole-meter M&V (P50; the simulation's own figure is ₹26.83 lakh, mostly demand charge). The whole-meter range is flagged as too narrow, and the device-meter result sits next to it.
- **Site menu → SITE-035, with the Demo account.** Refused: a household opens only for its own householder. Switch *Viewing as* to `home035`.
- **The home's plan and savings.** The EV charge moves into the solar-hours rebate, for about ₹924 a year (1.2 % of the bill). Whole-meter M&V says it cannot verify an effect this small. Say so plainly: this is the honest answer for a home with one EV and no solar.

## If something goes wrong

| Symptom | Fix |
|---|---|
| `port 8097 ... already in use` | Another SuryaSetu is running. Close it, or run `py -3 tools/hackathon_demo.py --port 8098`. |
| Devices shows `bms` offline | Check `var/hackathon_demo/logs/bms_sim.log`. A drop you injected ends after 25 s. |
| The OCPP adapter is offline | The charge point reconnects within a few seconds. See `var/hackathon_demo/logs/ocpp_cp_sim.log`. |
| No recommendations left to approve | They were approved earlier in this launch. Restart the demo: each launch gets a fresh database. |
| The backtest starts running (10 min) | No run was found in `results/hackathon/backtest/`. Let it finish once. |
