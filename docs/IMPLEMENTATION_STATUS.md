# City PoC: implementation status

- **Branch:** `city-poc`, created from `stage4e` @ `2873cb9` (3 December 2026). `stage4e` and every historical tag are untouched.
- **Baseline before any change:** `pytest tests` gave 196 passed (248 s).
- **Stage 4D:** for review (not accepted).
- **Stage 4E:** deferred (`docs/STAGE4E_DEFERRED_ITEMS.md`).

The labels used below:

| Label | Meaning |
|---|---|
| IMPLEMENTED | The code exists and runs in the workflow |
| SIMULATED | Executed on simulated physics |
| SYNTHETIC / ASSUMED | The data and parameters are not real |
| NOT FIELD VALIDATED | Applies to everything here |

## 1. Workstreams

| Workstream | Status | Evidence |
|---|---|---|
| A. Engine 1 demo crash and output folder | IMPLEMENTED, tested | `write_openapi` restored; `run_prototype.py --out`. `--stage demo --quick --out <scratch>` completed (8.5 min, on 2 shared cores), then `--stage openadr` in the same folder; tracked `results/` unchanged. Tests: `tests/test_demo_path.py`. |
| B. City hierarchy and FDR-01 adapter | IMPLEMENTED, bit-identity PASS | `suryasetu/city.py`, `cities/reference_city.json`, `suryasetu/city_adapter.py`. `results/city/adapter_check.json`: baseline, tariff_diverse, static_guarded and coordinated are identical at full precision to direct engine calls and to the Stage 4B cache on 2020-06-20 (binding day). Tests: `tests/test_city_adapter.py`. |
| B. Parent-level shared constraint | IMPLEMENTED (optional `SharedLimit.limit_kw_t`) | The default path is unchanged (bit-identity tests). Refused with the experimental fallbacks and planner guards. |
| C. Six sector models plus PV/BESS | IMPLEMENTED, simplified (SYNTHETIC / ASSUMED) | `suryasetu/sectors.py`. Residential reuses Engine 2 (no second simulator). Tests: `tests/test_city.py`. |
| D. Registry and city orchestration | IMPLEMENTED | `suryasetu/city.py` (FlexRegistry), `suryasetu/city_opt.py`, `suryasetu/city_orch.py` |
| E. Five-way comparison | See §3 | `tools/city_run.py` → `results/city/` |
| F. City dashboard | IMPLEMENTED (generated-results page) | `dashboard/city_template.html` plus `dashboard/build_city.py` → `dashboard/city.html` (git-ignored, regenerable) |

## 2. Commands

```
python -m pytest -q tests
python tools/city_adapter_check.py            # ~7 min
python tools/city_run.py                      # three scenarios, ~30-40 min on 2 cores
python tools/engine1_household_impact.py --quick
python dashboard/build_city.py                # -> dashboard/city.html
python run_prototype.py --stage demo --quick --out /tmp/demo_out   # Engine 1, safe folder
```

## 3. Results (generated runs, commit `c5b2aea`, `results/city/`)

All runs use one representative day: 2020-06-20, about 43 °C, Engine 2 stress day. Inputs and seeds are identical across methods. Loads are realised simulated loads, active power only. "Overload" is energy above the limit summed over every limited node, including FDR-01's own head and transformer limits.

