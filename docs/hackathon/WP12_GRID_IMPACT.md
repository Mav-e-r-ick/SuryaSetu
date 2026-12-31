# WP12 · One transformer to the country

The console's top-level **Economics** area has a **Transformer → national** page (`#econ/slide9`, API
`GET /api/impact/slide9`, code `suryasetu/experiments/fullsite/pitch.py` `slide9()`). It is a general view: it reads
aggregated replay results (`results/p_annual.json`, `p_pilot.json`, from `python run_prototype.py`) and no customer
data, so it needs no sign-in.

| Level | Result |
|---|---|
| One transformer (DT #4417, 250 kVA, 251 homes; 84 real CEEW meters, NASA POWER weather, IEX 2024 prices, control simulated) | evening peak 171 → 154 kW in the heaviest months (−19 kW, −19 % on the mean day); +42 kWh/day used in solar hours; DISCOM power-purchase saving ₹1.39 lakh/yr; payback 1.3 months on a ₹6,000 data gateway where EV chargers are already connected, 10 months on a ₹0.48 lakh outlay if smart plugs are bought (SuryaSetu's fee starts once the outlay is repaid); hours above rating 1.8 → 0 a year |
| Pilot (10 transformers) | 2,561 homes, ₹0.60 lakh of data gateways (₹5.29 lakh if smart plugs are bought), ₹13.74 lakh/yr; overloaded transformers on the worst day 3 → 0 |
| 10 lakh transformers | 19.2 GW evening flexibility, 15.4 TWh/yr into solar hours, ₹13,868 cr/yr power-purchase saving; no CO₂ claimed (average hourly grid intensity would give 2.5 Mt/yr, but at hourly marginal factors shifting alone saves no CO₂ on today's grid) |

**Scale (A-IMP-01).** 10 lakh transformers is 6.6 % of India's ~1.51 crore distribution transformers and under half of
the 23.11 lakh urban ones (CEA metering-status report as on 31 March 2024, as reported by T&D India and Prayas Energy
Group). The result is linear: each transformer is taken to behave like DT #4417, an urban 250 kVA transformer with
15 % EV homes. Smaller rural transformers with fewer EVs would give less.

**CO₂ (A-IMP-02).** A shift moves energy and avoids none. The CO₂ figure values each moved kWh at the Grid-India 15-min
grid intensity of the block it left minus the block it went to; it is never called CO₂ saved.
