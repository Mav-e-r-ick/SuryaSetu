"""
WP5 — 12-month backtest of one Business mall under the official tariff (WP11: also a Surya300 home and the plant,
simulate_flex below, on the same forecaster, optimiser, bill engine and M&V).

    python tools/backtest_year.py --site SITE-281 --tariff MH_TPC-D_HT-II-Commercial_FY2025-26.json --year 2025

Labels (never mixed in one series): site attributes and load SYNTHETIC (Surya300 mall, calibrated in WP4); weather
REAL_PUBLIC (NASA POWER hourly, Mumbai); tariff from the official order (MERC, TPC-D); execution SIMULATED_EXECUTION.

Two twins of the same mall share every random draw (common random numbers), so their difference is SuryaSetu alone:
  baseline  usual control every day: what the mall does without SuryaSetu (the WP4 usual controller);
  managed   each day d: a forecast issued at 00:00 IST on d from days before d only (WP3 service, refitted weekly);
            a plan for d (WP2 optimiser with the WP4 chiller plant) given the month's demand so far; execution against
            the ACTUAL weather and load, where a local controller tracks the planned zone temperature within the
            plant's capacity and the other assets follow the plan; re-plans at 12:00 and 17:00 from what has happened
            (measured load, solar, asset power and zone temperature). A day without a feasible plan runs usual control.
The year before the backtest (pre-period) is the baseline twin only: the M&V baseline period and the forecaster's
first year of history. Both twins are billed month by month with the one bill engine (suryasetu/tariff/engine.py).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from .. import realdata as RD
from ..core import forecasting as FC
from ..core import plan_status as PS
from ..core import site_optimiser as SO
from ..sites import mall as ML
from ..tariff import engine as TE
from ..tariff import model as TM

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "results" / "hackathon" / "backtest"
VERSION = "backtest/1"
N, DT = 96, 0.25
H = np.arange(N) / 4
BANNER = "SYNTHETIC SITE · REAL TARIFF · SIMULATED EXECUTION"
LABELS = dict(site="SYNTHETIC: Surya300 mall attributes; load = WP4 mall model calibrated to the Surya300 package",
              weather="REAL_PUBLIC: NASA POWER hourly, Mumbai (equal mix of two grid cells, A-MALL-15)",
              tariff="REAL: official tariff order (reference in tariff.source)",
              execution="SIMULATED_EXECUTION: no real equipment was controlled",
              noise="SYNTHETIC: non-HVAC load = fitted profile + a Surya300 package residual day of the same day type (A-BT-02)")


@dataclass(frozen=True)
class Config:
    site_id: str = "SITE-281"
    tariff: str = "MH_TPC-D_HT-II-Commercial_FY2025-26.json"
    start: str = "2025-04-01"
    end: str = "2026-03-31"
    pre_start: str = "2024-04-01"          # baseline year (no SuryaSetu): M&V baseline period, forecaster history
    replan_at: tuple = ("12:00", "17:00")  # A-BT-05
    refit_every_days: int = 7              # A-BT-04
    seed: int = 20250401
    temp_fc_sd_c: float = 1.0              # A-BT-03: day-ahead weather forecast error (house convention,
    ghi_fc_sd: float = 0.10                #   suryasetu/backtest/feeder_forecast.py); humidity x N(1, 0.05)
    qv_fc_sd: float = 0.05
    inland_share: float = RD.MUMBAI_INLAND_SHARE
    pf: float = 0.98                       # A-OPT-01
    baseline_early_start_h: float = 0.0    # sensitivity: the usual controller starts cooling this long before opening
    n_boot: int = 400                      # M&V bootstrap replicates (suryasetu/backtest/mv.py)

    @staticmethod
    def for_year(site_id: str, tariff: str, year: int, **kw) -> "Config":
        """Financial year `year`-`year+1` (April to March), with the year before it as the baseline period."""
        return Config(site_id=site_id, tariff=tariff, start=f"{year}-04-01", end=f"{year + 1}-03-31",
                      pre_start=f"{year - 1}-04-01", **kw)


def tariff_path(name: str) -> Path:
    p = Path(name)
    return p if p.exists() else TM.TARIFF_DIR / name


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------------------------------------- truth
def package_residuals(sid: str, m: ML.Mall):
    """Surya300 package load minus the calibrated model (fitted non-HVAC profile + usual plant on the package
    weather), one row of 96 per package day, with its weekday (SYNTHETIC)."""
    from ..s300 import service as SV
    run = SV.compute({})
    R, wd = [], []
    for d in run.model.dates:
        x = SV.site_day(run, sid, d)
        drv = ML.drive(m, np.asarray(x["weather"]["temp_c"], float), np.asarray(x["weather"]["ghi_wm2"], float))
        P = ML.usual(m, drv, ML.periodic_t0(m, drv, cycles=2))["plant_kw"]
        R.append(np.asarray(x["load_kw"], float) - P - np.asarray(m.base_kw))
        wd.append(pd.Timestamp(d).weekday())
    return np.array(R), np.array(wd), [str(d) for d in run.model.dates]


@dataclass
class Truth:
    dates: list
    temp: np.ndarray            # (D, 96) actual weather, REAL_PUBLIC
    ghi: np.ndarray
    qv: np.ndarray
    temp_fc: np.ndarray         # (D, 96) day-ahead forecast (actual + error, A-BT-03)
    ghi_fc: np.ndarray
    qv_fc: np.ndarray
    nonhvac: np.ndarray         # (D, 96) non-HVAC load, SYNTHETIC
    pv: np.ndarray              # (D, 96) actual solar (pvlib path, actual weather)
    pv_fc: np.ndarray           # (D, 96) solar point forecast (forecast weather)
    plant_b: np.ndarray         # (D, 96) baseline twin plant power
    temp_b: np.ndarray          # (D, 97) baseline twin zone temperature
    residual_day: np.ndarray    # (D,) package day drawn for the non-HVAC residual
    fingerprint: dict

    def idx(self, day) -> int:
        return self.dates.index(pd.Timestamp(day).date())

    @property
    def gross_b(self):
        return self.nonhvac + self.plant_b


def build_truth(cfg: Config, m: ML.Mall) -> Truth:
    days = pd.date_range(cfg.pre_start, cfg.end, freq="D")
    D = len(days)
    W = RD.mumbai_weather(cfg.pre_start, cfg.end, cfg.inland_share)
    mat = lambda c: W[c].to_numpy(float).reshape(D, N)
    temp, ghi, qv = mat("temp_air"), np.clip(mat("ghi"), 0, None), np.clip(mat("qv_g_kg"), 0, None)
    R, wd, pdays = package_residuals(cfg.site_id, m)
    pool = {True: np.where(wd >= 5)[0], False: np.where(wd < 5)[0]}
    pick, e_t, e_g, e_q = (np.empty(D, int), np.empty(D), np.empty(D), np.empty(D))
    for j, d in enumerate(days):                 # one generator per calendar day: a day's draws never depend on the period
        rng = np.random.default_rng([cfg.seed, d.toordinal()])
        pick[j] = int(rng.choice(pool[d.weekday() >= 5]))
        e_t[j] = rng.normal(0.0, cfg.temp_fc_sd_c)
        e_g[j] = np.clip(rng.normal(1.0, cfg.ghi_fc_sd), 0.5, 1.5)
        e_q[j] = np.clip(rng.normal(1.0, cfg.qv_fc_sd), 0.5, 1.5)
    nonhvac = np.clip(np.asarray(m.base_kw)[None, :] + R[pick], 0, None)
    temp_fc, ghi_fc, qv_fc = temp + e_t[:, None], ghi * e_g[:, None], qv * e_q[:, None]
    doy = days.dayofyear
    pv = np.array([ML.pv_kw(m, ghi[j], temp[j], int(doy[j])) for j in range(D)])
    pv_fc = np.array([ML.pv_kw(m, ghi_fc[j], temp_fc[j], int(doy[j])) for j in range(D)])
    P, TT, T0 = [], [], None
    for j in range(D):
        drv = ML.drive(m, temp[j], ghi[j], qv[j])
        e = cfg.baseline_early_start_h
        u = ML.usual(m, drv, ML.periodic_t0(m, drv, early_start_h=e) if T0 is None else T0, e)
        T0 = float(u["temp_c"][-1])
        P.append(u["plant_kw"])
        TT.append(u["temp_c"])
    fp = dict(weather_sha256=_sha(np.round(W.to_numpy(float), 6).tobytes()), package_days=f"{pdays[0]}..{pdays[-1]}",
              package_residual_sha256=_sha(np.round(R, 6).tobytes()), mall=ML.summary(m))
    return Truth([d.date() for d in days], temp, ghi, qv, temp_fc, ghi_fc, qv_fc, nonhvac, pv, pv_fc,
                 np.array(P), np.array(TT), pick, fp)


# ---------------------------------------------------------------------------------------------- billing helpers
def kva_md(import_kw, tv: TM.TariffVersion, pf: float):
    """(MD in the billing-demand window, MD at any hour) of one day, in the tariff's demand unit."""
    D = tv.demand
    iv = np.clip(np.asarray(import_kw, float), 0, None) * DT / pf
    return (TE.max_demand(iv, 15, D.integration_min, D.alignment, TE.in_window(H, *D.window)),
            TE.max_demand(iv, 15, D.integration_min, D.alignment))


