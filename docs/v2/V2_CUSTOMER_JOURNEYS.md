# Customer journeys (V2)

Every journey below can be clicked through in the running demonstrator; the V2 Playwright flow
(`tools/v2_uiflow.js`) exercises them and is the evidence.

## Residential (Meena)
1. Sign in as the demo persona → Overview (bill, solar, data quality).
2. Equipment: add or mark devices unavailable; critical devices are fixed.
3. Data import: CSV or (admin) MDMS export; quality report.
4. **Tomorrow & recommendations** → *Generate tomorrow's plan*: Tomorrow chart; strategy table A–E; four cards.
5. On the water-pump card: *Modify time* → 12:00 → re-billed (₹3.49 for that device) → 20:00 is refused ("leaves
   the device's allowed window 10:00-16:00").
6. *Approve once* → *Run (simulated)* → eight gates shown; or *Approve + standing permission* with an overnight
   window for the EV (22 → 6).
7. Automation & control: history, one-tap override, emergency stop, withdraw consent (revokes every permission).
8. Investments: +2 kWp NPV ≈ +₹32,500; 5 kWh battery NPV ≈ −₹97,000 (V1 results, unchanged).

## Commercial (Orchid Arcade)
Plan → HVAC pre-cooling, battery and EV recommendations (5); battery included because its contribution to the full
plan passes ₹0.50 even when its solo saving does not → approve → measured equals planned on the studio day.

## Industrial (Ganga Foods)
Plan respects contract demand as a hard constraint; cold-chain set-points stay within product limits; lifts,
fire and process-safety loads are critical and never automated. Comms outage in the studio → every command blocked
at the compatibility gate, nothing executed.

## DISCOM operator
Network & feeders → select DTs → compare (% of rating) → feeder F-2 head chart (limit, verdict) → what-if capacity →
Flexibility events (DT-01 or F2-DT-0x) → DISCOM report → *Generate auditable report* → download Markdown with hash.

## SLDC analyst
Flexibility report and event history; informational only, no dispatch.

## Platform admin
AMI / MDMS → load demonstration file → validate and ingest → mapping error and VEE counts → connector health; API
credentials → create (shown once) → revoke; models (file hashes); data quality and consents; customer support lookup.

![consumer to DISCOM](diagrams/v2_consumer_to_discom.png)
