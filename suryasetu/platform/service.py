"""
Service layer used by the API: assembles a site's day (devices, history, weather, PV, tariff) from the database and
runs the engines (forecast, balance, scheduler, recommendations, flexibility, scenarios, investment appraisal).
"""
from __future__ import annotations

import json
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from . import assets as AS
from . import balance as BAL
from . import economics as EC
from . import flexibility as FX
from . import forecasting as FC
from . import recommend as RC
from . import scenarios as SN
from . import solar as SO
from .db import DB, ROOT, new_id
from .scheduler import BLOCKS, DT_H, Infeasible, compare, evaluate, habitual
from .seed import site_devices

SUMMARY = ROOT / "results" / "platform" / "demo_summary.json"
VALID = ROOT / "results" / "platform" / "forecast_validation.json"


@lru_cache(maxsize=1)
def demo_summary() -> dict | None:
    return json.loads(SUMMARY.read_text(encoding="utf-8")) if SUMMARY.exists() else None


@lru_cache(maxsize=1)
def bands() -> dict | None:
    if not VALID.exists():
        return None
    v = json.loads(VALID.read_text(encoding="utf-8"))
    b = dict(v["demand"]["bands"])
    b["solar"] = v["solar"]["bands"]
    return b


def target_day(db: DB) -> pd.Timestamp:
    return pd.Timestamp(db.setting("demo_day") or "2020-06-19")


def history(db: DB, site_id: str) -> np.ndarray:
    rows = db.query("SELECT ts, value FROM measurements WHERE site_id = ? AND quantity IN ('consumption_kw',"
                    "'import_kw') ORDER BY ts", (site_id,))
    if not rows:
        return np.zeros((0, BLOCKS))
    s = pd.Series([r["value"] for r in rows], index=pd.to_datetime([r["ts"] for r in rows], format="mixed"))
    s = s[~s.index.duplicated()]
    s.index = s.index.tz_localize(None) if s.index.tz is not None else s.index
    days = sorted({d.normalize() for d in s.index})
    idx = pd.date_range(days[0], days[-1] + pd.Timedelta(days=1), freq="15min", inclusive="left")
    return s.reindex(idx).values.reshape(-1, BLOCKS)


def weather(db: DB, day: pd.Timestamp, n_days=15):
    rows = db.query("SELECT ts, ghi, temp_c FROM weather WHERE location = 'Mathura' ORDER BY ts")
    w = pd.DataFrame(rows)
    t = pd.to_datetime(w["ts"])
    w = w[["ghi", "temp_c"]].astype(float)
    w.index = t.dt.tz_localize(None) if t.dt.tz is not None else t
    idx = pd.date_range(day - pd.Timedelta(days=n_days - 1), day + pd.Timedelta(days=1), freq="15min",
                        inclusive="left")
    w = w.reindex(idx).interpolate(limit_direction="both")
    return w["ghi"].values.reshape(n_days, BLOCKS), w["temp_c"].values.reshape(n_days, BLOCKS)


def site_ctx(db: DB, site_id: str, day: pd.Timestamp | None = None) -> dict:
    site = db.get("sites", site_id)
    day = day or target_day(db)
    cust = db.get("customers", site["customer_id"])
    tariff = BAL.tariff(cust["tariff_id"])
    gh, tp = weather(db, day)
    temp = tp[-1]
    devs = site_devices(db, site_id, temp)
    H = history(db, site_id)
    pv_cfg = (site.get("json") or {}).get("pv") if site["solar_status"] == "existing" else None
    if H.shape[0] == 0:
        H = np.full((7, BLOCKS), 0.4)                    # no data yet: flat ESTIMATED profile, confidence low
        data_class = "ESTIMATED (no meter data imported)"
    else:
        data_class = "imported / modelled history"
    f = FC.site_next_day(H, pv_cfg, dict(ghi=gh[:-1], temp=tp[:-1]), day, bands(),
                         (json.loads(VALID.read_text(encoding="utf-8"))["solar"]["weights"] if VALID.exists() else None))
    hab = sum((np.clip(habitual(d, temp), 0, None) for d in devs if d["kind"] != "battery"), np.zeros(BLOCKS))
    floor = 0.05 if cust["segment"] == "residential" else 0.0
    base = np.clip(np.asarray(f["load"]["p50"]) - hab, floor, None)
    monthly = float(np.nanmean(H) * 24 * 30)
    return dict(site=site, customer=cust, segment=cust["segment"], tariff=tariff, devices=devs, base=base,
                pv=np.asarray(f["pv"]["p50"]), pv_fc=f["pv"], temp=temp, monthly_kwh=max(monthly, 30.0),
                connected_kw=float(site["connection_kw"] or 3.0), contract_kw=(site["contract_demand_kva"] * 0.9
                                                                               if site["contract_demand_kva"] else None),
                forecast=f, history=H, day=day, data_class=data_class, weather_hist=(gh, tp))


