"""A1 · DT #4417 real-proof backtest: every day of 2020, day-ahead committed events, placebo-calibrated M&V.

    py -3 -m suryasetu.deck.transformer_backtest            # ~20 min on 6 workers; reuses a finished run of the same id
    py -3 -m suryasetu.deck.transformer_backtest --force    # recompute

What runs (all through the existing replay, imported from run_prototype.py; nothing is re-modelled):
  * all 366 days of 2020 in usual operation (`chain(date, "baseline")`): the transformer as metered without SuryaSetu;
  * the day-ahead commit rule (A-DK-BT-01): a day is an event when the mean whole-transformer baseline of the previous
    7 metered days puts the 17:00-24:00 peak at or above 80 % of rating. Only meter data of earlier days is used;
  * SuryaSetu on event days only (A-DK-BT-02, `chain(date, "suryasetu")`); other days stay usual operation;
  * per day, from `run_prototype.day_metrics`: peak, evening peak, hours above 80 % / 100 % of rating, IEC 60076-7
    hot-spot and loss of life (`thermal.day_cycle`), IEX purchase cost, each household's ToD bill.

M&V (A-DK-BT-04), the WP5 method on one year of data: the meter is the managed load on event days and the usual load
otherwise. A per-block regression on day features (`mv_design.day_features`) is fitted on non-event days; each of 400
replicates resamples the training days within month (`backtest.mv.resample_days`) and adds a same-day-type residual
(`backtest.mv.residual_draws`). The placebo predicts each month's non-event days with a model that never saw that month;
the verified saving is each event replicate minus the placebo replicate of the same month. The true effect (managed
twin minus usual twin) is simulation only: a pilot would never see it.

Kept apart, never added together: evening peak (kW), hours above rating, ageing (h of loss of life), DISCOM purchase
cost at IEX (Rs), households' ToD bills and no-loss credits (Rs). Shifted kWh is never called saved, and a purchase-cost
reduction is not DISCOM profit (the households' ToD discount and credits are DISCOM revenue given up).
"""
from __future__ import annotations

import argparse
import multiprocessing as mp
import sys
import time

import numpy as np
import pandas as pd

from . import common as C

sys.path.insert(0, str(C.ROOT))

VERSION = "deck-bt-transformer/1"
THRESHOLD = 0.80
EVERY = 4                         # re-plan every 60 min, as the replay's year stage
N_BOOT, SEED = 400, 17
YEAR = 2020
EVENING = slice(68, 96)           # 17:00-24:00
WINDOW = slice(72, 96)            # 18:00-24:00, the M&V event window (mv_design.W_START)
SOLAR = slice(36, 68)             # 09:00-17:00
DT = 0.25


# ---------------------------------------------------------------------------------------------- replay (imported)
def _rp():
    import run_prototype as RP
    return RP


def _setup():
    RP = _rp()
    g = RP.setup()
    RP.G["every"] = EVERY
    return g


def _metrics(m: dict) -> dict:
    return {k: v for k, v in m.items() if k != "bills"}


def _base_day(date: str) -> dict:
    RP, g = _rp(), _setup()
    cfg = g["cfg"]
    h, a, base = RP.chain(date, "baseline")
    m = RP.day_metrics(cfg, h, a, base)
    return dict(date=date, net=base.net_kw.copy(), temp=a.temp.copy(), price=a.price.copy(), metrics=_metrics(m),
                bills=np.asarray(m["bills"], float))


def _event_day(date: str) -> dict:
    RP, g = _rp(), _setup()
    cfg = g["cfg"]
    h, a, base = RP.chain(date, "baseline")
    _, _, ss = RP.chain(date, "suryasetu", every=EVERY)
    mb = RP.day_metrics(cfg, h, a, base)
    ms = RP.day_metrics(cfg, h, a, ss, base=base)
    return dict(date=date, net=ss.net_kw.copy(), metrics=_metrics(ms), bills=np.asarray(ms["bills"], float),
                base_bills=np.asarray(mb["bills"], float))


