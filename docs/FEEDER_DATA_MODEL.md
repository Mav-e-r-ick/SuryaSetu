# Feeder data model (Stage 4A)

**Module:** `suryasetu/feeder.py`. **Status:** SIMULATED. The feeder topology and ratings are SYNTHETIC; households come from REAL CEEW 2020 meters (repeated); EVs, PV and devices are MODELLED.

> **Accounting, not power flow.** Every aggregate is lossless active-power accounting. There is no voltage, reactive-power flow, line or transformer loss, or phase-unbalance physics. Loading in kVA is |P| / power factor with a fixed power factor. No result from this model may be presented as a voltage, loss, unbalance or power-flow outcome.

## 1. Hierarchy

```
Feeder (1) ─┬─ Branch (≥1, may nest: a branch's parent is the feeder or another branch)
            │     └─ Transformer (≥1 per branch subtree)
            │           └─ Phase (exactly A, B, C)
            │                 └─ Household (each on exactly one transformer and one phase)
            │                       └─ Device (EV, AC, PUMP, PV; same transformer and phase as its household)
```

| Entity | Class | Identity | Key attributes |
|---|---|---|---|
| Feeder | `FeederSpec` | `id` (e.g. `FDR-01`) | `voltage_kv`, `head_capacity_kva`, `head_power_factor` |
| Branch | `BranchSpec` | `id` (e.g. `BR-03`) | `parent` (feeder or branch id) |
| Transformer | `TransformerSpec` | `id` (e.g. `DT-02`) | `branch`, `rating_kva`, `power_factor`, `capacity_limit_pu`, `phase_allocation`, `scenario` (household, EV, PV and enrolment inputs) |
| Phase | implicit | `<transformer>/<A\|B\|C>` | the households allocated to it |
| Household | `Household` (frozen) | `<transformer>-H<nnnn>` (e.g. `DT-01-H0001`) | `transformer`, `phase`, `meter` (real CEEW meter id), `meter_shift_days` (0 = original, < 0 = repeat of that meter on an earlier day), `pv_kwp`, `enrolled`, `devices` |
| Device | `DeviceRec` (frozen) | `<household>/<KIND>` (e.g. `DT-01-H0001/EV`) | `kind`, `rated_kw`, `controllable` (EV, AC, PUMP), `available` (controllable **and** household enrolled) |

IDs match `^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$`. They are unique across all entity types; a test checks this.

## 2. What each household and device is made of

| Component | Source | Label |
|---|---|---|
| Non-flexible household load | CEEW meter, minus the parts modelled as flexible | REAL (repeated meters) |
| AC load (controller device) | CEEW AC decomposition for homes above the enrolment threshold | REAL-derived |
| Pump / geyser bursts (relay device) | CEEW burst decomposition, `burst_share` of it treated as shiftable | REAL-derived |
| EV charging | `ev_fleet` (e-2W 0.6 kW, e-3W 1.2 kW; arrival 18:00–21:30; departure 07:30) | MODELLED |
| Rooftop PV | `pv_kwp × pv_derate × NASA POWER GHI` | MODELLED (real weather) |
| Enrolment | seeded share of households with a controllable device | MODELLED |

**Meter policy.** There are only 84 real meters.
- **`disjoint`** (default): the meters are partitioned among transformers in proportion to their households, so no real household sits on two transformers. Each transformer then has few meters (17–41 in the reference) and many repeats.
- **`shared`**: every transformer draws from all 84. The same real household on the same day appears on several transformers, which is an upper bound on cross-transformer coincidence.

Neither gives independent households. Both are recorded in every result (`real_meters_used`, `repeated_households`).

## 3. Accounting identities (checked by tests)

For each 15-minute block, with P > 0 for import and P < 0 for export:

```
P_household  = base + PV(≤0) + Σ device loads              (mv_design.home_net_kw, unchanged)
P_phase      = Σ P_household on that phase
P_transformer= Σ_phases P_phase  = base + PV + EV + AC + PUMP   (components close exactly)
P_branch     = Σ P_transformer of every transformer in the branch subtree
P_head       = Σ P_branch of the feeder's top-level branches = Σ every P_household  (lossless)
```

The transformer accounting also equals the existing engine's net load (`simulate.run_day`) to within 1e-9 kW.

## 4. Loading and capacity

| Quantity | Formula | Meaning |
|---|---|---|
| Transformer loading (pu) | \|P_tx\| / pf_tx / rating_kva | export (reverse flow) loads the transformer as much as import |
| Above limit | loading > `capacity_limit_pu` (default 1.0) | accounting flag, not a thermal model |
| Phase loading (pu) | \|P_phase\| / pf_tx / (rating_kva / 3) | **accounting share only**; not an unbalance or voltage result |
| Head kVA | \|P_head\| / head_power_factor | |
| Head utilisation | head kVA / head_capacity_kva | the feeder-level aggregate constraint |
| Coincidence factor | peak(P_head) / Σ peak(P_tx) | diversity between transformers |

## 5. Not in the model (by design, Stage 4A)

- Line impedances, voltages, tap positions, losses, reactive power, phase-to-neutral physics: these need a validated network solver such as OpenDSS, which was not approved.
- Three-phase loads: every household and device is single-phase.
- Any control: the runs are **unmanaged**. Feeder-wide coordination is Stage 4B.