def dashboard(db: DB, site_id: str) -> dict:
    c = site_ctx(db, site_id)
    H = c["history"]
    y = np.nan_to_num(H[-1])
    gh, tp = c["weather_hist"]
    pv_cfg = (c["site"].get("json") or {}).get("pv") if c["site"]["solar_status"] == "existing" else None
    yday = c["day"] - pd.Timedelta(days=1)
    pv = SO.pv_ac_kw(gh[-2], tp[-2], yday.dayofyear, pv_cfg["kwp"], pv_cfg["lat"], pv_cfg["lon"],
                     pv_cfg.get("tilt", 20), pv_cfg.get("azimuth", 180)) if pv_cfg else np.zeros(BLOCKS)
    b = BAL.balance(y, pv)
    bill = BAL.settle_day(b["series"]["import_kw"], b["series"]["export_kw"], c["tariff"], c["monthly_kwh"],
                          c["connected_kw"], pv_kw=pv, load_kw=y)
    imp_m = float(np.nanmean(np.clip(H, 0, None)) * 24 * 30)
    md = float(np.nanmax(H)) / 0.9 if c["segment"] != "residential" else 0.0
    mbill = BAL.monthly_bill(c["tariff"], max(imp_m - b["totals"]["export_kwh"] * 30 * 0, 0),
                             b["totals"]["export_kwh"] * 30, c["connected_kw"], md)
    recs = db.query("SELECT * FROM recommendations WHERE site_id = ? ORDER BY created_at DESC", (site_id,))
    rules = db.query("SELECT * FROM automation_rules WHERE site_id = ?", (site_id,))
    cmds = db.query("SELECT * FROM control_commands WHERE site_id = ? ORDER BY created_at DESC LIMIT 20", (site_id,))
    f = c["forecast"]
    return dict(site=c["site"], segment=c["segment"], tariff=dict(id=c["tariff"]["id"], name=c["tariff"]["name"],
                                                                  settlement=c["tariff"]["settlement"]["mode"],
                                                                  label=c["tariff"]["label"]),
                today=dict(date=str(yday.date()), consumption_kw=y.tolist(), solar_kw=pv.tolist(),
                           import_kw=b["series"]["import_kw"].tolist(), export_kw=b["series"]["export_kw"].tolist(),
                           totals=b["totals"], cost=bill, solar_label="MODELLED from measured irradiance"),
                estimated_monthly_bill=mbill,
                tomorrow=dict(date=str(c["day"].date()), load=_l(f["load"]), pv=_l(f["pv"]),
                              expected_pv_kwh=f["expected_pv_kwh"], expected_load_kwh=f["expected_load_kwh"],
                              expected_surplus_kwh=f["expected_surplus_kwh"],
                              surplus_windows=[[FX._hh(a), FX._hh(b)] for a, b in f["surplus_windows"]],
                              evening_peak_at=FX._hh(f["evening_peak_block"]), method=f["method"]),
                recommendations=dict(count=len(recs), proposed=sum(r["status"] == "proposed" for r in recs),
                                     expected_saving_rs=float(sum(r["json"].get("expected_saving_rs", 0)
                                                                  for r in recs if r["status"] in
                                                                  ("proposed", "approved", "scheduled", "executed")))),
                automation=dict(active_rules=sum(r["status"] == "active" for r in rules),
                                emergency_stop=db.setting(f"estop:{site_id}") == "1",
                                recent_commands=[dict(id=x["id"], asset=x["asset_id"], status=x["status"]) for x in cmds]),
                data_class=c["data_class"])


def _l(d):
    return {k: [round(float(x), 3) for x in v] for k, v in d.items()}


