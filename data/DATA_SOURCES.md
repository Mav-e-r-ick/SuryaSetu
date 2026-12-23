# Data sources

Raw data is **not** committed. `bash data/fetch_data.sh` clones the public repositories below into
`data/external/`. Before quoting any number to an investor or a DISCOM, re-download the primary source.

| Data | Primary source | Copy used here | How the prototype uses it | Caveat |
|---|---|---|---|---|
| Household smart-meter data, Mathura (38 homes) and Bareilly (46 homes), 3-min, resampled to 15-min | CEEW, *High frequency smart meter data from two districts in India (Mathura and Bareilly)*, Harvard Dataverse, doi:10.7910/DVN/GOCHJH | github.com/MYTH-09/IEMS_CC `data/processed/meters_15min.parquet` | Every home on DT #4417 is one of these meters, 2020, unscaled. Repeats of a home use its reading from a day 1–7 days earlier | Third-party resample. The licence page was not reachable from the build environment, so check Dataverse terms before redistributing. 2020 includes the COVID lockdown. Missing readings are taken as zero (outage proxy); a meter-day under 0.2 kWh (32% of meter-days) is a dead meter and is replaced by the same meter's nearest earlier live day |
| Hourly weather, Mathura and Bareilly 2020 (temperature, GHI) | NASA POWER | same repo, `data/solar/<City>_<year>.parquet` | Mean of the two cities, interpolated to 15 min: transformer ambient, rooftop PV output, forecaster features | Hourly source |
| Hourly weather, Mumbai, Jan 2024 – Mar 2026 (temperature, GHI/DNI/DHI, humidity, wind) | NASA POWER hourly API (no restrictions; cite the NASA POWER Project) | `tools/fetch_nasa_power.py` → `data/external/nasa_power/` (inland cell 19.0 N 73.125 E and coastal cell 19.0 N 72.5 E) | Equal mix of the two cells the city straddles, interpolated to 15 min: mall HVAC model (WP4), backtest weather (WP5) | Grid cells, not a station; checked against JMA normals for Santacruz (A-MALL-15) |
| IEX day-ahead market (DAM) clearing price, 15-min, Jan 2023 to Sep 2025 (1,005 days) | Indian Energy Exchange market data (iexindia.com) | github.com/divyeshBhartiya/IEXInsiderMCP `IEX_Market_Data.csv` | 2024 prices on the same calendar date for the year replay; 2025 for the demo day; yearly spreads | That repo's README says "Internal POC – Not for public distribution", so use it for analysis only and re-download from IEX for anything published |
| IEX DAM market snapshot, 24 May 2026 | IEX | github.com/rohaniyer27/iex-dam-market-analysis `DATA/DAM_Market Snapshot.xlsx` | Price context in the claims check | One day; no licence file in that repo |
| All-India 15-min generation by source and state supply, Oct 2025–Oct 2026 | Grid-India daily PSP reports | github.com/krish-exe/Indian-Energy-Generation-Observatory | CO₂ intensity of each 15-min block, SLDC stress days | No licence file in that repo: re-source from Grid-India before publishing |

**Joined by calendar date.** 2020 household loads, 2018 factory loads, 2024/2025 IEX prices and the 2025-26
Grid-India mix are matched on month and day only. Weekday, weather, price and carbon are each real, not jointly real.

**What the published console carries.** IEX prices appear only as hourly means; no raw meter bytes (DLMS PDU sample)
are embedded; `results/lake/` and `data/external/` are never zipped or published. The local `dashboard/index.html`
keeps everything for the team.

**Modelled, not measured:**
- EV charging (15% of homes, 25% of them e-rickshaws): 2-wheelers 1.5–2.5 kWh/day at 0.6 kW; e-rickshaws 5–7 kWh/day
  at 1.2 kW; usual arrival 18:00–21:30, departure 07:30; 40%/60% parked at home at midday. Each day varies (arrival
  ±45 min, energy ×0.6–1.4, midday parking 70% as likely) and the planner sees only the usual pattern until the vehicle
  plugs in. From published figures; replace with real charging-session data.
- Rooftop PV (15% of homes): 3 kWp, output from the real irradiance.


**Assumed (tagged in `suryasetu/config.py` and `suryasetu/realdt.py`):** half of short spikes are pumps/geysers;
room pre-cooling store (0.22 kWh of AC per °C, 3 °C below setting, ~20%/h loss); the 1 °C comfort band;
enrolment thresholds; outage rules; device and install prices.

Market and cost figures cited in the console:

- EVreporter / Vahan, FY2025-26: 25.5 lakh EVs, 14.7 lakh e-2W, 4.78 lakh e-rickshaws.
- TERI, via the Zerodha Daily Brief (9 Jul 2026): uncontrolled EV charging adds 5–22% transformer overload. The same piece gives DISCOM losses of ₹6.9 lakh crore.
- The Tribune, Ludhiana (12 Jul 2025): PSPCL statements on night-time EV charging.
- Wipro 16A smart plug at ₹899 (Smartprix). 250 kVA oil-cooled DT listed at ₹2.53–3.60 lakh (IndiaMART).
