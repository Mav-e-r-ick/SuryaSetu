# DISCOM console, lineman work orders and business case (B1-B3)

Generated from `suryasetu/deck/discom.py` over the saved prototype runs `BT-DT4417-3CE7AFE74AF3`, `NB-0EA3C4976438`, `EV-DT4417-483FCC35D0F4`, `BF-2855A5B1AEA9`, `OADR-EB6B097660EE`. Screens: *SuryaSetu Grid → DISCOM console / Lineman work orders / DISCOM business case* (DISCOM personas only). Per transformer (DT #4417) and the Surya300 pilot cluster only.

## B1 · Console flow on 2020-09-18

1. **Heat-map**: DT #4417's day-ahead forecast (REAL meter history) beside the 24 Surya300 banks on package day 2026-03-02 (SYNTHETIC), with the A5 reverse-flow screen.
2. **Alert**: "Overload predicted at 20:45: forecast 88 % of rating at 22:15 (day-ahead, 7-day mean)" (SIMULATED_EXECUTION · forecast from REAL meter history (A-DK-BT-01)).
3. **Plan**: evening peak 201 kW usual → 173 kW planned against 200 kW rating (SIMULATED_EXECUTION).
4. **Simulated dispatch**: OpenADR 2.0b to 3 VENs (all optIn); OCPP 1.6J charging profiles 13/13 at 5 %, 36/36 at 15 %, 69/69 at 30 % accepted.
5. **Measured result**: M&V P10 -102.8, P50 -60.7, P90 -13.8 kWh against 104.1 kWh simulated. **Not verified.** The console says so instead of showing the plan as a result.
6. **Settlement** (2020): 251 pseudonymous homes, bills ₹4,080,212 → ₹4,073,458, no-loss credits ₹1,582 to 107 homes. Purchase reduction ₹50,920 simulated; M&V P50 −₹66,541.

## B2 · Lineman work orders

| Kind | Count |
|---|---|
| backfeed: reverse flow | 7 |
| meter communication gap | 43 |
| meter data outage | 3 |
| pre-peak check | 1 |
| still heavily loaded | 1 |

Pre-peak checks come from the day-ahead alert; *still heavily loaded* lists days at or above 90 % (missed events marked); meter communication gaps and data outages come from the C1 MDMS checks; backfeed flags from the A5 screen.

## B3 · Business case (one transformer, one year; ASSUMED values with ranges)

| Item | Low | Central | High | Counts now? |
|---|---|---|---|---|
| Deferred reinforcement (250 → next size) | ₹63,676 | ₹40,092 | ₹29,397 | yes |
| Avoided transformer failures | ₹2,935 | ₹6,522 | ₹13,044 | yes |
| MERC demand-flexibility / DSM credit | ₹19,778 | ₹39,557 | ₹59,335 | only if verified |

* Recurring value claimable now: ₹2,935 / ₹6,522 / ₹13,044 a year. If the M&V verified the reduction (it does not): ₹46,079 central.
* Beside it, the purchase spread at IEX (A1): ₹50,920 simulated, DISCOM keeps ₹41,170 after ToD revenue and credits; M&V P50 −₹66,541. Purchase-cost reduction is not DISCOM profit: ToD revenue given up and no-loss credits are subtracted in the net.
* And the Surya300 base case: DISCOM net −₹45,711 over 28 days (`S300R-reference`). The Surya300 base case: the DISCOM loses money over 28 days once retail and demand-charge revenue passed to consumers is counted.
* Kit for DT #4417 (existing `economics.kit_cost`): ₹389,200 capex plus ₹99,000 a year in enrolment incentives.
* economics.dt_economics counts deferral only with ≥ 2 h a year above nameplate: 0.25 h here, so ₹0 by that rule
