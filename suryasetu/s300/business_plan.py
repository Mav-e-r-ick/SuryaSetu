"""
Business (mall) workspace → the one site optimiser (suryasetu/core/site_optimiser.py).

Inputs are the Surya300 mall sites SITE-281 … SITE-290 (SYNTHETIC: 15-minute load, solar, weather forecast and
equipment), billed under an official tariff order (REAL_PUBLIC: MERC TPC-D HT II Commercial FY2025-26). Nothing is
executed here: plans are SIMULATED decisions on synthetic sites.

Forecast (WP3): P10/P50/P90 of mall load and solar from the forecasting service (suryasetu/core/forecasting.py),
issued at 00:00 IST from the package history before the day, pooled over the ten malls. Until the service has
MIN_TRAIN_DAYS of training history (package days before SERVICE_FROM) the package's own fixed-ratio bands are used and
labelled as a fallback.

Interpretations the package does not state (registered in data/catalogue/ASSUMPTIONS_REGISTER.csv):
  A-OPT-01  mall average power factor 0.98 for kVAh / kVA billing
  A-OPT-02  contract demand sized at 110 % of the site's highest unmanaged 30-minute kVA in the sizing days, rounded up
            to 50 kVA (alternative: the package's sanctioned limit converted at the order's 0.8)
  A-OPT-03  month-to-date demand from the package's unmanaged import on earlier package days of the same month;
            no preceding months in the package, so the 11-month history floor is not applied
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
import pandas as pd

from ..core import forecasting as FC
from ..core import site_optimiser as SO
from ..sites import mall as ML
from ..tariff import engine as TE
from ..tariff import model as TM

MALLS = tuple(f"SITE-{i}" for i in range(281, 291))
TARIFF_ID = "MH_TPC-D_HT-II-Commercial_FY2025-26"
PF = 0.98                        # A-OPT-01
CD_MARGIN, CD_STEP = 1.10, 50.0  # A-OPT-02
BANNER = "SYNTHETIC SITE · REAL TARIFF · SIMULATED EXECUTION"
FORECAST_NOTE = ("SYNTHETIC — Surya300 package day-ahead forecast; q10/q90 demand = 0.78/1.22 x q50, "
                 "q10/q90 solar = 0.6/1.35 x q50 (capped at inverter)")
FALLBACK_NOTE = ("package fallback: the forecasting service has fewer than {n} training days before {date} "
                 "(each needs 7 earlier days); " + FORECAST_NOTE)
SERVICE_FROM = "2026-03-16"      # first package day with MIN_TRAIN_DAYS (7) training days, each with 7 lag days


def _run():
    from . import service as SV
    return SV, SV.compute({})


def _days(run):
    return list(run.model.dates)


def _site_day(sid, date):
    SV, run = _run()
    if sid not in SITES:
        raise ValueError(f"{sid} is not a real-proof site (malls {MALLS[0]}…{MALLS[-1]}, home {HOME_SITE}, plant {INDUSTRY_SITE})")
    if date not in _days(run):
        raise ValueError(f"{date} is outside the Surya300 reference period ({_days(run)[0]} to {_days(run)[-1]})")
    return SV.site_day(run, sid, date)


def package_days() -> list:
    return _days(_run()[1])


@lru_cache(maxsize=4)
def history_sites(group: tuple = MALLS):
    """The package history of a group of sites (the ten malls, pooled; or one home or the plant on its own) as
    forecasting-service inputs (SYNTHETIC), plus the package's own forecast as a reference:
    ({site_id: SiteDays}, {site_id: {date: dict(p10, p50, p90, pv10, pv50, pv90)}})."""
    SV, run = _run()
    rows, ref, caps = [], {"_label": "Surya300 package forecast (SYNTHETIC generator; fixed bands 0.78 / 1.22 x q50)"}, {}
    for sid in group:
        for d in _days(run):
            x = SV.site_day(run, sid, d)
            rows.append(pd.DataFrame(dict(site_id=sid, ts=pd.date_range(d, periods=96, freq="15min"),
                                          load_kw=x["load_kw"], pv_kw=x["pv_kw"], temp_c=x["weather"]["temp_c"],
                                          temp_fc_c=x["weather"]["forecast_c"], pv_fc_kw=x["pv50"])))
            ref.setdefault(sid, {})[pd.Timestamp(d).date()] = dict(p10=x["d10"], p50=x["d50"], p90=x["d90"],
                                                                   pv10=x["pv10"], pv50=x["pv50"], pv90=x["pv90"])
            caps[sid] = float(x["inverter_kw"])
    H = pd.concat(rows, ignore_index=True)
    return {sid: FC.site_days(H, sid, caps[sid] or None) for sid in group}, ref


def _group(sid: str) -> tuple:
    return MALLS if sid in MALLS else (sid,)


@lru_cache(maxsize=32)
def _model(date: str, group: tuple = MALLS):
    return FC.LoadForecaster().fit(history_sites(group)[0], date)


def forecast(sid: str, date: str) -> dict:
    """P10/P50/P90 load and solar for the planner, issued at 00:00 IST on `date` from earlier package days only."""
    d = _site_day(sid, date)
    g = _group(sid)
    try:
        f = FC.forecast_day(history_sites(g)[0], sid, date, _model(date, g))
    except FC.InsufficientHistory:
        return _with_irradiance(sid, dict(base_q10=d["d10"], base_q50=d["d50"], base_q90=d["d90"], pv_q10=d["pv10"],
                                          pv_q50=d["pv50"], pv_q90=d["pv90"], temp_c=d["weather"]["forecast_c"],
                                          source="package fallback", provenance=FALLBACK_NOTE.format(n=FC.MIN_TRAIN_DAYS, date=date)))
    f["source"] = "service"
    return _with_irradiance(sid, f)


def _with_irradiance(sid, f):
    """Solar gains for the mall model: irradiance implied by the solar P50 forecast (the package carries no
    irradiance forecast): W/m2 = P50 / (kWp x 0.86 derate x 0.96 inverter) x 1000 (platform/solar.py constants)."""
    if sid not in MALLS:
        return f
    kwp = ML.from_surya300(sid).pv_kwp
    if kwp > 0:
        f["ghi_wm2"] = np.asarray(f["pv_q50"], float) / (kwp * 0.86 * 0.96) * 1000.0
    return f


def actual(sid: str, date: str) -> dict:
    """The package's own outcome for the day without SuryaSetu control (SYNTHETIC): site load, solar, grid import."""
    d = _site_day(sid, date)
    return dict(load_kw=np.asarray(d["load_kw"], float), pv_kw=np.asarray(d["pv_kw"], float),
                grid_kw=np.asarray(d["baseline_grid_kw"], float), provenance="SYNTHETIC — Surya300 package replay (unmanaged)")