def day_intervals(day, import_kw, export_kw) -> dict:
    return dict(ts=pd.date_range(str(day), periods=N, freq="15min"), import_kwh=np.asarray(import_kw, float) * DT,
                export_kwh=np.asarray(export_kw, float) * DT)


def net(gross, pv):
    x = np.asarray(gross, float) - np.asarray(pv, float)
    return np.clip(x, 0, None), np.clip(-x, 0, None)


def size_contract(tv, imports, pf):
    """A-OPT-02 on the baseline year: 110 % of the highest unmanaged 30-min demand, rounded up to 50 (tariff unit)."""
    from ..s300 import business_plan as BP
    peak = max(kva_md(x, tv, pf)[1] for x in imports)
    return math.ceil(peak * BP.CD_MARGIN / BP.CD_STEP) * BP.CD_STEP, peak


def history_billing_demand(tv, dates, imports, cd, pf, hist=()):
    """Billing demand of each calendar month of `dates` (the order's rule, oldest first), continuing `hist`."""
    hist = list(hist)
    mds = {}
    for d, x in zip(dates, imports):
        k = (d.year, d.month)
        mds[k] = max(mds.get(k, 0.0), kva_md(x, tv, pf)[0])
    for k in sorted(mds):
        hist.append(TE.billing_demand(tv, mds[k], cd, hist))
    return hist


# ---------------------------------------------------------------------------------------------- execution
def track(m: ML.Mall, drv: dict, i: int, T: float, target: float, precool: np.ndarray):
    """Local controller for one interval: the cooling that brings the zone to the planned temperature, within
    [latent load while open, rated capacity while open or pre-cooling, 0 otherwise]. Returns (cooling kWth, next T)."""
    occ = bool(drv["open"][i])
    lat = float(drv["latent_served"][i]) if occ else 0.0
    ub = m.qc_rated_kw if (occ or precool[i]) else 0.0
    a, c, d = float(drv["a"][i]), float(drv["c"][i]), float(drv["d"][i])
    q = lat + (a * T + c - target) / d
    q = min(max(q, lat), max(ub, lat))
    return q, a * T + c - d * (q - lat)


