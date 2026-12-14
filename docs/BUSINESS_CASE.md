# SuryaSetu — final business case

**Status:** ORIGINAL SUBMITTED BUSINESS-CASE HYPOTHESIS, preserved, with the evidence gathered since. None of the
figures in sections 1–3 is a validated deployment result. They are pitch arithmetic based on stated assumptions.

**Source:** `docs/original_pitch/SuryaSetu_YuvaYodha_2026.pptx`, slides 9 and 10 (unmodified; SHA-256
`ec5824dc3e1626698c1dd362dc9952aa4242c1088e18dea513281bcdb62dcd69`). The arithmetic is reproduced by
`suryasetu/experiments/fullsite/pitch.py` and shown on the website under Impact & performance → Original pitch vs evidence.

**Separation rule.** The figures below are not combined with the full-site city simulation (Stages 11–13). That
simulation is a different, synthetic 408-home network on one reference day; its results appear in
`RESULTS_AND_FINDINGS.md` and are never added to, scaled into or substituted for the pitch figures.

---

## 1. Per-transformer hypothesis (slide 9)

| Item | Value | How it is obtained | Nature |
|---|---|---|---|
| Transformer rating | 250 kVA | deck assumption | ASSUMED |
| Homes per transformer | 150 | deck assumption | ASSUMED |
| Flexible evening load per home | 0.3 kW | deck assumption | ASSUMED |
| Theoretical flexibility | 45 kW | 150 × 0.3 kW | DERIVED |
| Shifting window | 2.45 h | deck assumption | ASSUMED |
| Energy shifted per day | 110.25 kWh/day | 45 kW × 2.45 h (printed "+110 kWh/day") | DERIVED |
| Operating days | 300 per year | deck assumption | ASSUMED |
| Energy shifted per year | 33,075 kWh/year | 110.25 × 300 | DERIVED |
| Price spread | ₹5/kWh | deck assumption ("conservative"; ₹7.5 observed in June 2025) | ASSUMED |
| Gross annual value | ₹1,65,375 | 33,075 × ₹5 (printed "₹1.65 lakh/yr") | DERIVED |
| Hardware | ₹1,20,000 per transformer | deck assumption | ASSUMED |
| Software | ₹12,000 per year | deck assumption | ASSUMED |
| Value after software | ₹1,53,375 per year | 1,65,375 − 12,000 | DERIVED |
| Illustrative payback | about 9.4 months | 1,20,000 ÷ 1,53,375 × 12 (printed "~9 months") | DERIVED |
| Evening-peak target | 180 kW → 135 kW (−25 %) | deck chart | ASSUMED TARGET |

**What the ₹1,65,375 represents.** It is a gross price-spread value: the energy moved from evening to solar hours,
multiplied by an assumed difference in purchase price. The deck labelled it "DISCOM power-purchase savings". It is not a
profit and not a realised saving. It does not deduct customer rewards, programme operation, retail-tariff revenue
forgone, losses in stores, or the cost of energy added during the day.

## 2. Ten-transformer pilot (slides 9 and 10)

| Item | Value | Basis |
|---|---|---|
| Transformers | 10 | deck |
| Homes | about 1,500 | 10 × 150 |
| Hardware investment | about ₹12 lakh | 10 × ₹1,20,000 |
| Original annual gross value | about ₹16.5 lakh | 10 × ₹1,65,375 = ₹16,53,750 |
| Pilot target | at least 20 % evening-peak reduction | slide 10 |
| Duration | 0–6 months | slide 10 |

No pilot has taken place. A related simulation exists: the Stage-1 "pilot" stage simulated 10 transformers (2,561
modelled homes, every home a real CEEW profile), in which overloaded transformers fell from 3 to 0 on the worst day
(`results/p_pilot.json`). That is a simulation on recorded profiles, not field evidence, and its homes and sizing differ
from the deck's 1,500-home pilot.

## 3. National scenario (slide 9)

