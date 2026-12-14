# Stage 4E — Approval request

**Requested:** 3 December 2026 · **Branch:** `stage4e` (from `main` @ `92ba98b`, tag `stage4d-for-review`)
**Plan:** `docs/STAGE4E_AUDIT_AND_EXPERIMENT_PLAN.md`

## 0. Baseline verified

- `92ba98b` and tag `stage4d-for-review` exist. The working tree is clean.
- The Stage 4D manifest sha256 `5d77a35d…94b3` matches its recorded hash.
- **`pytest tests`: 196 passed in 161 s** (`92ba98b`, run 3 Dec 2026).
- The Stage 4D baseline figures quoted in the Stage 4E prompt match `results/stage4d/s4b_head_tight.json`.
- One discrepancy: the repository records Stage 4D as **for review** (no acceptance tag), not as accepted.

## 1. Decisions requested

1. **Budget (D8):**
   - minimum credible set ≈ **29.5 CPU-h (≈ 15 h wall)**;
   - full set ≈ **46 CPU-h (≈ 23 h wall)**;
   - or a custom subset from plan §4.

   I will stop and ask if smoke tests project more than +10 % over the approved figure.
2. **D1, hard cap vs network conflict:** run network-first (CH2) and customer-first (CH2c, +2.6 CPU-h)? Or only one, and which?
3. **D2, fail-safe parameters:**
   - lease 30 min;
   - stagger 30 min;
   - ramp ≤ 25 % of rated power per block;
   - flexibility window margin 30 min;
   - failure mix 5 % / 5 % / 2 % / 2 %.

   All are ASSUMPTIONS. Approve, or give values.
4. **D3, comfort coefficients:** {0, 0.25, 1, 4, 16, 64} ₹ per kWh-block. Approve or amend.
5. **D4, as-of enrolment decision date:** 1 Jun 2020 (fixed), with the seasonal caveat; rolling enrolment optional.
6. **D5:** reuse Stage 4D outputs for overlapping arms after a 2-unit bit-identity recheck.
7. **D6:** network-gated recovery assumes the DT edge gateway still reaches the charger when the cloud link is lost (labelled ASSUMPTION).
8. **D7:** copy-home diversity as a desk evaluation only, with no new synthetic population.

## 2. What will not happen without further approval

- No production planner, objective, fallback or default changes. No coefficient, cap, guard or fail-safe is promoted.
- No rewriting of Stage 1–4D reports, no deletion or overwriting of outputs, and the Stage 4D tag is not moved.
- No OpenDSS, packages, APIs, hardware, frontend or OCPP integration. The fail-safe is a simulated state machine only.
- No city-scale expansion.
- No use of copy homes as independent household observations.