def _with_t0(site: SO.Site, plant_id: str, t0: float) -> SO.Site:
    assets = []
    for a in site.assets:
        if a["asset_id"] == plant_id:
            a = dict(a, params=dict(a["params"], t0_c=round(float(t0), 6)))
        assets.append(a)
    return replace(site, assets=assets)


def _hhmm(s: str) -> int:
    h, mm = (int(v) for v in s.split(":"))
    if mm % 15:
        raise ValueError("re-plan times fall on 15-minute boundaries")
    return h * 4 + mm // 15


def _mv_version() -> str:
    from . import mv as MV
    return MV.VERSION


def run_id(cfg: Config, truth: Truth, site: SO.Site) -> str:
    payload = dict(v=VERSION, cfg=asdict(cfg), tariff_sha256=_sha(tariff_path(cfg.tariff).read_bytes()),
                   truth=truth.fingerprint, contract=[site.contract_demand, site.contract_unit],
                   code=dict(model=ML.MODEL, forecaster=FC.VERSION, optimiser=SO.VERSION, mv=_mv_version()))
    return "BT-" + _sha(json.dumps(payload, sort_keys=True, default=str).encode())[:12].upper()


def simulate(cfg: Config, progress=None) -> dict:
    """Run the year. Returns the truth, both twins' interval series, daily records and monthly bills."""
    from ..s300 import business_plan as BP
    if cfg.site_id not in BP.MALLS:
        if site_kind(cfg.site_id) in ("Home", "Fertiliser"):
            return simulate_flex(cfg, progress)
        raise ValueError(f"{cfg.site_id} is not a Surya300 mall ({BP.MALLS[0]}..{BP.MALLS[-1]}), home or the fertiliser plant")
    tv = TM.load(tariff_path(cfg.tariff))
    start, end = pd.Timestamp(cfg.start).date(), pd.Timestamp(cfg.end).date()
    if not (tv.valid_on(start) and tv.valid_on(end)):
        raise ValueError(f"tariff {tv.id} is valid {tv.valid_from}..{tv.valid_to}, not {start}..{end}")
    m = ML.from_surya300(cfg.site_id)
    if m.tes_kwh_th > 0:
        raise NotImplementedError("chilled-water storage is not executed by the backtest controller")
    truth = build_truth(cfg, m)
    j0 = truth.idx(start)
    pre = slice(0, j0)
    imp_b, exp_b = net(truth.gross_b, truth.pv)
    cd, cd_peak = size_contract(tv, imp_b[pre], cfg.pf)
    unit = tv.demand.unit if tv.demand else "kVA"
    pre_hist = history_billing_demand(tv, truth.dates[pre], imp_b[pre], cd, cfg.pf)
    base_site = BP.mall_site(cfg.site_id)
    site = replace(base_site, tariff=tv, contract_demand=cd, contract_unit=unit, pf=cfg.pf,
                   labels=dict(base_site.labels, contract_note=(
                       f"ASSUMED (A-OPT-02): 110 % of the highest unmanaged 30-min demand of the baseline year "
                       f"({cd_peak:.0f} {unit}, {cfg.pre_start}..{truth.dates[j0 - 1]}), rounded up to 50")))
    if cfg.baseline_early_start_h:
        site = replace(site, assets=[dict(a, params=dict(a["params"], usual_early_start_h=cfg.baseline_early_start_h))
                                     if a["type"] == "chiller" and a["params"].get("model") == ML.MODEL else a
                                     for a in site.assets])
    rid = run_id(cfg, truth, site)
    plant = next(a for a in site.assets if a["type"] == "chiller" and a["params"].get("model") == ML.MODEL)
    pid = plant["asset_id"]
    precool_h = float(plant["params"].get("precool_h", ML.PRECOOL_H))
    precool = TE.in_window(H, (m.open_h - precool_h) % 24, m.open_h)
    others = None                          # the planner's other asset rows (set from the first plan)
    sites = {cfg.site_id: FC.SiteDays(cfg.site_id, truth.dates, truth.gross_b, truth.pv, truth.temp, truth.temp_fc,
                                      truth.pv_fc, float(m.inverter_kw or 0) or None)}
    ks = [_hhmm(t) for t in cfg.replan_at]
    segs = [0] + ks + [N]
    opts = dict(pf=cfg.pf, consumption_provenance="SIMULATED_EXECUTION")
    hist_m, hist_b = list(pre_hist), list(pre_hist)
    st_m = st_b = None
    month = None
    model, model_day = None, None
    Tm = float(truth.temp_b[j0 - 1][-1])
    gross_m_all, plant_m_all, temp_m_all, daily, plans = [], [], [], [], []
    for j in range(j0, len(truth.dates)):
        d = truth.dates[j]
        if (d.year, d.month) != month:
            if month is not None:
                hist_m.append(TE.billing_demand(tv, st_m.md_window, cd, hist_m))
                hist_b.append(TE.billing_demand(tv, st_b.md_window, cd, hist_b))
            month = (d.year, d.month)
            st_m = TE.MonthState(history_billing_demand=tuple(hist_m), provenance="SIMULATED_EXECUTION")
            st_b = TE.MonthState(history_billing_demand=tuple(hist_b), provenance="SIMULATED (baseline twin)")
        if model is None or (d - model_day).days >= cfg.refit_every_days:
            model, model_day = FC.LoadForecaster().fit(sites, d), d
        f = FC.forecast_day(sites, cfg.site_id, d, model)
        f.update(ghi_wm2=truth.ghi_fc[j], qv_g_kg=truth.qv_fc[j],
                 provenance=f"{FC.VERSION} on the baseline twin's history (SYNTHETIC); weather forecast = NASA POWER "
                            "actual + error (A-BT-03)")
        site_d = _with_t0(site, pid, Tm)
        drv = ML.drive(m, truth.temp[j], truth.ghi[j], truth.qv[j])
        res = SO.optimise(site_d, d, f, st_m)
        ok = res["plan_status"]["status"] == PS.FEASIBLE
        if others is None:
            others = [r["asset_id"] for r in res["assets"] if r["asset_id"] != pid]
        T = np.empty(N + 1)
        T[0] = Tm
        q = np.zeros(N)
        exe = {a: np.zeros(N) for a in others}
        usual = {a: np.zeros(N) for a in others}
        rids, replans_ok, replans_failed = [res["run_id"]], 0, 0
        if not ok:
            u = ML.usual(m, drv, Tm, cfg.baseline_early_start_h)
            q, T = np.asarray(u["qc"], float), np.asarray(u["temp_c"], float)
        else:
            rows0 = {r["asset_id"]: r for r in res["assets"]}
            for a in others:
                usual[a] = np.asarray(rows0[a]["usual_kw"], float)
            cur = res
            for s in range(len(segs) - 1):
                ka, kb = segs[s], segs[s + 1]
                if s > 0:
                    pkw = ML.plant_kw(m, q[:ka])
                    g = truth.gross_b[j][:ka] - truth.plant_b[j][:ka] + pkw + sum(exe[a][:ka] - usual[a][:ka] for a in others)
                    f2 = dict(f)
                    for key, act in (("temp_c", truth.temp[j]), ("ghi_wm2", truth.ghi[j]), ("qv_g_kg", truth.qv[j])):
                        v = np.array(f[key], float)
                        v[:ka] = act[:ka]
                        f2[key] = v
                    actuals = dict(load_kw=g, pv_kw=truth.pv[j][:ka], asset_kw={pid: pkw, **{a: exe[a][:ka] for a in others}},
                                   zone_c={pid: float(T[ka])})
                    r2 = SO.replan(site_d, f"{d} {cfg.replan_at[s - 1]}", actuals, forecast=f2, previous=cur, state=st_m)
                    rids.append(r2["run_id"])
                    if r2["plan_status"]["status"] == PS.FEASIBLE:
                        cur, replans_ok = r2, replans_ok + 1
                    else:
                        replans_failed += 1
                rows = {r["asset_id"]: r for r in cur["assets"]}
                Tp = np.asarray(rows[pid]["extra"]["temp_c"], float)
                for i in range(ka, kb):
                    q[i], T[i + 1] = track(m, drv, i, T[i], Tp[i + 1], precool)
                for a in others:
                    exe[a][ka:kb] = np.asarray(rows[a]["plan_kw"], float)[ka:kb]
        pkw = ML.plant_kw(m, q)
        gross_m = truth.gross_b[j] - truth.plant_b[j] + pkw + sum(exe[a] - usual[a] for a in others)
        Tm = float(T[N])
        im, em = net(gross_m, truth.pv[j])
        ib, eb = imp_b[j], exp_b[j]
        cm = TE.day_cost(day_intervals(d, im, em), tv, cd, unit, st_m, opts)
        cb = TE.day_cost(day_intervals(d, ib, eb), tv, cd, unit, st_b, opts)
        st_m = st_m.after(cm["bill"])
        st_b = st_b.after(cb["bill"])
        gross_m_all.append(gross_m)
        plant_m_all.append(pkw)
        temp_m_all.append(T)
        occ = drv["open"]
        lo, hi = m.comfort_c
        dlt = (gross_m - truth.gross_b[j]) * DT
        added, removed = float(np.clip(dlt, 0, None).sum()), float(np.clip(-dlt, 0, None).sum())
        y = truth.gross_b[j]
        p10, p50, p90 = (np.asarray(f[k], float) for k in ("base_q10", "base_q50", "base_q90"))
        Tb = truth.temp_b[j]
        daily.append(dict(
            date=str(d), month=f"{d.year}-{d.month:02d}", weekday=d.weekday(),
            plan_status="FEASIBLE" if ok else "NO FEASIBLE PLAN: usual control", replans_ok=replans_ok,
            replans_failed=replans_failed, plan_run_ids=",".join(rids),
            forecast_mae_kw=float(np.abs(y - p50).mean()), forecast_coverage=float(((y >= p10) & (y <= p90)).mean()),
            tmax_c=float(truth.temp[j].max()), tmin_c=float(truth.temp[j].min()), qv_mean_g_kg=float(truth.qv[j].mean()),
            ghi_kwh_m2=float(truth.ghi[j].sum() * DT / 1000),
            baseline_kwh=float(y.sum() * DT), managed_kwh=float(gross_m.sum() * DT), pv_kwh=float(truth.pv[j].sum() * DT),
            baseline_import_kwh=float(ib.sum() * DT), managed_import_kwh=float(im.sum() * DT),
            added_kwh=added, removed_kwh=removed, shifted_kwh=min(added, removed),
            avoided_kwh=max(removed - added, 0.0), rebound_kwh=max(added - removed, 0.0),
            baseline_plant_kwh=float(truth.plant_b[j].sum() * DT), managed_plant_kwh=float(pkw.sum() * DT),
            baseline_md=float(cb["window_md"]), managed_md=float(cm["window_md"]),
            baseline_energy_inr=float(cb["energy_inr"]), managed_energy_inr=float(cm["energy_inr"]),
            baseline_demand_increase_inr=float(cb["demand_increase_inr"] + cb["excess_increase_inr"]),
            managed_demand_increase_inr=float(cm["demand_increase_inr"] + cm["excess_increase_inr"]),
            baseline_mean_open_c=float(Tb[1:][occ].mean()), managed_mean_open_c=float(T[1:][occ].mean()),
            baseline_max_open_c=float(Tb[1:][occ].max()), managed_max_open_c=float(T[1:][occ].max()),
            baseline_above_band_ch=float(np.clip(Tb[1:][occ] - hi, 0, None).sum() * DT),
            managed_above_band_ch=float(np.clip(T[1:][occ] - hi, 0, None).sum() * DT),
            baseline_below_band_ch=float(np.clip(lo - Tb[1:][occ], 0, None).sum() * DT),
            managed_below_band_ch=float(np.clip(lo - T[1:][occ], 0, None).sum() * DT)))
        plans.append(dict(date=str(d), run_ids=rids, status=res["plan_status"]["status"],
                          diagnostic=None if ok else res["plan_status"].get("diagnostic")))
        if progress:
            progress(j - j0 + 1, len(truth.dates) - j0, daily[-1])
    rep = slice(j0, len(truth.dates))
    gm = np.array(gross_m_all)
    im_all, em_all = net(gm, truth.pv[rep])
    ts = pd.date_range(cfg.start, periods=gm.size, freq="15min")
    frame = lambda i, e: pd.DataFrame(dict(ts=ts, import_kwh=i.ravel() * DT, export_kwh=e.ravel() * DT))
    bills_b = TE.bill_months(frame(imp_b[rep], exp_b[rep]), tv, cd, unit, pre_hist, dict(opts, consumption_provenance="SIMULATED (baseline twin)"))
    bills_m = TE.bill_months(frame(im_all, em_all), tv, cd, unit, pre_hist, opts)
    intervals = pd.DataFrame(dict(
        ts=pd.date_range(cfg.pre_start, periods=truth.gross_b.size, freq="15min"),
        period=np.repeat(np.where(np.arange(len(truth.dates)) < j0, "pre", "report"), N),
        temp_c=truth.temp.ravel(), ghi_wm2=truth.ghi.ravel(), qv_g_kg=truth.qv.ravel(), pv_kw=truth.pv.ravel(),
        baseline_kw=truth.gross_b.ravel(), baseline_import_kw=imp_b.ravel(), baseline_zone_c=truth.temp_b[:, 1:].ravel(),
        managed_kw=np.r_[np.full(j0 * N, np.nan), gm.ravel()],
        managed_import_kw=np.r_[np.full(j0 * N, np.nan), im_all.ravel()],
        managed_zone_c=np.r_[np.full(j0 * N, np.nan), np.array(temp_m_all)[:, 1:].ravel()]))
    return dict(run_id=rid, cfg=cfg, mall=m, kind="Mall", noun="mall", truth=truth, site=site, tariff=tv, contract_demand=cd, contract_unit=unit,
                pre_history_billing_demand=pre_hist, intervals=intervals, daily=pd.DataFrame(daily), plans=plans,
                bills_baseline=bills_b, bills_managed=bills_m, labels=LABELS, banner=BANNER)


