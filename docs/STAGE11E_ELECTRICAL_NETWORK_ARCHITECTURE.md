# Stage 11E — electrical network architecture

**Status:** IMPLEMENTED — REVIEW CONDITIONS ADDRESSED — READY FOR PROJECT-OWNER ACCEPTANCE

**REPRESENTATIVE SYNTHETIC DISTRIBUTION NETWORK — NOT AN ACTUAL TPDDL NETWORK OR FIELD-VALIDATED UTILITY MODEL**

Hierarchy: external grid → primary substation transformer (SS-1, 33/11 kV) → 11 kV busbar → primary feeders → branch / switching structure → transformers → customer and facility buses → loads and DER.

```mermaid
graph TD
  GRID-33 --> SS-1 --> SS-1-BUS
  SS-1-BUS --> PF-1 & PF-2 & PF-3
  PF-1 --> FDR-01 --> BR-01 & BR-02
  BR-02 --> BR-03
  BR-01 --> DT-01
  BR-02 --> DT-02
  BR-03 --> DT-03
  PF-1 --> DT-C1 --> COM-1-LV
  PF-1 --> DT-W1 --> WTR-1-LV
  PF-1 --> BESS-1-TX --> BESS-1-LV
  PF-2 --> DT-H1 --> HOS-1-LV --> HOS-1-ESS & HOS-1-NES
  PF-2 --> DT-T1 --> DEP-1-LV
  PF-3 --> IND-1-HT --> IND-1-SS --> IND-1-TX1 --> IND-1-LV
  PF-1 -. TIE-12 normally open .-> PF-2
```

## Supply path of every significant facility

| Facility | Path (grid → facility bus) | Transformer(s) | Buses | DER / standby |
|---|---|---|---|---|
| BESS-1 | GRID-33 → SS-1 → SS-1-BUS → PF-1 → BESS-1-TX → BESS-1-LV → BESS-1 | BESS-1-TX | BESS-1-LV | BESS-1 |
| COM-1 | GRID-33 → SS-1 → SS-1-BUS → PF-1 → DT-C1 → COM-1-LV → COM-1-L-BASE | DT-C1 | COM-1-LV | COM-1-PV |
| DEP-1 | GRID-33 → SS-1 → SS-1-BUS → PF-2 → DT-T1 → DEP-1-LV → DEP-1-L-CHG | DT-T1 | DEP-1-LV | — |
| HOS-1 | GRID-33 → SS-1 → SS-1-BUS → PF-2 → DT-H1 → HOS-1-LV → HOS-1-ESS → HOS-1-L-CRIT | DT-H1 | HOS-1-LV, HOS-1-ESS, HOS-1-NES | DG-H1, BESS-H1 |
| IND-1 | GRID-33 → SS-1 → SS-1-BUS → PF-3 → IND-1-HT → IND-1-SS → IND-1-TX1 → IND-1-LV → IND-1-L-CRIT | IND-1-TX1 | IND-1-LV | — |
| WTR-1 | GRID-33 → SS-1 → SS-1-BUS → PF-1 → DT-W1 → WTR-1-LV → WTR-1-L-PUMP | DT-W1 | WTR-1-LV | WTR-1-PV |

## Transformer count basis per facility

- **COM-1**: existing configured facility transformer; LV bus SYNTHETIC (A11E-05). Unresolved: internal LV distribution, cable ratings and protection not modelled.
- **DEP-1**: existing configured facility transformer; LV bus SYNTHETIC (A11E-05). Unresolved: internal LV distribution, cable ratings and protection not modelled.
- **HOS-1**: existing DT-H1; essential / non-essential buses are SYNTHETIC (A11E-06); generator and hypothetical battery on the essential bus, kept separate from grid supply. Unresolved: internal LV distribution, cable ratings and protection not modelled.
- **IND-1**: one SYNTHETIC consumer transformer behind the existing HT connection (A11E-03/04): one aggregated process bus, no separately supplied process groups in the model. Unresolved: internal LV distribution, cable ratings and protection not modelled; number and rating of IND-1 consumer transformers unknown (A11E-04 range 1,000-1,600 kVA).
- **WTR-1**: existing configured facility transformer; LV bus SYNTHETIC (A11E-05). Unresolved: internal LV distribution, cable ratings and protection not modelled.

## Switching

- **SEC-PF2** (sectionaliser): PF-2 → section DT-H1, DT-T1; normally closed
- **TIE-12** (tie): PF-1 → section DT-H1, DT-T1; normally open; 400 kVA, pf 0.9, 45 min manual switching; conditions: faulted section isolated (PF-2 breaker and SEC-PF2 open) before closing; receiving section de-energised (no parallel operation of PF-1 and PF-2); transferred load within tie rating, PF-1 limit and SS-1 limit in every block of the transfer, using expected (planned) loads; whole transformer nodes are transferred (no partial DT pick-up); hospital first, then other nodes by priority

## Electrical modelling scope

- Active-power accounting only, both flow directions. Rated active-power equivalent = kVA × assumed pf; loading proxy = kW / that. **Not** an apparent-power, AC power-flow, voltage, reactive-power, loss, impedance, phase-balance or protection study.
- Generator DG-H1 and the hypothetical BESS-H1 are standby sources on the hospital essential bus; they are not grid supply and not transformers.
- Unrated nodes (busbar, branches, buses, IND-1-SS) are NOT_ASSESSABLE, never reported as passing.
- Evidence label `EXISTING_CONFIGURED` means configured in this synthetic project repository, not field-measured; facility load parameters are ASSUMED even where an asset's topology is configured. No element is a real TPDDL transformer, feeder, bus or substation.
