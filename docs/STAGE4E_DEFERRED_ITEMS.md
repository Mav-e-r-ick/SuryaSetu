# Stage 4E: deferred items

**Status, 3 December 2026.** Stage 4E is **deferred**: it has been neither run nor completed. Stage 4D remains **for review**; it has no acceptance tag.

The plan and the approval request are preserved without change:
- `docs/STAGE4E_AUDIT_AND_EXPERIMENT_PLAN.md`
- `docs/STAGE4E_APPROVAL_REQUEST.md`

Both are on branch `stage4e` @ `2873cb9`, and are inherited by `city-poc`. Decisions D1–D8 are still open.

The City PoC sprint (branch `city-poc`) makes no change to residential production defaults. The targeted pre-review checks in `docs/IMPLEMENTATION_STATUS.md` §4 are **not** Stage 4E.

| # | Item | Why it matters | Status | Where it is planned |
|---|---|---|---|---|
| 1 | **Charger-side fail-safe** for loss of acknowledgement after a deferral (lease, stagger, ramp, recovery) | Stage 4D O6: EV readiness 93.4 %, 39–40 kWh short. No planner guard can command a charger that stopped acknowledging. | **NOT IMPLEMENTED** | 4E workstream B; D2 (parameters), D6 (gateway reachability) |
| 2 | **Hard comfort caps** (pre-emptive band repayment) | Caps 2/4/8 K·h/zone-day are *targets*: 13.8 % of zone-days exceed 2 K·h under the 2 K·h cap | Targets only; **not guaranteed** | 4E workstream A; CT2/4/8, CH2 / CH2c |
| 3 | **Customer vs network conflict comparisons** (network-first CH2 vs customer-first CH2c) | Principle: the grid's problem must not be silently transferred to the customer | Not run | 4E D1 |
| 4 | **As-of enrolment and remaining data validation** (L4; copy-home diversity L3) | 8 AC and 12 pump meters classify differently with as-of enrolment; copies carry ~80 % of the energy | Reported only; accepted enrolment still used for inputs | 4E workstream C; D4, D7 |
| 5 | **Comfort-coefficient sensitivity** {0, 0.25, 1, 4, 16, 64} ₹ per kWh-block | Band use is priced cheaply (w = 1.0, about ₹0.9/K·h) | Not run | 4E workstream D; D3 |
| 6 | **Full Stage 4E experiment matrix** (about 29.5–46 CPU-h; the sprint brief quotes about 32.1) | Scenarios HT/HI/BR/LB/HD/LE × arms | **Not run** (deferred by the City PoC authorisation) | 4E plan §4; D8 |
| 7 | G1/G2 guards and caps on head_insufficient and local_binding | Untested in the reduced Stage 4D set | Not run | 4E plan |
| 8 | Reuse of Stage 4D outputs after a 2-unit bit-identity recheck | Saves compute | Not run | 4E D5 |

The City PoC uses Engine 2 exactly as accepted for Stage 4B (coordinated, L1, no guards). None of the items above is assumed solved.

## Update, 3 December 2026 (Stage 11B)

- Stage 4E is still **deferred and plan-only**, and Stage 4D is still **for review**.
- Stage 11B adds an optional supply-availability input to Engine 2 (default `None`, bit-identical). It models **supply interruption**, not loss of communication.
- Item 1, the charger-side fail-safe, remains **NOT IMPLEMENTED**. Stage 11 scenario R7 (communication loss, planned for 11E) will report the gap and will not implement the 4E programme.
