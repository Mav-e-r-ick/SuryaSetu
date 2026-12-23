# SuryaSetu V3.2 — original proposition completion: neighbourhood virtual battery, transformer-level coordination, DISCOM and SLDC

Branch `platform/demonstrator` (local only: not pushed, not deployed). `main` (Final) untouched. Recovery tags
`recovery/pre-consolidation-2026-12-17` and `recovery/pre-v3.2-2026-12-17` (= the audit commit, before any V3.2 code).
Start: `run_v3.bat` (Windows) or `python -m suryasetu.v3` → http://127.0.0.1:8097.

> **One household or facility changes its electricity schedule. SuryaSetu coordinates that decision with its
> neighbours, measures the effect on the distribution transformer, aggregates it at feeder and DISCOM level,
> communicates authorised flexibility to the SLDC and calculates the economic value — all in one run with one run ID.**
> Shown in Simulation Studio › **★ Household → grid value** and on every Operations page.

## 1. Product integration audit

`docs/v3_2/PRODUCT_INTEGRATION_AUDIT.md` (committed before any code change). Main finding: the Final full-site
city LP already **is** a transformer-level coordinator (408 modelled homes on DT-01/02/03, hard DT and feeder
limits) but no V3 page used it; V3.1's residential transformer was a linear scaling of a stored result.

## 2. Architecture and data flow

```mermaid
flowchart LR
  subgraph Inputs
    W[Weather: NASA POWER reference day / Open-Meteo forecast]
    M[84 CEEW 2020 meter profiles → 408 modelled homes]
    I[IEX DAM 2025 prices, hourly means shown]
    L[Equipment & process library]
  end
  W --> TP[Tomorrow plans: pvlib + site MILP<br/>reference home · mall · cement]
  L --> TP
  TP -- reference home planned import --> NB[Neighbourhood coordinator<br/>Final city LP, residential only<br/>hard DT and FDR-01 limits]
  TP -- solar forecast ratio per 15 min --> NB
  M --> NB
  I --> NB
  NB --> DT[DT-01 · DT-02 · DT-03]
  TP --> HT[MALL-TX on FDR-02 · CEM-TX on FDR-03]
  DT --> F1[FDR-01]
  HT --> F23[FDR-02 · FDR-03]
  F1 --> SS[SS-A 33/11 kV]
  F23 --> SS
  SS --> DIV[DIV-01 → CIR-01 → DISCOM-DEMO]
  DIV --> SLDC[SLDC-UP: informational aggregate]
  DT --> VB[Virtual battery per transformer + FDR-01]
  SS --> DISCOM[DISCOM assessment · risk · M&V]
  DISCOM --> ECON[Stakeholder ledger × 3 cases]
  SLDC --> ECON
  ECON --> CHK[Checks: aggregation, labels, reconciliation]
```

