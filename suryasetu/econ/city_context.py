"""
Delhi Real-World Context Pack (separate layer; not a simulator).

Builds a structured evidence pack from data/catalogue/CITY_CONTEXT_DATA_REGISTER.csv and the locally verified
datasets. It never changes a simulation input: the 84 CEEW meters, the NASA POWER weather of Mathura/Bareilly and
the synthetic network stay exactly as Stage 11C used them. Every comparison is a contextual benchmark.

"Delhi-contextualised synthetic city simulation" - not a validated digital twin of Delhi's (or TPDDL's) actual
distribution network.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
REGISTER = ROOT / "data" / "catalogue" / "CITY_CONTEXT_DATA_REGISTER.csv"
PHRASE = "Delhi-contextualised synthetic city simulation"
DISCLAIMER = (f"This is a {PHRASE}. It is not a validated digital twin of Delhi's or TPDDL's actual distribution "
              "network: substations, feeders, transformers, facilities and their connections are synthetic, and no "
              "TPDDL feeder name, rating, coordinate or asset connection is used or implied.")
SIM_DATE = "2020-06-20"
FIELDS = ("source_id", "dataset_name", "publisher", "url", "access_date", "publication_date", "observation_start",
          "observation_end", "geography", "spatial_resolution", "temporal_resolution", "variables", "units", "licence",
          "access_status", "data_classification", "source_quality", "preprocessing", "model_use", "limitations",
          "local_path", "checksum", "redistribution_allowed")
ACCESS = ("ACCESSIBLE_AND_VERIFIED", "LOCAL_COPY_VERIFIED", "READ_ONLINE_ONLY", "ACCESS_CONTROLLED_APPROVAL_REQUIRED",
          "NOT_DOWNLOADED_NETWORK_BLOCKED", "NOT_AVAILABLE", "EXISTING_PROJECT_DATA_ONLY")
CLASSES = ("REAL - MEASURED", "REAL - OFFICIAL STATISTICS", "REAL - INDUSTRY BENCHMARK", "MODELLED FROM REAL INPUTS",
           "SYNTHETIC / ASSUMED")
SMART_METER_STATUS = ("ACCESSIBLE AND VERIFIED", "ACCESS CONTROLLED - APPROVAL REQUIRED", "NOT AVAILABLE",
                      "EXISTING PROJECT DATA ONLY")


class ContextError(ValueError):
    pass


# ---------------------------------------------------------------------------------------------- register rules
def load_register(path=REGISTER):
    rows = list(csv.DictReader(Path(path).read_text(encoding="utf-8").splitlines()))
    for r in rows:
        validate_record(r)
    return {r["source_id"]: r for r in rows}


def validate_record(r):
    missing = [f for f in FIELDS if f not in r]
    if missing:
        raise ContextError(f"{r.get('source_id')}: missing fields {missing}")
    if r["access_status"] not in ACCESS:
        raise ContextError(f"{r['source_id']}: access status {r['access_status']!r}")
    if r["data_classification"] not in CLASSES:
        raise ContextError(f"{r['source_id']}: class {r['data_classification']!r}")
    txt = (r["variables"] + " " + r["dataset_name"] + " " + r["limitations"]).lower()
    if ("estimat" in txt or "model output" in txt) and r["data_classification"] == "REAL - MEASURED" \
            and "measured" not in r["dataset_name"].lower() and "observed" not in r["dataset_name"].lower():
        raise ContextError(f"{r['source_id']}: estimated / modelled values cannot be classed REAL - MEASURED")
    if r["access_status"] in ("ACCESSIBLE_AND_VERIFIED", "LOCAL_COPY_VERIFIED") and not r["checksum"]:
        raise ContextError(f"{r['source_id']}: a dataset claimed as verified needs a checksum")
    if r["access_status"] in ("ACCESS_CONTROLLED_APPROVAL_REQUIRED",) and r["redistribution_allowed"].upper() != "NO":
        raise ContextError(f"{r['source_id']}: access-controlled data is not open data")
    return True


def is_delhi(r):
    g = r["geography"].lower()
    return "delhi" in g and "not delhi" not in g


def label_dataset(reg, source_id, claimed_geography):
    """Refuses to label a dataset with a geography it does not cover (e.g. Mathura/Bareilly meters as Delhi)."""
    r = reg[source_id]
    if "delhi" in claimed_geography.lower() and not is_delhi(r):
        raise ContextError(f"{source_id} ({r['geography']}) cannot be labelled as Delhi data")
    return f"{r['dataset_name']} [{r['geography']}]"


def topology_label(text):
    """Refuses any statement that presents the synthetic network as real TPDDL topology."""
    t = text.lower()
    if ("tpddl" in t or "tata power" in t) and not any(w in t for w in ("synthetic", "not tpddl", "not actual")):
        raise ContextError("synthetic electrical topology cannot be labelled as TPDDL assets")
    return text


def verify_local(r):
    if not r["local_path"]:
        return None
    out = []
    for p, h in zip(r["local_path"].split(";"), r["checksum"].split(";")):
        fp = ROOT / p
        ok = fp.exists() and hashlib.sha256(fp.read_bytes()).hexdigest() == h
        out.append(dict(path=p, exists=fp.exists(), checksum_ok=ok))
    return out


def smart_meter_status(reg):
    delhi = [r for r in reg.values() if r["source_id"].startswith("DCX-SM") and is_delhi(r)]
    project = [r for r in reg.values() if r["source_id"].startswith("DCX-SM") and not is_delhi(r)]
    if any(r["access_status"] in ("ACCESSIBLE_AND_VERIFIED", "LOCAL_COPY_VERIFIED") for r in delhi):
        status = "ACCESSIBLE AND VERIFIED"
    elif any(r["access_status"] == "EXISTING_PROJECT_DATA_ONLY" for r in project):
        status = "EXISTING PROJECT DATA ONLY"
    else:
        status = "NOT AVAILABLE"
    delhi_route = ("ACCESS CONTROLLED - APPROVAL REQUIRED" if any(r["access_status"] ==
                   "ACCESS_CONTROLLED_APPROVAL_REQUIRED" for r in reg.values() if r["source_id"] == "DCX-SM-01")
                   else "NOT AVAILABLE")
    return dict(status=status, delhi_route=delhi_route,
                future_access_pathway="IGC Energy Insights and Innovation Lab (Tata Power): approved researchers via "
                                      "the IGC Research Dataset Store; apply through the Lab's researcher contact; "
                                      "confirm Delhi (TPDDL) coverage, variables and licence before use",
                note="Mathura/Bareilly (UP) meters are the existing project foundation, not Delhi data, and not an "
                     "independent benchmark (the Stage 11C population is built from them)")


# ---------------------------------------------------------------------------------------------- analyses
def delhi_electricity(reg):
    import pandas as pd
    r = reg["DCX-EL-01"]
    d = pd.read_parquet(ROOT / r["local_path"])
    d = d[d.state_code == "DL"].copy()
    d["date"] = pd.to_datetime(d["date"])
    mon = d.groupby(d.date.dt.to_period("M")).agg(energy_mu=("energy_met_mu", "sum"),
                                                   max_demand_mw=("max_demand_met_mw", "max"),
                                                   days=("energy_met_mu", "size"))
    pk = d.loc[d.max_demand_met_mw.idxmax()]
    june = d[d.date.dt.month == 6]
    return dict(source="DCX-EL-01 Grid-India PSP Delhi rows (official, third-party copy)",
                period=f"{d.date.min().date()}..{d.date.max().date()}", days=int(len(d)),
                energy_met_mu_total=round(float(d.energy_met_mu.sum()), 2),
                mean_daily_energy_mu=round(float(d.energy_met_mu.mean()), 3),
                max_demand_met_mw=float(pk.max_demand_met_mw), max_demand_date=str(pk.date.date()),
                june=dict(mean_daily_energy_mu=round(float(june.energy_met_mu.mean()), 3),
                          max_demand_mw=float(june.max_demand_met_mw.max()), days=int(len(june))),
                shortage_mu_total=round(float(d.energy_shortage_mu.sum()), 3),
                monthly={str(k): dict(energy_mu=round(float(v.energy_mu), 2), max_demand_mw=float(v.max_demand_mw),
                                      days=int(v.days)) for k, v in mon.iterrows()},
                official_annual=dict(source="S11-D13 IEEFA-Ember (secondary compilation)",
                                     fy2024_consumption_mu=32319, fy2026_requirement_mu=38482,
                                     peak_mw_june_2025=8442, peak_mw_29_june_2026=8748,
                                     category_share_fy2024=dict(domestic=0.56, commercial=0.26, industrial=0.09,
                                                                agriculture=0.001),
                                     atc_loss_fy2025=dict(TPDDL=0.057, BRPL=0.067, BYPL=0.0715)))


SECTOR_MAP = {"IND-1": "industrial", "COM-1": "commercial", "HOS-1": "commercial (institutional)",
              "WTR-1": "public utility (municipal water)", "DEP-1": "transport (EV depot)", "BESS-1": "utility storage"}


def sector_comparison(E1, delhi):
    tot = sum(float(np.sum(s["net_kw"])) * 0.25 for k, s in E1["sites"].items() if k != "BESS-1")
    res = float(np.sum(E1["residential"]["head_kw"])) * 0.25
    allk = tot + res
    syn = dict(domestic=res / allk)
    for k, s in E1["sites"].items():
        if k == "BESS-1":
            continue
        syn[f"{k} ({SECTOR_MAP[k]})"] = float(np.sum(s["net_kw"])) * 0.25 / allk
    grp = dict(domestic=syn["domestic"],
               commercial=sum(v for k, v in syn.items() if "commercial" in k),
               industrial=sum(v for k, v in syn.items() if "industrial" in k),
               other=sum(v for k, v in syn.items() if k != "domestic" and "commercial" not in k
                         and "industrial" not in k))
    sh = delhi["official_annual"]["category_share_fy2024"]
    return dict(synthetic_reference_day_share={k: round(v, 4) for k, v in syn.items()},
                synthetic_grouped={k: round(v, 4) for k, v in grp.items()},
                delhi_fy2024_share=sh, synthetic_day_energy_kwh=round(allk, 1),
                delhi_mean_daily_energy_kwh=round(delhi["mean_daily_energy_mu"] * 1e6, 0),
                scale_ratio=round(allk / (delhi["mean_daily_energy_mu"] * 1e6), 7),
                finding=("The synthetic city is industry-heavy (one large factory) while Delhi's consumption is "
                         "domestic-led (~56 %). The synthetic city is ~0.03 % of a mean Delhi day. No scaling is "
                         "applied: this is a contextual benchmark, not a validation."))


def weather_context():
    import pandas as pd
    base = ROOT / "data" / "external" / "MYTH-09_IEMS_CC" / "data" / "solar"
    days = {}
    for city in ("Mathura", "Bareilly"):
        w = pd.read_parquet(base / f"{city}_2020.parquet")
        w["timestamp"] = pd.to_datetime(w["timestamp"])
        d = w[w.timestamp.dt.strftime("%Y-%m-%d") == SIM_DATE]
        g = w.groupby(w.timestamp.dt.date).temp_air.max()
        days[city] = dict(tmax_c=round(float(d.temp_air.max()), 2), tmin_c=round(float(d.temp_air.min()), 2),
                          hours=int(len(d)), hot_days_2020_tmax_ge_40=int((g >= 40).sum()),
                          june_2020_mean_tmax_c=round(float(g[[x.month == 6 for x in g.index]].mean()), 2))
    normals = {"Jan": (7.5, 20.1, 19.2, 1.7), "Feb": (10.6, 24.2, 21.5, 1.5), "Mar": (15.6, 29.9, 19.1, 1.7),
               "Apr": (21.3, 36.5, 12.5, 1.0), "May": (25.8, 39.9, 29.4, 2.7), "Jun": (27.7, 39.0, 80.6, 4.8),
               "Jul": (27.5, 35.6, 195.8, 9.7), "Aug": (26.7, 34.2, 226.8, 10.2), "Sep": (25.0, 34.1, 128.0, 5.5),
               "Oct": (19.5, 33.0, 14.1, 0.8), "Nov": (13.0, 28.4, 4.1, 0.4), "Dec": (8.4, 22.8, 8.0, 0.6)}
    sim_tmax = float(np.mean([v["tmax_c"] for v in days.values()]))
    return dict(
        simulation_weather=dict(source="DCX-WX-06 NASA POWER hourly 2020 (Mathura, Bareilly; NOT Delhi)",
                                classification="MODELLED FROM REAL INPUTS (reanalysis/satellite, hourly)",
                                alignment="hourly values interpolated to 15 min by the existing model; interpolation "
                                          "creates no new observations",
                                reference_day=SIM_DATE, by_city=days, mean_tmax_c=round(sim_tmax, 2)),
        delhi_normals=dict(source="DCX-WX-01 IMD Safdarjung 1991-2020 climatological table",
                           classification="REAL - OFFICIAL STATISTICS (monthly normals)",
                           monthly={k: dict(mean_min_c=v[0], mean_max_c=v[1], rain_mm=v[2], rainy_days=v[3])
                                    for k, v in normals.items()},
                           hottest_months=["May", "Jun"], wettest_months=["Jul", "Aug"]),
        reference_day_delhi=dict(observation_codes_20_june_2020="TS, -RA, BLDU, HZ (thunderstorm, light rain, "
                                                                   "blowing dust, haze) at IGI airport - DCX-WX-03 "
                                                                   "(secondary, proprietary site)",
                                 monsoon_onset_delhi="2020-06-25 (MoES, DCX-WX-02)",
                                 numeric_observations="NOT OBTAINED (IMD/ERA5/NASA hosts not reachable; "
                                                      "DCX-WX-04/05)"),
        comparison=dict(sim_tmax_vs_delhi_june_normal_c=round(sim_tmax - normals["Jun"][1], 2),
                        statement="The simulation day's temperature is from Mathura/Bareilly reanalysis. It is "
                                  "compared with Delhi's June normal only as context; Delhi's own 2020-06-20 "
                                  "observations were not obtained. A pre-monsoon June day is the hottest, highest-"
                                  "cooling season in Delhi; no causal demand relationship is inferred."),
        humidity="NOT OBTAINED (no Delhi humidity series accessible); cooling-demand context is qualitative only",
        coverage=dict(delhi_hourly_observations=False, delhi_monthly_normals=True, reanalysis_for_delhi=False,
                      simulation_weather_hours=sum(v["hours"] for v in days.values())))


def household_shape():
    import pandas as pd
    m = pd.read_parquet(ROOT / "data" / "external" / "MYTH-09_IEMS_CC" / "data" / "processed" / "meters_15min.parquet",
                        columns=["meter_id", "timestamp", "power_kw", "is_outage", "voltage_v", "is_weekend"])
    m["timestamp"] = pd.to_datetime(m["timestamp"])
    jun = m[(m.timestamp.dt.year == 2020) & (m.timestamp.dt.month == 6)]
    slot = jun.timestamp.dt.hour * 4 + jun.timestamp.dt.minute // 15
    prof = {}
    for wk, g in jun.groupby(jun.is_weekend):
        s = g.groupby(slot[g.index]).power_kw.mean().reindex(range(96))
        prof["weekend" if wk else "weekday"] = s.to_numpy(float)
    meters = int(jun.meter_id.nunique())
    hhmm = lambda b: f"{int(b) // 4:02d}:{int(b) % 4 * 15:02d}"
    return dict(source="DCX-SM-02 CEEW Mathura/Bareilly (UP, NOT Delhi), June 2020, aggregate of all meters",
                meters=meters, weekday_peak_hour=hhmm(np.nanargmax(prof["weekday"])),
                weekend_peak_hour=hhmm(np.nanargmax(prof["weekend"])),
                weekday_mean_kw_per_home=round(float(np.nanmean(prof["weekday"])), 4),
                outage_share=round(float(jun.is_outage.mean()), 4),
                voltage_mean_v=round(float(jun.voltage_v.mean()), 2), _profiles=prof)


def shape_vs_simulation(shape, E1):
    head = np.asarray(E1["residential"]["head_kw"], float)
    wk = shape["_profiles"]["weekday"]
    ok = ~np.isnan(wk)
    corr = float(np.corrcoef(head[ok] / head[ok].mean(), wk[ok] / np.nanmean(wk))[0, 1])
    return dict(synthetic_head_peak_hour=f"{int(head.argmax()) // 4:02d}:{int(head.argmax()) % 4 * 15:02d}",
                meters_weekday_peak_hour=shape["weekday_peak_hour"], shape_correlation=round(corr, 4),
                note="circular check: the synthetic population is built from these same meters (plus modelled EVs, "
                     "pumps and ACs); it shows internal consistency, not Delhi validity")


def mobility_context(city_json):
    dep = next(a for a in city_json["assets"] if a["id"] == "DEP-1")["params"]["groups"]
    win = [dict(group=g["name"], count=g["count"], arrive_h=g["arrive_hours"], depart_h=g["depart_hours"]) for g in dep]
    obs = (8.0, 14.0)
    overlap = [w["group"] for w in win if w["depart_h"][1] > obs[0] and w["depart_h"][0] < obs[1]]
    return dict(depot_windows=win, residential_ev="usual arrival 18:00-21:30, departure 07:30 (Stage 11C model)",
                traffic_observed_hours="08:00-14:00 IST (TRIPP 2018, DCX-TR-01); estimated hours are model output "
                                       "(DCX-TR-02); intersection densities 07:00-22:00 Sep-Dec 2020 (DCX-TR-03)",
                overlap_with_charging_windows=dict(observed_hours_cover_departures_of=overlap,
                                                   observed_hours_cover_charging=False),
                vehicle_classes_observed=["2W", "3W", "car", "bus", "minibus", "HCV", "LCV", "NMV"],
                finding="Observed traffic hours do not cover the evening/overnight charging windows; traffic data "
                        "can only frame vehicle-class composition and daytime congestion. No vehicle count is "
                        "converted to kWh; no charging demand is inferred.",
                data_status="metadata only: datasets not downloaded (proxy/licence)")


def alignment_table(reg):
    rows = []
    for sid in ("DCX-SM-02", "DCX-EL-01", "DCX-EL-02", "DCX-TF-01", "DCX-WX-01", "DCX-WX-02", "DCX-WX-03",
                "DCX-WX-06", "DCX-TR-01", "DCX-TR-02", "DCX-TR-03"):
        r = reg[sid]
        a, b = r["observation_start"], r["observation_end"]
        overlap = bool(a and b and a <= SIM_DATE <= b)
        method = ("used directly by the existing model (unchanged)" if r["access_status"] == "EXISTING_PROJECT_DATA_ONLY"
                  else "contextual comparison only; no date join")
        res = r["temporal_resolution"].lower()
        day_level = any(k in res for k in ("15-min", "3-min", "hourly", "daily", "observation codes"))
        if not overlap:
            quality = "different period - context only"
        elif not day_level:
            quality = f"period covers the date at {r['temporal_resolution']} resolution - not an observation of the day"
        elif not is_delhi(r):
            quality = "same date, different geography"
        else:
            quality = "same date, Delhi"
        rows.append(dict(source=sid, geography=r["geography"], observation_period=f"{a}..{b}",
                         temporal_resolution=r["temporal_resolution"], simulation_period=SIM_DATE,
                         overlap=overlap, alignment_method=method, alignment_quality=quality))
    return rows


def transferability():
    return dict(
        transferable=["accounting method (flows, transfers vs resources, reconciliation)",
                      "direction: storage and pre-cooling losses raise net energy; a flat price values timing at zero",
                      "the need for a time-varying procurement spread for shifting to pay",
                      "the structure of customer gains/losses under ToD vs flat slab tariffs"],
        not_transferable=["absolute rupee values (synthetic city, assumed costs, 2020 day)",
                          "sector mix (synthetic city is industry-heavy; Delhi is domestic-led)",
                          "network overload magnitudes (synthetic topology, not TPDDL feeders)",
                          "household behaviour (synthetic personas; UP meters, 2020 COVID year)",
                          "reliability values (scenario-level 11B outages; no failure frequencies)",
                          "TPDDL tariff applicability to synthetic sites (category mapping assumed)"])


def build_pack(E1, city_json):
    reg = load_register()
    local = {sid: verify_local(r) for sid, r in reg.items() if r["local_path"]}
    delhi = delhi_electricity(reg)
    shape = household_shape()
    pack = dict(
        phrase=PHRASE, disclaimer=DISCLAIMER,
        geography=dict(context="Delhi NCT", utility_context="Tata Power Delhi Distribution Ltd (TPDDL), "
                       "North/North-West Delhi", citywide_statistics="Grid-India PSP, IEEFA-Ember (CEA/ICED data)",
                       electrical_topology="existing SuryaSetu synthetic city (cities/reference_city.json)"),
        smart_meter=smart_meter_status(reg), electricity=delhi, sector_comparison=sector_comparison(E1, delhi),
        tariff_source=dict(case="TPDDL (DERC schedule FY2020-21, DCX-TF-01/S11-D11) + PPAC order (DCX-TF-02)",
                           verification="schedule read from the primary PDF; its currency in 2025-26 is NOT verified "
                                        "(last comprehensive DERC order Sept 2021); TPDDL rates are not generalised "
                                        "to BRPL, BYPL or NDMC"),
        weather=weather_context(),
        household_shape={k: v for k, v in shape.items() if not k.startswith("_")},
        household_shape_vs_simulation=shape_vs_simulation(shape, E1),
        mobility=mobility_context(city_json), data_alignment=alignment_table(reg),
        source_coverage=[dict(source_id=r["source_id"], access_status=r["access_status"],
                              classification=r["data_classification"], redistribution=r["redistribution_allowed"],
                              local_verification=local.get(r["source_id"])) for r in reg.values()],
        licence_restrictions=dict(ceew="licence unverified: aggregates only", iex="internal only",
                                  traffic="ESSD dataset CC BY-NC-ND 4.0 (no derivatives); density dataset licence "
                                          "not stated", grid_india_copy="no licence file in the third-party copy",
                                  osm="ODbL (not used)"),
        model_applicability=transferability(),
        limitations=["no Delhi interval smart-meter data (access controlled)",
                     "no Delhi numeric weather observation for the reference day; humidity not obtained",
                     "traffic datasets not downloaded (network/licence); metadata only",
                     "sources are not contemporaneous (2018 traffic; 2019-21 meters; 2020 simulation day; 2020-21 "
                     "tariff schedule; 2024-26 electricity statistics)",
                     "the synthetic network is not TPDDL's network"])
    return pack, reg