# ---------------------------------------------------------------------------------------------- home and industry (WP11)
FLEX_VERSION = "backtest-flex/1"
DRAW_WINDOW_DAYS = 15          # A-BT-15: package days drawn within +-15 days of the same day of year, same day type
JOB_DETECT_SHARE = 0.5         # A-BT-16: a package day has its job if the block lifts the load by half the job's power
KIND_NOUN = {"Mall": "mall", "Home": "home", "Fertiliser": "plant"}
FLEX_LABELS = dict(
    site="SYNTHETIC: Surya300 site attributes and equipment; load = Surya300 one-year volume set (S300-365-balanced), "
         "package days drawn by season and day type (A-BT-15)",
    weather="REAL_PUBLIC: NASA POWER hourly, Mumbai (equal mix of two grid cells, A-MALL-15): solar output, forecaster and M&V",
    tariff="REAL: official tariff order (reference in tariff.source)",
    execution="SIMULATED_EXECUTION: no real equipment was controlled",
    job="SYNTHETIC: the package's flexible job runs at its baseline hour on the days the package scheduled it (A-BT-16)")


def site_kind(sid: str) -> str:
    from ..s300 import service as SV
    return str(SV.site_detail(SV.compute({}), sid)["site"]["category"])


def tariff_for(sid: str) -> str:
    from ..s300 import business_plan as BP
    return BP.TARIFFS[site_kind(sid)] + ".json"


