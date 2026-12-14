# SuryaSetu full-site flexibility optimiser and interactive demonstrator

**Status:** FULL-SITE DEMONSTRATOR IMPLEMENTED — MODEL RESULTS GENERATED — READY FOR REVIEW

**REPRESENTATIVE SYNTHETIC DISTRIBUTION NETWORK — NOT AN ACTUAL TPDDL NETWORK OR FIELD-VALIDATED UTILITY MODEL.**
This is a simulation and decision-support prototype. It claims no utility deployment, no live control, no field
validation and no realised financial savings.

Branch `experiment/suryasetu-full-site-demo`. Code commit `34ed5fc`, which is the commit recorded in
`results/full_site_demo/manifest.json`; the outputs and docs are committed in the commit after it. The branch is built from `fix/stage11e-review-conditions` @ `998d83f`. That is the
corrected Stage 11E baseline: reviewed implementation `b0ef67c` plus the S11E-D10 review conditions.

## 1. Run it

```bash
pip install fastapi uvicorn          # already present in this repository's environment
python tools/fullsite_serve.py       # builds the model (~5 s), then serves http://127.0.0.1:8095
```

To run a custom scenario:

1. Open **2 · Flexibility configuration** and pick a preset or move any segment slider.
2. Open **3 · Run optimisation**, choose the price basis and objective, and press **Run optimisation**. Each run
   executes the real backend in 1–5 s.
3. Read **4 · Results & economics**. You can download JSON, the interval CSV, a summary CSV or a markdown report.
4. Open **5 · Scenario comparison**, tick three or more runs and download the comparison CSV.

**API.** `POST /api/run` takes a configuration JSON and returns the full result.

**Run files.** Every run is keyed by its configuration hash and written to `results/full_site_demo/runs/<id>/`
(git-ignored) as `config.json` and `result.json`.

**Evidence pack.** To regenerate it, run `python tools/fullsite_presets.py` (about 40 s). Screenshots are in
`docs/fullsite_screenshots/`.

## 2. Site population: 408 homes, not 480

The source of truth is `feeders/s4b_head_tight.json` (Engine 2 FDR-01), built by `suryasetu.feeder.Network`.

| Item | Verified value |
|---|---|
| Residential homes in the model | **408** (DT-01 200, DT-02 128, DT-03 80) |
| Homes with at least one controllable device (eligible) | **234** |
| Household devices | 173 AC, 185 pumps, 61 EVs, 61 rooftop PV systems = **480** |
| Homes in any other input file | none; no newer file adds homes |

