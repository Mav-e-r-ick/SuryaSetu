# Stage 4A — Feeder digital-twin architecture

**Status:** complete, awaiting review. Stage 4B (feeder-wide coordination), OpenDSS, frontend and hardware are **not started**.

**Scope.** A structurally validated, reproducible multi-transformer feeder representation built on the accepted single-transformer engine. Only unmanaged load is accounted; no optimisation is run.

**Labels.** SIMULATED. SYNTHETIC topology and ratings (illustrative). REAL CEEW 2020 household meters, repeated. MODELLED EVs, PV, devices and enrolment. **Active-power accounting, not a power-flow solution.**

Companion documents:
- [FEEDER_DATA_MODEL.md](FEEDER_DATA_MODEL.md): entities, identities, accounting identities;
- [FEEDER_CONFIGURATION.md](FEEDER_CONFIGURATION.md): schema, validation rules, example, catalogue;
- [STAGE4A_VALIDATION_REPORT.md](STAGE4A_VALIDATION_REPORT.md): tests, accounting checks, results.

## 1. Network architecture (reference feeder)

Mermaid source: `docs/diagrams/feeder_network.mmd`; rendered: `docs/diagrams/feeder_network.svg`.

```mermaid
flowchart TD
    FDR["FDR-01 · feeder head (common supply point)<br/>11 kV · head capacity 510 kVA · pf 0.8"]
    BR1["BR-01 · main section 1"]
    BR2["BR-02 · main section 2"]
    BR3["BR-03 · lateral off BR-02"]
    DT1["DT-01 · 250 kVA · pf 0.8<br/>200 households (0.8 /kVA)"]
    DT2["DT-02 · 160 kVA · pf 0.8<br/>128 households (0.8 /kVA)"]
    DT3["DT-03 · 100 kVA · pf 0.8<br/>80 households (0.8 /kVA)"]
    FDR --> BR1 --> DT1
    FDR --> BR2 --> DT2
    BR2 --> BR3 --> DT3
    DT1 --> P1A["DT-01/A · 67 hh"] & P1B["DT-01/B · 67 hh"] & P1C["DT-01/C · 66 hh"]
    DT2 --> P2A["DT-02/A · 51 hh"] & P2B["DT-02/B · 45 hh"] & P2C["DT-02/C · 32 hh"]
    DT3 --> P3A["DT-03/A · 27 hh"] & P3B["DT-03/B · 27 hh"] & P3C["DT-03/C · 26 hh"]
    P1A --> H["DT-01-H0001 · household<br/>real CEEW meter (+ shift days) · enrolled?"]
    H --> D1["…/EV · modelled charger"]
    H --> D2["…/AC · controller (real AC load)"]
    H --> D3["…/PUMP · relay (real pump/geyser load)"]
    H --> D4["…/PV · modelled rooftop solar (not controllable)"]
```

Active-power accounting runs bottom-up and is lossless:

> P_head = Σ P_branch(top-level) = Σ P_transformer = Σ P_phase = Σ P_household

with P > 0 for import and P < 0 for export.

## 2. Module architecture

Mermaid source: `docs/diagrams/stage4a_modules.mmd`; rendered: `docs/diagrams/stage4a_modules.svg`.

```mermaid
flowchart LR
    subgraph data["Data (REAL, unchanged)"]
        CEEW["CEEW 2020 meters (84)"]
        NASA["NASA POWER 2020 weather"]
        IEX["IEX 2024 prices"]
    end
    subgraph reused["Reused engine (Stages 0-3)"]
        RD["realdata.py / realdt.py<br/>RealDT, build(meter_subset=…)"]
        SC["scenario.py<br/>Scenario per transformer"]
        SIM["simulate.run_day<br/>(baseline mode)"]
        MV["mv_design.home_net_kw<br/>(per-household meter net)"]
    end
    subgraph new["New in Stage 4A"]
        CFG["feeders/*.json<br/>FeederConfig (validated schema)"]
        NET["feeder.Network<br/>Feeder→Branch→Transformer→Phase→Household→Device"]
        ACC["feeder.Network.day / FeederDay<br/>lossless active-power accounting"]
        RUN["tools/feeder_run.py<br/>366-day runs → results/feeder/*.json"]
    end
    CEEW --> RD
    NASA --> RD
    IEX --> RD
    CFG --> NET
    SC --> NET
    RD --> SC
    NET --> ACC
    SIM --> ACC
    MV --> ACC
    ACC --> RUN
```