@dataclass
class FlexTruth:
    dates: list
    temp: np.ndarray
    ghi: np.ndarray
    qv: np.ndarray
    temp_fc: np.ndarray
    ghi_fc: np.ndarray
    qv_fc: np.ndarray
    gross_b: np.ndarray         # (D, 96) site load without SuryaSetu, SYNTHETIC
    job_kw: np.ndarray          # (D, 96) the job's baseline block inside gross_b (zero on days without the job)
    job_on: np.ndarray          # (D,) the package scheduled the job that day
    pv: np.ndarray
    pv_fc: np.ndarray
    package_day: np.ndarray     # (D,) index of the package day drawn
    fingerprint: dict

    def idx(self, day) -> int:
        return self.dates.index(pd.Timestamp(day).date())


def package_pool(sid: str, job: dict):
    """The site's package days: load (P, 96), the job block (96,), which days carry it, and each day's date."""
    from ..s300 import provider as PR
    x = PR.get().annual_site(sid)
    L = x.load_kw.to_numpy(float).reshape(-1, N)
    days = pd.to_datetime(x.ts.iloc[::N]).dt.date.tolist()
    s0, k = int(round(float(job["baseline_start_h"]) * 4)), int(round(float(job["duration_h"]) * 4))
    block = np.zeros(N)
    block[s0:s0 + k] = float(job["kw"])
    pre = L[:, max(s0 - k, 0):s0].mean(1)
    on = (L[:, s0:s0 + k].mean(1) - pre) > JOB_DETECT_SHARE * float(job["kw"])
    return L, block, on, days