**480 is the number of household devices**, as recorded in `docs/STAGE4A_VALIDATION_REPORT.md` ("408 households and
480 devices"). It is not a home count, so no homes were added.

Household load comes from 84 real CEEW meters (Mathura and Bareilly, Uttar Pradesh, 2020), repeated across the 408
homes. That makes 408 modelled homes, not 408 independent measurements.

## 3. Site asset and segment register (`results/full_site_demo/site_registry.json`)

| Segment | Model (reused) | Control in the demonstrator | Protected / not modelled |
|---|---|---|---|
| Residential (408 homes on DT-01/02/03) | Engine 2 household AC, pump and EV devices (Stage 11E inputs) | % of the 234 eligible homes enrolled, in a seeded order; AC / pump / EV toggles | AC never switched on when the household's AC is off; household geysers NOT_MODELLED |
| Hospital HOS-1 | `sectors.institutional` | % of eligible **non-critical** capacity (discretionary HVAC, laundry, water heating) | critical 150 kW + critical HVAC 60 kW fixed; no restoration claim |
| Industrial IND-1 | `sectors.industrial` | % of the flexible process capacity (pumps/tank, compressors/receiver, motors with quota, auxiliary) | process-critical 420 kW fixed; process scheduling beyond these parameters NOT_MODELLED |
| Commercial COM-1 | `sectors.commercial` | % of HVAC and refrigeration capacity | lighting and plug loads fixed |
| Water WTR-1 | `sectors.municipal` | % of pump flexibility | reservoir minimum 30 %, no pumping 13–14 h, terminal level |
| EV depot DEP-1 | `sectors.transport` | % of the 16 vehicle sessions enrolled (seeded order) | **0 vehicles present 09:00–17:00** |
| BESS-1 | `sectors.battery` | % of the 250 kW power rating available | SoC 10–90 %, terminal SoC ≥ start |
| Solar PV | NASA POWER irradiance × configured kWp | % of modelled output (a generation input, not participation) | curtailment NOT_MODELLED |
| Network | Stage 11E hierarchy: 10 transformers, 3 feeders, SS-1 | limits on every rated asset | active-power proxy only |

Data classes are listed in the registry:
- household load: MODELLED_FROM_REAL_INPUTS;
- weather: REAL_MEASURED;
- IEX prices: REAL_MEASURED (internal);
- facilities, network and BESS: SYNTHETIC_ASSUMED;
- participation presets: ASSUMED_SCENARIO.

## 4. Method

### Participation framework

Each segment keeps these stages distinct:

- **Eligible:** homes with a controllable device, or a facility's flexible components and their power ranges.
- **Enrolled:** homes or vehicles, or a share of eligible capacity.
- **Available:** the device availability masks, charger sessions and shift windows.
- **Feasible:** the hard constraints in the LP.
- **Dispatched:** the D / I / S / N decomposition of what actually moves.

Non-enrolled homes, devices, vehicles and capacity keep today's operation. Participation does not guarantee
dispatch.

### Facility capacity share

For a facility capacity share s, each flexible store's power range narrows around its unmanaged schedule b:

- p_min' = b − s(b − p_min)
- p_max' = b + s(p_max − b)

So s = 0 reproduces the unmanaged schedule exactly. For BESS, s multiplies the power rating.

### Integrated optimisation

Every scenario is **re-optimised** in one Stage 11E simultaneous LP (`suryasetu/experiments/stage11e/cityopt.py`).
All participating segments share the same load day, the same price series and network, the same DER and the same
hard constraints. The LP is lexicographic: it minimises network violation first, then the objective.

The three objectives are:

- **cost:** procurement plus battery wear;
- **peak:** minimise the SS-1 peak, then cost;
- **balanced:** cost, with the SS-1 peak capped at its unmanaged level. No weights are involved.

No result is scaled from a 100 % run, and no standalone results are added together. A test checks that a mixed run
issues exactly one joint LP.

### Planning-reserve convention

`city_opt._add_store` keeps a 5 % inventory reserve. With a narrowed power range, that reserve can be infeasible only
because today's control already uses that band. The demonstrator therefore keeps the reserve but never makes it
tighter than the unmanaged inventory trajectory (`engine._widen_adder`). This is passed to the LP through a new,
optional `store_adder` hook. Without it, the reviewed Stage 11E behaviour is unchanged (test 20).

Consequence: the "maximum feasible" preset gives ₹8,536/day. That is ₹14 above Stage 11E S6 (₹8,522.5) for the same
flexibility, because of this convention.

### Windows

- Afternoon: 09:00–17:00 (daytime / solar).
- Evening: 18:00–23:00.
- Rebound is measured outside the evening window.

### Economics

These use the Stage 11D and Stage 11E corrected conventions (`commercial.perspectives`):

- **Modelled procurement-cost reduction:** SS-1 import × market price.
- **Operating view:** that reduction minus battery throughput wear.
- **Society view:** reduction minus annualised residential programme cost (Stage 11D `programme.costs`, scaled to
  the enrolled devices) minus annualised BESS cost. Wear is **not** deducted twice.
- **DISCOM view:** the society view plus retail bill changes, which are transfers.

Other cost items:
- Facility programme costs are **NOT_COMPUTED**, so both net views are upper bounds.
- Incentives are NOT_MODELLED.
- Annual figures, NPV, IRR, BCR and payback are NOT_COMPUTED.

## 5. Results (reference day; P-DAM; cost objective)

Full tables are in `results/full_site_demo/slide_tables.md`; every figure there comes from an executed run.

| Preset | Shifted kWh | Added 09–17 | Removed 18–23 | Net kWh | Evening peak kW | Day peak kW | Procurement reduction ₹/day | Society (UB) | DISCOM (UB) | Overload kWh |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Unmanaged | 0 | 0 | 0 | 0.0 | 1,776 | 1,776 | 0 | 0 | 0 | 93.3 |
| Residential only (60 %) | 181 | 118 | 72 | +22.3 | 1,765 | 1,765 | 372 | −814 | −827 | 12.5 |
| Facilities only (50 %) | 1,444 | 914 | 737 | 0.0 | 1,609 | 1,669 | 3,778 | 3,778* | 1,716* | 93.3 |
| Low mixed | 1,169 | 782 | 627 | +40.6 | 1,660 | 1,660 | 3,529 | −1,675 | −2,726 | 58.3 |
| Base mixed | 1,717 | 1,185 | 952 | +58.1 | 1,627 | 1,879 | 5,076 | −379 | −2,117 | 29.3 |
| High mixed | 2,615 | 1,607 | 1,387 | +49.7 | 1,678 | 2,032 | 7,273 | 1,476 | −1,148 | 9.7 |
| Residential-led | 1,124 | 715 | 587 | +49.2 | 1,676 | 1,676 | 3,317 | −2,593 | −3,378 | 4.8 |
| Industry-led | 1,752 | 1,321 | 1,021 | +40.6 | 1,580 | 1,714 | 5,330 | 126 | −2,384 | 58.3 |
| Maximum feasible | 3,283 | 1,792 | 1,694 | +52.7 | 1,686 | 2,060 | 8,536 | 2,374 | −731 | 0.0 |

\* Facilities only: no programme cost is charged, because facility programme costs are NOT_COMPUTED. These are
upper bounds in the strict sense.

**What the scenarios show**

- **Value by segment.** Facility flexibility (industrial, depot, water) and BESS carry most of the
  procurement-cost reduction.
- **Households.**
  - 408 homes add about ₹200–650/day but cost about ₹950–1,660/day-equivalent in programme costs.
  - The household feeder FDR-01 head overload (93 kWh unmanaged) is only fully removed when every eligible home
    participates.
- **Energy shifted, not saved.** Net energy rises whenever household AC stores or the battery are used (decay and
  losses).
- **Peaks and margins.**
  - Price-led dispatch creates a new daytime substation peak (up to 2,060 kW, within the 2,250 kW proxy).
  - The **balanced** objective holds SS-1 at 1,776 kW for almost the same value (base mixed: ₹5,072 vs ₹5,076).
  - FDR-01 and IND-1-HT reach 100 % loading (zero modelled margin) in the higher cases.
- **Restoration.** The hospital transformer rises to 395 kW in the maximum case, the Stage 11E F01 restoration
  limitation. The website shows it in the warnings panel.
- **Prices.**
  - The result depends on the price basis. Base mixed gives ₹5,076 under P-DAM, ₹1,664 under P-TOD and −₹110 under
    P-FLAT, where losses cost money.
  - G-DAM is shown as a green reference only.
- **Customers.**
  - Under the ASSUMED household ToD tariff, some homes pay slightly more and some less (base mixed: 50 worse off,
    30 better off). Customer figures are distributions; no per-home bills are shown.
  - On the flat TPDDL slab, more homes pay more.
  - Facility bills fall under the ASSUMED C&I ToD tariff.

## 6. Network feasibility

Every run recomputes, from its own dispatched flows, the loading of every rated asset: peak, % of the proxy limit,
blocks at or above 95 / 99 / 100 %, overload energy, maximum overload, new daytime peak and zero margin. Unrated
nodes are listed as not assessable.

This is an active-power proxy (kVA × assumed pf). It is **not** a power-flow, voltage, protection or field-validated
network simulation. Normal-operation feasibility is not emergency restoration feasibility.

## 7. Tests (`tests/test_fullsite.py`, 13 tests covering acceptance criteria 1–19 plus a check that the Stage 11E default is unchanged)

1. Counts: 408 homes; 234 eligible; 173/185/61/61 devices = 480; facilities match the configuration; 0 depot
   vehicles present 09–17.
2. Zero flexibility reproduces the unmanaged baseline bit for bit.
3. Non-participants keep unmanaged leaves; enrolled homes follow the seeded order.
4. A segment setting affects only its segment.
5. Hospital critical loads are never dispatched.
6. The industrial quota is met.
7. Building comfort bands are met.
8. Every inventory ends at least as full as unmanaged.
9. EVs charge only within their session and meet departure energy.
10. BESS SoC and terminal state hold.
11. One joint LP is issued for all segments.
12. Afternoon, evening and net energy reconcile, and segments sum to the site total.
13. Procurement cost reconciles from interval imports × price.
14. The financial views do not double count.
15. The network is recomputed for every scenario.
16. Website controls change the backend configuration; invalid input is rejected (HTTP 422).
17. Website results equal a direct backend run, and the page holds no hard-coded results.
18. Repeated runs are byte-identical.
19. Stage 11E/11D/11C/11B/city and PPT-BCE-01 results are unchanged against `998d83f`.
20. Stage 11E default behaviour is unchanged (S6 peak reproduced).

## 8. Limitations

- **One reference day.** Load is 2020-06-20 and IEX prices are 2025-06-20, which are not contemporaneous. There is no
  representative year or multi-day operation.
- **Planning only.** Results are planning-level with perfect foresight; forecast error and realised execution are not
  simulated.
- **Synthetic inputs.** The facility models are aggregated operating models with ASSUMED parameters. The network is
  synthetic.
- **Participation.** Presets are ASSUMED_SCENARIO values; no consent, willingness or empirical availability is
  modelled. The Stage 11C customer-choice simulation is not used here.
- **Capacity share.** The facility capacity share is a demonstrator convention: it narrows the power range around
  today's schedule.
- **Costs and transfers.** Facility programme costs are NOT_COMPUTED and incentives are NOT_MODELLED. BESS and
  residential programme costs are ASSUMED (Stage 11D registry).
- **Restoration.** There is no restoration-reserve constraint (Stage 11E F01): the optimised schedules are not checked
  for emergency transfer capability.
- **Electrical scope.** Active power only: no AC power flow, voltage, reactive power, losses, phase balance or
  protection.
- **Data handling.** Public outputs hold site- and segment-level aggregates only (408 homes aggregated). IEX price
  curves are never written or plotted; P-TOD and P-FLAT prices are plotted.