# ---------------------------------------------------------------------------------------------- commit rule
def commit(base_net: np.ndarray, kva: float, threshold: float = THRESHOLD, days: int = 7):
    """Day-ahead: day i is committed from days i-7..i-1 only (fewer at the start of the year, none on day 0)."""
    D = len(base_net)
    fc = np.full(D, np.nan)
    for i in range(1, D):
        prev = base_net[max(0, i - days):i]
        fc[i] = prev.mean(axis=0)[EVENING].max() / kva
    return np.nan_to_num(fc, nan=0.0) >= threshold, fc


# ---------------------------------------------------------------------------------------------- M&V
def _outcomes(delta: np.ndarray, price: np.ndarray, pk: np.ndarray) -> np.ndarray:
    """Per day: [purchase cost reduction Rs, evening-window energy reduction kWh, peak-hour reduction kW, net kWh].
    delta = estimated baseline minus metered (kW), aligned blocks (mv_design principle 1)."""
    cost = (delta * price).sum(axis=1) * DT
    win = delta[:, WINDOW].sum(axis=1) * DT
    peak = np.take_along_axis(delta, pk, axis=1).mean(axis=1)
    net = delta.sum(axis=1) * DT
    return np.column_stack([cost, win, peak, net])


OUTCOMES = ("purchase_cost_inr", "evening_kwh", "peak_hour_kw", "net_kwh")


def mv(Y, X, events, dates, price, n_boot=N_BOOT, seed=SEED) -> dict:
    """Placebo-calibrated event-day M&V on the metered transformer load Y (D, 96)."""
    from .. import mv_design as MD
    from ..backtest import mv as BMV
    rng = np.random.default_rng(seed)
    dts = pd.to_datetime(pd.Series(dates))
    months = dts.dt.month.to_numpy()
    doy = dts.dt.dayofyear.to_numpy().astype(float)
    weekend = (dts.dt.weekday >= 5).to_numpy()
    train = np.where(~events)[0]
    ev = np.where(events)[0]
    full = BMV._beta(Y, X, train)
    fit_res = Y[train] - X[train] @ full
    point = X @ full
    pk_all = np.array([MD.peak_blocks(point[d]) for d in range(len(Y))])
    ev_months = sorted(set(months[ev]))
    pl_months = sorted(set(months[train]))
    # placebo: each month's non-event days predicted by a model fitted without that month
    fit_res_wo = {mo: Y[train] - X[train] @ BMV._beta(Y, X, train[months[train] != mo]) for mo in pl_months}
    excl = np.array([months[train] == months[j] for j in train])
    pdraw = BMV.residual_draws(doy[train], weekend[train], doy[train], weekend[train], n_boot, rng, exclude=excl)
    edraw = BMV.residual_draws(doy[ev], weekend[ev], doy[train], weekend[train], n_boot, rng) if len(ev) else None
    K = len(OUTCOMES)
    ev_sum = np.zeros((n_boot, len(ev_months), K))
    pl_mean = np.zeros((n_boot, len(pl_months), K))
    for r in range(n_boot):
        if len(ev):
            b = BMV._beta(Y, X, BMV.resample_days(train, months, rng))
            pred = X[ev] @ b + fit_res[edraw[r]]
            o = _outcomes(pred - Y[ev], price[ev], pk_all[ev])
            for k, mo in enumerate(ev_months):
                ev_sum[r, k] = o[months[ev] == mo].sum(axis=0)
        for k, mo in enumerate(pl_months):
            sel = months[train] == mo
            tgt = train[sel]
            b = BMV._beta(Y, X, BMV.resample_days(train[~sel], months, rng))
            pred = X[tgt] @ b + fit_res_wo[mo][pdraw[r][sel]]
            pl_mean[r, k] = _outcomes(pred - Y[tgt], price[tgt], pk_all[tgt]).mean(axis=0)
    # calibration: each event month minus (its event days x the placebo per-day error of the same / nearest month)
    pm = np.array(pl_months)
    cmap = [int(np.argmin(np.minimum(np.abs(pm - m), 12 - np.abs(pm - m)))) for m in ev_months]
    n_ev = np.array([(months[ev] == mo).sum() for mo in ev_months])
    plac_scaled = (pl_mean[:, cmap, :] * n_ev[None, :, None]) if len(ev) else np.zeros((n_boot, 0, K))
    verified = ev_sum - plac_scaled
    q = lambda x: {"p10": float(np.quantile(x, 0.1)), "p50": float(np.quantile(x, 0.5)), "p90": float(np.quantile(x, 0.9))}
    ann_plac = plac_scaled.sum(axis=1)
    resid = (Y[train] - point[train])
    daily_err = resid.sum(axis=1) * DT
    return dict(
        method=("placebo-calibrated event-day M&V (WP5 method, backtest/mv.py + mv_design.py): per-block regression on "
                "[1, Tmax, Tmin, weekend] fitted on non-event days; verified = event replicate minus the placebo "
                "replicate of the same month"),
        replicates=n_boot, seed=seed, event_days=int(len(ev)), training_days=int(len(train)),
        verified={o: q(verified[:, :, i].sum(axis=1)) for i, o in enumerate(OUTCOMES)},
        uncalibrated={o: q(ev_sum[:, :, i].sum(axis=1)) for i, o in enumerate(OUTCOMES)},
        placebo=dict(rule="passes when the P10-P90 range of the placebo, scaled to the event days, contains zero (cost)",
                     passed=bool(np.quantile(ann_plac[:, 0], 0.1) <= 0 <= np.quantile(ann_plac[:, 0], 0.9)),
                     scaled={o: q(ann_plac[:, i]) for i, o in enumerate(OUTCOMES)},
                     months_with_zero_inside=int(sum(np.quantile(pl_mean[:, k, 0], 0.1) <= 0 <= np.quantile(pl_mean[:, k, 0], 0.9)
                                                     for k in range(len(pl_months)))),
                     months=len(pl_months), days=int(len(train))),
        monthly={int(mo): dict(event_days=int(n_ev[k]), **{o: q(verified[:, k, i]) for i, o in enumerate(OUTCOMES)})
                 for k, mo in enumerate(ev_months)},
        model=dict(features=["1", "Tmax", "Tmin", "weekend"], fitted_on="non-event days of 2020",
                   daily_cvrmse_pct=float(np.sqrt((daily_err ** 2).mean()) / (Y[train].sum(axis=1).mean() * DT) * 100),
                   daily_nmbe_pct=float(daily_err.mean() / (Y[train].sum(axis=1).mean() * DT) * 100)),
        point_peak_blocks=pk_all)


