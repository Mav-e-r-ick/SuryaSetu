# Data ingestion guide

## Supported inputs in this build

| Input | How | Status |
|---|---|---|
| 15-minute meter data | CSV upload on the Data import page or `POST /api/sites/{sid}/import` with `{csv, unit, cumulative}` | Working |
| DLMS/COSEM block load profile | `integrations.DLMSMeterAdapter` reads the simulated meter in `dlms.py` (OBIS 1.0.99.1.0.255) | MOCK |
| Weather | NASA POWER hourly archive (Mathura), interpolated to 15 min | Real file |
| Market prices | IEX DAM 2025: 15-minute values kept internal, hourly means published | Real file (internal) |
| Inverter / BMS / Modbus | `InverterMock`, `ModbusMock` | MOCK |
| Manual entry | Equipment fields; site form | Working |

## CSV format

```
ts,value
2020-06-05 00:00,0.42
2020-06-05 00:15,0.40
```

- `ts`: any pandas-parseable timestamp. Naive timestamps are taken as Asia/Kolkata.
- `value`: number in the unit you choose (kW, W, kWh or Wh). Choose "cumulative register" for meter registers; resets
  are detected.
- Up to 5 MB of CSV text per upload. An accepted upload **replaces** the site's stored consumption series.

## Quality checks (in order)

| # | Check | Action |
|---|---|---|
| 1 | Unparseable timestamp / value | Timestamp: row dropped, counted. Value: treated as missing |
| 2 | Out-of-order rows | Sorted, counted |
| 3 | Clock drift (off the 15-minute grid) | Snapped to the nearest block, counted |
| 4 | Duplicate timestamps | First kept, counted |
| 5 | Unit conversion | W→kW, kWh per interval → kW, Wh → kW |
| 6 | Register resets (cumulative) | Negative step treated as a reset; the interval is set to missing |
| 7 | Impossible values (negative consumption, above twice the sanctioned load) | REJECTED |
| 8 | Negative generation (PV quantities) | Reported separately |
| 9 | Isolated spikes (robust z of first differences > 8, up then down) | SUSPECT, kept |
| 10 | Stuck values (same non-zero value ≥ 8 intervals) | SUSPECT, kept |
| 11 | Missing intervals | Linear fill if the gap is ≤ 4 intervals (ESTIMATED), otherwise MISSING |

The file is **usable** if at least 90 % of intervals are GOOD, ESTIMATED or SUSPECT. Otherwise the upload is reported
as rejected and nothing is stored.

## Verified example (UI test run, 17 Dec 2026)

The built-in "sample with faults" generates 14 days with negative values, a spike, a 12-interval gap and a duplicate.
Result: 1,337 readings stored; flags GOOD 1,325, REJECTED 8, MISSING 7, ESTIMATED 4; completeness 98.6 %; usable.

## From a real DISCOM (future, not built)

A DISCOM integration would read interval data from the MDM or head-end, not from meters directly. Two conditions must
be met first:

- an agreement on data custody (see the APDCL AMISP clause in `COMPETITOR_ANALYSIS.md`);
- recorded consent for each consumer.

The adapter contract is in `integrations.CONTRACTS["dlms_meter"]`.
