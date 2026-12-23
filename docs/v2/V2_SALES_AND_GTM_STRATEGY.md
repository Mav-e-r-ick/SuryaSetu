# Sales and go-to-market strategy (V2, hypotheses)

Nothing here is a signed customer, partnership, data agreement or regulatory approval. Each motion lists the evidence
it still needs.

## 1. Commercial & industrial (lead motion)

- **Who buys**: plant energy manager or facility head; CFO signs.
- **Why now**: ToD tariffs for C&I (UP as reported: −15 % 07:00–16:00, +15 % 19:00–02:00, Apr–Sep), demand charges,
  growing captive rooftop PV.
- **Offer**: 4-week *shadow mode* on the site's own meter export: SuryaSetu produces next-day plans and recommendations,
  the site acts manually, savings are measured against the counterfactual. No control hardware in phase 1.
- **Proof needed**: measured saving on the customer's own bills; zero production or safety incidents; operator time
  per day.
- **Channels**: rooftop EPC / O&M companies (they already hold the inverter data), ESCOs, industrial-park
  associations.

## 2. DISCOM programme

- **Who buys**: DISCOM DSM cell / planning; needs regulator-recognised DSM or deferral budget.
- **Offer**: DT screening (risk ranking on the DISCOM's own DT meter and MDMS data) → 3–5 overloaded DTs → event
  programme with consented customers → auditable M&V report.
- **Honest position**: base-case NPV on DT-01 is negative (−₹3.25 lakh); the case turns only with a credible
  augmentation deferral or a regulatory incentive. On F-2 coordination did not meet the head limit on the stress day,
  which is a reinforcement signal the product reports rather than hides.
- **Gatekeepers**: AMISP (data IP may vest with the AMISP, e.g. APDCL contract), DISCOM IT, regulator.

## 3. Residential

- Reached through the DISCOM programme or a rooftop installer bundle, not retail app downloads.
- Value per home is small (about ₹7,600 a year in the Meena model), so cost to serve must be near zero: no
  SuryaSetu hardware, consent-driven, mostly recommendations.

## 4. SLDC

Informational interface only. SLDC is not assumed to be a paying customer.

## 5. Sales process (C&I)

| Stage | Exit criterion | Artefact in this repo |
|---|---|---|
| Qualify | ToD or demand charge; ≥ 50 kW flexible non-critical load; meter export available | segmentation doc |
| Discovery | equipment list, constraints, critical loads named | equipment view, catalogue API |
| Shadow pilot | 4 weeks of plans; measured savings report | studio, plan view, M&V |
| Assisted automation | standing permissions with windows and runtime caps | automation view |
| Contract | pricing agreed using the calculator inputs, not list prices | pricing calculator |

## 6. Claims policy for sales material

No "first" or "only"; no CO₂ claims from shifting alone; no "150 measured households" (DT-01 households are
modelled from 84 real CEEW meters); no partner logos without written agreement.