def month_flags(row: dict) -> list:
    """Flags of one month; months flagged are still counted in every annual figure."""
    if row["event_days"] == 0:
        return ["NO EVENT DAYS: nothing to verify; counted as zero"]
    f = []
    if row["mv_p90_inr"] < 0:
        f.append("REVERSED: the whole M&V range reads a cost increase")
    elif row["mv_p10_inr"] <= 0:
        f.append("NOT VERIFIED: the M&V range includes zero")
    if row["true_purchase_cost_reduction_inr"] < 0:
        f.append("BAD MONTH: the managed purchase cost is higher than usual")
    if not (row["mv_p10_inr"] <= row["true_purchase_cost_reduction_inr"] <= row["mv_p90_inr"]):
        f.append("TRUTH OUTSIDE RANGE")
    if row["evening_peak_managed_kw"] > row["evening_peak_usual_kw"] + 0.5:
        f.append("PEAK UP")
    return f


def refresh(rid: str) -> dict:
    """Re-derive the month flags of a finished run from its stored monthly rows and regenerate its report."""
    folder = C.RESULTS / rid
    st = C.jload(folder / "statement.json")
    for row in st["monthly"]:
        row["flags"] = "; ".join(month_flags(row))
    pd.DataFrame(st["monthly"]).to_csv(folder / "monthly.csv", index=False)
    C.jdump(folder / "statement.json", st)
    from . import reports
    reports.backtest_transformer(st)
    return st


# ---------------------------------------------------------------------------------------------- the year
def _pool(n):
    return mp.get_context("spawn").Pool(n, initializer=_setup)


