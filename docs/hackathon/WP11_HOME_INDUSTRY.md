# WP11: a home and a plant to the same real-proof standard

**SYNTHETIC SITE · REAL TARIFF · SIMULATED EXECUTION.**

The Business screens now work for one home and one plant, next to the ten malls:
- **SITE-035** is a home with an EV charger, a 3-phase connection and a 12 kW sanctioned load. It has no solar and no battery.
- **SITE-300** is a fertiliser plant: about 11.6 MW of process load, 7.5 MWp of solar and a 400 kW packing line.

Both are Surya300 sites, used read-only. Both are billed under the same official order as the malls.

## Tariffs (REAL_PUBLIC)

Both tariffs come from MERC Case No. 210 of 2024 (TPC-D, FY2025-26), the same PDF and sha256 as HT II.

| Tariff | File | Rules from the order | Reference bill, reproduced to the paisa |
|---|---|---|---|
| LT I (B) Residential, 3-phase | `data/tariffs/MH_TPC-D_LT-I-B-Residential_FY2025-26.json` | Telescopic slabs 0-100 / 101-300 / 301-500 / >500 kWh at ₹2.00 / 5.20 / 10.79 / 11.79 (p. 300). Wheeling ₹2.76/kWh. Solar-hours rebate ₹0.50/kWh 09:00-17:00 with a smart meter, and no evening surcharge (p. 301). Fixed ₹160, plus ₹250 per 10 kW above 10 kW (p. 301 note a). | July 2025, 0.75 kW flat, 12 kW sanctioned: **₹5,938.90** |
| HT I Industry | `data/tariffs/MH_TPC-D_HT-I-Industry_FY2025-26.json` | ₹6.11/kVAh energy, ₹0.78 wheeling, ₹400/kVA demand (p. 316). ToD as HT II (p. 317). Billing-demand and load-factor rules (pp. 331-334). Bulk-consumption rebate 0 / 2 / 1.5 / 1 % (p. 330, A-TAR-13). | October 2025, 13,000 kVA contract: **₹5,40,41,199.40** |

The engine gained three rule types, each tested:
- monthly slab tariffs with part-month proration;
- a flat per-unit ToD adjustment;
- the reverse-telescopic bulk rebate.

The tests are in `tests/test_tariff_home_industry.py`. Assumptions A-TAR-10 … 14 are in the register.

## What is planned

Only the package's own eligible job is planned (A-BT-17). Every device the package locks stays in the metered base load.

- **Home:** the EV charge. Its usual start is 18:00 for 2 h at 3.3 kW, on 73 % of days. The car plugs in at 10:00 and must be charged by 08:00.
- **Plant:** the 2-hour packing run at 400 kW, every day. Its usual start is 18:00. The package's window allows a start between 10:00 and 14:00, and the product buffers stay within 388–676 t for any start in it (A-BT-18).

Both go through the one site optimiser (`core/site_optimiser.py` → `product/planner.py`), as block jobs.

## The 12-month backtests

The reporting year is April 2025 to March 2026, against a baseline year of April 2024 to March 2025. The load is drawn from the package's one-year volume set by season and day type (A-BT-15), and the job runs on the package's own days (A-BT-16).

| | Home SITE-035 (`BT-36436E429477`) | Plant SITE-300 (`BT-598CF68BEAAF`) |
|---|---|---|
| Baseline bill, year | ₹77,862 | ₹70.31 crore |
| Simulated true saving | ₹924 (1.19 %), all from the solar-hours rebate | ₹26.83 lakh (0.38 %): demand ₹19.50 lakh, ToD ₹7.43 lakh, bulk rebate −₹0.10 lakh |
| Package's cost of moving the job | ₹277 (₹0.15/kWh moved) | ₹2.92 lakh (₹1.0/kWh moved) |
| Saving net of that cost | ₹647 | ₹23.91 lakh |
| Whole-meter M&V (Option C), P10 / P50 / P90 | −₹4,668 / −₹2,487 / −₹223: **cannot verify** (warning raised) | ₹19.68 / ₹22.22 / ₹24.79 lakh: ranges **too narrow** (4 of 12 monthly placebo ranges contain zero; warning raised) |
| Device-meter M&V (Option B), P10 / P50 / P90 | ₹916 / ₹924 / ₹931 | ₹26.59 / ₹26.84 / ₹27.03 lakh |
| Shifted energy (never called saved) | 1,848 kWh | 292,000 kWh |
| Net import avoided; CO₂ | 0 kWh; 0 t | 0 kWh; 0 t |
| Plans | 280 job days all feasible, 85 days without a job | 365 of 365 feasible |
| Placebo test; ledger | passed; balanced | passed; balanced |

How to read the table:
- **Small savings.** Moving one job in time saves little on these two sites:
  - The home's only lever is the ₹0.50/kWh rebate. Its usual evening charge carries no surcharge.
  - The plant's packing run is 400 kW out of 11.6 MW. Its saving is mostly the 417 kVA of peak demand it stops adding at 18:00.
- **Whole-meter verification.** A whole-meter model cannot see a 1 % effect on a home whose daily meter error is about 20 %, so the report says so instead of claiming a range.
- **Device-meter verification.** The verification a pilot would run is on the charger's own meter (OCPP MeterValues) or the packing line's sub-meter: IPMVP Option B (A-BT-19). In this simulation it recovers the simulated truth by construction, because the rest of the load is the same in both twins. It is a method, not independent evidence.

The full reports are [BACKTEST_HOME.md](BACKTEST_HOME.md) and [BACKTEST_INDUSTRY.md](BACKTEST_INDUSTRY.md), both generated.

Reproduce:

```
py -3 tools/backtest_year.py --site SITE-035 --year 2025
py -3 tools/backtest_year.py --site SITE-300 --year 2025
```

## Screens and roles

Business screens:
- **Picker:** a Site menu covers the ten malls, the home and the plant.
- **Bill check:** uses each site's own tariff and its own reference bill.
- **Tomorrow's plan:** plans only the eligible job.
- **Approvals:**
  - the home's EV charge goes out as an OCPP 1.6J charging profile;
  - the plant's packing run becomes an audited **operator instruction**. SuryaSetu sends no command, because this build has no PLC protocol.
- **Savings:** shows the whole-meter range, its warnings and the device-meter result side by side.

Roles (WP9 rules kept):
- `home035` (residential) and `plant300` (industrial) each reach only their own site.
- The admin reads the plant but never the home.
- A household never opens through a business account or the admin.

Tests: `tests/test_business_home_industry.py`.