def plan(db: DB, site_id: str, actor: str) -> dict:
    """Strategies A-E, explainable recommendations (stored as 'proposed'), flexibility inventory."""
    c = site_ctx(db, site_id)
    t0 = time.time()
    cmp = compare(c["devices"], c["base"], c["pv"], c["temp"], c["tariff"], c["monthly_kwh"], c["connected_kw"],
                  contract_kw=c["contract_kw"])
    dc = {a["id"]: ("USER_ENTERED" if any(v == "USER_ENTERED" for v in (a["params"].get("data_class") or {}).values())
                    else "ESTIMATED") for a in db.query("SELECT * FROM assets WHERE site_id = ?", (site_id,))}
    recs = RC.build(c["site"], c["devices"], cmp, c["base"], c["pv_fc"], c["temp"], c["tariff"], c["monthly_kwh"],
                    c["connected_kw"], str(c["day"].date()), dc)
    db.execute("UPDATE recommendations SET status = 'expired' WHERE site_id = ? AND status = 'proposed'", (site_id,))
    stored = []
    for r in recs:
        if r.get("status") == "infeasible":
            continue
        rid = new_id("rec")
        db.insert("recommendations", dict(id=rid, site_id=site_id, asset_id=r["asset_id"], target_date=r["target_date"],
                                          created_at=time.time(), status="proposed", json=r))
        stored.append(dict(r, id=rid, status="proposed"))
    meta = {}
    conns = {x["kind"]: x["status"] for x in db.query("SELECT * FROM connectors WHERE site_id = ?", (site_id,))}
    approved_assets = {r["asset_id"] for r in db.query("SELECT asset_id FROM automation_rules WHERE site_id = ? AND "
                                                        "status = 'active'", (site_id,))}
    for d in c["devices"]:
        meta[d["id"]] = dict(data_class=dc.get(d["id"], "ESTIMATED"),
                             controller_online=bool(d.get("controller") and conns.get(d["controller"]) == "online"),
                             approved=d["id"] in approved_assets)
    inv = FX.inventory(c["devices"], meta, c["temp"])
    db.audit(actor, "plan", site_id, "ok", recommendations=len(stored))
    st = cmp["strategies"]
    for k in st:
        st[k].pop("device_kw", None)
    if not stored and "E" in st and "A" in st:
        stored.append(RC.no_action(c["site"], st["A"]["bill_rs"], st["E"]["bill_rs"]))
    f = c["forecast"]
    tomorrow = dict(pv_p10=_l(f["pv"])["p10"], pv_p50=_l(f["pv"])["p50"], pv_p90=_l(f["pv"])["p90"],
                    demand_baseline=st["A"]["load_kw"] if "A" in st else None,
                    demand_optimised=st["E"]["load_kw"] if "E" in st else None,
                    import_optimised=st["E"]["import_kw"] if "E" in st else None,
                    export_optimised=st["E"]["export_kw"] if "E" in st else None,
                    battery_optimised=st["E"]["battery_kw"] if "E" in st else None,
                    labels=dict(pv="FORECAST (MODELLED_PHYSICAL)", demand="FORECAST (MODELLED_STATISTICAL) + plan",
                                plan="MODELLED"))
    return dict(strategies=st, infeasible=cmp["infeasible"], recommendations=stored, flexibility=inv, tomorrow=tomorrow,
                base_kw=c["base"].tolist(), pv_kw=c["pv"].tolist(), solve_s=round(time.time() - t0, 2),
                tariff=c["tariff"]["id"], settlement=c["tariff"]["settlement"]["mode"])


def scenarios(db: DB, site_id: str, ids=None) -> list[dict]:
    c = site_ctx(db, site_id)
    try:
        c["rep_days"] = _rep_days(db, c["site"])[::3]          # Jan, Apr, Jul, Oct (for ECO-B / ECO-S)
    except Exception:                                        # public copy without the weather archive
        c["rep_days"] = None
    return SN.run_all(c, demo_summary(), ids)