def build_flex_truth(cfg: Config, sid: str, m: dict, job: dict) -> FlexTruth:
    from ..platform.solar import pv_ac_kw
    days = pd.date_range(cfg.pre_start, cfg.end, freq="D")
    D = len(days)
    W = RD.mumbai_weather(cfg.pre_start, cfg.end, cfg.inland_share)
    mat = lambda c: W[c].to_numpy(float).reshape(D, N)
    temp, ghi, qv = mat("temp_air"), np.clip(mat("ghi"), 0, None), np.clip(mat("qv_g_kg"), 0, None)
    L, block, on, pdays = package_pool(sid, job)
    nonjob = np.clip(L - block[None, :] * on[:, None], 0, None)
    pdoy = np.array([pd.Timestamp(d).dayofyear for d in pdays])
    pwe = np.array([pd.Timestamp(d).weekday() >= 5 for d in pdays])
    pick, e_t, e_g, e_q = (np.empty(D, int), np.empty(D), np.empty(D), np.empty(D))
    for j, d in enumerate(days):
        rng = np.random.default_rng([cfg.seed, d.toordinal()])
        dist = np.abs(pdoy - d.dayofyear)
        dist = np.minimum(dist, 365 - dist)
        pool = np.where((dist <= DRAW_WINDOW_DAYS) & (pwe == (d.weekday() >= 5)))[0]
        pick[j] = int(rng.choice(pool))
        e_t[j] = rng.normal(0.0, cfg.temp_fc_sd_c)
        e_g[j] = np.clip(rng.normal(1.0, cfg.ghi_fc_sd), 0.5, 1.5)
        e_q[j] = np.clip(rng.normal(1.0, cfg.qv_fc_sd), 0.5, 1.5)
    job_on = on[pick]
    job_kw = block[None, :] * job_on[:, None]
    gross = nonjob[pick] + job_kw
    temp_fc, ghi_fc, qv_fc = temp + e_t[:, None], ghi * e_g[:, None], qv * e_q[:, None]
    kwp, inv = float(m.get("dc_kwp") or 0), float(m.get("ac_kw") or 0) or np.inf
    doy = days.dayofyear
    pv = np.array([np.minimum(pv_ac_kw(ghi[j], temp[j], int(doy[j]), kwp, *ML.MUMBAI), inv) for j in range(D)])
    pv_fc = np.array([np.minimum(pv_ac_kw(ghi_fc[j], temp_fc[j], int(doy[j]), kwp, *ML.MUMBAI), inv) for j in range(D)])
    fp = dict(weather_sha256=_sha(np.round(W.to_numpy(float), 6).tobytes()),
              package_days=f"{pdays[0]}..{pdays[-1]} ({len(pdays)} days, S300-365-balanced)",
              package_load_sha256=_sha(np.round(L, 6).tobytes()), job_days_in_package=int(on.sum()),
              site=dict(site_id=sid, category=m["category"], dc_kwp=kwp, ac_kw=None if inv == np.inf else inv,
                        sanctioned_kw=float(m["limit_kw"]), pf=float(m["pf"]), job=dict(job)))
    return FlexTruth([d.date() for d in days], temp, ghi, qv, temp_fc, ghi_fc, qv_fc, gross, job_kw, job_on, pv, pv_fc,
                     pick, fp)


def _flex_md(import_kw, tv, pf):
    if tv.demand is not None:
        return kva_md(import_kw, tv, pf)
    x = np.clip(np.asarray(import_kw, float), 0, None).reshape(-1, 2).mean(1).max()
    return float(x), float(x)


