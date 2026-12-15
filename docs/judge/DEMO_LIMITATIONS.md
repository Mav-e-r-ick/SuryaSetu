# Demonstration limitations

Read before presenting. Each point should be stated plainly if a judge asks, and the first three should be stated at
the start.

## 1. What the demonstration is

1. **A simulation on a representative synthetic network.** The network, its ratings, the 408-home assignment, the
   appliances and the facilities are constructed. It is not a real city and not a DISCOM network.
2. **Household base load is recorded, appliances are modelled.** Each home's base load is a 2020 CEEW meter profile
   (84 meters repeated). AC, pump and EV operation come from device models, not appliance meters.
3. **88 % participation is an ASSUMED SCENARIO.** It is the smallest participation at which the optimiser finds zero
   overload on FDR-01. It is not observed or expected adoption, and the programme cannot guarantee it.
4. **The customer is modelled.** "Meena — modelled household" (DT-02, home 48) is a model household. She is unrelated to
   the recorded DT #4417 Meena shown under Operations, which uses one recorded meter and is withheld in public-safe mode.
5. **Customer decisions are entered by the presenter.** No real customer, notification or app store is involved.
6. **Delivery is simulated.** R100 assumes every confirmed customer delivers; R25 and accept-but-fail show the
   consequences when they do not.
7. **Prices are non-contemporaneous.** IEX 20 June 2025 prices are replayed against the 20 June 2020 load.
8. **Contracts are assumed.** The market-position benefit depends on an assumed contracted portfolio with a take-or-pay
   conventional block treated as sunk.
9. **Carbon estimates are indicative.** Average-factor and time-specific methods give opposite signs; neither is marginal.
   Avoided curtailment is not computed.
10. **One reference day.** No annual value, NPV or payback is computed for the city simulation.
11. **No physical integration.** No live data, no relay, no transformer measurement and no utility system is connected.

## 2. Known behaviours that can surprise a viewer

| Behaviour | Explanation |
|---|---|
| FDR-01 shows 100 % loading in a feasible plan | The feeder is at its limit in 23 intervals: a binding constraint with no margin, not an overload. The reliability page labels it AT LIMIT. |
| The air conditioner's recommended schedule differs slightly but "no beneficial move" is shown | Small adjustments inside the comfort band; no evening energy moves. |
| The SS-1 daytime peak rises | Moving load into solar hours creates a new daytime peak (1,621 → 1,664 kW), still within the 2,250 kW proxy limit. |
| Net energy rises | Stores lose energy; the plan adds 1.71 kWh. |
| R25 pays no rewards | Its net system value is negative, so the budget cap is zero. |
| The first run after start-up takes longer | The model is built on start-up (about 5 s); a new configuration takes 5–15 s to solve. |

## 3. Backup recording plan

If the live demonstration cannot run, use a recording made in advance.

1. **Record** with any screen recorder at 1,360 × 900 or larger, browser zoom 100 %, server started with
   `--public-safe`.
2. **Follow** `JUDGE_DEMO_SCRIPT.md` steps 1–18 without pauses longer than 3 seconds. Narrate the "What to say" column.
3. **Show the run ID** clearly at steps 11, 14 and 17.
4. **Keep it to four minutes.** Cut the waiting time at step 10 and say that it was cut.
5. **Check before submission:** the run ID shown is `2bdbb2a7df23e367`; the numbers match `DEMO_RESULTS.md`; no
   household series of the recorded DT #4417 Meena appears.
6. **Fallback without video:** the screenshots in `docs/judge/screenshots/`, in the order of `SCREENSHOT_INDEX.md`.

A captioned recording (3 min 48 s, no audio) is in `docs/judge/SuryaSetu_demo.mp4`, made with `tools/record_demo_video.py` from a fresh clone. A spoken voice-over can be added over it.
