# City PoC: demo checklist

Work through this before any external demonstration. Every item should either be ticked or carry a note.

## Before the demo (repository)

- [ ] On branch `city-poc` with a clean working tree (`git status`).
- [ ] `python -m pytest -q tests` passes. Run `tests`, never the repository root, because `data/external` has its own tests.
- [ ] `python tools/city_adapter_check.py` writes `results/city/adapter_check.json` with `"pass": true` (about 7 minutes).
- [ ] `python tools/city_run.py` writes `results/city/S1_head.json`, `S2_local.json`, `S3_insufficient.json` and `summary.json` (about 30–40 minutes on 2 cores).
- [ ] `python tools/engine1_household_impact.py --quick` writes `results/city/engine1_household_impact.json` (about 3–5 minutes).
- [ ] `python dashboard/build_city.py` writes `dashboard/city.html`. Open it offline and check that the provenance line shows the commit.
- [ ] Engine 1 still works:
  - `python run_prototype.py --stage demo --quick --out <scratch dir>` completes;
  - `uvicorn suryasetu.api:app --port 8090` serves `/v1/der-groups`;
  - `python dashboard/build.py` builds the Engine 1 console.
- [ ] Do **not** run the demo stage without `--out`: it overwrites tracked `results/`.

## What to show

1. **Engine 2 inside the city.** The FDR-01 adapter is bit-identical to the standalone Stage 4B runs (dashboard footer, `adapter_check.json`).
2. **Network hierarchy** (panel 2): substation → three primary feeders → transformers and HT connection → sites. FDR-01 is one branch with its own limits.
3. **Constraint identification** (panel 5) and **only electrically relevant flexibility** (panel 6). For example, hospital and depot flexibility does not count against PF-1.
4. **Five-way comparison** (panel 7), with customer outcomes in the same row as network outcomes.
5. **A binding case**:
   - S1: the FDR-01 head and the city limits bind;
   - S2: local transformers bind.
6. **Insufficient flexibility** (S3): the residual overload is reported and the planned infeasible energy shown. No service constraint is relaxed.
7. **Customer impact.** Household bill-change distribution, worse-off counts, EV and fleet readiness, comfort, and sector service protection.

## What to say, and what not to say

Say:
- the city and every sector site are synthetic, with assumed parameters;
- residential uses real meters, repeated, with modelled devices;
- the model is active power only;
- execution is simulated;
- it covers one representative day and three scenarios.

Do not say:
- that it is deployed, live, field-validated, or integrated with SCADA, chargers or plants;
- that voltage feasibility or power flow has been validated;
- that it delivers real savings for industry or the city;
- that results are statistically significant;
- that Stage 4D is accepted or Stage 4E is complete.

Always state:
- the charger fail-safe is **not implemented**;
- comfort caps are targets, not hard limits;
- whenever peak reduction is shown, the worse-off households are shown with it.

## Data handling

- Do not share `results/feeder_cache`, `results/lake`, `data/external`, the IEX raw data or any meter-level series.
- `results/city/*.json` contains feeder-level aggregates and synthetic sector data only. Check the CEEW licence before sharing outside the team.