| Scenario | Method | City peak kW | Overload kWh | Nodes over limit | Res. EVs ready | AC warm K·h | Homes worse off (> ₹1/day) | Fleet ready | Sector services met |
|---|---|---|---|---|---|---|---|---|---|
| S1 head | 1 Unmanaged | 1,762 | 262.9 | SS-1, PF-1, FDR-01 head | 61/61 | 0 | 0 (0) / 234 | 16/16 | 6/6 |
| | 2 Tariff-only | 2,196 | 1,394.6 | SS-1, PF-1, FDR-01 head | 61/61 | 0 | 101 (1) | 16/16 | 6/6 |
| | 3 Static rules | 1,880 | 334.5 | SS-1, PF-1, FDR-01 head | 61/61 | 0 | 101 (1) | 16/16 | 6/6 |
| | 4 Residential coordination | 1,728 | 115.6 | SS-1, FDR-01 head | 61/61 | 350 | 129 (4) | 16/16 | 6/6 |
| | 5 Multi-sector | 1,674 | **32.7** | SS-1 (2.2 kWh), FDR-01 head (30.6 kWh) | 61/61 | 296 | 126 (3) | 16/16 | 6/6 |
| S2 local | 1 Unmanaged | 1,853 | 169.5 | DT-T1, FDR-01 DT-01, DT-02 | 82/82 | 0 | 0 (0) / 311 | 16/16 | 6/6 |
| | 2 Tariff-only | 2,299 | 243.5 | + SS-1 | 82/82 | 0 | 140 (0) | 16/16 | 6/6 |
| | 3 Static rules | 1,952 | 151.9 | DT-T1, DT-01, DT-02 | 82/82 | 0 | 140 (0) | 16/16 | 6/6 |
| | 4 Residential coordination | 1,811 | 104.7 | DT-T1, DT-01, DT-02 | 82/82 | 897 | 170 (24) | 16/16 | 6/6 |
| | 5 Multi-sector | 1,826 | **27.5** | FDR-01 DT-01 (0.8), DT-02 (26.7) | 82/82 | 897 | 170 (24) | 16/16 | 6/6 |
| S3 insufficient | 1 Unmanaged | 1,762 | 3,172.9 | SS-1, PF-1, FDR-01 head | 61/61 | 0 | 0 (0) / 234 | 16/16 | 6/6 |
| | 2 Tariff-only | 2,196 | 4,093.1 | SS-1, PF-1, FDR-01 head | 61/61 | 0 | 101 (1) | 16/16 | 6/6 |
| | 3 Static rules | 1,880 | 2,901.9 | SS-1, PF-1, FDR-01 head | 61/61 | 0 | 101 (1) | 16/16 | 6/6 |
| | 4 Residential coordination | 1,735 | 2,956.6 | SS-1, PF-1, FDR-01 head | 61/61 | 783 | 137 (47) | 16/16 | 6/6 |
| | 5 Multi-sector | 1,716 | **2,211.1 (residual)** | SS-1 (1,916 kWh, 22 h), PF-1 (0.9), FDR-01 head (294) | 61/61 | 1,264 | 142 (36) | 16/16 | 6/6 |

### What this shows, and what it does not

**S1, head constraints.**
- Multi-sector coordination removes the PF-1 overload and almost all of the substation overload (SS-1: 140.9 → 2.2 kWh).
- It uses the battery (207 kWh moved) and the water works, mall and depot.
- The FDR-01 head residual (about 31 kWh) is Engine 2's own: coordinated FDR-01 cannot meet its 265 kW head on this day, as in Stage 4B.
- Residential customer cost is visible: AC band use 296 K·h, 126 of 234 homes pay slightly more, 3 by more than ₹1/day.

**S2, local constraints.**
- The depot transformer overload (77 kWh) is removed entirely using the depot's own charging flexibility. The fleet is still 16/16 ready.
- FDR-01's DT-01 and DT-02 residuals are unchanged. Nothing outside FDR-01 is electrically able to relieve them: the battery and other sites are not counted.
- The parent limit did not bind, so the residential run is the Stage 4B coordinated run itself.

**S3, insufficient flexibility.**
- Designed to be infeasible. The planner reports 1,707 kWh of planned infeasibility (at the 97 % planning limit), and realised overload of 2,211 kWh remains, mostly at SS-1 (22 h).
- No customer, process or clinical constraint was relaxed to hide it: every site's services are met and every EV is ready.
- The battery is not used. SS-1 is over its limit almost all day, so there is no headroom to recharge it.
- The parent limit pushes FDR-01 households harder (AC band use 1,264 K·h; 36 homes worse off by more than ₹1/day), and FDR-01's own head residual is slightly larger than under method 4. **This is a customer cost of network-first operation in an infeasible case, reported rather than hidden** (Stage 4E D1 is the conflict study; deferred).

**Tariff-only** creates the largest new peaks (rebound into cheap hours), a known risk of network-blind price signals.

**Customer protection during execution.** Sector execution protected services against realised deviations (late buses, higher water demand and building gains) by adding or removing 122–136 kWh against plan in the optimised modes. This is recorded per site.

**Limits of the evidence.** One day, three designed scenarios and synthetic sector parameters. No statistical or real-world generalisation is made.

### Residential customer outcomes (Engine 1 evidence preserved)