Code: `suryasetu/v3/integrated.py` (run, hierarchy, network, virtual battery, DISCOM, SLDC, M&V, economics, checks,
persistence), `suryasetu/v3/neighbourhood.py` (reuses `experiments/fullsite/engine.scenario_inputs` and
`experiments/stage11e/cityopt.CityProblem`; no new optimiser), `suryasetu/thermal.py` (IEC 60076-7, reused),
`suryasetu/platform/network._risk` (reused). API: `GET/POST /api/v3/run` (`?lite=1`, `?activate=0`),
`/api/v3/run/{id}`, `/api/v3/run/{id}/activate`, `/api/v3/runs`, `/api/v3/hierarchy`, `/api/v3/neighbourhood/homes`.
UI: `web/v3/v32.js` (replaces V3.1's `v31.js`).

**Hierarchy** (stable ids, one parent each; levels map to the V2 schema — `organisations` sldc/discom,
`network_units` circle/division, `feeders`, `transformers`, `sites`, `meters`, `assets` — so no tables were added):
`SLDC-UP → DISCOM-DEMO → CIR-01 → DIV-01 → SS-A (33/11 kV, 2 × 8 MVA) →`
`FDR-01 (residential) → DT-01 250 kVA (200 homes + reference home) · DT-02 160 kVA (128) · DT-03 100 kVA (80)`;
`FDR-02 → HT-MALL (11 kV HT consumer) → MALL-TX 2 × 2,000 kVA consumer-owned → SITE-MALL`;
`FDR-03 (express) → HT-CEM → CEM-TX 2 × 2,500 kVA consumer substation → SITE-CEM`; connections, sites, meters
(modelled, no data) and PV under them. The mall and cement unit are HT consumers on their own feeders, not under a
residential transformer. Run-level entities (forecast, flexibility opportunity, approval, operating plan, run, M&V,
ledger) are keyed by run ID.

## 3. City & Grid Explorer (Operations › City & Grid Explorer)

Leaflet map (vendored) over OpenStreetMap when online, SVG otherwise. Layers: substation, feeders, transformers,
residential clusters, commercial, industrial, rooftop solar, available flexibility, schematic connections. Colour:
loading vs threshold or IEC hot-spot. Time slider and series (unmanaged / coordinated / simulated / stress).
Badge shows the active simulation. Drill-down:
- **substation** → feeders, aggregated demand, transformer count, flexibility;
- **feeder** → transformers, coincident loading vs limit, blocks above limit, demand response available;
- **transformer** → connected consumers, virtual battery now, unmanaged vs coordinated, hot-spot, enrolment;
- **site** → installed solar and inverter, solar P10/P50/P90 and demand forecast, flexible assets, recommendations,
  **Open Tomorrow's Energy Plan**; a **household cluster** → enrolled homes with modelled-device moves and bill change.

Positions are synthetic around Mathura (labelled); dashed lines are "schematic connection, not a route". The original
full-site schematic remains in Simulation Studio › City & grid.

## 4. Virtual-battery methodology (Operations › Transformer)

Per transformer and per 15-minute interval *t*, from the coordinated run:

| Quantity | Definition |
|---|---|
| unmanaged *U(t)* | transformer import without SuryaSetu (same inputs; the LP's "unmanaged" solve) |
| coordinated *P(t)* | transformer import with the coordinated plan (P50 forecast) |
| essential | gross demand (import + PV) − all flexible-device load |
| flexible | AC + pump + EV load (homes); non-fixed plan devices (mall, cement) |
| technically available | flexible load of devices that are eligible / controllable |
| customer-approved | flexible load of enrolled devices (participation and decisions) |
| scheduled *S(t)* | Σ devices max(0, habitual − planned) |
| simulated delivered | delivery factor × scheduled (SIMULATED EXECUTION) |
| measured, verified | **None** — shown "not available" |

Results: baseline peak = max *U*; coordinated peak = max *P*; peak reduction = their difference (coincident, never a
sum of interval reductions); evening (18–23 h) peaks; energy shifted = Σ *S*·¼; solar-hour increase = Σ max(0, *P*−*U*)
over 09–17 h; evening reduction; rebound = Σ max(0, *P*−*U*) outside solar hours, with its peak and a risk flag vs the
threshold; headroom = limit − *P*; loading; IEC 60076-7 hot-spot and loss of life (ambient = the run's weather).

**Deferred energy** *D(t)* = Σ<sub>τ≤t</sub> (*S* − absorbed)·¼ — energy moved later (+) or brought forward (−).
The **recovery obligation** = max(0, max *D*) − max(0, *D*<sub>end</sub>): energy that must still be consumed later
(EV charge, tank refill, cooling); a positive end balance is consumption avoided (comfort band / efficiency), a
negative one is extra energy (pre-cooling, standing losses). The panel says plainly that this is **not stored
electricity and not a state of charge**.

**The 25 % target.** The pitch deck's ~25 % evening-peak reduction is shown as a design target next to the computed
result and never used to set a baseline. Default run (`R-55618e1c8fc4`, 40 % participation, peak-first objective):

| | Evening peak: unmanaged → coordinated | Reduction | Shifted | To recover | Rebound |
|---|---|---|---|---|---|
| DT-01 (201 homes) | 142.7 → 130.2 kW | 8.8 % | 93.5 kWh | 7.4 kWh | 41.0 kWh, low |
| DT-02 (128) | 96.6 → 90.4 kW | 6.4 % | 70.7 kWh | 12.0 kWh | 23.0 kWh, **high** |
| DT-03 (80) | 58.5 → 56.4 kW | 3.6 % | 25.1 kWh | 3.1 kWh | 11.1 kWh, low |
| **FDR-01 neighbourhood** | **292.2 → 265.2 kW** | **9.2 %** | 189.3 kWh | 21.0 kWh | 71.2 kWh, watch |

So the computed neighbourhood result is about 9 %, not 25 %. The evening peak is held exactly at FDR-01's 265.2 kW
limit, but 33 kWh (9 night-time blocks) still exceed it. The DISCOM page reports that flexibility there is
insufficient.

## 5. DISCOM dashboard (Operations › DISCOM)

Ten sections on the same run:
1. network overview, including where flexibility is insufficient;
2. transformer risk ranking (peak loading, hot-spot, blocks above threshold; platform screening score);
3. feeder loading;
4. tomorrow's demand forecast with the stress day;
5. solar visibility;
6. flexibility by transformer;
7. participation by customer category (households enrolled / eligible by device, HT devices);
8. coordinated operating plan (reduce / absorb windows);
9. simulated M&V (counterfactual baseline, simulated meter, delivered; measured and verified not available, plus the
   deployable baselines a field programme would need);
10. programme economics with break-even participation.

Drill-down runs from substation to feeder, transformer and connected households on the Explorer and Transformer pages.
On the Transformer page the DISCOM can apply accept / decline / no-response decisions for enrolled homes and
re-coordinate.

## 6. SLDC dashboard (Operations › SLDC, also Renewable & Market › SLDC flexibility view)

**System demand**:
- forecast, simulated and unmanaged demand, plus the stress day;
- actual demand: not available;
- peak, 15-min and 1-h ramps;
- simulated forecast error.

**Renewable energy**:
- solar P10/P50/P90 and variability;
- wind: none in the area;
- renewable-rich periods;
- local export surplus;
- market-surplus proxy;
- demand moved into solar hours.

**Aggregated flexibility**:
- the funnel: theoretical → technical → approved → scheduled → delivered (sim.) → measured / verified "not available";
- by DISCOM, by feeder group (also over time), by area and by resource category (residential AC / pumps / EV,
  reference home, commercial HVAC / EV, industrial process).

**System relevance**:
- evening peak-management potential;
- solar-hour absorption;
- aggregate availability;
- balancing support (indicative);
- DR opportunities;
- constraints limiting demand response.

The status banner says it is an informational aggregate with no dispatch, market or equipment authority and no
Grid-India / SLDC integration (MOCK INTEGRATION label).

## 7. Stakeholder financial methodology (Impact › Stakeholder economics)

Six stakeholders, three cases (conservative / base / optimistic). For each: gross value, costs (operating,
programme, incentives, platform, equipment), annual net, cash flows, NPV, IRR and payback.

| Stakeholder | Value counted | Costs counted |
|---|---|---|
| Households | the reference home, plus the average and spread of enrolled neighbours (device-only bill change on the residential ToD tariff) and the incentive | equipment, subscription, maintenance, operation |
| Mall | energy and demand-charge savings, incentive, export | controls, platform fee, maintenance, comfort |
| Cement | energy and demand-charge savings, incentive | controls, platform fee, maintenance, rescheduling, wear per extra mill start, start energy, inventory; production commitments checked |
| SuryaSetu | subscriptions, enterprise fees, DISCOM service and performance fees | cloud, support, fixed operations, CAC, integration, sign-up incentives |
| DISCOM | avoided procurement (IEX price × change in import) | customers' bill savings as lost retail revenue, incentives, fees, administration, M&V, integration. Losses, deferral and capacity value are NOT COMPUTED unless supplied |
| SLDC | no revenue assumed | processing cost; value only with a supplied deviation or capacity rate |

**No double counting**:
- every transfer appears once as a payment and once as a receipt;
- a **value-flow ledger** on every run checks that the sum of all stakeholders' annual nets equals the real resource
  value minus real costs. It reconciles to the rupee in all three cases, and also with export, loss, capacity,
  deviation and fee overrides (tests).

**Break-even, where a case is negative**:
- households: the maximum subscription, and the incentive rate that would cover all costs;
- mall and cement: the maximum platform fee, and the cement wear per start;
- aggregator: sites or homes needed to cover fixed operations;
- DISCOM: participation, the share of customer savings a tariff design would have to return, and the value per
  delivered kWh;
- SLDC: the ₹/kW-year needed.

**Default run, annual net, base case (portfolio)**:
- Households: −₹0.9 lakh in total. The reference home is +₹6,213. An average enrolled neighbour is −₹1,031, and only
  3 % are better off after costs. The peak-first objective raises the bills of 57 % of enrolled homes slightly
  (pre-cooling).
- Mall: +₹48.3 lakh.
- Cement: −₹40.9 lakh. It is negative even with zero wear cost.
- SuryaSetu: −₹75.5 lakh. It needs about 38 C&I sites, because homes never cover their own cost to serve at these
  test fees.
- DISCOM: −₹89.0 lakh. It loses ₹49 lakh of retail revenue to customers' savings, and its procurement cost *rises*
  by ₹31.9 lakh.
- SLDC: −₹1 lakh.

Why the DISCOM's procurement cost rises: the cement plan follows the C&I ToD tariff, which treats 22:00–24:00 like
00:00–02:00. It therefore moves mill hours into 22–24 h, when the IEX price is about twice as high, adding
₹14,800/day. The tariff signal and the wholesale price disagree, which is a finding for the DISCOM, not a model
error.

## 8. End-to-end demonstration

1. Start `run_v3.bat`. Open **Simulation Studio › ★ Household → grid value** (or **▶ From household to grid value**
   on Operations › Overview).
2. Choose a cloud-cover level (default 80 %) and press **Run the journey**. It runs the active scenario and its
   cloud twin. That takes about 30 s the first time, and the active run is not changed.
3. Read the summary table, then stages 1–7. They cover the reference home's solar, demand, uncertainty and plan;
   DT-01 with its neighbours; the virtual battery (deferred energy, recovery, rebound); FDR-01 against its limit and
   the 25 % target; DISCOM stress, participation and economics; the SLDC aggregate; and stakeholder value with the
   ledger check and both run IDs.
4. To follow one change by hand:
   - On **Customer & Plan › Tomorrow's Energy Plan**, change the home (EV energy, cloud, an appliance unavailable) and
     calculate. The "Network and stakeholder impact" panel shows DT-01, FDR-01, SS-A, the virtual battery and
     economics with the new run ID.
   - Then open **Transformer**, **Feeder**, **DISCOM** and **SLDC**: all show that run ID.
   - Repeat for the mall (FDR-02) and the cement unit (FDR-03).
5. On **Transformer › DT-01**, decline devices for two homes and re-coordinate. Every level updates.
6. **Verification & Evidence › Integrated run & checks** shows the hierarchy, inputs, provenance, 20 checks and
   earlier runs, and you can make any V3.2 run active everywhere.

## 9. Screenshots

`docs/v3_2/figures/`:

| File | Shows |
|---|---|
| `01_overview.png` | Overview |
| `02_explorer_dt01.png` | Explorer with DT-01 selected |
| `04_tomorrow_home_impact.png` | Tomorrow with the network impact |
| `05_transformer_vb.png` | Transformer and virtual battery |
| `09_discom.png` | DISCOM |
| `10_sldc.png` | SLDC |
| `15_stakeholders.png` | Stakeholder economics |
| `18_run_record.png` | Run record and hierarchy |
| `19_proof.png` | The guided proof |
| `phone_explorer.png` | Explorer at 400 px |

## 10. Test results (this session)

- `tests/test_v32_virtual_battery.py`: **19 passed**. Covers hierarchy integrity and connections; 96-interval series
  and kW/kWh/kVA units; the 408 + 1 coordinated neighbourhood; the reference home exactly in DT-01; a home change
  updating DT-01; two households' decisions re-coordinating and aggregating; rejected invalid decisions; zero
  participation leaving the cluster unmanaged; every virtual-battery identity; residential stress ≥ plan; thermal and
  risk order; participation updating the battery; cloud cover reaching site, DTs, feeders, SS-A, SLDC, economics and
  M&V; DISCOM / SLDC / M&V reading the same run; insufficient flexibility reported; ledger reconciliation in all
  cases with overrides; fallback without data; and the API.
- `tests/test_v32_integration.py`: **22 passed**. These are the V3.1 propagation and API tests ported to the V3.2
  ids, with no assertion removed: mall → FDR-02 → SS-A, cement → FDR-03, home solar → DT-01 → FDR-01 → SLDC,
  economics, the batch.
- `tools/v32_journeys.js` (browser): **ALL PASSED**, criteria 1–19 plus no page or API errors and phone width.
- `tools/v3_final_journeys.js`: unchanged results (home ₹179 → ₹147, mall ₹24,453 saving, cement ₹3,457, 2,600 t
  infeasible, batch 9 + 1 infeasible), with no errors.
- Full regression `pytest tests experiments`: **777 passed, 5 skipped, 0 failed** (24 min 14 s). That is 758 before
  V3.2 plus the 19 new tests; the 22 V3.1 tests were ported, not dropped.

Defect found and fixed during testing: two overlapping run updates (Tomorrow's automatic write plus a user
recalculation) could finish out of order and leave a stale run active. Run updates are now serialised in the UI, and
a stale response never replaces a newer run.

## 11. Known limitations and further validation

- **Network**: invented ratings and positions; feeders are active-power sums with no load-flow, voltage or losses.
  FDR-01's rating (331.5 kVA) is the Final engine's planning value.
- **Households**: modelled homes with real-meter base profiles assigned (no physical connection). Devices are
  modelled; per-home PV and whole-house load stay internal for privacy. The load day (20 Jun 2020) and weather
  reference day (19 Jun 2020) differ by one day. The cluster's PV follows the reference home's forecast ratio; its
  demand does not follow the home's temperature or demand inputs.
- **Delivery and verification**: delivery is a factor, not a behavioural model; no measured or verified kWh exist.
  Field validation needs DT and consumer meter data, an approved baseline (X-of-Y days or a control group), consent
  and data-sharing agreements.
- **Coordination**: single day and deterministic; the stress case is not re-optimised for the cluster. The peak-first
  objective raises some households' bills. A tariff or incentive design that shares network value with them is not
  modelled.
- **Economics**: all inputs are ASSUMED and editable. Fees are test values (no published prices). Annualisation uses
  qualifying-day counts.
- **SLDC**: informational only; no Grid-India / SLDC interface exists (MOCK INTEGRATION).
- **Not reachable from the build sandbox**: Open-Meteo and OpenStreetMap tiles. The forecast and basemap paths are
  untested here; the offline fallbacks were used.
- **Without downloaded data**: the residential neighbourhood falls back to the V3.1 scaled DT-01, labelled
  RESIDENTIAL FALLBACK.
