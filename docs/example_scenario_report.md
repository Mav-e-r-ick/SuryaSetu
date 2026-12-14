# SuryaSetu scenario report — run 13a00032a72ff970

_Simulation and decision-support prototype on a REPRESENTATIVE SYNTHETIC network (not an actual DISCOM). One reference day (load 2020-06-20); market prices 2025 (non-contemporaneous). Figures are model results, not realised savings or trading profit._

## Configuration

```json
{
 "name": "Judge scenario: 70 % homes, 60 % industry",
 "note": "",
 "objective": "cost",
 "price": "P-DAM",
 "segments": {
  "bess": {
   "availability_pct": 100.0
  },
  "commercial": {
   "capacity_share_pct": 50.0
  },
  "ev_depot": {
   "vehicle_participation_pct": 50.0
  },
  "hospital": {
   "capacity_share_pct": 40.0
  },
  "industrial": {
   "capacity_share_pct": 60.0
  },
  "pv": {
   "availability_pct": 100.0
  },
  "residential": {
   "devices": {
    "ac": true,
    "ev": true,
    "pump": true
   },
   "participation_pct": 70.0
  },
  "water": {
   "capacity_share_pct": 60.0
  }
 }
}
```

- Objective: Minimise modelled procurement cost
- Price basis: IEX DAM 2025-06-20 replayed against the 2020-06-20 load (NON-CONTEMPORANEOUS; curve internal)
- Participating: BESS-1, COM-1, DEP-1, DT-01, DT-02, DT-03, HOS-1, IND-1, WTR-1
- Hard-constraint checks passed: 364
- Minimum network violation (LP stage 1): 9.65 kWh

## Energy

- Shifted: 1928 kWh (moved, not saved)
- Evening (18–23) removed: 1091 kWh; daytime (09–17) added: 1386 kWh
- Net daily change: +49.7 kWh (LOAD SHIFTING WITH ADDITIONAL CONSUMPTION)
- Evening peak 1776 → 1613 kW; whole-day peak 1776 → 1924 kW; daytime peak 1621 → 1924 kW

## Market and procurement

- Source: IEX DAM 2025-06-20 replayed against the 2020-06-20 load (NON-CONTEMPORANEOUS; curve internal) (hourly means shown; costs computed at 15-min)
- Daytime avg ₹1.16/kWh, evening avg ₹4.41/kWh, spread ₹3.25/kWh
- Procurement ₹93,455 → ₹87,573; modelled procurement-cost reduction ₹5,883/day
- Average purchase price ₹2.73 → ₹2.55/kWh
- Operating benefit after BESS wear ₹5,175; society (upper bound) ₹86; DISCOM (upper bound) ₹-2,193 per day-equivalent. Facility programme costs NOT COMPUTED.

## Network and reliability

- Overloaded assets: FDR-01 (9.7 kWh)
- Zero-margin assets: FDR-01, IND-1-HT
- Energy not served: 0 BY CONSTRUCTION — normal operation; the planning LP never sheds load: a limit it cannot meet is reported as overload energy (network violation), not as energy not served
- TIE-12 restoration check (planned flows): DT-H1 only (hospital first): unmanaged feasible, plan NOT feasible; DT-H1 + DT-T1: unmanaged NOT feasible, plan NOT feasible

## Carbon

- Estimated emissions increase: +35.3 kg CO₂/day using an average emissions factor. Marginal emissions impact not computed.
- Time-specific estimate: -192.3 kg CO₂/day (average generation-mix intensity; not marginal)

## Limitations

- One reference day: load 20 Jun 2020 with IEX prices of 20 Jun 2025 (non-contemporaneous).
- Perfect-foresight planning: no forecast error, no intraday re-planning.
- Synthetic facilities, network and BESS (representative system; not an actual TPDDL network).
- Participation values are ASSUMED SCENARIO inputs; no consent, willingness or empirical availability.
- No actual device or utility control; every plan is a simulation / recommendation.
- Active-power capacity proxy only: no AC power flow, voltage, reactive power, phase balance or protection.
- No emergency restoration feasibility check (Stage 11E finding F01).
- Facility programme costs NOT_COMPUTED and incentives NOT_MODELLED: society and DISCOM views are upper bounds.
- No representative-year commercial validation: no annual, NPV, IRR, BCR or payback figures.
- 408 homes are modelled from 84 real CEEW meter profiles repeated across households; 480 counts devices.
- No transformer thermal model and no forecast in the full-site network.
