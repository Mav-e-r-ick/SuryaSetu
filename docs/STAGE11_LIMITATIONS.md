# Stage 11: limitations (as of Stage 11B)

This is a research-grade **synthetic** simulation. It is not a utility reliability study, a protection study or a production system.

## Network and engineering

- **The network is synthetic.** It is not a DISCOM network, and its schematic is not geographic.
- **Active power only.** There is no voltage, reactive power, losses, unbalance, fault current, protection coordination, switching transients or AC power-flow validation. **No voltage feasibility or switching feasibility is claimed.**
- **Isolation is assumed, not modelled.** Every component is assumed to have an isolating device at its supply end, and isolation is instantaneous at 15-minute resolution. Protection operation (relay/fuse discrimination) is not modelled.
- **There is one declared tie (TIE-12).** Its location, 400 kVA rating, 45-minute manual switching time and the PF-2 fault location are ASSUMED. Transfers check active-power limits on *expected* loads; realised overloads are reported as congestion.
- **Transfers move whole transformer nodes.** There is no partial pick-up, load shedding within a DT, or LT ties.
- **There is no cold-load pickup.** After restoration, demand follows device physics only, which may understate restoration peaks.

## Reliability metrics

- Metrics are **scenario-level, one representative day (2020-06-20), deterministic events**. They are **not annual SAIDI/SAIFI** and must not be compared with DISCOM-reported indices (S11-R06..R08 are context only).
- **EENS is not computed**, because there is no event-probability model.
- **Momentary interruptions cannot be resolved** on the grid at 15-minute resolution. Only the generator changeover is recorded as a momentary event, and MAIFI is not reported.
- **Customer counts:** 408 Engine 2 homes plus one customer per facility. Facility customer populations are not modelled, so facility weight in SAIDI and SAIFI is small by construction.
- **Connection-entity weighting:** the denominator counts 408 modelled households (a synthetic population built from 84 meters) and 5 single-entity facility sites. SAIDI/SAIFI/CAIDI are **modelled connection-entity-weighted scenario indices**, not population-weighted city indices.
- **Changeover energy:** critical-load availability is energy-based at 15-minute resolution. The 15 s generator changeover is a separate momentary event and its ~0.9 kWh is not deducted.
- **Control-induced comfort use:** multi-sector coordination uses 349.6 K·h of AC band on the study day without any fault. Outage increments are reported on top of it, never instead of it (closure audit §5).

## Backup

- The hospital generator's rating and tank are ASSUMED. Its start time (15 s) follows IS/ISO 8528-12. The fuel curve is from **one HOMER worked example**, not this generator.
- The essential-bus split (only declared critical loads on the generator) is ASSUMED.
- BESS-1 is grid-following and gives no backup. BESS-H1 is **hypothetical**, used only in R6b.
- Fuel cost and CO₂ are recorded per event. **No economic valuation is made in 11B** (that is 11D).

## Customer service under outage

- Residential: Engine 2 physics with zero supply. Metered service beyond banked energy is unserved; comfort debt and EV energy carry forward.
- Sectors: equipment stops while unsupplied. After restoration, execution protects service up to equipment ratings. **Sector plans are not re-optimised after a fault**; event-driven re-planning is 11E.
- No customer choice or offers are modelled in 11B. Stage 11C adds them; see `docs/STAGE11C_LIMITATIONS.md`.

## Data

- **CEEW meter licence unverified.** Raw meter data must not be redistributed. Outputs hold feeder- and group-level aggregates only.
- **IEX data is internal POC only** and is not used in 11B outputs.
- **Repair times:** some come from regulatory restoration *limits* (UP SoP), used as scenario durations. They are not measured repair-time distributions. Others are ASSUMED.
- **VoLL:** found for households only (S11-R15, R18, R19). None was found for commercial, industrial per-kWh, hospital or municipal customers. No outage costs are applied in 11B.
- **CEA CO₂ Baseline v22.0 values were not retrieved** (the fetch failed). v20.0 (FY 2023-24) values are recorded; the latest version must be confirmed before 11D.

## Carried over

- Charger-side fail-safe NOT IMPLEMENTED (Stage 4E item 1).
- Comfort caps are targets only.
- Stage 4D is for review; Stage 4E is deferred.