def _kva_md(grid_kw, tv, pf: float = PF):
    D = tv.demand
    if D is None:
        return 0.0, 0.0
    iv = np.clip(np.asarray(grid_kw, float), 0, None) * 0.25 / pf
    return (TE.max_demand(iv, 15, D.integration_min, D.alignment, TE.in_window(np.arange(96) / 4, *D.window)),
            TE.max_demand(iv, 15, D.integration_min, D.alignment))


def contract_demand(sid: str, basis: str = "sized", sizing_days=None) -> tuple[float, str, str]:
    """(value, unit, note). sized: A-OPT-02 over sizing_days (default: every package day); package: sanctioned limit."""
    SV, run = _run()
    if basis == "package":
        lim = float(SV.site_detail(run, sid)["site"]["limit_kw"])
        return lim, "kW", "Surya300 sanctioned limit (SYNTHETIC), converted to kVA at the order's 0.8 (p.333)"
    if basis != "sized":
        raise ValueError("contract basis must be 'sized' or 'package'")
    tv = TM.load(tariff_id(sid) + ".json")
    if tv.demand is None:
        return None, "kW", f"no contract demand in {tv.category}"
    pf = PF if sid in MALLS else float(SV.site_detail(run, sid)["site"]["pf"])
    days = sizing_days or _days(run)
    peak = max(_kva_md(actual(sid, d)["grid_kw"], tv, pf)[1] for d in days)
    cd = math.ceil(peak * CD_MARGIN / CD_STEP) * CD_STEP
    return cd, "kVA", (f"ASSUMED (A-OPT-02): 110 % of the highest unmanaged 30-min demand {peak:.0f} kVA over "
                       f"{len(days)} package days ({days[0]}…{days[-1]}), rounded up to 50 kVA")


