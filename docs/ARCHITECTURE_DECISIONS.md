# City PoC: architecture decisions

Branch `city-poc` was created from `stage4e` @ `2873cb9` on 3 December 2026. The decisions follow the City PoC implementation authorisation of 3 December 2026.

## AD-1 Two engines, kept separate

**Engine 1** is the integrated single-transformer application:
- `run_prototype.py`, DT #4417, 251 homes;
- the API, the dashboard (`dashboard/build.py`), and the twin, M&V, thermal, reliability and protocol modules.

It is preserved. The only changes are the `write_openapi` fix and `--out` (AD-6).

**Engine 2** is the Stage 4A–4D feeder engine:
- `feeder.py`, `realdt.py`, `feeder_opt.py`, `service_guard.py`, `asof.py`;
- FDR-01, three transformers, 408 homes.

Engine 2 is the computational foundation of the city PoC, reached through `suryasetu/city_adapter.py`.

The engines are not merged. The residential model is not duplicated. The Engine 1 dashboard is not connected to Engine 2. The new city page (`dashboard/city.html`) reads only the generated `results/city/*.json`.

## AD-2 FDR-01 enters the city only through an adapter, accepted bit for bit

`ResidentialFeederAdapter` calls exactly the functions the Stage 4B comparison called:
- `run_prototype.chain` for baseline, tariff_diverse, static_guarded and independent;
- `feeder_opt.chain_feeder(..., "coordinated", shared_limits)` for coordinated.

Acceptance runs on 2020-06-20, a stress day on which the FDR-01 head limit binds:
- `tests/test_city_adapter.py` compares every mode with the Stage 4B cache and, for the per-transformer modes, with a direct call at full precision;
- `tools/city_adapter_check.py` also checks the coordinated mode at full precision. The result is in `results/city/adapter_check.json`, with PASS in all four modes.

## AD-3 Parent-level constraints are an optional, time-varying SharedLimit

The city can tighten FDR-01 only through **one extra SharedLimit** covering all three of its transformers. Its value, `limit_kw_t`, is the capacity the parent nodes (PF-1, SS-1) leave after the city's planned non-residential loads.

- `limit_kw_t = None` is the default. With it, every code path is the accepted one; the constant-array test shows bit-identity.
- Time-varying limits are refused with the experimental fallbacks and with planner guards, because those paths are untested.
- The parent limit is added only when it is tighter than the FDR-01 head limit somewhere.

## AD-4 City orchestration is sequential and network-gated

The pipeline runs in eleven steps:

1. city network and sector inputs;
2. demand and generation profiles;
3. forecast, using the residential persistence forecast (data before the day);
4. constraint identification;
5. eligible flexibility, from the registry (path to root);
6. sector and customer constraint checks: infeasible requirements are capped and reported before planning;
7. the city LP over sector assets plus BESS, with the residential forecast as a fixed background on its parent nodes;
8. Engine 2 coordinated, with the parent limit;
9. simulated execution against realised conditions;
10. measurement on realised loads;
11. results and residual reporting.

Rules that apply throughout:
- A node constraint may only be relieved by assets below that node. The LP rows sum only those assets, and tests check this.
- Customer, process and clinical constraints have **no slack**. Network limits carry the only slack, using lexicographic L1 as in Engine 2: minimise violation energy first; then, within that, minimum intervention.
  - Deviation from today's schedule costs ₹1 per kW-block for customer loads.
  - The shared battery has a small weight (₹0.02), so storage is used before customers are disturbed.
  - The tariff is only a tie-break (weight 0.05). An earlier draft minimised bills and pushed sites up to the network limits; this was found in the first S2 run and changed.
- Infeasible network requests appear as planned violation kWh and as residual overload on realised loads.

The residential flexibility plan is made by Engine 2 itself; the city does not dispatch households. The residential background is Engine 2's own planner forecast: the persistence base plus device forecasts, as Engine 2 treats non-enrolled devices. The sequential design (sectors first, then residential under the leftover parent capacity) is a simplification of joint optimisation. The sector LP sees the residential load as unmanaged-forecast, which is conservative.

## AD-5 Sector models share one interface, with distinct constraints

The interface is `sectors.Fixed`, `sectors.Store` and PV (see the module docstring). Each sector builds its own constraint set:

| Sector | Constraints |
|---|---|
| Industrial | Protected process baseload; minimum process flow; ramp limits; production quota in the shift window plus a mid-shift recovery check; buffers restored |
| Commercial | Comfort band while open; cold-room band at all times |
| Hospital | Protected critical loads and critical-zone HVAC; ward band 24 h; laundry batch window; clinical hot-water minimum |
| Water | Reservoir minimum (service and fire reserve); maintenance window; level restored |
| Fleet | Per-vehicle sessions, charger rating, departure energy, late arrivals |
| BESS | SOC limits, separate charge and discharge, end-of-day SOC |

There is one linear LP (HiGHS via scipy, as Engine 2 uses). No new packages were added.

## AD-6 Engine 1 demo path

- `suryasetu.api.write_openapi` was restored; the demo stage had imported it since `c47fc52`.
- `run_prototype.py --out DIR` sends every write of a run to `DIR`. The default (`results/`) and the output formats are unchanged.

## AD-7 Planning reserves (ASSUMED)

- Inventories are planned 5 % of their range inside their hard bounds.
- Network and contract limits are planned at 97 %.

Both values are checked at 100 % on realised loads. Without the reserves, plans that sit exactly on a bound breach it under realised deviations; this was seen in the first smoke test.

## AD-8 One periodic representative day

Every scenario uses 2020-06-20, the hottest stress day common to the Stage 4B families used here: about 43 °C, with the head binding. Sector sessions that cross midnight (fleet) are on a periodic 24 h clock.

No statistical generalisation is made from these three scenarios.
