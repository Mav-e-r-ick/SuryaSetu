# AMI / HES / MDMS integration (V2)

![AMI](diagrams/v2_ami_hes_mdms.png)

## Position
SuryaSetu does **not** assume direct access to smart meters or to the Head-End System. India's AMI chain is meter →
DCU (RF/PLC) or cellular → HES → MDM, with HES–MDM exchange on CIM / IEC 61968 (CEA AMI functional requirements,
Aug 2016). CEA's Jan 2025 interoperability guidelines for smart meter, HES and MDM keep the MDM at AMISP or utility
level. AMISP contracts can vest data IP in the AMISP (APDCL contract). Access therefore needs a written data agreement
with the DISCOM and, where relevant, the AMISP.

## Modes
| Mode | Meaning | State |
|---|---|---|
| A | Real authorised MDMS export | **not configured**; no endpoint, no credentials |
| B | Demonstration file with the real contract | active; rows stored as SYNTHETIC |

## Contract (read direction)
Interface: authorised MDMS export by REST (paged JSON), SFTP/HTTPS batch, or event push. Content follows IEC 61968-9
meter-reading semantics. Fields: `consumer_id, meter_id, interval_start, interval_min, import_kwh, export_kwh,
voltage_v, current_a, demand_kw, power_factor, vee_status, event_code`. Optional fields that are absent stay absent.

## Processing (`suryasetu/platform/ami.py::ingest`)
1. Parse; reject missing required columns.
2. Map `meter_id` → site through the `meters` table. Unmapped meters are listed as mapping errors, **never guessed**.
3. Reject non-15-minute intervals.
4. Net kWh per interval (import − export) × 4 → kW; VEE `MISSING` rows become gaps.
5. Run `quality.check` (gaps, duplicates, order, range). VEE `ESTIMATED`/`EDITED` rows become quality ESTIMATED.
6. Store with `data_class` (SYNTHETIC in mode B) and a `processing` list recording each step.
7. Upsert connector `con_mdms` with health JSON; audit the batch (content hash).

Demonstration file result: 288 intervals stored for `sit_meena`; completeness 99.3 %; flags GOOD 285, ESTIMATED 3;
one duplicate and one out-of-order row detected; one unmapped meter reported; missing 0.69 %.

## Health shown to the admin
last successful reading · latency (shown as ~57,000 h because the demo file is dated 2020) · missing % · mapping
errors · authentication method · error log · last batch.

## Authentication
Admin bearer token, or `X-API-Key` with scope `mdms:ingest`. Keys are shown once, stored as SHA-256, revocable; every
denial is audited.

## Missing data rule
Gaps of up to four intervals (one hour) may be interpolated by the quality step and are then flagged ESTIMATED;
longer gaps stay MISSING, and forecasts fall back to the last valid history with low confidence. No synthetic
reading is ever substituted for missing real data.
