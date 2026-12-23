# Customer segmentation (V2)

Extends `docs/platform/CUSTOMER_SEGMENTATION.md`. Values are from this repository's models; none is a market survey.

| Segment | Example in the demo | What they control | Value lever | Value seen in the model | Who pays (hypothesis) |
|---|---|---|---|---|---|
| Residential with rooftop PV | Meena, 3 kWp, net metering | AC, pump, geyser, washing machine, EV | self-consumption, ToD where offered | ₹148.4 → ₹115.7 per day-equivalent on the heatwave demo day; about ₹7,600 a year (12 representative days) | DISCOM programme or installer bundle; direct retail willingness to pay untested |
| Residential without PV | not modelled as a persona | same | ToD only | depends on a residential ToD tariff; UP LMV-1 as reported has none, so the lever is close to zero there | — |
| Commercial building | Orchid Arcade, 120 kWp + battery | HVAC pre-cooling, battery, EV fleet | ToD + demand charge + self-consumption | ₹1,420.87 on the studio day (planned = measured) | building owner / facility manager |
| Industrial facility | Ganga Foods, 500 kWp, cold chain | cold-store set-points, pumps, compressors (non-critical only) | ToD (UP C&I: −15 % 07–16 h, +15 % 19–02 h, as reported) + demand charge | ₹5,036.58 planned, ₹3,765.25 measured on the studio day; plant peak 369 → 169 kW in V1 | plant energy manager; ESCO |
| DISCOM | DT-01 and feeder F-2 | nothing directly: receives aggregates, sends event requests | DT overload relief, procurement, deferral | procurement −₹47 per day on DT-01; programme NPV −₹1.7 / −3.25 / −5.9 lakh (optimistic / base / conservative) | DISCOM, only if a regulator-recognised DSM or capex-deferral case exists |
| SLDC | informational | nothing | visibility of distributed flexibility | not a value stream | not assumed to be a paying customer |

## Segment priorities for a pilot

1. **C&I with ToD and demand charges**: the clearest bill lever and a single decision maker.
2. **DISCOM DT programme** on a few overloaded DTs: honest result so far is negative NPV in the base case; the case
   needs a capex deferral that only the DISCOM can supply.
3. **Residential**: real but small saving; reach is through a DISCOM or installer channel, not app-store retail.

Excluded by design: hospitals' critical systems and any safety-critical equipment (automation refused at the
permission gate), and any process where optimisation would reduce production or process safety.