**Design choices:**
1. **Extend, don't rewrite.** Each transformer *is* a Stage 3 `Scenario`, built by the unchanged engine. The feeder layer adds topology, identities, phase allocation and aggregation on top of it.
2. **One source of truth per input.** A transformer's rating and power factor live on the transformer. Household, EV, PV and enrolment inputs live in its `scenario` block. Overlapping overrides are rejected.
3. **Accounting reuses the meter definition.** Household net comes from `mv_design.home_net_kw`, the same per-meter definition used by Stage 1 holdout, without modification. A per-day check confirms that the transformer sum equals `simulate.run_day`'s net load within 1e-9 kW.
4. **Validation before use.** `FeederConfig.validate` rejects bad topology and values. `Network.check` verifies the built households and devices. `tools/feeder_run.py` refuses to run a network with any structural problem.
5. **Reproducibility.** All seeds are in the configuration. Results carry the git commit, a clean-tree flag and SHA-256 hashes of every array. Re-running `three_dt_reference` gives identical hashes.

## 3. Module mapping (reused vs new)

| Module | Status in 4A | Role |
|---|---|---|
| `suryasetu/realdata.py` | **reused, unchanged** | loads the CEEW meters, NASA weather and IEX prices |
| `suryasetu/realdt.py` | **reused, one additive option** | `build(..., meter_subset=None)` restricts a transformer to its own meters; the default path is unchanged (picks, PV, EVs and the unmanaged year identical) |
| `suryasetu/scenario.py` | **reused, one additive option** | `Scenario.build(rd, meter_subset=None)` pass-through |
| `suryasetu/twin.py` (`Home`, `Device`, `DayInputs`) | reused, unchanged | per-day household and device objects |
| `suryasetu/simulate.py` (`run_day`, `flatten`) | reused, unchanged | baseline device loads |
| `suryasetu/mv_design.py` (`home_net_kw`) | reused, **unchanged** (hash-guarded) | per-household meter net |
| `suryasetu/optimiser.py`, `strategies.py`, `edge.py` | **unchanged, not used in 4A** | the four strategies are retained for 4B |
| `run_prototype.py` | unchanged | single-transformer pipeline still runs as before |
| `dashboard/` | unchanged | no frontend work |
| `suryasetu/feeder.py` | **new** | schema (`FeederSpec`, `BranchSpec`, `TransformerSpec`, `FeederConfig`), validation, `Network`, `Household`, `DeviceRec`, `FeederDay`, loading and capacity functions |
| `feeders/*.json` | **new** | 9 stored configurations (reference, 7 use cases, single-DT benchmark) |
| `tools/feeder_catalogue.py` | **new** | writes the configurations |
| `tools/feeder_run.py` | **new** | 366-day unmanaged accounting → `results/feeder/*.json` (arrays in git-ignored `results/feeder_cache/`) |
| `tests/test_feeder.py` | **new** | 35 tests |
| `suryasetu/mv_policy.py`, `tests/test_mv_policy.py` | **new** (part A of the approval) | M&V eligibility and labelling |

## 4. Interfaces Stage 4B will build on (not implemented)

- `Network.dt[tx]`, `Network.txcfg[tx]` and `Scenario.enrol_fn` let the existing four strategies run per transformer with identical inputs.
- `FeederDay` provides the per-transformer and head arrays against which local and shared constraints will be checked.
- `TransformerSpec.capacity_limit_pu` and `FeederSpec.head_capacity_kva` are the local and shared limits already in the schema.

## 5. Change list and commits

| Commit | Content |
|---|---|
| `135eafb` | M&V operating policy (part A): `mv_policy.py`, policy and revision-log docs, revised claim row, README, revision notes |
| `1cd4be4` | Feeder model, schema, catalogue, runner, `meter_subset` option (results produced from this commit, clean tree) |
| this commit | tests, results, documents, diagrams; hash given in the review message |

Tags:
- `stage3-scenarios-accepted` at `a744a7c`;
- `stage35-mv-accepted` at `145d787`;
- `stage4a-feeder-for-review` on the final commit.

Complete file list: see the validation report, section 7.