def mall_site(sid: str, contract: str = "sized", md_target=None) -> SO.Site:
    from ..product import store as ST
    SV, run = _run()
    sd = SV.site_detail(run, sid)
    m = sd["site"]
    if m["category"] != "Mall":
        raise ValueError(f"{sid} is a {m['category']}, not a mall")
    cd, unit, note = contract_demand(sid, contract)
    return SO.Site(site_id=sid, assets=mall_assets(sid, ST._seed_equipment(sid, sd, m)), tariff=TM.load(TARIFF_ID + ".json"),
                   contract_demand=cd, contract_unit=unit, pf=PF, open=(int(m["opening"]), int(m["closing"])),
                   md_target=md_target, provenance="SYNTHETIC",
                   labels=dict(banner=BANNER, contract_note=note, pf_note="ASSUMED (A-OPT-01): average power factor 0.98",
                               site_name=f"Modelled Mall {sid[-3:]} (Surya300, synthetic)"))


# ---------------------------------------------------------------------------------------------- home and industry (WP11)
HOME_TARIFF_ID = "MH_TPC-D_LT-I-B-Residential_FY2025-26"
INDUSTRY_TARIFF_ID = "MH_TPC-D_HT-I-Industry_FY2025-26"
TARIFFS = {"Mall": TARIFF_ID, "Home": HOME_TARIFF_ID, "Fertiliser": INDUSTRY_TARIFF_ID}
HOME_SITE, INDUSTRY_SITE = "SITE-035", "SITE-300"   # real-proof examples: EV home without solar (A-BT-17), the plant
SITES = MALLS + (HOME_SITE, INDUSTRY_SITE)
KIND = {**{m: "Mall" for m in MALLS}, HOME_SITE: "Home", INDUSTRY_SITE: "Fertiliser"}


def kind(sid: str) -> str:
    if sid not in KIND:
        raise ValueError(f"{sid} is not a real-proof site")
    return KIND[sid]


def tariff_id(sid: str) -> str:
    return TARIFFS[kind(sid)]


def flex_site(sid: str) -> SO.Site:
    """A Surya300 home or the fertiliser plant for the one site optimiser. Only what the package marks eligible is
    planned (the home's job, a home battery; the plant's 400 kW packing block, as one block in its approved window);
    every locked device stays in the metered base load (SYNTHETIC attributes, REAL tariff)."""
    from ..product import store as ST
    SV, run = _run()
    sd = SV.site_detail(run, sid)
    m = sd["site"]
    cat = m["category"]
    if cat not in ("Home", "Fertiliser"):
        raise ValueError(f"{sid} is a {cat}: flex_site covers Surya300 homes and the fertiliser plant")
    eligible = {e["asset_id"]: (bool(e["eligible"]), e) for e in sd["equipment"]}
    j = sd["flexible_job"]
    assets, locked = [], []
    for a in ST._seed_equipment(sid, sd, m):
        src_id = a["source"].split()[3]
        ok, e = eligible.get(src_id, (False, None))
        if a["type"] == "home_battery":
            ok = True
        if not ok:
            locked.append(a["name"])
            continue
        if a["type"] == "packing_line":
            a = dict(a, params=dict(a["params"], block_plan=True, run_h=float(j["duration_h"]), usual_start=float(j["baseline_start_h"]),
                                    earliest=int(e["earliest_hour"]), latest_end=int(e["last_start_hour"]) + float(j["duration_h"])))
        assets.append(a)
    tv = TM.load(TARIFFS[cat] + ".json")
    pf = float(m["pf"]) if tv.energy.unit == "kVAh" else None
    return SO.Site(site_id=sid, assets=assets, tariff=tv, contract_demand=None, contract_unit="kVA" if tv.demand else "kW",
                   pf=pf, open=(int(m["opening"]), int(m["closing"])), provenance="SYNTHETIC",
                   labels=dict(banner=BANNER, site_name=f"{m['display']} (Surya300, synthetic)",
                               category=cat, sanctioned_kw=float(m["limit_kw"]),
                               locked_note="locked by the package (no dispatch), kept in the metered base load: " + ", ".join(locked),
                               pf_note=(f"SYNTHETIC: Surya300 site power factor {pf:g} for kVAh / kVA billing" if pf else
                                        "kWh billing: power factor not used")))


