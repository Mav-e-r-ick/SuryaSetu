# Stage 11D: economic architecture

**Status:** IMPLEMENTED — READY FOR INDEPENDENT REVIEW — NOT YET FORMALLY ACCEPTED (branch `stage11d`, parent `stage11c-closeout` @ `ac26780`).

Stage 11D is an additive economic layer over the preserved Stage 11B and 11C results. It does not change any of the following:

- a simulation engine: `feeder_opt`, `simulate`, `optimiser`, `realdt`, `choice_sim`, `city_*`, `grid_reliability`;
- the prototype pitch economics in `mv.py` and `economics.py`, which are legacy and are not imported;
- any Stage 11B or 11C source file, test or result.

It is a **Delhi-contextualised synthetic city simulation**, not a validated digital twin of TPDDL's network.

## Data flow

```text
results/stage11c_final/*.json  ──(git-blob check vs ac26780)──┐
results/stage11/reliability/*.json ───────────────────────────┤
                                                              ▼
tools/econ_export.py  re-runs the UNCHANGED Stage 11C policy ─► hash gate: every case must reproduce the committed
  (CaptureRun = ChoiceRun + read-only observation hook)          canonical hash; attribution rows must match
        │  writes AGGREGATES ONLY (no per-home bills or energy arrays, no IEX curve)
        ▼
results/stage11d/inputs/{E1_unmanaged,E2_sites_no_bess,E3_sites_with_bess,C1_p00..C4}.json + export_manifest.json
        │
        ▼
suryasetu/econ/inputs.py   EconomicInputs: hash-verified access; same schema can later take 11E event outputs
        │
        ├─ physical.py      decomposition D/I/S/N, inventory-adjusted net change, components, residual, network
        ├─ tariffs.py       retail tariffs (RETAIL_TARIFF) vs procurement bases P-FLAT / P-TOD / P-IEX (internal)
        ├─ flows.py         typed Flow (RESOURCE | TRANSFER), FlowBook, party and society projections
        ├─ ledgers.py       evaluate_normal / evaluate_reliability -> flows -> customer / DISCOM / society
        ├─ bess.py          route A (utility capex) / route B (contract); throughput wear
        ├─ programme.py     device, installation, enrolment, gateway, platform, M&V, comms (ASSUMED ranges)
        ├─ emissions.py     one grid factor per run (CEA v21), DG from litres; no carbon price
        ├─ reliability_value.py  physical-first; household VoLL only (HYPOTHETICAL); critical never monetised
        ├─ capacity.py      NOT_ASSESSED without a reinforcement plan
        ├─ appraisal.py     NPV/BCR/payback/CRF maths + gate (NOT_COMPUTED) + break-even thresholds
        ├─ sensitivity.py   OAT, tornado, joint cases, spread threshold (deterministic)
        ├─ reconcile.py     the 15 accounting checks
        ├─ schema.py        output schema 11D-1.0, privacy scan, 11G rows
        └─ city_context.py  Delhi Real-World Context Pack (separate layer)
        ▼
tools/econ_run.py ─► results/stage11d/{scenarios,context,reports,audits}/, manifest.json, econ_11g.json
                     results/stage11d/internal/ (P-IEX, gitignored)
tools/econ_audit.py, tools/city_context_audit.py ─► results/stage11d/audits/
tools/econ_report.py ─► docs/STAGE11D_ECONOMIC_REPORT.md
```

## Registers

| File | Content |
|---|---|
| `data/catalogue/ECONOMIC_PARAMETERS.csv` | 42 typed parameters. Each has a unit, currency, reference year, low/base/high, sources, class, confidence and risk bearer. |
| `data/catalogue/CITY_CONTEXT_DATA_REGISTER.csv` | 17 Delhi context sources, using the required fields (access status, licence, redistribution, local path, checksum) |
| `data/catalogue/DATA_SOURCE_REGISTER.csv` | Appended with S11-D01..D13 and the DCX-* IDs |
| `data/catalogue/ASSUMPTIONS_REGISTER.csv` | Appended with A11-50..58 |
| `cities/economic_scenarios.json` | Normal-operation scenarios E2–E8 (E1 is the counterfactual) and reliability scenarios E9–E11, R2a, R2b, R3; price bases; tariff cases; ownership cases |

## Output schema (11D-1.0)

Every scenario JSON contains these sections:

- `metadata`, `scenario`, `counterfactual`, `physical`, `flows`;
- `customer_ledger`, `discom_ledger`, `society_ledger`;
- `reconciliation`, `appraisal`, `sensitivity`, `city_context`;
- `data_provenance`, `limitations`, `labels`.

Normal-operation files also carry a `variants` section with three named cases: TPDDL tariffs, customer-funded devices, and the contracted battery.

`manifest.json` records:

- the commit and branch;
- the parameter-file hash and the input-file hashes (each checked against the parent commit);
- the export manifest and its hash gate;
- source-data checksums;
- the price bases and licence flags;
- upstream acceptance status;
- the software environment;
- the hashes of all outputs.

`econ_11g.json` is the only Stage 11G deliverable. It is a flat, versioned row list that covers only the public price bases.

## Design rules

- **One effect, one flow.** Ledgers are projections of the flows. Transfers never reach society.
- **Retail tariffs and procurement prices are different types.** Using either in place of the other raises `TypeMismatch`.
- **Scenario-day values and annualised availability costs are separate temporal bases.** They are compared only through break-even thresholds.
- **Nothing is multiplied from one day to a year.** NPV, BCR and payback return `NOT_COMPUTED`, and capacity deferral returns `NOT_ASSESSED`.
- **Per-home quantities exist only in memory.** They exist inside the export and are written out only as distributions and cohorts with n ≥ 5.
- **P-IEX results are INTERNAL.** They are written to a gitignored directory, and a privacy scan rejects any public output that contains the curve.
