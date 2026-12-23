# DISCOM integration (V2)

Builds on `docs/platform/DISCOM_INTEGRATION_GUIDE.md` and `SLDC_INTEGRATION_GUIDE.md`. No DISCOM, AMISP or SLDC
system is connected. No agreement exists.

## Inputs SuryaSetu would need from a DISCOM
| Input | Source system | Format | Used for |
|---|---|---|---|
| consumer interval data (consented) | MDMS (via AMISP) | IEC 61968-9 content; CSV/JSON export | forecasts, M&V |
| DT meter data | DT smart meters / MDMS | same | DT risk, verification |
| network model: feeder → DT → consumer mapping | GIS / CIS | CSV or CIM | aggregation |
| DT ratings, power factor, thresholds | asset register | CSV | thermal and loading |
| tariffs and ToD orders | commercial | order PDF → config | billing |
| augmentation plans | planning | list with cost and year | capacity deferral (else NOT_COMPUTED) |

## Outputs to the DISCOM
- DT risk ranking and screening score (convention, stated as such).
- Feeder head view with the coincident series and verdict.
- Event planner (target kW, window) and simulated OpenADR-shaped event.
- Auditable report (Markdown, SHA-256, audit entry).
- Pseudonymous DT/feeder aggregates; never household identities.

## SLDC
Informational: flexibility available and delivered, by geography (F-1 and F-2 now listed). SuryaSetu does not
dispatch for the SLDC and does not assume the SLDC pays.

## Integration steps for a pilot
1. Data-sharing agreement (purposes, retention, AMISP consent if data IP vests with the AMISP).
2. Mode A connector against a test MDMS export; mapping table from the DISCOM's CIS.
3. Shadow month: SuryaSetu forecasts and DT screening compared with DT meter readings.
4. Event pilot on 3–5 DTs with consented customers; M&V report reviewed by the DISCOM.