# ---------------------------------------------------------------------------------------------- investments
def _rep_days(db: DB, site: dict):
    """12 representative days: the 15th of each month (real Mathura weather 2020)."""
    from ..realdata import weather as W
    w = W("Mathura", 2020)
    out = []
    for m in range(1, 13):
        d = pd.Timestamp(2020, m, 15)
        x = w.loc[str(d.date())]
        out.append((d, x["ghi"].values[:BLOCKS], x["temp_air"].values[:BLOCKS], pd.Timestamp(2020, m, 1).days_in_month))
    return out


def investments(db: DB, site_id: str, budget_rs: float | None = None, add_kwp: float | None = None,
                battery_kwh: float | None = None, pm_surya_ghar: bool = True) -> dict:
    c = site_ctx(db, site_id)
    seg = c["segment"]
    P = EC.CONSUMER
    pv_cfg = (c["site"].get("json") or {}).get("pv") or dict(kwp=0.0, tilt=20, azimuth=180, lat=27.49, lon=77.67)
    kwp0 = pv_cfg["kwp"] if c["site"]["solar_status"] == "existing" else 0.0
    add_kwp = add_kwp if add_kwp is not None else (2.0 if seg == "residential" else max(25.0, 0.25 * kwp0))
    batt = battery_kwh if battery_kwh is not None else (5.0 if seg == "residential" else 100.0)
    days = _rep_days(db, c["site"])
    profile = np.nanmean(c["history"], axis=0)
    hab = sum((np.clip(habitual(d, c["temp"]), 0, None) for d in c["devices"] if d["kind"] != "battery"),
              np.zeros(BLOCKS))
    base = np.clip(profile - hab, 0.05 if seg == "residential" else 0.0, None)
    battery_dev = AS.device_model("battery", AS.field_values("battery", dict(
        capacity_kwh=batt, power_kw=batt / 2, grid_charging=0 if seg == "residential" else 1))[0], "Battery (option)",
        "opt_battery")
    no_ctl = [d for d in c["devices"] if d["kind"] not in ("fixed",) and not d.get("controller")]

    def annual(kwp, extra_dev=None, strategy="E"):
        """(annual bill Rs, annual K-hours outside the comfort band while occupied) for one strategy."""
        tot, ckh = 0.0, 0.0
        for d, g, t, nd in days:
            pv = SO.pv_ac_kw(g, t, d.dayofyear, kwp, pv_cfg["lat"], pv_cfg["lon"], pv_cfg.get("tilt", 20),
                             pv_cfg.get("azimuth", 180)) if kwp > 0 else np.zeros(BLOCKS)
            devs = c["devices"] + ([extra_dev] if extra_dev else [])
            r = compare(devs, base, pv, t, c["tariff"], c["monthly_kwh"], c["connected_kw"], contract_kw=c["contract_kw"])
            st = r["strategies"]
            k = strategy if strategy in st else "A"
            tot += st[k]["bill_rs"] * nd
            ckh += st[k]["comfort_violation_kh"] * nd
        return tot, ckh

    t0 = time.time()
    ref, ref_c = annual(kwp0, strategy="A")
    opt, opt_c = annual(kwp0, strategy="E")
    alt = {k: annual(kwp0, strategy=k) for k in ("B", "C", "D")}
    sol, sol_c = annual(kwp0 + add_kwp, strategy="E")
    bat, bat_c = annual(kwp0, battery_dev, strategy="E")
    solbat, solbat_c = annual(kwp0 + add_kwp, battery_dev, strategy="E")
    cfa = EC.pm_surya_ghar_cfa(add_kwp) if (seg == "residential" and pm_surya_ghar and kwp0 + add_kwp <= 10) else 0.0
    # PM Surya Ghar CFA applies to a household's rooftop system; for an existing 3 kW system the extra kW may not
    # qualify - the customer must confirm eligibility (flag below)
    comfort_note = lambda kh: (f"leaves rooms outside the comfort band for {kh:,.0f} K-h a year (today's habit)"
                               if kh > 1 else None)
    opts = []
    opts.append(dict(option="1 Existing system", annual_bill_rs=ref, capex_rs=0.0, appraisal=None,
                     comfort_kh_y=ref_c, note=comfort_note(ref_c)))
    opts.append(dict(option="2 Optimisation, no new hardware", annual_bill_rs=opt, annual_saving_rs=ref - opt,
                     capex_rs=0.0, appraisal=None, comfort_kh_y=opt_c,
                     note="programme-funded / freemium for residential; keeps rooms inside the comfort band"
                     if ref_c > 1 else "programme-funded / freemium for residential"))
    for k, nm in (("B", "7a Tariff-only timers"), ("C", "7b Solar-surplus-only"), ("D", "7c Static timer schedule")):
        bill_k, c_k = alt[k]
        opts.append(dict(option=nm, annual_bill_rs=bill_k, annual_saving_rs=ref - bill_k, capex_rs=0.0, appraisal=None,
                         comfort_kh_y=c_k, note=("cheaper partly because it keeps today's AC use, which "
                                                 + comfort_note(c_k)) if c_k > opt_c + 1 and bill_k < opt else
                         comfort_note(c_k)))
    hw = {}                                         # appraisal inputs, reused by the sensitivity analysis

    def hardware(name, capex, saving, life, **kw):
        hw[name] = dict(capex=capex, annual_saving=saving, life_years=life, **kw)
        return EC.appraise(capex, saving, life, P["discount_rate"], budget_rs, **kw)

    cap_s = P["solar_capex_rs_per_kwp"] * add_kwp
    n_sol = f"3 Additional solar +{add_kwp:g} kWp"
    a_s = hardware(n_sol, cap_s, opt - sol, P["solar_life_y"], om_per_year=P["solar_om_rs_per_kwp_y"] * add_kwp,
                   degradation=P["solar_degradation"], escalation=P["tariff_escalation"], subsidy=cfa)
    opts.append(dict(option=n_sol, annual_bill_rs=sol, annual_saving_rs=opt - sol, comfort_kh_y=sol_c,
                     capex_rs=cap_s, subsidy_rs=cfa, subsidy_note="PM Surya Ghar CFA, only if the customer confirms "
                     "eligibility" if cfa else None, appraisal=_ap(a_s)))
    cap_b = P["battery_capex_rs_per_kwh"] * batt
    n_bat = f"4 Battery {batt:g} kWh"
    a_b = hardware(n_bat, cap_b, opt - bat, P["battery_life_y"], om_per_year=P["battery_om_rs_y"],
                   escalation=P["tariff_escalation"])
    opts.append(dict(option=n_bat, annual_bill_rs=bat, annual_saving_rs=opt - bat, capex_rs=cap_b, comfort_kh_y=bat_c,
                     appraisal=_ap(a_b)))
    n_ctl = len(no_ctl)
    cap_a = P["automation_rs_per_device"] * n_ctl
    n_aut = f"5 Load automation ({n_ctl} controller(s))"
    a_a = hardware(n_aut, cap_a, (ref - opt) * 0.5, P["automation_life_y"]) if n_ctl else None
    opts.append(dict(option=n_aut, capex_rs=cap_a, annual_saving_rs=(ref - opt) * 0.5 if n_ctl else 0.0,
                     note="ASSUMED: without a controller half of the optimisation saving is realised manually"
                     if n_ctl else "every flexible device already has a controller", appraisal=_ap(a_a) if a_a else None))
    n_sb = f"6 Solar +{add_kwp:g} kWp + battery {batt:g} kWh"
    a_sb = hardware(n_sb, cap_s + cap_b, opt - solbat, P["battery_life_y"],
                    om_per_year=P["solar_om_rs_per_kwp_y"] * add_kwp + P["battery_om_rs_y"],
                    escalation=P["tariff_escalation"], subsidy=cfa)
    opts.append(dict(option=n_sb, annual_bill_rs=solbat, annual_saving_rs=opt - solbat, capex_rs=cap_s + cap_b,
                     subsidy_rs=cfa, appraisal=_ap(a_sb), comfort_kh_y=solbat_c,
                     note="appraised over the battery life (10 y), conservative for the solar part"))
    top = max((o for o in opts if o.get("appraisal")), key=lambda o: o["appraisal"]["npv_rs"], default=None)
    best = max((o for o in opts if (o.get("appraisal") or {}).get("recommended")),
               key=lambda o: o["appraisal"]["npv_rs"], default=None)
    sens = None
    if top:
        b = hw[top["option"]]
        sens = EC.sensitivity(b, dict(capex=(b["capex"] * 0.7, b["capex"] * 1.3),
                                      annual_saving=(b["annual_saving"] * 0.7, b["annual_saving"] * 1.3),
                                      escalation=(0.0, 0.06), rate=(0.08, 0.14)), rate=P["discount_rate"])
    return dict(site=site_id, segment=seg, options=opts, best=best["option"] if best else None,
                highest_npv=top["option"] if top else None, sensitivity=sens,
                method="annual bill = sum over 12 representative days (15th of each month, real 2020 weather) x days "
                       "in the month; the site's average daily load profile is used every month (limitation: no "
                       "seasonal load model for this site). Hardware options (3, 4, 6) are credited only with the saving "
                       "they add on top of option 2 (optimisation of the existing system), so the optimisation saving "
                       "is never counted twice. Comfort is reported beside the bill: a cheaper option that leaves rooms "
                       "hotter is not the same service", assumptions=P, budget_rs=budget_rs,
                runtime_s=round(time.time() - t0, 1),
                rule="equipment is recommended only when NPV > 0, payback < life and it fits the stated budget; the "
                     "sensitivity uses the same subsidy, O&M, degradation and escalation as the appraisal")


