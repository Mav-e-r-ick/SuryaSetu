# Customer journeys

Diagram: `diagrams/journeys.svg` (residential day). Each step below names the screen and the API call it uses, so
every journey can be replayed in the demonstrator.

## 1. Residential: Meena

| # | Step | Screen | API |
|---|---|---|---|
| 1 | Picks the persona (demo) or signs in | Login | `POST /api/auth/demo-login` |
| 2 | Registers a home: connection, tariff, smart meter, 3 kWp solar | Overview → Register a site | `POST /api/sites` |
| 3 | Adds equipment; leaves unknown values empty (ESTIMATED) | Equipment | `POST /api/sites/{sid}/assets` |
| 4 | Uploads 14 days of 15-minute meter data; sees the quality report | Data import | `POST /api/sites/{sid}/import` |
| 5 | Sees today's balance and tomorrow's P10/P50/P90 forecast | Overview | `GET /api/sites/{sid}/dashboard` |
| 6 | Generates tomorrow's plan; compares A–E | Plan | `POST /api/sites/{sid}/plan` |
| 7 | Approves the pump with a standing permission (10–16 h, 60 min, "the tank requires filling"); rejects another | Plan | `POST /api/recommendations/{rid}/decision` |
| 8 | Runs a recommendation; sees the eight steps (SIMULATED) | Plan | `POST /api/recommendations/{rid}/execute` |
| 9 | Overrides the AC with one tap; tries the emergency stop | Automation | `POST /api/commands/{cid}/override`, `POST /api/sites/{sid}/emergency-stop` |
| 10 | Runs scenarios: cloudy day, outage, rejection | Scenarios | `POST /api/sites/{sid}/scenarios` |
| 11 | Appraises +2 kWp solar vs a 5 kWh battery | Investments | `POST /api/sites/{sid}/economics` |
| 12 | Withdraws automation consent: all permissions are revoked | Consent | `POST /api/consents` |

## 2. Commercial: Orchid Realty (shopping complex and clinic)

1. Switch between the two sites with the site selector.
2. On the clinic's Equipment page, the critical clinical loads, lifts and generator are marked "never controlled".
3. The plan pre-cools HVAC zones and cold rooms on solar and reduces demand-charge peaks. On the clinic, comfort
   outside the band stays near zero (0.4 K·h for E) because the clinical loads are fixed.
4. The operating-day card shows cost per operating day and the demand-charge share.

## 3. Industrial: Ganga Foods

1. The production card shows tonnes per day, kWh per tonne and cost per tonne (production volume ASSUMED).
2. The plan moves the batch process to 11:30–13:30 and the cooling-tower pump into solar hours. It charges the battery
   from solar and discharges it from 17:45 to 22:00. Peak import falls from 369 kW (A) to 169 kW (E). The cold room stays inside its food-safety band. Contract demand is
   never exceeded.

## 4. DISCOM operator

1. The network overview shows the hierarchy, DT-01, households and participation.
2. The transformer page shows unmanaged, planned and actual loading against the threshold and rating, the forecast
   band, solar forecast vs actual, triggers, and what failed and how the system responded.
3. The strategy comparison sets peak, threshold intervals and procurement against service shortfalls.
4. Flexibility events: request 19:00–23:00 for 5 kW. The response is accepted (simulated) or partial, with an OpenADR
   2.0b message.
5. The report keeps estimates and verified results apart and shows the five-year programme case (low, base, high).

## 5. SLDC analyst

Reads the aggregated block-by-block report: theoretical, controllable, approved and delivered flexibility, the
confidence level, an INFORMATIONAL banner and an OpenADR report preview. It cannot reach site data or dispatch.

## 6. Administrator

Toggles a connector offline. Commands through it are then blocked at the compatibility step. The administrator can
inject `no_ack`, `no_response` or `late_ack` device faults, read the audit log and review the 24 triggers.
