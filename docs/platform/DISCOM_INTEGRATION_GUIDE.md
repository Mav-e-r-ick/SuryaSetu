# DISCOM integration guide

**Status:** no DISCOM is connected. "Demo DISCOM" is fictional. The DISCOM views run on the demonstration's modelled
DT-01 (150 households built from 84 real CEEW meters).

## What the DISCOM role sees

| View | API | Content |
|---|---|---|
| Network overview | `GET /api/discom/overview` | Hierarchy (circle → division → subdivision → feeder → DT), DT rating, threshold, households, participating households, unmanaged and managed peaks |
| Transformer | `GET /api/discom/transformers/{id}` | Loading series (unmanaged, planned, actual, intraday variant), forecast P10/P50/P90, PV forecast vs actual, IEC 60076-7 hot-spot and loss of life, rebound, trigger firings, failure script, flexibility funnel, strategy series, participation sensitivity |
| Events | `GET/POST /api/discom/events` | Request a reduction window; response accepted / partial (simulated), with an OpenADR 2.0b event preview |
| Participation | `GET /api/discom/participation` | HMAC pseudonyms; per-household evening reduction, verifiability and reward. **Aggregate only in public-safe mode.** |
| Report | `GET /api/discom/report` | Estimates vs verified results, procurement change, consumer bills, rewards, emissions, M&V, programme economics (low / base / high) |

The DISCOM role **cannot** open customer sites (403) or command devices. Organisation scope limits it to its own
network (`security.discom_scope`).

## Event handling

`POST /api/discom/events {transformer_id, start_block, end_block, target_kw}` compares the request with the
**approved** flexibility in the day-ahead plan, i.e. the planned-minus-unmanaged reduction in the window. Theoretical
or controllable potential is not used.

- Accepted (simulated) when the mean available reduction ≥ the target.
- Partial (simulated) when it is lower.

The OpenADR message is a real 2.0b encoding from `openadr.distribute_event`, produced for inspection and not sent
anywhere. Dispatch for real would need programme qualification, contracts, telemetry and authorisation.

## How value is counted (no double counting)

| Line | Basis |
|---|---|
| Energy (procurement) value | Change in DT import × marginal purchase price (IEX DAM 2025 hourly mean). Shifted kWh are **not** priced at a spread. |
| Incentives | ₹ per **verified** kWh (M&V); unverifiable homes (meter gaps) get nothing |
| Retail revenue change | Change in customers' bills (a cost to the DISCOM when bills fall) |
| Operating cost | Platform fee, O&M, M&V |
| Capex | Hardware per enrolled home + integration per DT |
| Capacity deferral | **NOT_COMPUTED** unless the DISCOM supplies an augmentation need, cost and date. It is never inferred from a peak reduction. |

## DT-01 demonstration results (MODELLED / SIMULATED)

- Peak: 109.1 kW unmanaged → 105.3 kW as executed, with failures (−3.9 kW, −3.5 %). Intervals above the 80 %
  threshold: 7 → 2. No new peak.
- Hot-spot 91.6 → 88.5 °C; loss of life 3.04 → 2.65 h on the day (IEC 60076-7).
- Evening flexibility: theoretical 161 kWh, controllable 137, approved plan 25.9, delivered 14.3.
- Procurement change −₹47/day. Customer bills −₹12/day in total across 68 participating homes.
- Programme NPV over 5 years: −₹1.73 lakh (low), −₹3.25 lakh (base), −₹5.93 lakh (high). In the base case, energy value
  is ₹5,611 a year against operating cost of ₹30,600 a year.

**The honest reading.** On one 160 kVA DT, under these illustrative tariffs and costs, the programme does not pay for
itself on energy value alone. It needs one or more of:

- a capacity-deferral case backed by a real augmentation plan;
- a regulatory flexibility obligation (Rajasthan, Maharashtra) that values verified MW;
- lower per-home costs, for example devices that are already connected.

## Integration path (future, not built)

1. MDM / head-end read API for consumer interval data and DT meters, under a data-sharing agreement and consumer
   consent.
2. GIS or consumer indexing for the consumer → DT → feeder mapping.
3. An OpenADR 2.0b VTN at the DISCOM, or an ADMS/DERMS integration. The existing `suryasetu/api.py` is shaped for
   that.
4. Agreement on M&V and settlement rules: baseline method and verification (the regulator may require independent
   verification).
