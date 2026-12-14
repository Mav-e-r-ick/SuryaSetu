# User guide

This guide explains how to start the SuryaSetu website and use each area. For a scripted judge demonstration, use
`docs/judge/JUDGE_DEMO_SCRIPT.md`.

## 1. Start the website

```bash
pip install -r requirements.txt          # Python 3.10 or newer
bash data/fetch_data.sh                  # public data into data/external/ (not redistributed)
python tools/fullsite_serve.py --public-safe
```

Open http://127.0.0.1:8095. The server builds the model in about 5 seconds. Keep the terminal open; closing it stops
the server. The site runs on this computer only and sends nothing elsewhere.

- `--public-safe` withholds the single recorded household's series and bill. Use it for any audience outside the team.
- `--port 8096` uses another port.

On Windows without bash, run the three `git clone` commands in `data/fetch_data.sh` by hand inside `data/external/`.

## 2. Two datasets, one site

The **Site** selector at the top right switches the Operations pages between:

| Dataset | Use |
|---|---|
| Original transformer replay — DT #4417 | Recorded prototype run of October 2026: 251 modelled homes, 19 June 2020. Read-only. |
| Full-site planning network — synthetic distribution system | Every other area. Each configuration is optimised live. |

The two are never combined. The status chip shows which one a page is using: "RECORDED RUN · replay" or "LIVE
BACKEND".

## 3. Areas

| Area | Pages | Use it to |
|---|---|---|
| Operations | Overview, Transformer, Customer, DISCOM, Field team | See a transformer's day, a customer view, a DISCOM fleet view and field work orders, for either dataset |
| Simulation Studio | City & Grid Explorer, Price & Load Explorer, Simulation Studio, Market & Financial Value, Grid Reliability & Operations | Explore the synthetic network, run scenarios, inspect assets, prices, reliability and restoration |
| Flexibility planner | 1 Site overview → 5 Scenario comparison | Configure participation and devices, run the optimiser, read results, download files, compare runs |
| Impact & performance | Energy, Network, Economic, Customer, Carbon & renewables, Original pitch vs evidence | Read the impact of the active run, and compare the original pitch figures with the evidence |
| Renewable & market | A utilisation, B procurement, C flexibility vs BESS, D adoption and incentives, E delivery risk | Market position (DAM, G-DAM, RTM), renewable absorption, battery comparison, incentive budget, non-delivery |
| Customer & plan | Customer app (modelled), Feasibility & plan, DISCOM view | Make customer decisions, check the ten feasibility checks, see the DISCOM's planning view |
| Verification & evidence | Verification, Data & provenance, Assumptions & limitations, Protocols & integration | Check reconciliation identities, sources, limitations and integration status |

## 4. The active run

- Every full-site page reads the **active run**, shown in the context bar with its name and run ID.
- A run ID is a hash of the configuration: the same settings always give the same ID and result.
- Customer decisions in the customer app are part of the configuration, so accepting or declining creates a new run.
- To change the scenario, use the Flexibility planner (2 · configuration → 3 · run) or Simulation Studio.

## 5. Customer app

1. **Home:** modelled appliance energy, eligible equipment and participation status.
2. **Equipment:** rating, energy, normal time, required duration, permitted window and constraints for each appliance.
3. **Advice:** original vs recommended time, energy, price, local solar, bill effect, expected reward and the network
   reason. Choose Accept, Decline, Leave unanswered, or another permitted time.
4. **Rewards:** verified kWh, reward and the programme budget for the selected delivery scenario.

If the active run is a standard-mode run, the app offers **Start Stage 13 plan**, which runs the feasibility-first
demonstration configuration.

## 6. Downloads

Flexibility planner → 4 · Results & economics offers JSON, interval CSV, summary CSV and a markdown report for the active
run. Interval files contain network-level and segment-level series only; household series are not exported.

## 7. Troubleshooting

| Symptom | Action |
|---|---|
| "can't connect" in the browser | Wait 10 seconds after start-up and refresh |
| A page says "could not render" | Check the terminal for the error; confirm `data/external/` is complete |
| Old values on a page | Check the run ID in the context bar; pages are keyed by run ID |
| Port in use | Start with `--port 8096` |
