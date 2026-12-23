# Pricing and unit economics (V2)

SuryaSetu has **no published prices**. The calculator (`suryasetu/platform/pricing.py`, view *Pricing calculator*,
`POST /api/business/pricing`) takes every input from the user and refuses to run with any input missing.

## Inputs (all required)
segment · sites · recurring fee per site-month · onboarding fee · hardware cost per site · cost to serve per site-month
· acquisition cost per site · monthly churn % · customer's annual saving per site.

## Outputs
ARR = 12 × fee × sites · gross margin % and per site-month · expected life = 1 / churn · LTV = monthly margin × life ·
upfront = CAC + hardware − onboarding fee · LTV / upfront · payback months · fee as % of the customer's saving ·
customer's net benefit · ±20 % sensitivity on fee, cost to serve, CAC and churn · warnings (fee above saving, negative
margin, payback beyond lifetime). No discounting and no expansion revenue (stated in the output).

Hand-checked case (test `test_pricing_hand_checked`, illustrative inputs only): 100 sites, fee ₹99, cost ₹40,
hardware ₹1,500, CAC ₹800, churn 2 %, saving ₹7,600 → ARR ₹1,18,800; margin ₹59 / site-month; LTV ₹2,950; payback
39.0 months; customer keeps ₹6,412 a year. These inputs are a test fixture, not a proposal.

## Value ceilings from the models (what a price must stay well below)

| Segment | Modelled value | Basis |
|---|---|---|
| Residential (Meena) | ≈ ₹7,600 / year | 12 representative days, 2020 Mathura weather, ASSUMED tariff |
| Commercial (Orchid) | ₹1,420.87 on one heatwave day | studio day; **not** annualisable by ×365 |
| Industrial (Ganga) | ₹3,765.25 measured on one heatwave day | studio day; same caveat |
| DISCOM DT-01 | procurement −₹47 / day; NPV −₹3.25 lakh base | stored V1 economics |

## Cost references (external, reported)

- AMISP smart-metering TOTEX ₹60–79 per meter-month (Prayas, Aug 2025, as recorded in the V1 due diligence). This
  bounds what a DISCOM already pays per meter for data, not what it would pay SuryaSetu.

## What must be learned in a pilot
willingness to pay per segment; real cost to serve (support minutes, data pipeline); churn; whether C&I prefer a
fixed fee or a share of measured savings (the calculator supports either by setting the fee).