def simulate_flex(cfg: Config, progress=None) -> dict:
    """The year for a Surya300 home or the fertiliser plant: the package's flexible job is the only planned asset; the
    baseline twin runs it at its baseline hour on the package's job days, the managed twin where the plan puts it."""
    from ..s300 import business_plan as BP
    from ..s300 import service as SV
    sd = SV.site_detail(SV.compute({}), cfg.site_id)
    m, job = sd["site"], sd["flexible_job"]
    tv = TM.load(tariff_path(cfg.tariff))
    start, end = pd.Timestamp(cfg.start).date(), pd.Timestamp(cfg.end).date()
    if not (tv.valid_on(start) and tv.valid_on(end)):
        raise ValueError(f"tariff {tv.id} is valid {tv.valid_from}..{tv.valid_to}, not {start}..{end}")
    base_site = BP.flex_site(cfg.site_id)
    if any(a["type"] in ("home_battery", "commercial_bess") for a in base_site.assets):
        raise NotImplementedError("the backtest does not model how a battery runs without SuryaSetu: pick a site without one")
    jobs = [a for a in base_site.assets if a["flex_enabled"] and not a["essential"]]
    if len(jobs) != 1:
        raise NotImplementedError(f"{cfg.site_id}: the backtest executes exactly one flexible job ({len(jobs)} found)")
    jid = jobs[0]["asset_id"]
    erow = next((e for e in sd["equipment"] if e.get("eligible")), {})
    job = dict(job, shift_cost_inr_kwh=float(erow.get("shift_cost_inr_kwh") or 0.0),
               window=f"start {int(erow.get('earliest_hour') or 0):02d}:00-{int(erow.get('last_start_hour') or 0):02d}:00 (package)")
    truth = build_flex_truth(cfg, cfg.site_id, m, job)
    j0 = truth.idx(start)
    pre = slice(0, j0)
    imp_b, exp_b = net(truth.gross_b, truth.pv)
    pf = base_site.pf or cfg.pf
    if tv.demand is not None:
        cd, cd_peak = size_contract(tv, imp_b[pre], pf)
        unit = tv.demand.unit
        pre_hist = history_billing_demand(tv, truth.dates[pre], imp_b[pre], cd, pf)
        cnote = (f"ASSUMED (A-OPT-02): 110 % of the highest unmanaged 30-min demand of the baseline year "
                 f"({cd_peak:.0f} {unit}, {cfg.pre_start}..{truth.dates[j0 - 1]}), rounded up to 50")
    else:
        cd, unit, pre_hist = None, "kW", []
        cnote = f"no contract demand in {tv.category}; sanctioned load {float(m['limit_kw']):g} kW (SYNTHETIC) sets the fixed charge"
    site = replace(base_site, contract_demand=cd, contract_unit=unit, pf=pf,
                   labels=dict(base_site.labels, contract_note=cnote))
    payload = dict(v=FLEX_VERSION, cfg=asdict(cfg), tariff_sha256=_sha(tariff_path(cfg.tariff).read_bytes()),
                   truth=truth.fingerprint, contract=[cd, unit], draw=[DRAW_WINDOW_DAYS, JOB_DETECT_SHARE],
                   code=dict(forecaster=FC.VERSION, optimiser=SO.VERSION, mv=_mv_version()))
    rid = "BT-" + _sha(json.dumps(payload, sort_keys=True, default=str).encode())[:12].upper()
    sites = {cfg.site_id: FC.SiteDays(cfg.site_id, truth.dates, truth.gross_b, truth.pv, truth.temp, truth.temp_fc,
                                      truth.pv_fc, float(m.get("ac_kw") or 0) or None)}
    ks = [_hhmm(t) for t in cfg.replan_at]
    segs = [0] + ks + [N]
    opts = dict(pf=pf, consumption_provenance="SIMULATED_EXECUTION", sanctioned_kw=float(m["limit_kw"]))
    hist_m, hist_b = list(pre_hist), list(pre_hist)
    st_m = st_b = None
    month = None
    model, model_day = None, None
    gross_m_all, daily, plans = [], [], []
    for j in range(j0, len(truth.dates)):
        d = truth.dates[j]
        if (d.year, d.month) != month:
            if month is not None and tv.demand is not None:
                hist_m.append(TE.billing_demand(tv, st_m.md_window, cd, hist_m))
                hist_b.append(TE.billing_demand(tv, st_b.md_window, cd, hist_b))
            month = (d.year, d.month)
            st_m = TE.MonthState(history_billing_demand=tuple(hist_m), provenance="SIMULATED_EXECUTION")
            st_b = TE.MonthState(history_billing_demand=tuple(hist_b), provenance="SIMULATED (baseline twin)")
        if model is None or (d - model_day).days >= cfg.refit_every_days:
            model, model_day = FC.LoadForecaster().fit(sites, d), d
        f = FC.forecast_day(sites, cfg.site_id, d, model)
        f.update(ghi_wm2=truth.ghi_fc[j], qv_g_kg=truth.qv_fc[j],
                 provenance=f"{FC.VERSION} on the baseline twin's history (SYNTHETIC); weather forecast = NASA POWER "
                            "actual + error (A-BT-03)")
        u_truth = truth.job_kw[j]
        exe = u_truth.copy()
        rids, replans_ok, replans_failed, status, start_h = [], 0, 0, "NO JOB TODAY", None
        if truth.job_on[j]:
            res = SO.optimise(site, d, f, st_m)
            rids.append(res["run_id"])
            ok = res["plan_status"]["status"] == PS.FEASIBLE
            status = "FEASIBLE" if ok else "NO FEASIBLE PLAN: usual control"
            if ok:
                row0 = next(r for r in res["assets"] if r["asset_id"] == jid)
                if not np.allclose(np.asarray(row0["usual_kw"], float), u_truth, atol=1e-6):
                    raise AssertionError(f"{d}: the planner's usual {jid} schedule differs from the package's baseline block")
                cur = res
                exe = np.zeros(N)
                for s in range(len(segs) - 1):
                    ka, kb = segs[s], segs[s + 1]
                    if s > 0:
                        g = truth.gross_b[j][:ka] - u_truth[:ka] + exe[:ka]
                        f2 = dict(f)
                        for key, act in (("temp_c", truth.temp[j]), ("ghi_wm2", truth.ghi[j]), ("qv_g_kg", truth.qv[j])):
                            v = np.array(f[key], float)
                            v[:ka] = act[:ka]
                            f2[key] = v
                        r2 = SO.replan(site, f"{d} {cfg.replan_at[s - 1]}", dict(load_kw=g, pv_kw=truth.pv[j][:ka],
                                                                                    asset_kw={jid: exe[:ka]}),
                                       forecast=f2, previous=cur, state=st_m)
                        rids.append(r2["run_id"])
                        if r2["plan_status"]["status"] == PS.FEASIBLE:
                            cur, replans_ok = r2, replans_ok + 1
                        else:
                            replans_failed += 1
                    row = next(r for r in cur["assets"] if r["asset_id"] == jid)
                    exe[ka:kb] = np.asarray(row["plan_kw"], float)[ka:kb]
                on = np.where(exe > 1e-6)[0]
                start_h = float(on[0] / 4) if len(on) else None
            plans.append(dict(date=str(d), run_ids=rids, status=res["plan_status"]["status"],
                              diagnostic=None if ok else res["plan_status"].get("diagnostic")))
        gross_m = truth.gross_b[j] - u_truth + exe
        im, em = net(gross_m, truth.pv[j])
        ib, eb = imp_b[j], exp_b[j]
        cm = TE.day_cost(day_intervals(d, im, em), tv, cd, unit, st_m, opts)
        cb = TE.day_cost(day_intervals(d, ib, eb), tv, cd, unit, st_b, opts)
        st_m = st_m.after(cm["bill"])
        st_b = st_b.after(cb["bill"])
        gross_m_all.append(gross_m)
        dlt = (gross_m - truth.gross_b[j]) * DT
        added, removed = float(np.clip(dlt, 0, None).sum()), float(np.clip(-dlt, 0, None).sum())
        y = truth.gross_b[j]
        p10, p50, p90 = (np.asarray(f[k], float) for k in ("base_q10", "base_q50", "base_q90"))
        bmd, mmd = _flex_md(ib, tv, pf)[0], _flex_md(im, tv, pf)[0]
        daily.append(dict(
            date=str(d), month=f"{d.year}-{d.month:02d}", weekday=d.weekday(), plan_status=status, job_on=bool(truth.job_on[j]),
            job_start_h=start_h, replans_ok=replans_ok, replans_failed=replans_failed, plan_run_ids=",".join(rids),
            forecast_mae_kw=float(np.abs(y - p50).mean()), forecast_coverage=float(((y >= p10) & (y <= p90)).mean()),
            tmax_c=float(truth.temp[j].max()), tmin_c=float(truth.temp[j].min()), qv_mean_g_kg=float(truth.qv[j].mean()),
            ghi_kwh_m2=float(truth.ghi[j].sum() * DT / 1000),
            baseline_kwh=float(y.sum() * DT), managed_kwh=float(gross_m.sum() * DT), pv_kwh=float(truth.pv[j].sum() * DT),
            baseline_import_kwh=float(ib.sum() * DT), managed_import_kwh=float(im.sum() * DT),
            added_kwh=added, removed_kwh=removed, shifted_kwh=min(added, removed),
            avoided_kwh=max(removed - added, 0.0), rebound_kwh=max(added - removed, 0.0),
            baseline_plant_kwh=float(u_truth.sum() * DT), managed_plant_kwh=float(exe.sum() * DT),
            baseline_md=bmd, managed_md=mmd,
            baseline_energy_inr=float(cb["energy_inr"]), managed_energy_inr=float(cm["energy_inr"]),
            baseline_demand_increase_inr=float(cb["demand_increase_inr"] + cb["excess_increase_inr"]),
            managed_demand_increase_inr=float(cm["demand_increase_inr"] + cm["excess_increase_inr"]),
            baseline_mean_open_c=np.nan, managed_mean_open_c=np.nan, baseline_max_open_c=np.nan, managed_max_open_c=np.nan,
            baseline_above_band_ch=0.0, managed_above_band_ch=0.0, baseline_below_band_ch=0.0, managed_below_band_ch=0.0))
        if progress:
            progress(j - j0 + 1, len(truth.dates) - j0, daily[-1])
    rep = slice(j0, len(truth.dates))
    gm = np.array(gross_m_all)
    im_all, em_all = net(gm, truth.pv[rep])
    ts = pd.date_range(cfg.start, periods=gm.size, freq="15min")
    frame = lambda i, e: pd.DataFrame(dict(ts=ts, import_kwh=i.ravel() * DT, export_kwh=e.ravel() * DT))
    bills_b = TE.bill_months(frame(imp_b[rep], exp_b[rep]), tv, cd, unit, pre_hist, dict(opts, consumption_provenance="SIMULATED (baseline twin)"))
    bills_m = TE.bill_months(frame(im_all, em_all), tv, cd, unit, pre_hist, opts)
    intervals = pd.DataFrame(dict(
        ts=pd.date_range(cfg.pre_start, periods=truth.gross_b.size, freq="15min"),
        period=np.repeat(np.where(np.arange(len(truth.dates)) < j0, "pre", "report"), N),
        temp_c=truth.temp.ravel(), ghi_wm2=truth.ghi.ravel(), qv_g_kg=truth.qv.ravel(), pv_kw=truth.pv.ravel(),
        baseline_kw=truth.gross_b.ravel(), baseline_import_kw=imp_b.ravel(), baseline_job_kw=truth.job_kw.ravel(),
        managed_kw=np.r_[np.full(j0 * N, np.nan), gm.ravel()],
        managed_import_kw=np.r_[np.full(j0 * N, np.nan), im_all.ravel()],
        managed_job_kw=np.r_[np.full(j0 * N, np.nan), (gm - (truth.gross_b[rep] - truth.job_kw[rep])).ravel()]))
    kind = m["category"]
    labels = dict(FLEX_LABELS, site=FLEX_LABELS["site"].replace("site attributes", f"{KIND_NOUN[kind]} attributes"))
    return dict(run_id=rid, cfg=cfg, mall=None, kind=kind, noun=KIND_NOUN[kind], job=dict(job, asset_id=jid, name=jobs[0]["name"]),
                truth=truth, site=site, tariff=tv, contract_demand=cd, contract_unit=unit, bill_options=opts,
                pre_history_billing_demand=pre_hist, intervals=intervals, daily=pd.DataFrame(daily), plans=plans,
                bills_baseline=bills_b, bills_managed=bills_m, labels=labels, banner=BANNER)