def _ap(a):
    return {k: a[k] for k in ("capex_rs", "net_capex_rs", "annual_saving_y1_rs", "npv_rs", "irr", "simple_payback_years",
                              "discounted_payback_years", "affordable", "recommended", "verdict", "life_years")}


def modify_recommendation(db: DB, rid: str, start_h: float, actor: str) -> dict:
    """Customer moves a recommended run/store/EV action to another start time. The new time must stay inside the
    device's own allowed window; the saving is re-billed for that device alone. Returns the updated record."""
    from .automation import _hm
    r = db.get("recommendations", rid)
    j = r["json"]
    if j.get("model") not in ("run", "store", "ev"):
        raise ValueError("only run-, store- and EV-type actions can be moved; thermal and battery plans are re-optimised")
    c = site_ctx(db, r["site_id"])
    flex = [d for d in c["devices"] if d["kind"] != "fixed"]
    i = next((k for k, d in enumerate(flex) if d.get("id") == r["asset_id"]), None)
    if i is None:
        raise ValueError("device no longer registered")
    d = flex[i]
    prof = np.asarray(j["profile_kw"], float)
    on = np.where(np.abs(prof) > 1e-6)[0]
    if not len(on):
        raise ValueError("nothing to move")
    shift = int(round(start_h * 4)) - int(on.min())
    new = np.roll(prof, shift)
    lo, hi = (d["params"].get("window") or d["params"].get("plugged") or [0, BLOCKS])
    blocks = (np.arange(BLOCKS) - lo) % BLOCKS if hi < lo else None
    new_on = (on + shift) % BLOCKS
    inside = all(((b - lo) % BLOCKS) < ((hi - lo) % BLOCKS) for b in new_on) if hi < lo else \
        all(lo <= b < hi for b in new_on) and on.max() + shift < BLOCKS and on.min() + shift >= 0
    if not inside:
        raise ValueError(f"the new time leaves the device's allowed window {_hm(lo / 4)}-{_hm(hi / 4)}")
    base = c["base"] + sum((np.asarray(x["params"]["profile_kw"]) for x in c["devices"] if x["kind"] == "fixed"),
                           np.zeros(BLOCKS))
    hab = [habitual(x, c["temp"]) for x in flex]
    a = evaluate(flex, hab, base, c["pv"], c["tariff"], c["monthly_kwh"], c["connected_kw"])["bill"]["total_rs"]
    trial = list(hab)
    trial[i] = new
    b = evaluate(flex, trial, base, c["pv"], c["tariff"], c["monthly_kwh"], c["connected_kw"])["bill"]["total_rs"]
    nj = dict(j, profile_kw=new.tolist(), start_block=int(new_on.min()), end_block=int(new_on.max()) + 1,
              window=f"{_hm(new_on.min() / 4)}-{_hm((new_on.max() + 1) / 4)}", expected_saving_rs=float(a - b),
              modified_by_customer=True, original_window=j.get("window"),
              saving_basis="this device alone at the customer's chosen time, re-billed (day-equivalent)")
    db.update("recommendations", "id", rid, json=nj)
    db.audit(actor, "recommendation_modified", rid, "ok", start_h=start_h)
    return db.get("recommendations", rid)
