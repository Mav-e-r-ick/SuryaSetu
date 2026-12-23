# Problem statement

Every statement below is labelled with how we know it:

- **[FACT]**: verified at a cited source.
- **[REPORTED]**: from a credible secondary source, not checked against the primary document.
- **[MODELLED]**: our own engine on real data.
- **[INFERENCE]**: our reasoning.

## The problem, in one paragraph

Indian electricity is cheap and plentiful at noon and scarce in the evening. The stress is local. Distribution
transformers (DTs) overheat on hot evenings while rooftop solar on the same street is exported or wasted at midday.
Households already own the buffers that could move load between those hours: water tanks and pumps, geysers, inverter
batteries, EVs and the thermal mass of air-conditioned rooms. Smart meters now record when those buffers draw power.
Nobody coordinates them against the transformer's limit, the customer's tariff and the customer's comfort.

## Evidence

| Statement | Class | Source |
|---|---|---|
| Evening net-load ramp (13:00–20:00) reached 73.67 GW in May 2026, up from 35.73 GW in 2023 | FACT | EAC-PM Working Paper, Jul 2026 (<https://eacpm.gov.in/wp-content/uploads/2026/07/2026.07.03_Working_Paper_Current.pdf>) |
| In Apr–May 2026, peak shortage occurred on 36 of 61 days in non-solar hours vs 6 of 61 in solar hours | FACT | same |
| Day-ahead market average-day range in May 2026 was ₹1.11 to ₹9.71/kWh | FACT | same |
| 7.24 crore smart meters installed by 30 Jun 2026, of 20.33 crore sanctioned under RDSS (incl. 52.53 lakh DT meters) | FACT | Parliament reply, as recorded in project research |
| 42 % of India's ~1.51 crore DTs were metered (31 Mar 2024) | FACT | CEA metering status via Prayas |
| ToD tariffs: solar hours at least 10–20 % below normal, peak 10–20 % above (2023 Rules); 2026 draft restates C&I by 1 Apr 2027, others by 1 Apr 2028 | FACT | Electricity (Rights of Consumers) Amendment Rules 2023; draft 2026 rules (<https://solarquarter.com/2026/03/14/ministry-of-power-proposes-electricity-consumer-rights-amendment-rules-2026-to-introduce-demand-response-time-of-day-tariffs-and-stronger-billing-protection/>) |
| PM Surya Ghar reached ~51 lakh installations by Oct 2026 | REPORTED | Angel One, 7 Oct 2026 (<https://www.angelone.in/news/economy/pm-surya-ghar-crosses-60-lakh-households-while-rooftop-additions-fall-for-second-month>) |
| PM Surya Ghar CFA: ₹30,000/kW for the first 2 kW, ₹18,000 for the third kW, capped at ₹78,000 | FACT | pmsuryaghar.gov.in / state portals (solar.delhi.gov.in, wb.gov.in) |
| Rajasthan applications were rejected for insufficient transformer capacity (2024) | REPORTED | Down To Earth, 11 Jun 2024 |
| Of 14 DISCOMs surveyed, none used smart-meter data to understand demand drivers | FACT | CEEW, Jun 2026 (<https://www.ceew.in/sites/default/files/ceew-how-can-india-create-a-demand-flexibility-market-web-ready.pdf>) |
| Rajasthan DF/DSM Regulations 2026 create a flexibility portfolio obligation of 0.25 % → 2 % of peak by 2029-30, with independent verification | REPORTED | Down To Earth, 4 Feb 2026 |
| On a real heatwave day, 84 CEEW smart meters scaled to 150 homes peak at 109 kW on a 160 kVA DT: 7 intervals above an 80 % operating threshold, peak at 00:15 (night cooling load) | MODELLED | `results/platform/demo_summary.json` |

## Who has the problem

| Stakeholder | Pain | What they lack |
|---|---|---|
| Household with rooftop solar | Exports at ₹2–3/kWh at noon, imports at ₹6–7 in the evening (illustrative tariff) | Knowing which appliance to move, when, and what it saves |
| Commercial building | Demand charges and evening tariffs; cannot risk comfort or safety | A schedule that respects occupancy, cold chain and critical loads |
| Industrial plant | Demand charges and ToD on process loads | Production-aware scheduling of movable loads |
| DISCOM | DT overloads, failures, evening purchases, new DF obligations | Transformer-level forecasts and verified, locational flexibility |
| SLDC | Evening ramp | Visibility of distributed flexibility (informational, not dispatchable) |

## What the product must not do

The product must not:

- price shifted kWh as avoided purchase cost;
- claim a forecast is a dispatchable resource;
- switch critical loads;
- invent savings;
- send real device commands without verified authorisation.

These rules appear again as tests in `tests/test_platform.py`.

## Problem we do not solve

SuryaSetu does not add generation or storage, does not fix network faults and does not replace augmentation where a
DT is structurally undersized. Our own modelled numbers show the limit: on DT-01, coordinated shifting cuts the peak by
3.9 kW (3.5 %) with every failure the demonstration injects. That relieves a marginal overload, not a structural one.
