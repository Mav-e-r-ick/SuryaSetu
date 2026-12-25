# WP12 · Grid impact: slide 9 of the deck in the prototype

The console's top-level **Economics** area has a **Transformer → national (slide 9)** page (`#econ/slide9`, API
`GET /api/impact/slide9`, code `suryasetu/experiments/fullsite/pitch.py` `slide9()`). It is a general view, not part of a
Business account: it reads aggregated replay results and no customer data, so it needs no sign-in, like the other
impact pages. The deck's figures come from the pitch module's verified deck table (each quote checked against the deck). It shows slide 9 of the submitted deck ("₹1.2 lakh per transformer, paid back in
about nine months") next to what the prototype measures. It reads the recorded runs (`results/p_annual.json`,
`p_pilot.json`, `claims.json`, from `python run_prototype.py && python claims.py`) and re-models nothing.

## What it shows

| Level | Slide | Prototype |
|---|---|---|
| One transformer (DT #4417, 250 kVA) | 180 → 135 kW evening peak, +110 kWh/day in solar hours, ₹1.65 lakh/yr, ~9 months payback | the year replay on 251 homes (84 real CEEW meters and repeats), real NASA POWER weather, real IEX 2024 prices: −19 kW (19 %) on the mean day, +42 kWh/day into solar hours, ₹1.39 lakh/yr at real prices, 13 months by the slide's method; overload hours 1.8 → 0 a year |
| Pilot (10 transformers) | ~1,500 homes, ~₹12 lakh hardware, ~₹16.5 lakh/yr | 2,561 real homes, EV-first kit ₹7.5 lakh, ₹13.7 lakh/yr; 3 transformers over nameplate on their worst day without SuryaSetu, 0 with it |
| Nationwide (1 lakh transformers) | 4.5 GW, 3.3 TWh/yr, ₹1,650 cr/yr, ~3 Mt CO₂ | 1.9 GW, 1.5 TWh/yr, ₹1,387 cr/yr at real IEX prices, ~0.25 Mt CO₂ in the hourly-intensity view |

The screen also checks the slide's price spread on the real IEX data: June 2025 averaged ₹1.62/kWh in solar hours and
₹6.76/kWh in the evening, a mean spread of ₹5.14 (the slide's "conservative ₹5"); the mean daily high–low gap was
₹7.60 (the slide's "₹7.5 observed").

## How the national view is labelled

- The owner asked for the nationwide impact (25 Dec 2026). It is the per-transformer year result × 1 lakh
  transformers, linear: **scale-up arithmetic, not a forecast** (A-IMP-01). Real transformers differ in rating, homes,
  EVs, AC share, tariffs and prices.
- The slide's figure is kept beside each prototype figure with its claims-check status (`DIFFERENT`, `CORRECTED`).

## CO₂

A shift moves energy and avoids none, so the screen never calls it CO₂ saved. The separate hourly-intensity view
values each moved kWh at the Grid-India 15-min intensity of the block it left minus the block it went to (A-IMP-02):
evening ~0.74, midday ~0.53, night ~0.76 t/MWh. Moving use to midday lowers it; moving EV charging to late night can
raise it. The slide's method (0.92 t/MWh on every shifted kWh, ~2.7 Mt by that method) is withdrawn.

## Not built

- The live relay on a real load (needs real hardware, WP8).
- The slide's context facts (4.2 GW shortfall, 2.3 TWh curtailed, RDSS meter counts) are shown as sourced, not checked.
  The "under 8 % of DT meters" line should be restated: CEA reports 42 % of transformers metered.