`results/city/engine1_household_impact.json` recomputes the Engine 1 quick demo day (DT #4417, 2020-06-19, 60-min re-plans) and reproduces the audit figures exactly:
- 78 of 142 homes with devices are worse off, 5 by more than ₹1/day, worst ₹2.11/day.
- The decomposition closes to 5 × 10⁻¹⁴.
- For the 78 worse-off homes, the average change is +₹0.36/day:
  - extra device energy (mainly AC pre-cooling and pump energy not banked) +₹0.43;
  - time shift −₹0.08;
  - 74 of 78 are energy-dominated, and 6 had a household override.
- The 5 material cases: +₹1.81/day average, 4 energy-dominated, 3 with overrides.

These are shown next to every peak result on the city dashboard (panel 8b).

### Forecast finding during the sprint (fixed, `c5b2aea`)

The first city runs passed the planner only Engine 2's base-load persistence forecast (2,439 kWh). It omitted the device baselines, while realised unmanaged residential energy was 4,657 kWh. The planner now adds each device's forecast as Engine 2 treats non-enrolled devices: 3,623 kWh, peak 276 kW vs realised 315 kW. The remaining gap is the persistence forecast on a hot day, a known Engine 2 limitation (Stage 4C).

## 4. Targeted pre-review reliability checks (not Stage 4E)

| # | Check | Status | Evidence |
|---|---|---|---|
| 1 | Existing regression tests | PASS | `pytest tests`: 217 passed (462 s), the 196 baseline plus 21 new |
| 2 | Residential end-to-end flow | PASS (simulated) | Engine 1 demo stage completes with `--out` (8.5 min); Engine 2 runs end-to-end through the adapter in all three scenarios |
| 3 | EV readiness, feasible scenario | PASS | Residential EVs ready 61/61 (S1, S3) and 82/82 (S2) in every method; depot 16/16 |
| 4 | Communication loss / non-acknowledgement | **FAIL, documented limitation** | Stage 4D O6: readiness 93.4 % with 10 % non-acknowledgement. The charger-side fail-safe is **NOT IMPLEMENTED** (Stage 4E item 1). The depot model assumes chargers execute commands. |
| 5 | Customer override | PASS (tested) | `tests/test_service_guard.py`: overrides in the feeder path are bit-identical to `simulate`, and coordinated runs honour overrides. Not exercised in the city runs. |
| 6 | Comfort metrics and cap exceedances | PARTIAL | AC band use is reported per method (K·h). Caps are not used in the city PoC; Stage 4D caps are targets (13.8 % of zone-days above 2 K·h under the 2 K·h cap). |
| 7 | Insufficient flexibility and residual overload | PASS (reported) | S3: planned infeasibility 1,707 kWh, realised residual 2,211 kWh reported per node; no service constraint relaxed (`tests/test_city.py::test_insufficient_flexibility_is_reported_never_hidden`) |
| 8 | Repeatability | PASS | `results/city/repeatability_check.json`: identical JSON hash on repeat (S1, methods 1–3). Engine 2 coordinated repeat was bit-identical in Phase 0; the adapter check on `20e4337` passed. |

## 5. Definition-of-done check

| # | Criterion | Status |
|---|---|---|
| 1 | Residential system remains reproducible | Yes: bit-identity tests; Engine 1 demo fixed |
| 2 | Feeder engine runs through the city adapter | Yes |
| 3 | City hierarchy in executable configuration | Yes: `cities/reference_city.json`, validated |
| 4 | Six sectors with distinct, functioning model logic | Yes, simplified and synthetic (residential = Engine 2) |
| 5 | Integrated city orchestration scenario runs | Yes: three scenarios |
| 6 | Binding network scenario demonstrates constraint handling | Yes: S1 (head / primary / substation) and S2 (local transformers) |
| 7 | Customer and sector constraints respected or reported infeasible | Yes. Sector constraints are hard; infeasible requirements are reported before planning; residual network overload is reported |
| 8 | Comparison outputs from actual runs | Yes: `tools/city_run.py` → `results/city/` |
| 9 | Dashboard from generated results | Yes: `dashboard/build_city.py` |
| 10 | Tests pass and limitations documented | Yes |

**Overall:** a research-grade synthetic PoC. It is **not** a production-ready city energy management system.
