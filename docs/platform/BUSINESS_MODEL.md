# Business model (options, not validated)

**Status:** no customer, DISCOM or partner has agreed to pay for anything. Willingness to pay is **unvalidated** for
every option below. The demonstrator's own economics (see `ECONOMIC_MODEL.md`) show that a per-DT programme on energy
value alone has a negative NPV under the assumed costs.

## Who could pay, and for what

| Payer | What they would buy | Revenue form | Evidence for / against |
|---|---|---|---|
| C&I site owner | Demand-charge and ToD optimisation; investment appraisal | SaaS per site, or a share of verified bill savings | For: demand charges make savings large (Ganga Foods ₹5,037/day modelled; Orchid Arcade ₹1,421/day). Against: BMS and energy-management vendors already sell this. |
| Household | Solar self-consumption, bill insight, automation | Freemium; controllers sold or bundled with rooftop installs | Against: savings of ₹10–35 a day (modelled) are small next to device and acquisition cost |
| Rooftop installer / channel | Sizing and battery-vs-solar appraisal for PM Surya Ghar customers | Per-lead or white-label | For: about 51 lakh installations by Oct 2026 [REPORTED]. Against: unvalidated. |
| DISCOM | Transformer-level flexibility, DT risk ranking, verified M&V for DF obligations | Platform fee per DT, M&V fee, or performance-based | For: Rajasthan and Maharashtra DF regulations require verified flexibility [REPORTED]. Against: DT-01 programme NPV is negative; incumbents build in-house (Tata Power-DDL). |
| Aggregator | White-label household and C&I enrolment and verification | Licence | Depends on regulations admitting aggregators |

## Recommended wedge for a hackathon follow-up

1. **C&I first.** The modelled savings come from demand charges and the evening ToD on movable process loads. The
   customer pays from its own bill, without a regulator in the loop. Validate with three plants' real bills and
   15-minute data.
2. **Verification-as-a-service for DF obligations.** The M&V engine (counterfactual + deployable baseline, approved
   policy) is the most reusable asset. Validate with one DISCOM DF/DSM cell.
3. **Households through installers.** Investment appraisal (solar vs battery vs controllers, with the CFA) at the point
   of sale. Validate conversion with one installer.

## Unit economics to validate (questions, not answers)

- Cost to connect one controllable device in the field, compared with the ₹2,000 assumed.
- Customer acquisition cost for C&I sites.
- Share of recommendations that customers approve. The demonstration scripts it at 84 % (58 of 69); nothing is
  measured.
- Delivery ratio. The simulation gives 0.60; field experience will differ.
