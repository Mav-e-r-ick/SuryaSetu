"""
Stage 4C: day-ahead forecasting for feeder-wide coordination, with strict decision-time information boundaries.

Targets, per transformer (DT) and for the feeder hierarchy (head, branches):
  U    uncontrolled net load the optimiser plans around = household base load - rooftop PV  (kW, 96 blocks)
  BASE household base load without PV (REAL - HISTORICAL meters, resampled)
  PV   rooftop PV output (MODELLED: derate x kWp x GHI; GHI is REAL NASA POWER)
  AC   aggregate metered AC-like load of controllable homes (REAL meters) - drives each home's device forecast
  TX   unmanaged transformer load (Stage 4A year run: base - PV + every device's uncontrolled use, incl. SIMULATED EVs)

Information boundary. A forecast for day d is ISSUED AT 00:00 on day d and may use:
  * realised meter data up to the end of day d-1 (the same assumption the accepted persistence forecast makes);
  * the PV system sizes (configuration);
  * a day-ahead WEATHER FORECAST for day d. No archived numerical weather forecasts are available offline, so the
    weather forecast is the realised NASA POWER weather plus a seeded synthetic error (ASSUMPTION W1 below). The
    realised weather of day d itself is never used.
It may NOT use realised load, PV or EV sessions of day d or later. Models are refitted on an expanding window that
ends before the issue day (rolling origin), so every forecast is out of sample.

Models
  persistence   the accepted Stage 2-4B forecast: mean of the previous 7 days (U, TX); device forecasts unchanged
  regression    calendar/weather ridge regression per block (ARX): temperature, heat index term, daily max,
                irradiance, weekend, season harmonics, plus the 7-day mean and yesterday's value of the target
  lgbm          the EXISTING LightGBM quantile forecaster (suryasetu.forecast.DTForecaster), unchanged, refitted on
                the same rolling origin; it forecasts U and TX only (device forecasts unchanged)
  feeder_aware  the regression model fitted at every node of the 4A/4B hierarchy (head, branches, DTs) with
                feeder-level features (head yesterday / 7-day mean), then reconciled so DT forecasts add up to the
                branch and head forecasts (OLS structural reconciliation)

EV sessions are SIMULATED; no model forecasts them (the planner keeps the nominal session, as in Stage 4B). Any EV
statistic in Stage 4C is a property of the simulator, not of real EV behaviour.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import BLOCKS

# ASSUMPTION W1 (day-ahead weather forecast error, synthetic; seeded by date so every model sees the SAME forecast):
WEATHER_ERR = dict(temp_daily_sd_c=1.0, temp_block_sd_c=0.5, ghi_daily_rel_sd=0.15, seed=4242)
MODELS = ("persistence", "regression", "lgbm", "feeder_aware")
# Ablation (operational runs only): the regression load forecast (U) with the device forecasts left as in Stage 4B
# (AC ratio 1). Separates the value of the base-load forecast from the value/cost of rescaling AC device forecasts.
ABLATIONS = {"regression_no_ac": "regression"}
OPS_MODELS = MODELS + tuple(ABLATIONS)
TRAIN_START = 14            # first usable target day index (needs 7-day lags and a 7-day mean of lags)
MIN_TRAIN_DAYS = 42
REFIT_EVERY = 7
LGBM_REFIT_EVERY = 14
RIDGE_ALPHAS = (0.3, 3.0, 30.0, 300.0)
VALID = ("2020-03-01", "2020-05-31")      # hyper-parameter selection only
TEST = ("2020-06-01", "2020-12-31")       # every reported forecast metric and every operational run
AC_RATIO_BOUNDS = (0.5, 2.5)


def weather_forecast(rd, di):
    """Day-ahead forecast of temperature (deg C, 96) and GHI/1000 (96) for day index di. ASSUMPTION W1."""
    rng = np.random.default_rng([WEATHER_ERR["seed"], int(di)])
    t = rd.temp[di].astype(float) + rng.normal(0, WEATHER_ERR["temp_daily_sd_c"]) + \
        rng.normal(0, WEATHER_ERR["temp_block_sd_c"], BLOCKS)
    g = np.clip(rd.irr[di].astype(float) * np.clip(1 + rng.normal(0, WEATHER_ERR["ghi_daily_rel_sd"]), 0.3, 1.7), 0, 1)
    return t, g


# ============================================================================================ dataset
def build_dataset(net, tx_year):
    """Daily 96-block arrays for every DT of a feeder.Network. tx_year: (n_tx, D, 96) unmanaged DT net load from the
    Stage 4A year run (results/feeder_cache). Returns dict of arrays (n_tx, D, 96) plus weather."""
    rd = net.rd
    dates = pd.DatetimeIndex(rd.dates)
    tids = [t.id for t in net.cfg.transformers]
    D, n = len(dates), len(tids)
    out = {k: np.zeros((n, D, BLOCKS)) for k in ("U", "BASE", "PV", "AC", "ACF", "TX")}
    npv = np.zeros(n)
    for k, t in enumerate(tids):
        dt = net.dt[t]
        npv[k] = dt.pv_derate * dt.pv_kwp * len(dt.pv)
        for di, d in enumerate(dates):
            h, a = dt.day(d)
            out["U"][k, di] = a.base_kw.sum(0) - a.solar_kw.sum(0)
            out["PV"][k, di] = a.solar_kw.sum(0)
            out["BASE"][k, di] = a.base_kw.sum(0)
            for x in h:
                for dv in x.devices:
                    if dv.kind == "ac":
                        out["AC"][k, di] += dv.params["b"]
                        out["ACF"][k, di] += dv.params["b_fc"]
    out["TX"] = np.asarray(tx_year, float)
    TF, GF = zip(*[weather_forecast(rd, di) for di in range(D)])
    out.update(tids=tids, dates=np.array([str(d.date()) for d in dates]), temp=rd.temp.astype(float),
               ghi=rd.irr.astype(float), temp_fc=np.array(TF), ghi_fc=np.array(GF), pv_kw_per_ghi=npv,
               weekend=np.array([d.dayofweek >= 5 for d in dates]), doy=np.array([d.dayofyear for d in dates]))
    return out


def hierarchy(cfg):
    """Nodes of the feeder hierarchy (unique transformer sets) and the summing matrix S (nodes x DTs)."""
    tids = [t.id for t in cfg.transformers]
    nodes = [(f"head:{cfg.feeder.id}", tuple(tids))]
    for b in cfg.branches:
        nodes.append((f"branch:{b.id}", tuple(cfg.transformers_under(b.id))))
    for t in tids:
        nodes.append((f"transformer:{t}", (t,)))
    seen, uniq = set(), []
    for name, ts in nodes:
        if ts not in seen:
            seen.add(ts)
            uniq.append((name, ts))
    S = np.array([[1.0 if t in ts else 0.0 for t in tids] for _, ts in uniq])
    return uniq, S


# ============================================================================================ models
def _mean7(Y, d):
    return Y[d - 7:d].mean(0)


def _design(ds, Y, d, use_forecast, feeder_Y=None):
    """Per-block design matrix (96, p) for target day d from data before d. Training days (in the past) use their
    realised weather; the issue day uses the day-ahead weather forecast (ASSUMPTION W1)."""
    T = ds["temp_fc"][d] if use_forecast else ds["temp"][d]
    G = ds["ghi_fc"][d] if use_forecast else ds["ghi"][d]
    tmax = T.max()
    ang = 2 * np.pi * ds["doy"][d] / 366.0
    cols = [np.ones(BLOCKS), T, np.maximum(T - 30.0, 0.0), np.full(BLOCKS, tmax), G,
            np.full(BLOCKS, float(ds["weekend"][d])), np.full(BLOCKS, np.sin(ang)), np.full(BLOCKS, np.cos(ang)),
            _mean7(Y, d), Y[d - 1]]
    if feeder_Y is not None:                      # feeder-aware: the head's recent level as a shared signal
        cols += [_mean7(feeder_Y, d), feeder_Y[d - 1]]
    return np.column_stack(cols)


class _Ridge:
    """Ridge per block (96 independent small regressions), features standardised on the training window."""

    def __init__(self, alpha):
        self.alpha = alpha

    def fit(self, Xs, Ys):                         # Xs: (n, 96, p), Ys: (n, 96)
        n, B, p = Xs.shape
        self.mu = Xs.mean(0)
        self.sd = Xs.std(0)
        self.sd[self.sd < 1e-9] = 1.0
        self.sd[:, 0] = 1.0
        self.mu[:, 0] = 0.0
        Z = (Xs - self.mu) / self.sd
        self.W = np.zeros((B, p))
        I = np.eye(p)
        I[0, 0] = 0.0                              # intercept not penalised
        for b in range(B):
            A = Z[:, b, :]
            self.W[b] = np.linalg.solve(A.T @ A + self.alpha * I, A.T @ Ys[:, b])
        return self

    def predict(self, X):                          # X: (96, p)
        return np.einsum("bp,bp->b", (X - self.mu) / self.sd, self.W)


def forecast_year(ds, cfg, model, alpha=3.0, days=None, verbose=False):
    """Out-of-sample day-ahead forecasts for every day index in `days` (default: all usable days).
    Returns dict: U, TX, ACR (AC device-forecast ratio per DT and day), P10/P90 of U and TX — arrays (n_tx, D, 96)."""
    n, D = len(ds["tids"]), len(ds["dates"])
    days = range(TRAIN_START + MIN_TRAIN_DAYS, D) if days is None else days
    out = {k: np.full((n, D, BLOCKS), np.nan) for k in ("U", "TX", "AC")}
    out["ACR"] = np.ones((n, D))
    pvfc = ds["pv_kw_per_ghi"][:, None, None] * ds["ghi_fc"][None]          # MODELLED PV forecast (n, D, 96)
    if model == "persistence":
        for d in days:
            for k in range(n):
                out["U"][k, d] = _mean7(ds["U"][k], d)
                out["TX"][k, d] = _mean7(ds["TX"][k], d)
                out["AC"][k, d] = ds["ACF"][k, d]
        return out
    if model in ("regression", "feeder_aware"):
        nodes, S = hierarchy(cfg)
        tidx = {t: i for i, t in enumerate(ds["tids"])}
        targets = ("BASE", "AC", "DEV")
        # DEV = unmanaged device use = TX - U (AC, pumps, SIMULATED EVs as run unmanaged)
        DEV = ds["TX"] - ds["U"]
        series = dict(BASE=ds["BASE"], AC=ds["AC"], DEV=DEV)
        if model == "regression":
            nd = [(t, (t,)) for t in ds["tids"]]
            Smat = np.eye(n)
        else:
            nd, Smat = nodes, S
        node_series = {tg: np.stack([sum(series[tg][tidx[t]] for t in ts) for _, ts in nd]) for tg in targets}
        head_series = {tg: series[tg].sum(0) for tg in targets}
        models = {}
        for d in days:
            if (d - (TRAIN_START + MIN_TRAIN_DAYS)) % REFIT_EVERY == 0 or not models:
                train = list(range(TRAIN_START, d))
                models = {}
                for tg in targets:
                    for j in range(len(nd)):
                        fy = head_series[tg] if model == "feeder_aware" else None
                        Xs = np.stack([_design(ds, node_series[tg][j], i, False, fy) for i in train])
                        models[(tg, j)] = _Ridge(alpha).fit(Xs, node_series[tg][j][train])
            pred = {}
            for tg in targets:
                fy = head_series[tg] if model == "feeder_aware" else None
                yh = np.stack([models[(tg, j)].predict(_design(ds, node_series[tg][j], d, True, fy))
                               for j in range(len(nd))])                     # (nodes, 96)
                if model == "feeder_aware":                                  # OLS structural reconciliation
                    P = np.linalg.solve(Smat.T @ Smat, Smat.T)              # (n_tx, nodes)
                    yh = P @ yh
                pred[tg] = yh                                                # (n_tx, 96)
            for k in range(n):
                out["U"][k, d] = pred["BASE"][k] - pvfc[k, d]
                out["TX"][k, d] = out["U"][k, d] + pred["DEV"][k]
                out["AC"][k, d] = np.maximum(pred["AC"][k], 0.0)
                pers = ds["ACF"][k, d].sum()
                out["ACR"][k, d] = float(np.clip(out["AC"][k, d].sum() / pers, *AC_RATIO_BOUNDS)) if pers > 1e-6 else 1.0
        return out
    if model == "lgbm":
        from .forecast import DTForecaster
        out["U_p10"] = np.full((n, D, BLOCKS), np.nan)
        out["U_p90"] = np.full((n, D, BLOCKS), np.nan)
        out["TX_p10"] = np.full((n, D, BLOCKS), np.nan)
        out["TX_p90"] = np.full((n, D, BLOCKS), np.nan)
        fitted = {}
        last_fit = None
        for d in days:
            if last_fit is None or d - last_fit >= LGBM_REFIT_EVERY:
                last_fit = d
                for k in range(n):
                    hist = [_lgbm_day(ds, k, j) for j in range(TRAIN_START, d)]
                    fitted[k] = DTForecaster().fit(hist)
                if verbose:
                    print("lgbm refit", ds["dates"][d], flush=True)
            for k in range(n):
                T, G = ds["temp_fc"][d], ds["ghi_fc"][d]
                pr = fitted[k].predict(T, G, float(T.max()), bool(ds["weekend"][d]), _lgbm_day(ds, k, d - 1))
                out["U"][k, d] = pr["uncontrolled"]["p50"]
                out["TX"][k, d] = pr["total"]["p50"]
                out["U_p10"][k, d], out["U_p90"][k, d] = pr["uncontrolled"]["p10"], pr["uncontrolled"]["p90"]
                out["TX_p10"][k, d], out["TX_p90"][k, d] = pr["total"]["p10"], pr["total"]["p90"]
                out["AC"][k, d] = ds["ACF"][k, d]
        return out
    raise ValueError(model)


def _lgbm_day(ds, k, j):
    """History record in the format the existing DTForecaster expects (realised weather: the day is in the past)."""
    return dict(temp=ds["temp"][j], irr=ds["ghi"][j], tmax=float(ds["temp"][j].max()), weekend=bool(ds["weekend"][j]),
                uncontrolled=ds["U"][k, j], total=ds["TX"][k, j])


def empirical_bands(ds, fc, key, window=28, q=(0.1, 0.9)):
    """P10/P90 from each model's OWN past out-of-sample residuals (last `window` days, same block +/- 1 h).
    Uses only forecasts and outcomes before the issue day."""
    Y = ds[key]
    F = fc[key]
    n, D, B = F.shape
    lo, hi = np.full(F.shape, np.nan), np.full(F.shape, np.nan)
    R = Y - F
    for d in range(D):
        past = [j for j in range(max(0, d - window), d) if not np.isnan(F[0, j, 0])]
        if len(past) < 14:
            continue
        for k in range(n):
            r = R[k, past]                                   # (m, 96)
            for b in range(B):
                w = r[:, [(b + s) % B for s in range(-4, 5)]].ravel()
                lo[k, d, b] = F[k, d, b] + np.quantile(w, q[0])
                hi[k, d, b] = F[k, d, b] + np.quantile(w, q[1])
    return lo, hi


# ============================================================================================ provider for chain_feeder
class Provider:
    """Feeds one model's precomputed day-ahead forecasts to feeder_opt.chain_feeder (decision-time information only).
    base(): the model's U forecast for that DT and day; temp(): the day-ahead temperature forecast (ASSUMPTION W1);
    adjust(): rescales every metered AC device's 7-day forecast by the model's DT-level AC ratio (1 for persistence
    and lgbm), leaving what physics must serve untouched."""

    def __init__(self, fc, ds):
        self.fc, self.ds = fc, ds
        self.dix = {d: i for i, d in enumerate(ds["dates"])}
        self.tix = {t: i for i, t in enumerate(ds["tids"])}

    def _i(self, day):
        return self.dix[str(pd.Timestamp(str(day)).date())]

    def base(self, tid, day, act):
        v = self.fc["U"][self.tix[tid], self._i(day)]
        if np.isnan(v).any():
            raise RuntimeError(f"no forecast for {tid} {day}")
        return v.copy()

    def temp(self, tid, day, act):
        return self.ds["temp_fc"][self._i(day)].copy()

    def adjust(self, tid, day, homes):
        r = float(self.fc["ACR"][self.tix[tid], self._i(day)])
        if r == 1.0:
            return homes
        for h in homes:
            for dv in h.devices:
                if dv.kind == "ac" and dv.params.get("svc") and "b_fc" in dv.params:
                    dv.params["b_fc"] = np.asarray(dv.params["b_fc"], float) * r      # zeros stay zero: avail unchanged
        return homes