def run(workers: int = 6, force: bool = False, progress=print, n_boot: int = N_BOOT) -> dict:
    g = _setup()
    cfg, dt = g["cfg"], g["dt"]
    kva = cfg.dt.rating_kva * cfg.dt.power_factor
    dates = [str(d.date()) for d in pd.date_range(f"{YEAR}-01-01", f"{YEAR}-12-31")]
    t0 = time.time()
    with _pool(workers) as p:
        base = p.map(_base_day, dates, chunksize=8)
    progress(f"[deck A1] usual operation, {len(base)} days, {time.time() - t0:.0f} s")
    B = np.array([b["net"] for b in base])
    events, fc = commit(B, kva)
    inputs = dict(version=VERSION, scenario=g["scenario"].name, threshold=THRESHOLD, every=EVERY, year=YEAR,
                  warm_days=_rp().WARM_DAYS, n_boot=n_boot, seed=SEED, homes=g["n"],
                  baseline_sha=C.sha(np.round(B, 3).tobytes()), events=[d for d, e in zip(dates, events) if e])
    rid = C.run_id("BT-DT4417", inputs)
    folder = C.RESULTS / rid
    if (folder / "statement.json").exists() and not force:
        progress(f"[deck A1] {rid} already computed: {folder}")
        return C.jload(folder / "statement.json")
    ev_dates = [d for d, e in zip(dates, events) if e]
    t0 = time.time()
    with _pool(workers) as p:
        evr = {r["date"]: r for r in p.imap_unordered(_event_day, ev_dates)}
    progress(f"[deck A1] {len(evr)} event days managed, {time.time() - t0:.0f} s")
    st = assemble(rid, inputs, dates, base, evr, events, fc, cfg, dt, n_boot)
    write(st, folder)
    return st


