# SuryaSetu full-site demonstrator — slide tables

_FULL-SITE DEMONSTRATOR IMPLEMENTED - MODEL RESULTS GENERATED - READY FOR REVIEW. One reference day (load 2020-06-20, IEX DAM 2025-06-20, non-contemporaneous). Representative synthetic network, not TPDDL. Participation values are ASSUMED_SCENARIO inputs. Modelled procurement-cost reduction is not profit or realised savings; society and DISCOM views are upper bounds (facility programme costs NOT_COMPUTED)._

## Presets (P-DAM, cost objective)

| Preset | Shifted kWh | Added 09–17 | Removed 18–23 | Net kWh | Evening peak kW | Day peak kW | Procurement reduction ₹/day | Society (UB) ₹/day-eq. | DISCOM (UB) ₹/day-eq. | Overload kWh |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Unmanaged baseline | 0 | 0 | 0 | 0.0 | 1,776→1,776 | 1,776→1,776 | 0 | 0 | 0 | 93.3 |
| Residential only | 181 | 118 | 72 | 22.3 | 1,776→1,765 | 1,776→1,765 | 372 | -814 | -827 | 12.5 |
| Facilities only | 1,444 | 914 | 737 | 0.0 | 1,776→1,609 | 1,776→1,669 | 3,778 | 3,778 | 1,716 | 93.3 |
| Low mixed participation | 1,169 | 782 | 627 | 40.6 | 1,776→1,660 | 1,776→1,660 | 3,529 | -1,675 | -2,726 | 58.3 |
| Base mixed participation | 1,717 | 1,185 | 952 | 58.1 | 1,776→1,627 | 1,776→1,879 | 5,076 | -379 | -2,117 | 29.3 |
| High mixed participation | 2,615 | 1,607 | 1,387 | 49.7 | 1,776→1,678 | 1,776→2,032 | 7,273 | 1,476 | -1,148 | 9.7 |
| Residential-led | 1,124 | 715 | 587 | 49.2 | 1,776→1,676 | 1,776→1,676 | 3,317 | -2,593 | -3,378 | 4.8 |
| Industry-led | 1,752 | 1,321 | 1,021 | 40.6 | 1,776→1,580 | 1,776→1,714 | 5,330 | 126 | -2,384 | 58.3 |
| Maximum feasible | 3,283 | 1,792 | 1,694 | 52.7 | 1,776→1,686 | 1,776→2,060 | 8,536 | 2,374 | -731 | 0.0 |

## Segment contribution — base mixed participation

| Segment | Participation | Shifted kWh | Added 09–17 | Removed 18–23 | Net kWh | Procurement ₹ |
|---|---|---:|---:|---:|---:|---:|
| residential | {"eligible_homes": 234, "enrolled_homes": 94, "device_categories": ["ac", "ev", "pump"], "enrolled_devices": 175, "enrolled_by_kind": {"ac": 71, "pump": 78, "ev": 26}} | 113.0 | 79.2 | 46.7 | 33.5 | 200 |
| hospital | {"share_pct": 40.0, "participating_max_up_kw": 62.05907482993197, "participating_max_down_kw": 43.54092517006802} | 170.0 | 105.5 | 32.0 | -0.0 | 215 |
| industrial | {"share_pct": 40.0, "participating_max_up_kw": 76.0, "participating_max_down_kw": 88.0} | 593.6 | 492.5 | 311.0 | 0.0 | 1,525 |
| commercial | {"share_pct": 50.0, "participating_max_up_kw": 92.87722222222223, "participating_max_down_kw": 96.12277777777777} | 289.0 | 155.5 | 57.3 | 0.0 | 291 |
| water | {"share_pct": 60.0, "participating_max_up_kw": 90.0, "participating_max_down_kw": 90.0} | 427.5 | 279.5 | 112.5 | 0.0 | 542 |
| ev_depot | {"eligible_vehicles": 16, "enrolled_vehicles": 8, "present_09_17": 0} | 528.5 | 0.0 | 236.0 | 0.0 | 936 |
| bess | {"share_pct": 100.0, "participating_max_up_kw": 250.0, "participating_max_down_kw": 250.0} | 228.0 | 252.6 | 228.0 | 24.6 | 1,367 |

## Sensitivity (base mixed unless stated)

| Case | Procurement reduction ₹/day | Society (UB) | DISCOM (UB) | Shifted kWh | Net kWh | Day peak kW |
|---|---:|---:|---:|---:|---:|---:|
| Base mixed, P-TOD | 1,664 | -3,791 | -5,921 | 1,312 | 27.8 | 1,913 |
| Base mixed, P-FLAT | -110 | -5,565 | -4,980 | 817 | 25.9 | 1,929 |
| Base mixed, P-GDAM | 4,783 | -672 | -2,631 | 2,133 | 78.4 | 1,944 |
| Base mixed, P-RTM | 3,010 | -2,445 | -3,667 | 1,923 | 43.9 | 1,927 |
| Base mixed, objective peak | 2,686 | -2,769 | -3,931 | 1,631 | 65.5 | 1,444 |
| Base mixed, objective balanced | 5,072 | -383 | -2,120 | 1,717 | 58.1 | 1,776 |
| Base mixed, residential 0 % | 4,875 | 375 | -1,470 | 1,617 | 24.6 | 1,864 |
| Base mixed, residential 25 % | 5,024 | -237 | -2,023 | 1,686 | 44.7 | 1,873 |
| Base mixed, residential 50 % | 5,166 | -411 | -2,235 | 1,753 | 47.4 | 1,885 |
| Base mixed, residential 75 % | 5,345 | -507 | -2,385 | 1,813 | 49.0 | 1,892 |
| Base mixed, residential 100 % | 5,525 | -636 | -2,556 | 1,871 | 52.7 | 1,915 |
| Base mixed, PV 50 % | 5,076 | -379 | -2,117 | 1,717 | 58.1 | 1,977 |
| Maximum feasible without household AC | 8,445 | 2,734 | -507 | 3,210 | 25.5 | 2,036 |