| Item | Value | Basis | Nature |
|---|---|---|---|
| Transformers | 1,00,000 | deck ("under 8 % of DT meters installed") | ASSUMED SCALE |
| Theoretical flexibility | 4.5 GW | 1,00,000 × 45 kW | LINEAR SCALING |
| Annual energy shifted | 3.3075 TWh | 1,00,000 × 33,075 kWh (printed "3.3 TWh/yr") | LINEAR SCALING |
| Annual gross price-spread value | ₹1,653.75 crore | 3.3075 TWh × ₹5/kWh (printed "₹1,650 cr/yr") | LINEAR SCALING |
| One-time hardware | ₹1,200 crore | 1,00,000 × ₹1,20,000 | LINEAR SCALING |
| Annual software | ₹120 crore | 1,00,000 × ₹12,000 | LINEAR SCALING |
| CO₂ estimate | 3.04 Mt per year (printed "~3 Mt") | 3.3075 TWh × 0.92 tCO₂/MWh | ORIGINAL AVERAGE-FACTOR UPPER BOUND |

**Why the CO₂ figure is an upper bound and is not supported by current evidence.** It counts every shifted kWh as
avoided generation at 0.92 tCO₂/MWh. Shifting moves energy in time; it does not remove it, and stores add losses. With
an average factor, a pure shift changes emissions only through the net change in energy, which is usually small and
can be an increase. A credible avoided-emissions figure needs a marginal or time-specific factor and evidence that
solar would otherwise have been curtailed. The project has neither at national level.

## 4. Assumptions and their weakest points

| Assumption | Why it matters | Evidence gathered since the pitch |
|---|---|---|
| 0.3 kW flexible per home | Drives every figure linearly | The recorded CEEW meters show about 0.076 kW of shiftable load per home. In the deck-sized engine experiment the device inventory supports 0.173 kW per home of evening-peak reduction (PPT-BCE-01). |
| 2.45 h at full flexibility | Sets daily volume | The deck-sized experiment removes at most 67.9 kWh of evening energy, not 110.25, and adds 18.2 kWh of net energy. |
| ₹5/kWh spread on 300 days | Sets value | IEX DAM data show the effective spread on the experiment day was ₹2.33/kWh. Over 276 May–July days the value averaged ₹365/day per transformer; winter spreads are narrower. |
| Full participation | Assumed implicitly | Participation is not observed anywhere in the project. Network results depend strongly on it (see `RESULTS_AND_FINDINGS.md`, section 3). |
| Hardware ₹1.2 lakh, software ₹12,000 | Sets payback | Not evidenced by quotations. |
| Avoided CO₂ | Upper bound | Average-factor and time-specific estimates give results of opposite sign; marginal emissions are not computed. |

## 5. What the deck-sized experiment found (PPT-BCE-01, `docs/PPT_BUSINESS_CASE_RECONCILIATION.md`)

This experiment built the deck's 250 kVA, 150-home transformer in the engine and valued it at recorded IEX prices. It is
a separate experiment from the city simulation.

| Measure | Deck | Experiment | Status |
|---|---|---|---|
| Evening-peak reduction | 25 % (180 → 135 kW) | 14.4 % on a normalised 180 kW benchmark | NOT VERIFIED |
| Daily value | ₹551/day implied | ₹209 on one modelled day; replay mean ₹365/day (P10–P90 ₹185–465) | NOT VERIFIED |
| Payback | 9.4 months | 14.8 months on the replay mean over 300 days (conditional; May–July only) | NOT VERIFIED |
| Break-even spread for 9.4 months | ₹5.00/kWh at deck volume | ₹5.58/kWh at the physically shiftable volume | — |
| National value | ₹1,653.75 crore | ₹73 crore under assumed derating (0.38 GW coincident, 0.312 TWh) | CONDITIONAL |

**Interpretation.** The direction of the business case holds: solar hours are cheaper than evening hours on most days
in the recorded market data, and household equipment can move some evening load. The size does not hold at the deck's
assumptions. The flexible load per home is smaller, the effective spread is narrower, and the payback is longer. The
case therefore rests on three things a pilot must measure: real flexible load per home, real participation and
delivery, and the price spread across a whole year.

## 6. Conditions under which the original figures could be approached

- Homes with EVs, pumps or air conditioners in a larger share than in the CEEW sample.
- Price spreads near ₹5/kWh on most operating days.
- Hardware and integration costs at or below the assumed ₹1.2 lakh per transformer.
- Participation and delivery high enough to be relied on, verified by metering.

None of these is demonstrated. They are the purpose of the proposed pilot.