def assemble(rid, inputs, dates, base, evr, events, fc, cfg, dt, n_boot=N_BOOT) -> dict:
    kva = cfg.dt.rating_kva * cfg.dt.power_factor
    D = len(dates)
    B = np.array([b["net"] for b in base])
    Y = B.copy()
    for i, d in enumerate(dates):
        if d in evr:
            Y[i] = evr[d]["net"]
    temp = np.array([b["temp"] for b in base])
    price = np.array([b["price"] for b in base])
    weekend = pd.to_datetime(pd.Series(dates)).dt.weekday.to_numpy() >= 5
    from .. import mv_design as MD
    X = MD.day_features(temp.max(axis=1), temp.min(axis=1), weekend)
    res = mv(Y, X, events, dates, price, n_boot=n_boot)
    mb = pd.DataFrame([b["metrics"] for b in base], index=dates)
    mm = mb.copy()
    for d, r in evr.items():
        for k, v in r["metrics"].items():
            if k in mm.columns:
                mm.loc[d, k] = v
    yr = lambda col, df: float(df[col].sum())
    # households: the year's ToD bills, usual vs with SuryaSetu on event days
    bills_base = np.array([b["bills"] for b in base]).sum(axis=0)
    delta = np.zeros_like(bills_base)
    credit = np.zeros_like(bills_base)
    for r in evr.values():
        dd = r["bills"] - r["base_bills"]
        delta += dd
        credit += np.clip(dd, 0, None)
    bills_ss = bills_base + delta
    hh = pd.DataFrame(dict(home=np.arange(len(bills_base)), bill_usual_inr=bills_base, bill_suryasetu_inr=bills_ss,
                           change_inr=bills_ss - bills_base, no_loss_credit_inr=credit,
                           bill_after_credit_inr=bills_ss - credit))
    # truth by month (simulation only)
    mon = pd.to_datetime(pd.Series(dates)).dt.month.to_numpy()
    ev_idx = np.where(events)[0]
    true_cost = np.zeros(D)
    true_cost[ev_idx] = ((B[ev_idx] - Y[ev_idx]) * price[ev_idx]).sum(axis=1) * DT
    monthly = []
    for mo in range(1, 13):
        sel = mon == mo
        n_ev = int((events & sel).sum())
        m = res["monthly"].get(mo)
        row = dict(month=f"{YEAR}-{mo:02d}", days=int(sel.sum()), event_days=n_ev,
                   evening_peak_usual_kw=float(B[sel][:, EVENING].max()), evening_peak_managed_kw=float(Y[sel][:, EVENING].max()),
                   hours_above_80_usual=float(mb.blocks80[sel].sum() / 4), hours_above_80_managed=float(mm.blocks80[sel].sum() / 4),
                   hours_above_100_usual=float(mb.blocks100[sel].sum() / 4), hours_above_100_managed=float(mm.blocks100[sel].sum() / 4),
                   loss_of_life_usual_h=float(mb.lol[sel].sum()), loss_of_life_managed_h=float(mm.lol[sel].sum()),
                   purchase_cost_usual_inr=float(mb.cost[sel].sum()), purchase_cost_managed_inr=float(mm.cost[sel].sum()),
                   true_purchase_cost_reduction_inr=float(true_cost[sel].sum()),
                   mv_p10_inr=m["purchase_cost_inr"]["p10"] if m else 0.0, mv_p50_inr=m["purchase_cost_inr"]["p50"] if m else 0.0,
                   mv_p90_inr=m["purchase_cost_inr"]["p90"] if m else 0.0)
        flags = month_flags(row)
        row["flags"] = "; ".join(flags)
        monthly.append(row)
    monthly = pd.DataFrame(monthly)
    # energy: removed / added / net, event days, truth
    dlt = B[ev_idx] - Y[ev_idx]
    removed_eve = float(np.clip(dlt[:, EVENING], 0, None).sum() * DT)
    added_day = float(np.clip(-dlt[:, SOLAR], 0, None).sum() * DT)
    net_change = float(-dlt.sum() * DT)          # managed minus usual: positive = more energy drawn
    reached = np.array([B[i][EVENING].max() / kva >= THRESHOLD for i in range(D)])
    drift = float(sum(r["metrics"].get("state_drift_kwh", 0.0) for r in evr.values()))
    st = dict(
        run_id=rid, version=VERSION, banner=C.BANNER, generated=time.strftime("%Y-%m-%d %H:%M"), inputs=inputs,
        transformer=dict(id=cfg.dt.dt_id, rating_kva=cfg.dt.rating_kva, pf=cfg.dt.power_factor, homes=len(bills_base),
                         provenance=dt.provenance()),
        labels=dict(meters="REAL_PUBLIC (CEEW smart meters, Mathura and Bareilly, 2020)", weather="REAL_PUBLIC (NASA POWER)",
                    prices="REAL_PUBLIC (IEX DAM 2024, same calendar date; proof-of-concept use only)",
                    evs_pv="SYNTHETIC (modelled EVs and rooftop PV)", control="SIMULATED_EXECUTION",
                    rules="ASSUMED (A-DK-BT-01..05)"),
        events=dict(rule=f"committed day-ahead when the 7-day mean baseline puts the 17:00-24:00 peak >= {THRESHOLD:.0%} of rating (A-DK-BT-01)",
                    committed=int(events.sum()), reached_80=int(reached.sum()), hit=int((events & reached).sum()),
                    missed=int((reached & ~events).sum()), false_alarms=int((events & ~reached).sum()),
                    by_month={int(k): int(v) for k, v in pd.Series(events).groupby(mon).sum().items()}),
        peak=dict(label="SIMULATED_EXECUTION",
                  year_evening_peak_usual_kw=float(B[:, EVENING].max()), year_evening_peak_managed_kw=float(Y[:, EVENING].max()),
                  event_day_mean_evening_peak_usual_kw=float(B[ev_idx][:, EVENING].max(axis=1).mean()) if len(ev_idx) else None,
                  event_day_mean_evening_peak_managed_kw=float(Y[ev_idx][:, EVENING].max(axis=1).mean()) if len(ev_idx) else None),
        loading=dict(label="SIMULATED_EXECUTION", hours_above_80_usual=yr("blocks80", mb) / 4, hours_above_80_managed=yr("blocks80", mm) / 4,
                     hours_above_100_usual=yr("blocks100", mb) / 4, hours_above_100_managed=yr("blocks100", mm) / 4,
                     max_loading_usual_pct=float(mb.kmax.max() * 100), max_loading_managed_pct=float(mm.kmax.max() * 100)),
        ageing=dict(label="SIMULATED_EXECUTION (IEC 60076-7 difference equations, thermal.day_cycle)",
                    loss_of_life_usual_h=yr("lol", mb), loss_of_life_managed_h=yr("lol", mm),
                    hotspot_max_usual_c=float(mb.hotspot.max()), hotspot_max_managed_c=float(mm.hotspot.max())),
        purchase=dict(label="REAL_PUBLIC prices · SIMULATED_EXECUTION load",
                      usual_inr=yr("cost", mb), managed_inr=yr("cost", mm), true_reduction_inr=float(true_cost.sum()),
                      verified_inr=res["verified"]["purchase_cost_inr"], uncalibrated_inr=res["uncalibrated"]["purchase_cost_inr"],
                      note="A purchase-cost reduction is not DISCOM profit: the households' ToD discount and no-loss credits are revenue given up"),
        energy=dict(label="SIMULATED_EXECUTION", evening_removed_kwh=removed_eve, daytime_added_kwh=added_day,
                    net_change_kwh=net_change, device_store_drift_kwh=drift,
                    losses_kwh=max(net_change - drift, 0.0),
                    verified_evening_kwh=res["verified"]["evening_kwh"], verified_peak_hour_kw=res["verified"]["peak_hour_kw"],
                    note="Shifted energy is never saved energy: evening removed, daytime added and the net change are separate"),
        households=dict(label="SIMULATED_EXECUTION · ASSUMED tariff (A-DK-BT-05)", homes=int(len(hh)),
                        bill_usual_inr=float(hh.bill_usual_inr.sum()), bill_suryasetu_inr=float(hh.bill_suryasetu_inr.sum()),
                        tod_revenue_given_up_inr=float(-hh.change_inr.clip(upper=0).sum()),
                        no_loss_credit_inr=float(hh.no_loss_credit_inr.sum()), homes_with_credit=int((hh.no_loss_credit_inr > 0.01).sum()),
                        homes_better_off=int((hh.change_inr < -0.01).sum()), homes_worse_before_credit=int((hh.change_inr > 0.01).sum())),
        comfort=dict(label="SIMULATED_EXECUTION", warm_k_hours_all_ac=float(mm.warm_k_hours.sum()), unmet_ev_kwh=float(mm.unmet_ev_kwh.sum())),
        mv={k: v for k, v in res.items() if k != "point_peak_blocks"},
        monthly=monthly.to_dict(orient="records"),
        discom_net_inr=dict(label="SIMULATED_EXECUTION", purchase_reduction=float(true_cost.sum()),
                            tod_revenue_given_up=float(-hh.change_inr.clip(upper=0).sum()), no_loss_credits=float(hh.no_loss_credit_inr.sum()),
                            net=float(true_cost.sum() + hh.change_inr.clip(upper=0).sum() - hh.no_loss_credit_inr.sum())),
        command="py -3 -m suryasetu.deck.transformer_backtest")
    st["_frames"] = dict(households=hh, monthly=monthly,
                         daily=pd.DataFrame(dict(date=dates, event=events, forecast_loading=fc,
                                                 evening_peak_usual_kw=B[:, EVENING].max(axis=1),
                                                 evening_peak_metered_kw=Y[:, EVENING].max(axis=1),
                                                 price_mean=price.mean(axis=1), tmax=temp.max(axis=1))))
    st["_series"] = dict(usual=np.round(B, 2), metered=np.round(Y, 2))
    return st


def write(st: dict, folder) -> None:
    fr = st.pop("_frames")
    se = st.pop("_series")
    folder.mkdir(parents=True, exist_ok=True)
    fr["households"].to_csv(folder / "households.csv", index=False)
    fr["monthly"].to_csv(folder / "monthly.csv", index=False)
    fr["daily"].to_csv(folder / "daily.csv", index=False)
    np.savez_compressed(folder / "series.npz", **se)
    C.jdump(folder / "statement.json", st)
    from . import reports
    reports.backtest_transformer(st)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    st = run(a.workers, a.force)
    print(f"{st['run_id']}: placebo {'passed' if st['mv']['placebo']['passed'] else 'FAILED'}; "
          f"{st['events']['committed']} event days; verified purchase-cost reduction P50 Rs {st['purchase']['verified_inr']['p50']:,.0f}")


if __name__ == "__main__":
    main()
