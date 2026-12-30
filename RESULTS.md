# Results (generated)

Written by `python tools/results_md.py` from `results/*.json`. Do not edit by hand.

> **Scope of this file.** It is the October 2026 prototype claims ledger for the DT #4417 replay. "Real homes" here means modelled homes whose load is a recorded CEEW meter profile (84 meters, repeated to 251 homes). DT #4417 is a modelled transformer: the meters are not shown to share any physical transformer, and no transformer-side measurement exists. The current project status, the full-site network results and the submission claims are in `README.md`, `docs/RESULTS_AND_FINDINGS.md` and `docs/submission/PROJECT_STATUS_REGISTER.md`.

## SuryaSetu · Challenge 03 · DT #4417

Demo night 19 Jun 2020: 251 real homes, re-planned every 15 min. Day peak 188 → 179 kW (94% → 89% of rating); evening (18–23 h) peak cut 15 kW; 61 kWh out of 6–11 PM; insulation ageing −32%; DISCOM purchase saving ₹136/day, net of ToD and credits ₹44/day.

Year (52 real days of 2020, re-plan 60 min): peak cut 19.2 kW mean (19%), 18.4 kW on the heaviest fifth; 42 kWh/day into solar hours; purchase saving ₹1.39 L/yr at real IEX 2024 prices, net of ToD and credits ₹1.04 L. EV-only kit ₹0.48 L: payback 10 months (SuryaSetu's fee starts once the kit is repaid; 22 if it ran from day one).

| EV case | Mean peak cut on heaviest days | Worst loading without → with |
|---|---|---|
| 0% · mixed | 3.5 kW | 88% → 87% |
| 5% · mixed | 10.7 kW | 91% → 87% |
| 15% · mixed | 26.0 kW | 100% → 87% |
| 30% · mixed | 44.1 kW | 112% → 91% |
| 45% · mixed | 62.2 kW | 124% → 94% |
| 15% · 2w_only | 18.5 kW | 96% → 87% |
| 15% · deterministic | 26.0 kW | 100% → 87% |

Pilot cluster: 10 DTs, 2,561 real homes; above nameplate on their worst real day 3 → 0.

### Claims ledger (Challenge 03)

| Status | Claim | Deck | Prototype |
|---|---|---|---|
| SOURCED | Midday price fell to ₹1.85/unit on 3 May 2026 | ₹1.85 | Real IEX snapshot 24 May 2026: midday 1.38–3.29 ₹/kWh |
| SOURCED | 4.2 GW short at 10:39 PM on 25 Apr 2026 | 4.2 GW | DT #4417's real homes also peak late: 00:00 on the demo day |
| SOURCED | 2.3 TWh of solar curtailed | 2.3 TWh (2025) | — |
| SOURCED | Midday–evening price gap tripled since 2019, ₹2.5 → ₹7.5/kWh | ₹2.5 → ₹7.5 (June 2019 → June 2025) | Real IEX DAM, evening (18–23 h) minus midday (10–16 h), yearly mean: 2023 ₹3.29, 2024 ₹3.71, 2025 ₹4.95 |
| VERIFIED | Evening units bought at ₹9–10 | ₹9–10 | Real IEX 24 May 2026: 19 of 24 blocks from 18:00 at ≥ ₹9 (cap ₹10). Not every day: the 2025 evening average was ₹7.11, and the demo date in 2025 peaked at ₹3.83 |
| SOURCED | 27.9 GW new coal proposals in 2025; 107 GW in pre-construction | 27.9 / 107 GW | — |
| SOURCED | 50 lakh rooftop-solar homes | 50 lakh | 38 of 251 homes on DT #4417 have modelled 3 kWp rooftop PV (real irradiance) |
| SOURCED | 1.3 million DT failures a year | 1.3 M | — |
| UPDATE | DISCOM accumulated losses ₹6.47 lakh crore | ₹6.47 lakh cr | Newer figure: ₹6.9 lakh crore |
| UPDATE | 5.28 crore smart meters installed | 5.28 cr (Dec 2025) | Newer figure: 7.24 crore (30 Jun 2026) |
| DIFFERENT | DT #4417, 250 kVA, about 150 homes | 250 kVA · ~150 homes | 250 kVA kept. Real homes draw less than the deck assumed, so the DT carries 251 real homes before its worst real block of 2020 reaches 97% of rating (150 real homes would load it to about 55%) |
| DIFFERENT | DT #4417 forecast at 92% loading at 19:30 | 92% at 19:30 | 19 Jun 2020: P50 85% at 00:00 (P10–P90 79–90%); the real peak came at 00:00, 94% |
| PARTIAL | Edge node at the DT reads RDSS smart meters (15-min), DLMS/COSEM (IS 16444) | 15-min reads | All 251 meters on DT #4417 read as a DLMS/COSEM block load profile (OBIS 1.0.99.1.0.255) from simulated meters serving the real readings; 96-block alignment and quality checks (236 usable); PDUs decode in the Gurux DLMS translator |
| BUILT | Secure, consent-tagged data lake | consent-tagged | Households stored under keyed pseudonyms; reads filtered by purpose (grid operations / settlement / research) and logged: grid_operations: 251 returned, 0 refused; research: 69 returned, 182 refused |
| PARTIAL | Smart relays on pumps, geysers, inverter chargers, EV chargers, AC pre-cooling | 5 load types | Controlled: 108 ACs and 114 pump/geyser relays, measured inside real meters; 38 EV chargers (modelled). Inverter charging is inside the meters but cannot be separated, so it stays uncontrolled. ESP32 relay firmware; software relay over MQTT |
| MODELLED | Scheduler moves use into solar hours, away from 6–11 PM, within comfort limits | within comfort limits | 19 Jun 2020: 61 kWh out of 6–11 PM, +63 kWh in solar hours. Pumps and geysers only run earlier, never later; ACs pre-cool only while the household runs them and may sit at most 1 °C above its own setting, and any cooling borrowed that way is paid back afterwards (3.7 °C·h per AC home that night); EV charge missed 0.0 kWh |
| BUILT | Rolling optimiser every 15 minutes | every 15 min | 96 re-plans on the demo day (15 min), each a 24-h LP over 260 devices; to keep run time down the year replay re-plans every 60 min and the pilot cluster every 120 min (fewer re-plans = a smaller cut, so those results are conservative on this point) |
| BUILT | Optimiser balances power-purchase cost, IEC 60076-7 ageing and comfort | 3 objectives | Objective = IEX cost + IEC 60076-7 ageing + overload guard + households' ToD bills + comfort; hot-spot 99 → 93 °C |
| MODELLED | Optional shared battery at the DT adds firm backup | optional | 50 kWh / 25 kW battery in the optimiser: peak −26 kW with it vs −9 kW without on 19 Jun 2020 |
| PARTIAL | DISCOM console; dispatchable MW over OpenADR | OpenADR 2.0b | Live OpenADR 2.0b VTN↔VEN exchange from the demo-day result: registration, LOAD_DISPATCH event, opt-in, 7 delivered-kW reports; console with DT heat-map |
| PARTIAL | Household app, WhatsApp and IVR | app, WhatsApp, IVR | Meena's view on her real meter (BR24, Bareilly); WhatsApp thread and IVR script generated in Hindi and English from her plan, reply grammar 1/2/3 |
| BUILT | Lineman app | lineman app | Field view with 7 work orders generated from the run: pre-peak checks from the forecast, transformers still overloaded in the pilot, meter comms gaps from DLMS checks, rooftop back-feed, relays on local rules |
| PARTIAL | EcoStruxure ADMS / DERMS API | integration | DER API (FastAPI, OpenAPI spec) exposing each transformer as a DER group: forecast, per-block flexibility, dispatch, M&V, consent-checked household plan; GET /v1/der-groups/DT4417/flexibility → up to 59 kW movable in one block; POST /v1/der-groups/DT4417/dispatch → accepted: firm 20 kW over the window |
| PARTIAL | Data from Grid-India schedules, Global Energy Monitor, PM Surya Ghar registry | sources | Grid-India 15-min all-India generation and state supply (2025-10-13 to 2026-10-12, 364 days, real) drive SLDC event days (55) and the CO₂ of each block; PM Surya Ghar state figures (MNRE, 20 Jul 2026) and RDSS meters rank pilot states. Global Energy Monitor was not reachable; the real CEA/Grid-India generation mix replaces it for the CO₂ baseline |
| DIFFERENT | ≈45 kW (≈25%) less evening peak per 250 kVA DT | 45 kW · 25% | Year on real data: −19 kW mean (19%), −18 kW (10%) on the heaviest fifth of days, 10% on the 16 days whose uncontrolled peak is ≥ 150 kW (ratio of mean peaks 16%); 19 Jun 2020: −9 kW (5%); with the shared battery −26 kW |
| DIFFERENT | 110 kWh/day moved into solar hours | 110 kWh/day | Year mean: 42 kWh/day added in solar hours; 82 kWh/day out of 6–11 PM |
| DIFFERENT | ₹1.65 lakh/yr DISCOM savings | ₹1.65 L/yr (₹5 spread × 300 days) | ₹5 spread × 300 days: ₹1.23 L; real IEX 2024 prices × 365 days: ₹1.39 L; net of the households' ToD discount and no-loss credits: ₹1.04 L (95% interval of the real-price figure ₹1.17–1.61 L). The ₹5 spread × 300 days is the deck's method; the real-price line is the one to quote |
| DIFFERENT | Payback ≈9 months on ₹1.2 lakh hardware | ≈9 months | Deck method (₹1.2 L kit, ₹5 spread × 300 d): 13.0 months. Real-price waterfall, EV-only kit (₹0.48 L): gross ₹138k − ToD revenue ₹34k − credits ₹0k = verified ₹104k − incentives & cloud ₹46k → payback 10 months, with SuryaSetu's 30% fee starting once the kit is repaid (22 months if it ran from day one). Full kit (260 devices, ₹3.36 L): does not pay back before fee, does not pay back after |
| DIFFERENT | 4.5 GW of evening flexibility at 1 lakh DTs (> 4.2 GW shortfall) | 4.5 GW | 1.9 GW (year mean), 1.7 GW (Apr–Sep) |
| DIFFERENT | 3.3 TWh/yr absorbed in solar hours (> 2.3 TWh curtailed) | 3.3 TWh/yr | 1.5 TWh/yr |
| DIFFERENT | ₹1,650 cr/yr DISCOM savings at 1 lakh DTs | ₹1,650 cr | ₹1,493 cr (₹5 spread, 365 d); ₹1,387 cr (real IEX) |
| CORRECTED | ~3 Mt CO₂/yr avoided | ~3 Mt (0.92 t/MWh on every shifted kWh) | ~0.25 Mt/yr at 1 lakh DTs, using the real Grid-India intensity of each 15-min block (evening ~0.74, midday ~0.53, night ~0.76 t/MWh). Moving a kWh to midday saves only the difference in intensity; moving it to late night (EVs) can ADD CO₂ |
| UPDATE | Under 8% of DT meters already installed | < 8% | CEA reports 42% of distribution transformers metered (T&D India); the deck's < 8% should be restated as communicating smart DT meters under RDSS, or replaced by the CEA figure. 1 lakh DTs = 1.9% of the 52.5 lakh DT meters sanctioned under RDSS |
| DIFFERENT | Households: 10–20% ToD savings on the use they shift | 10–20% | Year: 10% of the value of shifted use; 19 Jun 2020: 6%. Homes more than ₹1 worse off on a day: 0.9 of 142 on average (worst ₹3.83); a no-loss credit refunds every rupee, ₹4,743/yr per DT |
| DESIGN RULE | Households pay nothing | pay nothing | No-loss settlement: any home whose ToD bill rises is credited the difference; ₹4,743/yr per DT out of ₹138,683/yr purchase savings |
| MODELLED | Households: fewer outages | fewer outages | 19 Jun 2020: 0 → 0 min. As the same real homes' load grows: +10% load: 120 → 0 outage min/home; +20% load: 180 → 120 outage min/home; +30% load: 360 → 240 outage min/home. Year: 0 → 0 overload outage min/home; expected DT-failure outage 144 → 101 min/home |
| MODELLED | DISCOMs: longer transformer life | longer life | Insulation life used per year 237 → 166 h (−30%); hot-spot max 99 → 91 °C |
| MODELLED | DISCOMs: deferred upgrades | deferred upgrades | Hours above 80% rating per year 260 → 79; at +20% load the DT peaks at 112% without and 107% with SuryaSetu; EV hosting on the heaviest real days: within nameplate up to 5% EV homes without SuryaSetu, 45% with it |
| MODELLED | Falls back to local rules when offline | local rules | 19 Jun 2020: −11 kW with no cloud; year mean −16 kW |
| PARTIAL | DISCOMs pay per verified kW; households pay nothing | business model | SIMULATED, not field-validated. Transformer-level M&V (Stage 1 event-day baseline) is eligible only for events committed day-ahead with a recorded forecast. In simulation a 20-day random campaign recovers the 15.6 kW evening reduction with +1.9 kW bias, 90% interval 5.0 kW wide, 90.7% coverage; with day-ahead forecast selection +1.4 kW bias, 96% coverage. Intraday-triggered (-3.2 kW, 50%) and realised-peak-selected events (-9.7 kW, 0%) are not certified. Same-day adjustments are not used for settlement. Household holdout is a proposed pilot method. A single day cannot be certified at transformer level |
| _previously PARTIAL_ | _(revised 2026-11-29)_ | | _Previously reported: M&V against a deployable regression baseline (the forecaster's P50): verification error -24% vs the replayed counterfactual. Why revised: Stage 1: a P50 forecast is not a regression baseline and max-to-max comparison is biased. Stage 3.5: transformer-level estimates are biased when event days are chosen on same-day or realised load, so eligibility is restricted to day-ahead committed events (docs/CLAIMS_REVISION_LOG.md)_ |
| DIFFERENT | Pilot: 10 DTs, ~1,500 homes, ~₹12 L hardware, ~₹16.5 L/yr savings | 10 DTs · ₹12 L · ₹16.5 L/yr | 10 more transformers (100–400 kVA, 5–30% EV homes), 2,561 real homes: on their worst real day 3 were above nameplate without SuryaSetu, 0 with it; ₹13.7 L/yr at real IEX prices on an EV-first kit of ₹7.5 L |
| PARTIAL | MVP: digital twin of one DT and 150 homes, plus a live relay on a real load | twin + live relay | DT #4417 running on 251 real homes' meters, real weather and real prices; relay firmware and MQTT replay ready |
| VERIFIED | Per-transformer forecast with uncertainty bands | 96 blocks | 19 Jun 2020: error 6%, P10–P90 covered 77% of blocks (target 80%); backtest on DT #4417, Jun–Dec 2020: 10% error, 79% coverage, peak hour within 1 h on 79% of days, with forecast (not measured) weather |
| DIFFERENT | 0.3 kW shiftable evening load per home (0.74 kWh/day) | 0.3 kW/home | Measured in real UP homes: AC + pump/geyser-type spikes 0.42–0.48 kWh/home/day in summer evenings, and it can move only a little (pre-cooling decays ~20%/h); EV charging closes the gap |
| MODELLED | How much rests on modelled EVs | — | Mean peak cut on the heaviest real days by EV share: 0% EV homes: −4 kW; 5% EV homes: −11 kW; 15% EV homes: −26 kW; 30% EV homes: −44 kW; 45% EV homes: −62 kW. two-wheelers only (15%): −19 kW; every EV identical every day (15%): −26 kW |

Counts: BUILT 4, CORRECTED 1, DESIGN RULE 1, DIFFERENT 12, MODELLED 7, PARTIAL 8, SOURCED 7, UPDATE 3, VERIFIED 2
