"""
Level A (national / state) renewable curtailment context, the source register and the data-readiness matrix.

Three levels are kept apart everywhere in this layer:
  A  national / state curtailment            - published period totals only; NEVER inserted into the city simulation
  B  renewable energy scheduled or accessible to the market participant (contracted RE, G-DAM)
  C  local rooftop PV and local distribution demand (the synthetic full-site network)
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
GRID15 = ROOT / "data/external/krish-exe_Indian-Energy-Generation-Observatory/dashboard/data/downloads/grid_15min.parquet"

# ---------------------------------------------------------------------------------------------------------- level A
CREA = dict(
    id="SRC-CREA-Q2FY27",
    publisher="Centre for Research on Energy and Clean Air (CREA)",
    title="Quarterly energy snapshot for India: Q2 2026-27",
    url="https://energyandcleanair.org/quarterly-energy-snapshot-for-india-q2-2026-27/",
    pdf="https://energyandcleanair.org/wp/wp-content/uploads/2026/10/CREA_India-Energy-Snapshot-Q2-2026.pdf",
    publication_date="2026-10-12",
    period="July-August 2026 (two months of Q2 FY2026-27; 62 days)",
    region="All-India",
    underlying_sources="GRID-INDIA, Central Electricity Authority (CEA), National Power Portal (NPP) (as stated by CREA)",
    resolution="Two-month period total (no daily, hourly, state or plant breakdown published)",
    unit="MU (million kWh)",
    licence="Not stated; page carries '(c) CREA 2026'. Cited figures only; nothing redistributed.",
    preprocessing="None. Daily average = period total / 62 days (arithmetic by SuryaSetu).",
    limitations=("Period total only; no interval profile; curtailment definition and measurement method not "
                 "described in the snapshot; page text labels the period 'Q2 FY2026' while the report is Q2 FY2026-27; "
                 "national, not specific to any DISCOM, state or to the synthetic network."),
    verified="Text checked against the CREA web page and PDF on 2026-12-06",
    quote="During July and August of Q2 FY2026, approximately 1835 million units (MU) of [renewable] generation was "
          "curtailed (1462 MU solar and 373 MU wind).",
    solar_mu=1462.0, wind_mu=373.0, combined_mu=1835.0, days=62)

DISPLAY_TEXT = ("Approximately 23.6 MU/day of solar curtailment on average during July–August 2026, "
                "based on the reported two-month total.")
LEVEL_A_LABELS = ["India-wide", "July–August 2026", "daily figure calculated from the period total",
                  "not specific to the synthetic network", "not an hourly curtailment series"]


@lru_cache(maxsize=1)
def _grid_julaug():
    import pandas as pd
    g = pd.read_parquet(GRID15, columns=["date", "time", "solar_mw", "wind_mw"])
    s = g[(g.date >= "2026-07-01") & (g.date <= "2026-08-31")].copy()
    s["hour"] = s.time.str.slice(0, 2).astype(int)
    hourly = s.groupby("hour").solar_mw.mean()
    return dict(n_intervals=int(len(s)), complete=bool(len(s) == 62 * 96),
                solar_mu=float(s.solar_mw.sum() * 0.25 / 1000.0), wind_mu=float(s.wind_mw.sum() * 0.25 / 1000.0),
                hourly_solar_mw=[round(float(hourly.get(h, 0.0)), 0) for h in range(24)])


def national_context():
    c = CREA
    d = c["days"]
    out = dict(level="A", source=c, display_text=DISPLAY_TEXT, labels=LEVEL_A_LABELS,
               evidence="REAL — OFFICIAL STATISTICS (published period total, secondary compilation by CREA)",
               period_totals_mu=dict(solar=c["solar_mu"], wind=c["wind_mu"], combined=c["combined_mu"]),
               daily_average_mu=dict(solar=round(c["solar_mu"] / d, 2), wind=round(c["wind_mu"] / d, 2),
                                     combined=round(c["combined_mu"] / d, 2)),
               daily_average_method="period total / 62 days (1 July - 31 August 2026); NOT an observed daily series",
               reconciliation=dict(solar_plus_wind_mu=c["solar_mu"] + c["wind_mu"], combined_reported_mu=c["combined_mu"],
                                   reconciles=abs(c["solar_mu"] + c["wind_mu"] - c["combined_mu"]) < 1e-9),
               interval_profile="NOT AVAILABLE — no hourly or 15-minute curtailment series has been published or "
                                "obtained; no curtailment time pattern is shown or assumed",
               used_in_city_simulation=False)
    try:
        g = _grid_julaug()
        share = c["solar_mu"] / (g["solar_mu"] + c["solar_mu"])
        out["grid_india_generation"] = dict(
            evidence="REAL — MEASURED (Grid-India 15-min all-India power supply position, via the Indian Energy "
                     "Generation Observatory archive)",
            period="2026-07-01 to 2026-08-31", intervals=g["n_intervals"], complete=g["complete"],
            solar_generation_mu=round(g["solar_mu"], 0), wind_generation_mu=round(g["wind_mu"], 0),
            hourly_mean_solar_mw=g["hourly_solar_mw"],
            note="GENERATION that was delivered, not curtailment. The hourly profile shows when national solar is "
                 "available; it says nothing about when curtailment happened.")
        out["derived_indicator"] = dict(
            solar_curtailment_share_pct=round(100 * share, 2),
            formula="CREA curtailed solar / (Grid-India delivered solar + CREA curtailed solar), Jul-Aug 2026",
            evidence="MODELLED FROM REAL INPUTS (two independent sources combined by SuryaSetu; not published by CREA; "
                     "scope of the two sources may differ)")
    except Exception as e:                                           # pragma: no cover - data file absent
        out["grid_india_generation"] = dict(status="NOT AVAILABLE", reason=str(e)[:120])
    return out


# ---------------------------------------------------------------------------------------------------------- register
FIELDS = ("id", "publisher", "title", "url", "publication_date", "period", "region", "underlying_sources",
          "resolution", "unit", "licence", "preprocessing", "limitations")


def register():
    """Renewable availability, curtailment and market data sources actually used by this layer."""
    rows = [{k: CREA.get(k, "") for k in FIELDS} | dict(level="A", status="USED (display only)")]
    rows.append(dict(
        id="SRC-GRIDINDIA-PSP15", level="A", status="USED (generation context only)",
        publisher="Grid Controller of India (GRID-INDIA) daily PSP, archived by the Indian Energy Generation Observatory "
                  "(github.com/krish-exe)",
        title="All-India 15-minute generation by source (grid_15min.parquet)", url="https://grid-india.in/",
        publication_date="archive snapshot in repository (data to 2026-10-12)", period="2025-10-13 to 2026-10-12",
        region="All-India", underlying_sources="GRID-INDIA power supply position reports", resolution="15 minutes",
        unit="MW", licence="Public reports; archive licence per upstream repository (not re-verified)",
        preprocessing="Interval energy = MW x 0.25 h; period sums; hourly means",
        limitations="Delivered generation only; no curtailment, schedule or availability columns; storage columns "
                    "sparse"))
    rows.append(dict(
        id="SRC-IEX-MCPMCV", level="B", status="USED (2025-06-20 prices and cleared volumes; internal curves)",
        publisher="Indian Energy Exchange (IEX), compiled by the iexinsider repository",
        title="IEX DAM, G-DAM, RTM 15-min MCP, MCV, purchase and sell bids (IEX_Market_Data.csv)",
        url="https://www.iexindia.com/market-data", publication_date="compiled to 2025-10-01",
        period="2023-01-01 to 2025-10-01", region="All-India exchange (unconstrained MCP)",
        underlying_sources="IEX market snapshot", resolution="15 minutes", unit="Rs/kWh; GW",
        licence="Exchange data; redistribution terms not verified — curves stay internal, hourly means only",
        preprocessing="One day (2025-06-20) replayed against the 2020-06-20 synthetic load (NON-CONTEMPORANEOUS)",
        limitations="G-DAM is not split into solar / non-solar / hydro; no area-clearing prices; exchange-wide "
                    "volumes, not a DISCOM's own cleared quantity"))
    rows.append(dict(
        id="SRC-NASA-POWER", level="C", status="USED (local PV shape)", publisher="NASA POWER",
        title="Hourly irradiance (Bareilly / Mathura 2020) driving synthetic rooftop PV",
        url="https://power.larc.nasa.gov/", publication_date="reanalysis", period="2020", region="Uttar Pradesh sites",
        underlying_sources="MERRA-2 / CERES reanalysis", resolution="hourly -> 15 min", unit="W/m2 -> kW",
        licence="NASA open data", preprocessing="PV capacity per bus is SYNTHETIC / ASSUMED",
        limitations="Reanalysis, not a metered PV output; local, not grid-scale renewables"))
    rows.append(dict(
        id="SRC-IEX-PRODUCTS", level="B", status="USED (market rule documentation)", publisher="IEX",
        title="Products: DAM, G-DAM, RTM", url="https://www.iexindia.com/products/",
        publication_date="web page (retrieved 2026)", period="current rules", region="-",
        underlying_sources="IEX", resolution="-", unit="-", licence="cited",
        preprocessing="-", limitations="Process timelines partly published as images; rules can change"))
    rows.append(dict(
        id="SRC-CERC-CEILING", level="B", status="USED (price-stress ceiling)",
        publisher="CERC order (reported by Power Line, 2026-02-08)",
        title="Price ceiling Rs 10/kWh in DAM and RTM from 4 April 2023 (HP-DAM Rs 20/kWh)",
        url="https://powerline.net.in/2026/02/08/electricity-price-volatility-strategies-to-stabilise-prices-in-indias-spot-electricity-market/",
        publication_date="2026-02-08", period="from 2023-04-04", region="All-India exchanges",
        underlying_sources="CERC orders", resolution="-", unit="Rs/kWh", licence="cited",
        preprocessing="-", limitations="Secondary report of the order; to be re-checked against the CERC order"))
    for sid, title, why in (
            ("GAP-CURT-INTERVAL", "Interval (15-min / hourly) curtailment by state, plant or pooling station",
             "Needed to say WHEN curtailment happens and whether a DISCOM could absorb it"),
            ("GAP-RE-SCHEDULE", "Scheduled vs. available vs. actual RE generation for contracted plants",
             "Needed to separate curtailment from forecast error"),
            ("GAP-PPA", "DISCOM PPA / contract portfolio, must-run status, take-or-pay and compensation clauses",
             "Needed for avoidability of contracted cost"),
            ("GAP-CLEARED", "The DISCOM's own DAM / G-DAM / RTM bids, cleared volumes, settlement and fees",
             "Needed for any realised procurement or trading result")):
        rows.append(dict(id=sid, level="A/B", status="NOT AVAILABLE", publisher="-", title=title, url="",
                         publication_date="", period="", region="", underlying_sources="", resolution="", unit="",
                         licence="", preprocessing="", limitations=why))
    return rows


# ---------------------------------------------------------------------------------------------------------- readiness
R = "REAL — MEASURED"
OFF = "REAL — OFFICIAL STATISTICS"
BEN = "REAL — INDUSTRY BENCHMARK"
MOD = "MODELLED FROM REAL INPUTS"
SYN = "SYNTHETIC / ASSUMED"
SCN = "ASSUMED SCENARIO"
NA = "NOT AVAILABLE"
NM = "NOT MODELLED"
NC = "NOT COMPUTED"

READINESS = [
    # area, item, status, what exists, consequence in the product
    ("Renewable", "National solar / wind curtailment (period total)", OFF,
     "CREA Q2 FY2026-27: 1,462 MU solar, 373 MU wind, Jul–Aug 2026", "Shown as level-A context only"),
    ("Renewable", "Interval curtailment profile (national, state, plant)", NA, "—",
     "No curtailment timing; 'avoided curtailment' cannot be evidenced"),
    ("Renewable", "All-India delivered generation by source, 15 min", R, "Grid-India PSP archive, Oct 2025–Oct 2026",
     "Availability context; time-specific carbon intensity"),
    ("Renewable", "Contracted RE schedule of the DISCOM", NA, "—",
     "Level B uses an ASSUMED SCENARIO contracted portfolio (configurable)"),
    ("Renewable", "Local rooftop PV output", MOD, "NASA POWER irradiance x synthetic capacities",
     "Level C absorption computed per interval"),
    ("Market", "DAM / G-DAM / RTM clearing prices, 15 min", R, "IEX 2023–2025 (2025-06-20 used; curves internal)",
     "Position costing at market prices of a replay day (non-contemporaneous)"),
    ("Market", "Exchange-wide cleared volumes (MCV), bids", R, "IEX MCV, purchase / sell bids", "Liquidity context only"),
    ("Market", "G-DAM category split (solar / non-solar / hydro)", NA, "—",
     "G-DAM position categorised by time of day as an ASSUMED SCENARIO"),
    ("Market", "DISCOM's own bids, clearing, settlement, fees, deviation charges", NA, "—",
     "Trading profit and realised procurement saving NOT COMPUTED"),
    ("Market", "Price ceilings (Rs 10/kWh DAM and RTM)", OFF, "CERC order (via Power Line)", "Price-stress cap"),
    ("Supply portfolio", "PPAs, must-run, take-or-pay, compensation", NA, "—",
     "Contracted energy treated as unavoidable by default; avoidability is a scenario parameter"),
    ("Supply portfolio", "Contracted cost (Rs/kWh) by source", NA, "—",
     "Contracted cost cancels between cases; never counted as a saving"),
    ("Customer", "Household appliance inventory, availability", SYN, "Stage 11C synthetic city (408 homes, 480 devices)",
     "Participation scenarios"),
    ("Customer", "Observed DR response, opt-in, opt-out, complaints", NA, "—",
     "Non-delivery shown as explicit scenarios; no response probabilities"),
    ("Customer", "Incentive levels and programme costs", BEN + " / " + SYN,
     "TPDDL BDR benchmark (Rs 5/kWh, not re-verified); device and programme costs assumed", "Configurable budget rule"),
    ("Storage", "BESS capex, O&M, life, cycles", BEN, "IEEFA-JMK USD 115/kWh, 1.5 % O&M, 6,300 EFC, 12 y",
     "Daily-equivalent cost bands; NPV / IRR / payback NOT COMPUTED"),
    ("Storage", "Distribution premium, augmentation", SYN, "x1.3–2.2 premium, 0–20 % augmentation", "Kept visible"),
    ("Storage", "BESS sizing optimisation", NM, "Fixed 600 kWh / 250 kW", "Remaining storage requirement NOT COMPUTED"),
    ("Network", "Full-site topology and ratings", SYN, "Stage 11E synthetic network (not TPDDL)", "Feasibility checks"),
    ("Network", "Reinforcement costs", NA, "—", "Capacity deferral NOT COMPUTED"),
]


def readiness():
    return [dict(area=a, item=i, status=s, exists=e, consequence=c) for a, i, s, e, c in READINESS]


MARKET_RULES = [
    dict(market="DAM", rule="Bidding 10:00–12:00 on day T for delivery on T+1; 96 fifteen-minute blocks; NLDC "
                            "corridor availability by 14:00", source="https://www.iexindia.com/products/"),
    dict(market="G-DAM", rule="Part of the Integrated Day-Ahead Market; separate categories for solar, non-solar and "
                              "hydro sellers; uncleared G-DAM bids may be carried forward to DAM (Order Carry Forward)",
         source="https://www.iexindia.com/products/green-day-ahead-market"),
    dict(market="RTM", rule="48 bidding sessions per day; bids can be revised until gate closure; delivery on T and T+1; "
                            "15-minute blocks", source="https://www.iexindia.com/products/"),
    dict(market="All", rule="Price ceiling Rs 10/kWh in DAM and RTM (from 4 April 2023); HP-DAM Rs 20/kWh",
         source="https://powerline.net.in/2026/02/08/electricity-price-volatility-strategies-to-stabilise-prices-"
                "in-indias-spot-electricity-market/"),
]
