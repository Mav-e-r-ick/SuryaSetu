# Demonstration guide (V2)

## Start
```bash
cd SuryaSetu
pip install -r requirements.txt          # FastAPI, uvicorn, pandas, highspy …
python -m suryasetu.platform.app          # http://127.0.0.1:8096
```
The first start builds `var/platform.db` from the seed (about 20 s). Public data must be fetched as in the main
README for the data-dependent views; without it those views say so.

## Ten-minute script
1. **Open `/demo-studio`.** Point at the banner: nothing is live; every class is labelled.
2. **Residential → Run the day.** Step through with *Next*: forecast band, four recommendations, decisions, the 11:00
   execution with eight gates, 20:00 measurement (planned ₹32.72, measured ₹33.97, 11.32 kWh evening cut).
3. **Break it.** Weather *cloudy*, surprise *both*, comms *degraded*, override *yes*, approval *half* → Run → *Run
   complete*: measured −₹1.25, one command failed. "We report a bad day as a bad day."
4. **Manual mode** → zero executed, zero measured saving.
5. **Industrial, comms outage** → every command blocked at compatibility.
6. **DISCOM** → DT-01 105.3 kW peak, 2 intervals above 80 %, funnel 161 / 137 / 25.9 / 14.3 kWh, F-2 head 288.8 kW
   against 265.2 kW, NPV −₹3.25 lakh. "Coordination does not fix this feeder on this day."
7. **Open the full application** → sign in as *meena* → *Tomorrow & recommendations* → *Generate* → Tomorrow chart →
   *Modify time* on the pump to 12 (accepted) and 20 (refused).
8. **Switch persona → discom.operator → Network & feeders** → select DTs → *Compare* → what-if 400 kVA → *DISCOM
   report* → *Generate auditable report*.
9. **platform.admin → AMI / MDMS** → load demonstration file → ingest → mapping error and VEE counts → *API
   credentials* create and revoke.
10. **Pricing calculator** → press *Calculate* empty (refused) → enter your own assumptions.

## Questions to expect, and honest answers
- *Is this live?* No. Mode B, simulated devices, 2020 data.
- *How many real households?* 84 real CEEW meters; 150 DT-01 homes are modelled from them.
- *Does it save the DISCOM money?* Not in the base case on DT-01; it needs a deferral the DISCOM confirms.
- *Can you control my AC?* Only through a compatible controller, with your permission, never for critical loads; in
  this build only in simulation.

## Automated walkthrough
`node tools/v2_uiflow.js` (Playwright, app running) clicks every step above and writes screenshots.
