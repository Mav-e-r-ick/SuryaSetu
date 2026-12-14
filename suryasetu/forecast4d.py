"""
Stage 4D: service-safe forecasting on the as-of data layer.  EXPERIMENTAL - nothing here is production.

1. As-of DT datasets (`dataset_asof`): training series and lag features come from the as-of HISTORY view
   (backward-only imputation, suryasetu/asof.py); evaluation targets are the realised day. The Stage 4C models
   (forecast4c.forecast_year) run unchanged on them.
2. Home-specific AC model (`MeterAC`), fitted and evaluated on the ORIGINAL meters only (live days only, no
   imputation; copies are never training series). Two parts, pooled across meters:
     P(AC used today)  - logistic on [1, recent on-day share, forecast Tmax anomaly, forecast Tmax, weekend]
     E[kWh | used]     - ridge on [1, recent mean on-day kWh, forecast Tmax anomaly, forecast Tmax]
     shape             - the meter's mean normalised profile over its recent on-days (pooled shape if none)
   expected profile = P x E x shape. A copy home (meter m, shift s) issued on day d uses meter m's own timeline
   day t = d + s: features from live days < t, and a model whose training cut-off is <= t (no replay of its own
   target through the pooled model; test 6).
3. "Aggregate-correct, device-conservative" (ACDC) provider: the planner's NETWORK expectation uses the expected
   AC profile (it enters the DT base forecast as  sum(expected - conservative)), while each home's FLEXIBLE amount
   (`b_fc`, what may be pre-cooled or deferred) stays at the conservative as-of 30th percentile. No home's device
   forecast is inflated (the Stage 4C mechanism behind higher band use).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import forecast4c as Q
from .config import BLOCKS, DT_H

ON_KWH = 0.1                 # a day with >= 0.1 kWh of AC-like load counts as an AC-use day
MIN_LIVE_7 = 3               # fewer live days in the last 7 -> insufficient history (shrink to the pooled default)
LOOKBACK_ON = 28             # window searched for recent on-days
N_ON = 14                    # recent on-days used for level and shape
FOLDS = 6                    # grouped validation: folds of original AC meters
WEATHER_SIGMAS = (0.5, 1.0, 2.0)


def weather_forecast(rd, di, temp_daily_sd=None):
    """forecast4c.weather_forecast with a chosen daily temperature-error s.d. (common random numbers: the same
    seeded standard-normal draws are scaled, so sigma variants differ only in error magnitude)."""
    sd = Q.WEATHER_ERR["temp_daily_sd_c"] if temp_daily_sd is None else temp_daily_sd
    rng = np.random.default_rng([Q.WEATHER_ERR["seed"], int(di)])
    z_day = rng.normal(0, 1.0)
    z_blk = rng.normal(0, 1.0, BLOCKS)
    z_ghi = rng.normal(0, 1.0)
    t = rd.temp[di].astype(float) + sd * z_day + Q.WEATHER_ERR["temp_block_sd_c"] * z_blk
    g = np.clip(rd.irr[di].astype(float) * np.clip(1 + Q.WEATHER_ERR["ghi_daily_rel_sd"] * z_ghi, 0.3, 1.7), 0, 1)
    return t, g


# ============================================================================================ as-of DT datasets
def dataset_asof(net, tx_year, temp_daily_sd=None):
    """As-of dataset for forecast4c.forecast_year. Keys U/BASE/AC/TX are the HISTORY view (what the data system
    had recorded; used for training and lags); *_real are the realised days (evaluation targets only). ACF is the
    sum of the as-of per-home AC forecasts issued for that day. net must have as-of enabled."""
    rd = net.rd
    dates = pd.DatetimeIndex(rd.dates)
    tids = [t.id for t in net.cfg.transformers]
    D, n = len(dates), len(tids)
    keys = ("U", "BASE", "PV", "AC", "PUMP", "U_real", "AC_real", "PUMP_real", "ACF")
    out = {k: np.zeros((n, D, BLOCKS)) for k in keys}
    npv = np.zeros(n)
    for k, t in enumerate(tids):
        dt = net.dt[t]
        if not dt.asof:
            raise ValueError("dataset_asof needs as-of enabled (asof.enable(net))")
        npv[k] = dt.pv_derate * dt.pv_kwp * len(dt.pv)
        for di, d in enumerate(dates):
            h, a = dt.day(d)                                   # realised day + as-of forecasts
            out["U_real"][k, di] = a.base_kw.sum(0) - a.solar_kw.sum(0)
            out["PV"][k, di] = a.solar_kw.sum(0)
            for x in h:
                for dv in x.devices:
                    if dv.kind == "ac":
                        out["AC_real"][k, di] += dv.params["b"]
                        out["ACF"][k, di] += dv.params["b_fc"]
                    elif dv.kind == "pump":
                        out["PUMP_real"][k, di] += dv.params["b"]
            hh, ah = dt.day(d, view="history")                 # as recorded (backward-only)
            out["U"][k, di] = ah.base_kw.sum(0) - ah.solar_kw.sum(0)
            out["BASE"][k, di] = ah.base_kw.sum(0)
            for x in hh:
                for dv in x.devices:
                    if dv.kind == "ac":
                        out["AC"][k, di] += dv.params["b"]
                    elif dv.kind == "pump":
                        out["PUMP"][k, di] += dv.params["b"]
    tx = np.asarray(tx_year, float)
    out["TX_real"] = tx
    # unmanaged device use of metered devices is exactly their use b (baseline serves it); EVs are synthetic and
    # identical in both views, so the history-view unmanaged load swaps only the metered parts
    out["TX"] = tx - out["U_real"] - out["AC_real"] - out["PUMP_real"] + out["U"] + out["AC"] + out["PUMP"]
    TF, GF = zip(*[weather_forecast(rd, di, temp_daily_sd) for di in range(D)])
    out.update(tids=tids, dates=np.array([str(d.date()) for d in dates]), temp=rd.temp.astype(float),
               ghi=rd.irr.astype(float), temp_fc=np.array(TF), ghi_fc=np.array(GF), pv_kw_per_ghi=npv,
               weekend=np.array([d.dayofweek >= 5 for d in dates]), doy=np.array([d.dayofyear for d in dates]),
               temp_daily_sd=Q.WEATHER_ERR["temp_daily_sd_c"] if temp_daily_sd is None else temp_daily_sd)
    return out


def with_weather(ds, rd, temp_daily_sd):
    """Same dataset, different weather-forecast error (only temp_fc changes; identical seeds)."""
    TF = [weather_forecast(rd, di, temp_daily_sd)[0] for di in range(len(ds["dates"]))]
    return dict(ds, temp_fc=np.array(TF), temp_daily_sd=temp_daily_sd)


# ============================================================================================ home-specific AC
class MeterAC:
    """Pooled two-part home-specific AC model on ORIGINAL meters, live days only (see module docstring)."""

    def __init__(self, rd, meters, temp_fc, ridge=1.0):
        self.rd, self.meters = rd, np.asarray(meters)
        self.A = rd.ac                                         # (days, 96, meters) REAL meter AC-like load
        self.live = np.asarray(rd.live, bool)
        self.daily = self.A.sum(1) * DT_H                      # (days, meters)
        self.tmax = rd.temp.max(1).astype(float)
        self.tmax_fc = np.asarray(temp_fc).max(1)              # forecast daily max per ISSUE day
        dates = pd.DatetimeIndex(rd.dates)
        self.weekend = np.array([d.dayofweek >= 5 for d in dates])
        self.nd = len(dates)
        self.ridge = ridge
        self.models = {}                                       # cutoff -> (w_on, w_e, pooled_shape)

    # ---------------------------------------------------------------- features (meter timeline t, issue day d)
    def features(self, m, t, d):
        """Uses only meter m's live days < t, and the weather forecast for issue day d."""
        if t <= 0 or t > self.nd:
            return None
        L7 = [k for k in range(max(0, t - 7), t) if self.live[k, m]]
        if len(L7) < MIN_LIVE_7:
            return None
        on7 = float(np.mean(self.daily[L7, m] >= ON_KWH))
        on_days = [k for k in range(t - 1, max(-1, t - 1 - LOOKBACK_ON), -1)
                   if self.live[k, m] and self.daily[k, m] >= ON_KWH][:N_ON]
        mean_on = float(np.mean(self.daily[on_days, m])) if on_days else 0.0
        anom = float(self.tmax_fc[d] - np.mean(self.tmax[L7]))
        tf = float(self.tmax_fc[d])
        wk = float(self.weekend[d])
        shape = None
        if on_days:
            prof = self.A[on_days, :, m].astype(float)
            s = prof.sum(1, keepdims=True)
            shape = (prof / np.where(s > 0, s, 1)).mean(0)
        q30 = np.quantile(self.A[L7, :, m].astype(float), 0.3, axis=0)
        med = np.median(self.A[L7, :, m].astype(float), axis=0)
        mean7 = self.A[L7, :, m].astype(float).mean(0)
        return dict(x_on=np.array([1.0, on7, anom, tf, wk]), x_e=np.array([1.0, mean_on, anom, tf]),
                    shape=shape, q30=q30, med=med, mean7=mean7, on7=on7)

    # ---------------------------------------------------------------- fitting
    def fit(self, cutoff, meters=None):
        """Train on the given meters' live days t < cutoff (issue day = t: weather forecast of that day)."""
        meters = self.meters if meters is None else np.asarray(meters)
        Xo, yo, Xe, ye, shapes = [], [], [], [], []
        for m in meters:
            for t in range(Q.TRAIN_START, min(cutoff, self.nd)):
                if not self.live[t, m]:
                    continue
                f = self.features(m, t, t)
                if f is None:
                    continue
                on = self.daily[t, m] >= ON_KWH
                Xo.append(f["x_on"])
                yo.append(float(on))
                if on:
                    Xe.append(f["x_e"])
                    ye.append(self.daily[t, m])
                    p = self.A[t, :, m].astype(float)
                    shapes.append(p / max(p.sum(), 1e-9))
        if len(yo) < 50 or len(ye) < 20:
            return None
        w_on = _logistic(np.array(Xo), np.array(yo), l2=self.ridge)
        Xe = np.array(Xe)
        w_e = np.linalg.solve(Xe.T @ Xe + self.ridge * np.diag([0.0] + [1.0] * (Xe.shape[1] - 1)), Xe.T @ np.array(ye))
        return (w_on, w_e, np.mean(shapes, 0))

    def model_for(self, t, refit_every=7, start=Q.TRAIN_START + Q.MIN_TRAIN_DAYS, meters=None, key=None):
        """The latest model whose training cut-off is <= t (refits every `refit_every` days from `start`)."""
        if t < start:
            return None
        cut = start + ((t - start) // refit_every) * refit_every
        k = (key, cut)
        if k not in self.models:
            self.models[k] = self.fit(cut, meters)
        return self.models[k]

    def predict(self, m, t, d, model):
        """Expected AC profile (kW, 96) for meter m on its timeline day t, issued on day d; plus the conservative
        flexible baseline (as-of q30 over live days) and the probability of use. None if insufficient history."""
        f = self.features(m, t, d)
        if f is None or model is None:
            return None
        w_on, w_e, pooled = model
        p = float(1.0 / (1.0 + np.exp(-f["x_on"] @ w_on)))
        e = max(float(f["x_e"] @ w_e), 0.0)
        shape = f["shape"] if f["shape"] is not None else pooled
        return dict(expected=p * e * shape / DT_H, p_on=p, e_on=e, q30=f["q30"], med=f["med"], mean7=f["mean7"],
                    on7=f["on7"])


def _logistic(X, y, l2=1.0, iters=50):
    w = np.zeros(X.shape[1])
    R = l2 * np.diag([0.0] + [1.0] * (X.shape[1] - 1))
    for _ in range(iters):
        z = np.clip(X @ w, -30, 30)
        p = 1 / (1 + np.exp(-z))
        W = p * (1 - p) + 1e-9
        g = X.T @ (p - y) + R @ w
        Hm = (X * W[:, None]).T @ X + R
        step = np.linalg.solve(Hm, g)
        w -= step
        if np.abs(step).max() < 1e-8:
            break
    return w


def grouped_folds(meters, k=FOLDS):
    """Folds of ORIGINAL meters (round-robin over sorted ids): each meter is held out in exactly one fold."""
    ms = sorted(int(m) for m in meters)
    return [np.array(ms[i::k]) for i in range(k)]


# ============================================================================================ ACDC provider
class ProviderACDC:
    """Stage 4D provider for feeder_opt.chain_feeder: as-of regression base forecast + home-specific expected AC
    in the NETWORK expectation, conservative as-of per-home AC flexibility (b_fc untouched).
    fc: forecast4c-style dict with U (n_tx, D, 96) from the as-of dataset; ds: that dataset; net: as-of Network."""

    def __init__(self, fc, ds, net, mac):
        self.fc, self.ds, self.net, self.mac = fc, ds, net, mac
        self.dix = {d: i for i, d in enumerate(ds["dates"])}
        self.tix = {t: i for i, t in enumerate(ds["tids"])}
        self.resid = {}
        self.stats = {}

    def _i(self, day):
        return self.dix[str(pd.Timestamp(str(day)).date())]

    def adjust(self, tid, day, homes):
        dt = self.net.dt[tid]
        d = self._i(day)
        r = np.zeros(BLOCKS)
        n_ac = n_fb = 0
        for h in homes:
            for dv in h.devices:
                if dv.kind != "ac" or not dv.params.get("svc"):
                    continue
                n_ac += 1
                i = h.idx
                m, sh = dt.picks[i]
                t = d + sh
                pr = self.mac.predict(m, t, d, self.mac.model_for(t))
                if pr is None:                                  # insufficient history: shrink to the flexible baseline
                    n_fb += 1
                    continue
                f = 1.0 if dt.home_scale is None else float(dt.home_scale[i])
                sh_t = 0 if dt.home_roll is None else int(dt.home_roll[i])
                e = np.roll(pr["expected"], sh_t) * f if sh_t else pr["expected"] * f
                r += e - np.asarray(dv.params["b_fc"], float)
        self.resid[(tid, d)] = r
        self.stats[(tid, d)] = dict(ac_devices=n_ac, insufficient_history=n_fb, resid_kwh=float(r.sum() * DT_H))
        return homes

    def base(self, tid, day, act):
        d = self._i(day)
        v = self.fc["U"][self.tix[tid], d]
        if np.isnan(v).any():
            raise RuntimeError(f"no forecast for {tid} {day}")
        return v + self.resid.get((tid, d), 0.0)

    def temp(self, tid, day, act):
        return self.ds["temp_fc"][self._i(day)].copy()
