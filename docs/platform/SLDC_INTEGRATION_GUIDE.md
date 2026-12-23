# SLDC integration guide

**Status:** informational only. SuryaSetu does not offer, and must not be presented as, a certified, contracted or
dispatchable resource. "Demo SLDC" is fictional.

## What the SLDC analyst sees

`GET /api/sldc/report` returns:

| Field | Content |
|---|---|
| `status` | "INFORMATIONAL FORECAST - not a certified, contracted or dispatchable resource. Dispatch needs programme qualification, contracts, telemetry and SLDC authorisation." |
| `area`, `window` | DT-01 / Feeder F-1 / Demo sub-division, 18:00–00:00 |
| `time_blocks[]` | Per 15-minute block: theoretical, controllable, approved and delivered kW |
| `expected_mwh`, `delivered_mwh`, `delivery_ratio` | 0.035 MWh approved, 0.021 MWh delivered (SIMULATED), ratio 0.60 |
| `confidence` | Medium: day-ahead plan on the P50 forecast; simulated delivery |
| `openadr_report_preview` | An `oadrUpdateReport` encoded from the delivered series (not sent) |
| `events[]`, `geography[]` | Event history; aggregation by area |

The SLDC role cannot see sites, households or pseudonymous participation, and has no write access at all.

## Why the delivery ratio is 0.60

Everything the demonstration injects reduces delivery against the approved plan:

- one-time rejections (11);
- a failed pump;
- a communication outage for 15 homes (18:00–21:00);
- three AC overrides and one pump override;
- an evening demand surge in 30 homes;
- a 35 % solar dip at midday.

A real programme would report this ratio over many events before any qualification.

## What would be needed for real participation (not done)

- Programme qualification and aggregation rules set by the regulator and SLDC.
- Telemetry at the required resolution and latency.
- Contracts, and baselines agreed with the system operator.
- A certified OpenADR VEN, or the SLDC's own interface.
- Testing in the SLDC's environment.
