# Feeder configuration (Stage 4A)

Feeders are JSON files in `feeders/`, written by `tools/feeder_catalogue.py` and loaded with `FeederConfig.load(name)`. Loading **rejects** unknown fields at every level, and then validates the topology and values (section 3).

All parameters are **illustrative**. They are not a utility feeder, and no external feeder or customer dataset is used.

## 1. Schema

```jsonc
{
 "name": "three_dt_reference",                 // id-safe name
 "description": "...",
 "data_label": "SYNTHETIC FEEDER: ...",        // printed on every result
 "meter_policy": "disjoint",                   // "disjoint" | "shared" (see FEEDER_DATA_MODEL.md)
 "meter_seed": 4400,                           // seed for the meter partition
 "source_note": "Illustrative parameters ...",
 "feeder":  {"id": "FDR-01", "voltage_kv": 11.0, "head_capacity_kva": 510.0, "head_power_factor": 0.8,
             "description": "..."},
 "branches": [ {"id": "BR-01", "parent": "FDR-01"}, {"id": "BR-02", "parent": "FDR-01"},
               {"id": "BR-03", "parent": "BR-02"} ],                      // nesting allowed
 "transformers": [
   {"id": "DT-01", "branch": "BR-01", "rating_kva": 250.0, "power_factor": 0.8, "capacity_limit_pu": 1.0,
    "phase_allocation": {"method": "round_robin"},          // | {"method":"fractions","fractions":{"A":..,"B":..,"C":..}}
                                                            // | {"method":"single","phase":"A"}
    "scenario": {                                           // any Stage 3 Scenario field except rating/pf/name/description
       "homes_per_kva": 0.8,            // or "n_homes"
       "ev_share": 0.15, "pv_share": 0.15, "enrolment": 1.0,
       "seeds": {"assignment": 4417, "ev_fleet": 11, "enrolment": 2026, "diversity": 4418}
       // also: assignment, shift_max_days, scale_bound, jitter_blocks, ev_* (power, energy, arrival, departure),
       // pv_kwp, pv_derate, flex_ac, flex_pump, burst_share, temp_offset_c, price_year (see suryasetu/scenario.py)
    }}
 ]
}
```

**Inputs and where they live:**

| Input | Field |
|---|---|
| Transformer rating | `transformers[].rating_kva` |
| Transformer power factor | `transformers[].power_factor` |
| Transformer capacity limit | `transformers[].capacity_limit_pu` |
| Topology | `branches[].parent`, `transformers[].branch` |
| Feeder-head capacity | `feeder.head_capacity_kva` |
| Feeder-head power factor | `feeder.head_power_factor` |
| Phase allocation | `transformers[].phase_allocation` |
| Household density | `scenario.homes_per_kva` or `scenario.n_homes` |
| Load profiles | real meters via `scenario.assignment`, plus the diversity options |
| EV | `scenario.ev_*` |
| PV | `scenario.pv_*` |
| Flexible appliances | `scenario.flex_ac`, `scenario.flex_pump`, `scenario.burst_share` |
| Enrolment | `scenario.enrolment` |
| Determinism | all seeds (`scenario.seeds`, `meter_seed`) |

The transformer owns its rating, power factor and name. A `scenario` override that tries to set them is rejected, so each value has one source of truth. Nothing in a configuration sets a loading: loading is calculated.

## 2. The three-transformer example (`feeders/three_dt_reference.json`)

| Element | Value | Notes |
|---|---|---|
| Feeder | FDR-01, 11 kV, head capacity 510 kVA, pf 0.8 | head capacity = sum of DT ratings (no diversity credit) |
| Branches | BR-01, BR-02 from the feeder; BR-03 a lateral off BR-02 | |
| DT-01 | 250 kVA on BR-01, round-robin phases | 0.8 homes/kVA → 200 households |
| DT-02 | 160 kVA on BR-02, phase fractions 40/35/25% | 128 households; uneven phases on purpose |
| DT-03 | 100 kVA on BR-03, round-robin | 80 households |
| All transformers | EV 15%, PV 15% × 3 kWp, all eligible homes enrolled, pf 0.8, limit 1.0 pu | |
| Meters | `disjoint`, seed 4400 | 41 / 26 / 17 meters |

The approved default ratings (250 / 160 / 100 kVA) are inputs, not constants: change `rating_kva` to change them.

## 3. Validation rules (`FeederConfig.validate`)

| Check | Rejected when |
|---|---|
| Identifiers | Not ID-safe, or duplicated across feeder, branches and transformers |
| Missing nodes | A branch parent or transformer branch that does not exist |
| Cycles | A branch that is its own parent, or a loop of parents |
| Disconnected nodes | A branch whose parent chain does not reach the feeder |
| Dangling nodes | A branch with no transformer below it |
| Empty feeder | No branches, or no transformers |
| Numeric ranges | rating_kva in (0, 5000]; power_factor and head_power_factor in (0, 1]; capacity_limit_pu in (0, 2]; head_capacity_kva in (0, 100000]; voltage_kv in (0, 66] |
| Phase allocation | Unknown method; fractions outside A/B/C, negative, or not summing to 1; single phase not in A/B/C |
| Scenario overrides | Unknown fields; values out of range (Stage 3 `Scenario.validate`); attempts to set rating, pf, name or description |
| Meter policy | Not `disjoint`/`shared`; more transformers than real meters under `disjoint` |

`Network.check()` then checks the built network:
- every household is on exactly one transformer and phase;
- the phase lists partition each transformer's households;
- every device matches its household's transformer and phase, and there are no orphan devices;
- a device is available only if it is controllable and its household is enrolled;
- no identifier is duplicated;
- under `disjoint`, no meter is shared between transformers.

## 4. Use-case catalogue (`feeders/`)

Each case starts from the reference and changes only the factor named.

| File | Changes |
|---|---|
| `three_dt_reference` | – |
| `uc_heavy_light` | homes/kVA 1.0 / 0.5 / 0.5 (one heavy, two light) |
| `uc_ev_mix` | EV 30% / 15% / 5% |
| `uc_pv_mix` | PV 40% / 15% / 5% |
| `uc_density_mix` | homes/kVA 1.3 / 1.0 / 0.6 |
| `uc_participation_mix` | enrolment 100% / 50% / 25% |
| `uc_head_constraint` | head capacity 0.75 × Σ ratings = 382.5 kVA (rule fixed before any run) |
| `uc_shared_meters` | meter_policy `shared` (coincidence sensitivity) |
| `single_dt_benchmark` | one branch, one transformer = the accepted Stage 3 `original_dt4417` (regression) |

**Regenerate:**
```
python tools/feeder_catalogue.py
python tools/feeder_run.py
```
`feeder_run` takes about 3 min for all nine cases on 2 cores, and needs `bash data/fetch_data.sh`.
