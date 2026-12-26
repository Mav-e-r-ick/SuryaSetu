# Standards and edge (C1-C4, D3)

Local simulators only. No head-end system, MDMS, VTN service, charge point, MQTT broker or device outside this computer was
contacted. Figures are SIMULATED_EXECUTION unless marked. Screens: *SuryaSetu Grid → Standards & edge*.

## C1 · DLMS/COSEM meter simulator → MDMS ingest (`suryasetu/deck/dlms_sim.py`, run `MDMS-35DB7C08CBFC`)

The existing `suryasetu/dlms.py` encodes each real CEEW meter-day (REAL_PUBLIC, 2020-09-15 … 2020-09-21) as an
IEC 62056 load-profile response for OBIS `1.0.99.1.0.255` (IS 15959 block stamps); the adapter decodes it, checks quality
and files it as VALID, ESTIMATED, REJECTED or NO_RESPONSE. 3 % of blocks are dropped in transit at random (SYNTHETIC, A-DK-MD-01).

* Meter-days: REJECTED 333, VALID 215, NO_RESPONSE 3, ESTIMATED 2; 79 of the 84 meters report that week.
* Fleet-wide outages (every meter at zero, A-DK-MD-02): 2020-09-15, 2020-09-16, 2020-09-19. The REJECTED count is mostly
  these days and real dead meters, not the simulator: the CEEW data has them.
* Reconciliation on the blocks received: max difference 0.069 mWh (PDU rounds to whole Wh);
  3.09 kWh lost in transit is reported, not filled in silently.

## C2 · OpenADR 2.0b end to end, locally (`suryasetu/deck/openadr_e2e.py`, run `OADR-EB6B097660EE`)

openleadr 0.5.36 VTN on `http://127.0.0.1:52042/OpenADR2/Simple/2.0b` and three VENs on the same computer: event → optIn → 1-s telemetry reports → M&V attached.
87 messages. The event and report XML are written with the existing `openadr.distribute_event` / `update_report`.

| VEN | Day | Response | Telemetry | Planned kWh | Reported kWh |
|---|---|---|---|---|---|
| VEN-DT4417-HOMES | 2020-09-18 | optIn | 24/24 | 104.1 | 104.1 |
| VEN-DT4417-EV | 2020-09-21 | optIn | 24/24 | 106.2 | 106.2 |
| VEN-SITE-281 | 2026-03-18 | optIn | 16/16 | 343.8 | 39.0 |

M&V attached to the homes VEN (placebo-calibrated regression, A1 method): P10 -102.8, P50 -60.7, P90 -13.8 kWh against
104.1 kWh simulated: **not verified** on a single day. Telemetry reports what the plan sends; it is not a measurement.

Finding (not changed): openleadr 0.5.36 fails on Python 3.14 (`create_message() got multiple values for argument 'cert'`,
a `functools.partial` stored on the class binds like a method). The deck module wraps it at run time; the existing
`tools/openadr_live.py` would hit the same error on 3.14 and is left as it is.

## C3 · DER-group API (`suryasetu/deck/api.py`, `/api/deck/der/*`) and a sample ADMS/DERMS client (`suryasetu/deck/derms_client.py`)

OpenAPI document: `GET /api/deck/der/openapi.json` (a copy in `docs/deck/der_openapi.json`). Routes: list groups, one group with
hourly P10/P50 available kW, request a dispatch, read its status. A dispatch is checked against the group's P10 and answered
ACCEPTED, PARTIAL or REJECTED; nothing is dispatched (SIMULATED_EXECUTION) and the request is written to the audit log.
DISCOM persona only (`aggregate:read`, `event:manage`). Schneider Electric product names indicate integration targets for deployment; no partnership is implied.

## C4 · Edge gateway with the cloud cut (`suryasetu/deck/edge_sim.py`, run `EDGE-18137CA194A1`)

Fault injection on the existing `edge.EdgeGateway`: heartbeats stop at minute 10; the gateway declares itself offline 30 min
later and the homes fall back to their local rules (the existing replay's `offline` mode) on all 87 event days.

| Event days, 2020 | Usual | Cloud | No cloud (local rules) |
|---|---|---|---|
| Evening peak, mean kW | 174.3 | 154.5 | 154.9 |
| Evening peak, max kW | 200.5 | 173.8 | 173.6 |
| Hours above 80 % | 206.25 | 51.25 | 54.25 |
| Loss of life, h | 154.0 | 107.6 | 104.9 |
| IEX purchase cost, ₹ | 1,247,905 | 1,196,985 | 1,189,848 |

Without the cloud 890 kWh of EV charging ends short (the cloud plan delivers it all). On the worst day,
2020-09-22, the no-cloud peak is 174 kW against 161 kW with the cloud. The local rules do almost as
well on average because the fixed solar-hour slots suit these event days; they cannot follow a day that differs.

## D3 · MQTT relay simulator (`suryasetu/deck/relay_sim.py`)

A Python mirror of `firmware/relay_esp32/relay_esp32.ino` on the same topics (`suryasetu/dt4417/relay/<id>/schedule|override|state`,
`suryasetu/dt4417/heartbeat`) through an in-process bus; the existing `EdgeGateway` is its publisher. Modes as the firmware:
OVERRIDE > NOCLOCK > CLOUD > LOCAL. The scenario shows cloud from 00:00, local from 13:30 (30 min after the last heartbeat) and
the one-tap override at 18:00. Flashing a real ESP32 to drive a lamp: [ESP32_FLASHING.md](ESP32_FLASHING.md) (not done).