def mall_assets(sid: str, assets: list) -> list:
    """WP4: the chiller becomes the mall's chiller plant (chillers + chilled-water pumps + tower fans) driven by the
    mall model (suryasetu/sites/mall.py); the separate pump and tower-fan rows are folded into it."""
    mm = ML.from_surya300(sid)
    out = []
    for a in assets:
        if a["type"] in ("chw_pump", "cooling_tower"):
            continue
        if a["type"] == "chiller":
            a = dict(a)
            a.update(name="Chiller plant (chillers, chilled-water pumps, tower fans)", rated_kw=round(mm.plant_rated_kw, 2),
                     params=ML.planner_params(mm), source=f"{a.get('source', '')}; mall model {ML.MODEL} (WP4, A-MALL-*)")
        out.append(a)
    return out


def month_state(site: SO.Site, date: str) -> TE.MonthState:
    """A-OPT-03: the month's demand so far from the package's unmanaged import on earlier package days."""
    SV, run = _run()
    prev = [d for d in _days(run) if d[:7] == date[:7] and d < date]
    mw = mr = 0.0
    for d in prev:
        w, r = _kva_md(actual(site.site_id, d)["grid_kw"], site.tariff, site.pf or PF)
        mw, mr = max(mw, w), max(mr, r)
    first = f"{date[:7]}-01"
    start = prev[0] if prev else date
    missing = (np.datetime64(start) - np.datetime64(first)).astype(int)
    last_missing = str(np.datetime64(start) - np.timedelta64(1, "D"))
    gap = "" if missing <= 0 else (f"; {first}{'' if missing == 1 else ' … ' + last_missing} "
                                   f"{'is' if missing == 1 else 'are'} not in the package and taken to add no demand")
    return TE.MonthState(md_window=mw, md_recorded=mr, history_billing_demand=(), days=len(prev), provenance="SYNTHETIC",
                         note=f"ASSUMED (A-OPT-03): month to date from {len(prev)} unmanaged package days{gap}; "
                              "no preceding months, so the 11-month history floor is not applied")


def site(sid: str, contract: str = "sized", md_target=None) -> SO.Site:
    """The real-proof site for the one optimiser: a mall (WP4 plant model) or a home / the plant (flex_site), with its
    contract demand (A-OPT-02 over the package days; none under LT I)."""
    if sid in MALLS:
        return mall_site(sid, contract, md_target)
    if sid not in SITES:
        raise ValueError(f"{sid} is not a real-proof site")
    from dataclasses import replace
    fs = flex_site(sid)
    if fs.tariff.demand is None:
        return replace(fs, md_target=md_target, labels=dict(fs.labels, contract_note=f"no contract demand in {fs.tariff.category}"))
    cd, unit, note = contract_demand(sid, contract)
    return replace(fs, contract_demand=cd, contract_unit=unit, md_target=md_target, labels=dict(fs.labels, contract_note=note))


def plan_day(sid: str, date: str, contract: str = "sized", objective: str = "full", md_target=None) -> dict:
    site_ = site(sid, contract, md_target)
    res = SO.optimise(site_, date, forecast(sid, date), month_state(site_, date), objective)
    res["banner"] = BANNER
    res["labels"] = site_.labels
    return res


def compare_day(sid: str, date: str, contract: str = "sized") -> dict:
    site_ = site(sid, contract)
    out = SO.compare(site_, date, forecast(sid, date), month_state(site_, date))
    out.update(banner=BANNER, labels=site_.labels)
    return out


def replan_day(sid: str, from_ts: str, previous: dict | None = None, contract: str = "sized") -> dict:
    """Re-plan from from_ts with the package's own outcome as the (SYNTHETIC) actuals for the elapsed intervals."""
    date = from_ts[:10]
    site_ = site(sid, contract)
    a = actual(sid, date)
    res = SO.replan(site_, from_ts, dict(load_kw=a["load_kw"], pv_kw=a["pv_kw"]), forecast=forecast(sid, date),
                    previous=previous, state=month_state(site_, date))
    res["banner"] = BANNER
    res["labels"] = site_.labels
    return res
