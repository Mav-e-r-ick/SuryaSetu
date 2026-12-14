# Stage 11: data provenance and licensing

## Classification used

| Class | Meaning |
|---|---|
| REAL – MEASURED | Meter readings, utility operational data, recorded events |
| REAL – OFFICIAL STATISTICS | Government and regulator publications |
| REAL – INDUSTRY BENCHMARK | Standards, manufacturer or tool documentation, published benchmarks |
| LITERATURE ESTIMATE | Peer-reviewed or grey literature, news (price quotes) |
| MODELLED FROM REAL INPUTS | Computed from real inputs (e.g. diesel CO₂ per litre from IPCC factors × an assumed density) |
| SYNTHETIC / ASSUMED | Everything else: network, capacities, switching, repair times without a source, backup sizing, sector parameters |

Every Stage 11B input is in `data/catalogue/DATA_SOURCE_REGISTER.csv` or `data/catalogue/ASSUMPTIONS_REGISTER.csv`. The reliability configuration (`cities/reference_city_reliability.json`) carries a `*_source` or `label` field on each parameter.

## Storage

- Original external data stays in `data/external/`, which is git-ignored.
- Stage 11B downloaded **no new datasets**. Values were transcribed from web pages and PDFs read online, with URLs in the register.
- Raw scenario outputs are in `results/stage11/reliability/` and audit outputs in `results/stage11/audit/`. They contain feeder- and group-level aggregates and synthetic sector data only. No meter-level series are written.

## Licensing status

| Source | Status | Handling |
|---|---|---|
| CEEW residential meters | **Licence unverified** | Never commit, zip or publish raw or derived meter-level data. Aggregates only in outputs. |
| IEX prices | **Internal POC only** | Not used in Stage 11B outputs. |
| NASA POWER | Open | Used for weather. |
| Regulatory documents (SERC, CEA, MoP) | Public documents | Cited, with values transcribed. |
| IS/ISO 8528-12 | Standard, paywalled | Requirement quoted from a public summary (S11-R22); re-verify before external use. |
| News prices (S11-R28, R29) | Cited | Recorded only; conflicting values noted. |

## Transformations

- Regulatory restoration limits are used directly as scenario durations (labelled).
- Generator fuel-curve coefficients are derived from the HOMER worked example: slope = (15.3 − 8.48)/25 L/h per kW, intercept = (15.3 − 50 × slope)/50 L/h per rated kW.
- Diesel CO₂: 74.1 t/TJ × 43.0 TJ/Gg = 3.186 kg CO₂/kg; × 0.832 kg/L (ASSUMED) = 2.65 kg/L.
