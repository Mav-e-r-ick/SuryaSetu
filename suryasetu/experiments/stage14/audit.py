"""
Stage 14 audit: dataset inventory, search for a physical transformer, data-situation category, and an indicative
voltage co-movement analysis.

Category definitions (brief section 3):
  A  transformer identified, meters mapped, transformer readings available
  B  transformer identified, meters mapped, no transformer-side readings
  C  historical household readings, transformer association unknown
  D  only representative household profiles and assumed transformer parameters
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as D

ROOT = D.ROOT
TOKENS = re.compile(r"(transformer|\bdt[_ -]?id\b|feeder|substation|\bdtr\b|consumer_index|connection_id)", re.I)

INVENTORY = [
    dict(dataset="CEEW household smart-meter data (third-party 15-min resample)",
         source="CEEW, 'High frequency smart meter data from two districts in India (Mathura and Bareilly)', Harvard "
                "Dataverse doi:10.7910/DVN/GOCHJH; copy processed by github.com/MYTH-09/IEMS_CC "
                "(data/processed/meters_15min.parquet). Original 3-min raw files are NOT in the repository.",
         geography="Mathura and Bareilly districts, Uttar Pradesh (two cities about 200 km apart)",
         period="Mathura 2019-05-01 to 2020-12-31; Bareilly 2020-01-01 to 2021-10-31 (2020 used: 84 meters)",
         resolution="15 min (resampled by the third party from 3-min readings)",
         households="84 distinct meters in 2020 (Mathura 38, Bareilly 46); 93 meters described by CEEW for 2019",
         household_mapping="NONE: no transformer, feeder, pole or connection identifiers",
         transformer_data="NONE",
         units="energy_kwh per interval; power_kw = energy_kwh x 4 (derived); voltage_v; current_a; frequency_hz",
         missing="see data_quality: 94.8 % of meter-intervals present; outage-flagged intervals stored as 0 kWh",
         licence="UNVERIFIED (Dataverse terms not reachable from the build environment; CEEW page states none). "
                 "Per-household data are never committed or published",
         status="REAL — MEASURED (household level only)"),
    dict(dataset="Daily summary (third-party)", source="same IEMS_CC copy, daily_summary.parquet",
         geography="as above", period="as above", resolution="daily", households="as above",
         household_mapping="NONE", transformer_data="NONE", units="kWh/day, kW, V, outage hours", missing="derived",
         licence="as above", status="DERIVED"),
    dict(dataset="NASA POWER hourly weather", source="NASA POWER via IEMS_CC data/solar/<City>_<year>.parquet",
         geography="Mathura and Bareilly grid cells", period="2019-2021", resolution="hourly, interpolated to 15 min",
         households="-", household_mapping="-", transformer_data="-", units="deg C, W/m2", missing="none found",
         licence="NASA open data", status="REAL — MEASURED (reanalysis)"),
    dict(dataset="DT #4417 recorded replay", source="results/p_demo.json (commit c47fc52); results/dt4417_profiles.csv "
         "(git-ignored)", geography="none: the 84 meters from BOTH districts placed on one modelled transformer",
         period="2020 (demo day 2020-06-19)", resolution="15 min",
         households="251 modelled homes = 84 meters + 167 repeats of the same meters on earlier days",
         household_mapping="ASSIGNED by the model (suryasetu.realdt.build, cycle assignment, seed 4417), not observed",
         transformer_data="NONE: 250 kVA rating from the pitch deck; power factor 0.8 ASSUMED",
         units="kW, kVA (kW / 0.8)", missing="dead meter-days replaced by the same meter's nearest live day",
         licence="derived from CEEW (unverified)", status="SYNTHETIC / ASSUMED transformer on REAL household profiles"),
    dict(dataset="Stage 11B-11E / 13 full-site network", source="cities/reference_city.json, feeders/*.json",
         geography="none (synthetic city)", period="reference day 2020-06-20", resolution="15 min",
         households="408 modelled homes from the same 84 meters (repeated)", household_mapping="ASSIGNED by the model",
         transformer_data="NONE: ratings SYNTHETIC / ASSUMED", units="kW, kVA x pf", missing="as DT #4417",
         licence="derived", status="SYNTHETIC"),
    dict(dataset="Transformer thermal model", source="suryasetu/thermal.py (IEC 60076-7 ONAN defaults)",
         geography="-", period="-", resolution="15 min", households="-", household_mapping="-",
         transformer_data="generic default parameters; no asset test report or top-oil / hot-spot measurements",
         units="deg C, relative ageing", missing="-", licence="-", status="MODELLED (uncalibrated)"),
    dict(dataset="Forecasting modules (Stage 4C / 4D)", source="suryasetu/forecast4c.py, forecast4d.py",
         geography="-", period="2020", resolution="15 min", households="-", household_mapping="-",
         transformer_data="trained and scored on the MODELLED DT #4417 load, not on transformer measurements",
         units="kW", missing="-", licence="-", status="MODELLED"),
    dict(dataset="IEX prices; Grid-India generation mix", source="data/external (see DATA_SOURCES.md)",
         geography="All-India", period="2023-2025; Oct 2025-Oct 2026", resolution="15 min", households="-",
         household_mapping="-", transformer_data="-", units="Rs/kWh; MW", missing="-",
         licence="internal use / not verified", status="REAL — MEASURED (market / system context)"),
]


def transformer_search():
    """Scan column names of every tabular file under data/external and every repository config / doc for
    transformer, feeder or connection identifiers."""
    hits = dict(data_columns=[], configs=[], docs_mentioning_real_transformer=[])
    ext = ROOT / "data/external"
    for p in list(ext.rglob("*.parquet")) + list(ext.rglob("*.csv")):
        try:
            cols = list(pd.read_parquet(p).columns) if p.suffix == ".parquet" else list(pd.read_csv(p, nrows=0).columns)
        except Exception:                                     # noqa: BLE001
            continue
        found = [c for c in cols if TOKENS.search(str(c))]
        if found:
            hits["data_columns"].append(dict(file=str(p.relative_to(ROOT)), columns=found))
    for p in list((ROOT / "feeders").glob("*.json")) + list((ROOT / "cities").glob("*.json")):
        txt = p.read_text(encoding="utf-8")
        if re.search(r"\"DT-", txt):
            hits["configs"].append(str(p.relative_to(ROOT)))
    meter_cols = list(pd.read_parquet(D.CEEW).columns)
    return dict(hits=hits, ceew_columns=meter_cols,
                ceew_has_transformer_or_feeder_field=any(TOKENS.search(c) for c in meter_cols),
                conclusion="No dataset in the repository carries a distribution-transformer identifier, rating, "
                           "location, feeder id, meter-to-transformer mapping or transformer-side measurement. "
                           "Every 'DT-' identifier is in a SYNTHETIC configuration file. 'DT #4417' is a model label.")


def voltage_comovement(threshold=0.8, year=D.YEAR):
    """INDICATIVE ONLY. Meters supplied from the same LV point share voltage fluctuations. Pearson correlation of
    15-min voltage changes (valid readings only, clip bounds removed). Returns aggregate statistics and the sizes of
    groups linked above the threshold (pseudonymised). It cannot identify a transformer, its rating, or which other
    (unmetered) customers share it."""
    y = D.year_rows(year)
    v = y.pivot_table(index="timestamp", columns="meter_id", values="voltage_v", observed=True)
    v = v.where((v > D.V_CLIP[0] + 10) & (v < D.V_CLIP[1] - 10))
    c = v.diff().corr(min_periods=2000)
    cols = list(c.columns)
    city = {m: ("M" if m.startswith("MH") else "B") for m in cols}
    pairs = {"within_Mathura": [], "within_Bareilly": [], "across_cities": []}
    par = {x: x for x in cols}

    def f(x):
        while par[x] != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            r = c.loc[a, b]
            if np.isnan(r):
                continue
            k = ("within_Mathura" if city[a] == city[b] == "M" else "within_Bareilly" if city[a] == city[b] == "B"
                 else "across_cities")
            pairs[k].append(float(r))
            if r > threshold:
                par[f(a)] = f(b)
    groups = {}
    for x in cols:
        groups.setdefault(f(x), []).append(x)
    ps = D.pseudonyms()
    grp = sorted(([ps[m] for m in sorted(g)] for g in groups.values() if len(g) > 1), key=len, reverse=True)
    stats = {k: dict(pairs=len(v_), p50=float(np.median(v_)), p95=float(np.percentile(v_, 95)),
                     above_threshold=int(sum(x > threshold for x in v_))) for k, v_ in pairs.items() if v_}
    return dict(method="Pearson correlation of 15-min voltage changes, valid readings only (2020)",
                threshold=threshold, pair_statistics=stats, linked_groups=grp,
                largest_group=len(grp[0]) if grp else 1,
                interpretation=(
                    "Strongly correlated voltage changes occur only within a city and only among small groups of "
                    "meters (consistent with neighbouring homes on a shared LV supply). This is an INDICATIVE "
                    "shared-supply signal, not a transformer mapping: it gives no transformer identity or rating, "
                    "cannot tell a transformer from an LV feeder or phase, and says nothing about the other "
                    "(unmetered) customers on the same supply. A distribution transformer typically serves tens to "
                    "hundreds of connections, so a group of a few metered homes cannot reconstruct its loading."),
                label="INDICATIVE — NOT A MAPPING")


def classify(search, vc):
    return dict(
        ceew_data_category="C",
        ceew_reason="Historical household readings exist (84 meters, 2020), but no transformer association: no "
                    "transformer or feeder field, no mapping table, and the meters come from two districts.",
        dt4417_category="D",
        dt4417_reason="DT #4417 is a model construct: the 84 meters from both districts are assigned to one modelled "
                      "transformer, 167 of its 251 homes are repeats of the same meters on earlier days, its 250 kVA "
                      "rating comes from the pitch deck and its power factor (0.8) is assumed. The label 'DT #4417' "
                      "does not identify a physical transformer.",
        digital_twin_class=3,
        digital_twin_label="HISTORICAL-DATA-DRIVEN REPRESENTATIVE TRANSFORMER SIMULATION",
        statement=("Historical-data-driven representative distribution transformer simulation. Household consumption "
                   "profiles are based on real historical meter data, while transformer connections and operating "
                   "parameters are modelled or assumed. Validation against measured transformer-side loading has not "
                   "been completed."),
        why_not_stronger={
            "1 LIVE-CONNECTED DIGITAL TWIN": "no live data connection of any kind",
            "2 HISTORICALLY CALIBRATED PHYSICAL TRANSFORMER MODEL": "no physical asset identity and no transformer-side "
                                                                    "measurements to calibrate against",
        },
        why_not_weaker="class 4 (ASSUMED TRANSFORMER SIMULATION) understates the model: household demand is real "
                       "measured interval data, not assumed profiles",
        voltage_signal=f"largest voltage-linked group: {vc['largest_group']} meters (indicative only)")


def run():
    s = transformer_search()
    vc = voltage_comovement()
    return dict(inventory=INVENTORY, data_quality=D.quality(), transformer_search=s, voltage_comovement=vc,
                classification=classify(s, vc))


if __name__ == "__main__":
    print(json.dumps(run()["classification"], indent=1))
