# Screenshot index

**Folder:** `docs/judge/screenshots/`
**Capture:** `python tools/judge_screenshots.py` against a server started with `--public-safe`.
**Viewport:** desktop 1,360 × 900 px. Files 18 and 19 are at 390 px (mobile). Files 05, 07 and 14 are full-page captures.
**Source:** all images are of the latest application on 8 December 2026. They show aggregates and modelled appliances
only. No recorded household series and no 15-minute IEX curve appears.

| File | Script step | Page | Active run | What it shows |
|---|---|---|---|---|
| `01_city_explorer.png` | 1–2 | Simulation Studio → City & Grid Explorer | `482bb8275807a2ff` (default standard run, before the demonstration) | Synthetic network map, "not actual DISCOM network" banner |
| `02_single_line_network.png` | 3 | City & Grid Explorer, single-line view | `482bb8275807a2ff` | Network hierarchy with loading |
| `03_dt02_selected.png` | 4 | City & Grid Explorer, DT-02 selected | `482bb8275807a2ff` | DT-02 path, loading, flexible resources below |
| `04_app_equipment.png` | 5 | Customer app → Equipment | `435bc0ee21aaf4c7` (Stage 13 plan) | Modelled household's appliances and constraints |
| `05_app_advice_before.png` | 6–8 | Customer app → Advice | `435bc0ee21aaf4c7` | AC and pump recommendations before the decision |
| `06_app_after_accept.png` | 9–12 | Customer app after Accept | `2bdbb2a7df23e367` (judge run) | Decision recorded, FEASIBLE, FDR-01 loading chart |
| `07_feasibility_plan.png` | 13 | Customer & plan → Feasibility & plan | `2bdbb2a7df23e367` | Ten checks and energy accounting |
| `08_market_procurement.png` | 14 | Renewable & market → B | `2bdbb2a7df23e367` | Market position, both benefit figures, trading profit not computed |
| `09_app_rewards.png` | 15 | Customer app → Rewards | `2bdbb2a7df23e367` | Verified kWh, reward, programme budget |
| `10_carbon.png` | 16 | Impact → Carbon & renewables | `2bdbb2a7df23e367` | Two carbon methods with opposite signs |
| `11_discom_r100.png` | 17 | DISCOM view, R100 | `2bdbb2a7df23e367` | No overload, headroom, procurement |
| `12_discom_r25.png` | 17 | DISCOM view, R25 | `2bdbb2a7df23e367` | FDR-01 overload 65.6 kWh |
| `13_discom_accept_fail.png` | 17 | DISCOM view, accept but fail | `2bdbb2a7df23e367` | FDR-01 overload 93.3 kWh; RTM backup |
| `14_non_delivery_table.png` | 18 | Renewable & market → E | `2bdbb2a7df23e367` | Eleven delivery scenarios |
| `15_grid_reliability.png` | supplementary | Simulation Studio → Grid Reliability | `2bdbb2a7df23e367` | FDR-01 at its limit (not overloaded); 0 overloaded intervals; hospital transfer feasible |
| `16_energy_impact.png` | supplementary | Impact → Energy | `2bdbb2a7df23e367` | Shifted vs net energy |
| `17_pitch_vs_evidence.png` | supplementary | Impact → Original pitch vs evidence | `2bdbb2a7df23e367` | Pitch figures beside the evidence, in separate columns |
| `18_mobile_customer_app.png` | mobile | Customer app at 390 px | `2bdbb2a7df23e367` | Mobile layout |
| `19_mobile_discom.png` | mobile | DISCOM view at 390 px | `2bdbb2a7df23e367` | Mobile layout |

Every page captured after the decision (files 06–19) reads the judge run `2bdbb2a7df23e367`.

**Older screenshot folders.**
- `docs/product_screenshots/` and `docs/fullsite_screenshots/` are dated records of earlier stages.
- Stage 13 images 70, 71, 76 and 78 predate the AT LIMIT label fix (FDR-01 at 100 % was then coloured as an overload).
- The deck and the judge pack use this folder only.
