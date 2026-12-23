"""
Site day-ahead forecasting service: P10 / P50 / P90 of site load and solar for the 96 quarter-hours of a day, with
honest uncertainty and no future leakage.

Built from the two existing pieces rather than beside them:
  * suryasetu/forecast.py — LightGBM quantile regression and split-conformal (CQR) widening of the P10-P90 band
    (fit_quantile_models, conformal_margin; the transformer forecaster uses the same functions);
  * suryasetu/asof.py — the decision-time rule: a forecast issued at 00:00 IST on day d uses only observations
    recorded before d. Here every model is fitted on, and every feature computed from, `asof(history, issue)`;
    the only inputs dated on day d are forecasts issued before it (the temperature forecast, a solar point forecast).
    Missing intervals stay missing: nothing is filled, least of all from later data.

Load: one model pooled over the sites given, each site normalised by its own mean load of the previous seven days.
Features: quarter-hour (index, sine, cosine), weekday and weekend, yesterday, the same weekday last week, the 7-day
mean / median / spread at the same quarter-hour, and the day's temperature forecast and its departure from the last
seven days. The P10-P90 band is widened on the last `calib_days` of history so it covers ~80 % of outcomes.

Solar: the band around a solar point forecast comes from the empirical P10 / P50 / P90 of its own past errors (as of
the issue), per hour of day, scaled to the site's inverter rating and clipped to [0, rating].

Every forecast is reported against the mandatory baseline: the 7-day same-hour mean (the mean of the previous seven
days at the same quarter-hour). Metrics: MAE, WAPE, P10-P90 coverage (target 80 % +/- 5 pp) and daily-peak error,
plus the share of outcomes below P10 and above P90 (10 % each when calibrated): a band can reach 80 % overall while
one side never misses and the other misses twice as often as it should.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from ..forecast import conformal_margin, fit_quantile_models

N = 96
QUANTILES = (0.1, 0.5, 0.9)
TARGET_COVERAGE = 0.80
COVERAGE_TOLERANCE = 0.05
MIN_LAG_DAYS = 7
MIN_TRAIN_DAYS = 7          # complete site-days (by date) the load model must have before it issues a forecast
ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "results" / "hackathon" / "forecast_eval"
VERSION = "forecasting/1"
LGB_PARAMS = dict(n_estimators=300, learning_rate=0.05, num_leaves=31, min_child_samples=20, n_jobs=1,
                  deterministic=True, force_row_wise=True, seed=20261223)


# ---------------------------------------------------------------------------------------------- history and as-of
def _day(d) -> dt.date:
    return d if isinstance(d, dt.date) and not isinstance(d, dt.datetime) else pd.Timestamp(d).date()


def asof(history: pd.DataFrame, issue) -> pd.DataFrame:
    """Observations recorded before the issue time (interval start < issue). The forecast may use nothing else."""
    return history[history["ts"] < pd.Timestamp(issue)]


@dataclass
class SiteDays:
    """One site's history as day x quarter-hour matrices (NaN where an interval is missing)."""
    site_id: str
    dates: list
    load: np.ndarray
    pv: np.ndarray | None = None
    temp: np.ndarray | None = None         # observed temperature
    temp_fc: np.ndarray | None = None      # temperature forecast issued before each day
    pv_fc: np.ndarray | None = None        # solar point forecast issued before each day
    pv_cap_kw: float | None = None

    def idx(self, day) -> int:
        return self.dates.index(_day(day))


def site_days(df: pd.DataFrame, site_id: str, pv_cap_kw: float | None = None) -> SiteDays:
    """Long table (site_id, ts, load_kw[, pv_kw, temp_c, temp_fc_c, pv_fc_kw]) to day matrices. ts = IST interval start."""
    d = df[df["site_id"] == site_id].copy()
    d["ts"] = pd.to_datetime(d["ts"])
    d["date"] = d["ts"].dt.date
    d["k"] = (d["ts"].dt.hour * 60 + d["ts"].dt.minute) // 15
    dates = sorted(d["date"].unique())
    if dates:
        dates = [x.date() for x in pd.date_range(dates[0], dates[-1], freq="D")]    # gaps stay as NaN days
    pos = {x: i for i, x in enumerate(dates)}

    def mat(col):
        if col not in d:
            return None
        M = np.full((len(dates), N), np.nan)
        M[d["date"].map(pos).to_numpy(), d["k"].to_numpy()] = d[col].to_numpy(float)
        return M
    return SiteDays(site_id, dates, mat("load_kw"), mat("pv_kw"), mat("temp_c"), mat("temp_fc_c"), mat("pv_fc_kw"), pv_cap_kw)


def baseline_7day(S: SiteDays, day) -> np.ndarray | None:
    """Mandatory baseline: mean of the previous seven days at the same quarter-hour (None without seven days)."""
    i = S.idx(day)
    if i < MIN_LAG_DAYS:
        return None
    with np.errstate(all="ignore"):
        return np.nanmean(S.load[i - 7:i], axis=0)


# ---------------------------------------------------------------------------------------------- load model
def _features(S: SiteDays, i: int):
    """Feature rows for day i of site S from days < i and the day-i forecasts only. Returns (X, scale)."""
    L = S.load
    with np.errstate(all="ignore"):
        scale = float(np.nanmean(L[i - 7:i]))
        if not np.isfinite(scale) or scale <= 0:
            return None, None
        m7 = np.nanmean(L[i - 7:i], axis=0) / scale
        md7 = np.nanmedian(L[i - 7:i], axis=0) / scale
        sd7 = np.nanstd(L[i - 7:i], axis=0) / scale
    k = np.arange(N)
    ang = 2 * np.pi * k / N
    wd = pd.Timestamp(S.dates[i]).weekday()
    tfc = S.temp_fc[i] if S.temp_fc is not None else np.full(N, np.nan)
    if S.temp is not None:
        with np.errstate(all="ignore"):
            tdev = tfc - np.nanmean(S.temp[i - 7:i], axis=0)
    else:
        tdev = np.full(N, np.nan)
    X = np.column_stack([k, np.sin(ang), np.cos(ang), np.full(N, wd), np.full(N, float(wd >= 5)),
                         L[i - 1] / scale, L[i - 7] / scale, m7, md7, sd7, tfc, tdev])
    return X, scale


FEATURES = ("quarter_hour", "sin", "cos", "weekday", "weekend", "yesterday", "same_weekday_last_week", "mean7",
            "median7", "std7", "temp_forecast", "temp_forecast_minus_7day")


def _rows(sites: dict, days: list):
    X, Y, G = [], [], []
    for S in sites.values():
        for d in days:
            if d not in S.dates:
                continue
            i = S.idx(d)
            if i < MIN_LAG_DAYS or np.isnan(S.load[i]).any():
                continue
            f, sc = _features(S, i)
            if f is None:
                continue
            X.append(f)
            Y.append(S.load[i] / sc)
            G.append(d)
    if not X:
        return None, None, None
    return np.vstack(X), np.concatenate(Y), np.repeat(G, N)


class InsufficientHistory(ValueError):
    """Not enough history before the issue time to fit the load model honestly."""


class LoadForecaster:
    """Pooled LightGBM quantile model of normalised site load with split-conformal widening (as of an issue day)."""

    def __init__(self, coverage=TARGET_COVERAGE, calib_days=4, params=None, min_train_days=MIN_TRAIN_DAYS):
        self.coverage, self.calib_days, self.min_train_days = coverage, calib_days, min_train_days
        self.params = dict(LGB_PARAMS, **(params or {}))
        self.models, self.margin, self.issue, self.n_train_days, self.n_rows = {}, 0.0, None, 0, 0

    def fit(self, sites: dict, issue) -> "LoadForecaster":
        """Fit on every complete site-day before the issue day (00:00 IST)."""
        issue = _day(issue)
        days = sorted({d for S in sites.values() for d in S.dates if d < issue})
        X, Y, G = _rows(sites, days)
        if X is None:
            raise InsufficientHistory(f"no complete site-day with {MIN_LAG_DAYS} days of history before {issue} "
                                      f"(fewer than {self.min_train_days} training days)")
        train_days = sorted(set(G))
        if len(train_days) < self.min_train_days:
            raise InsufficientHistory(f"{len(train_days)} training days before {issue} (fewer than {self.min_train_days}); "
                                      f"each needs {MIN_LAG_DAYS} earlier days for its features")
        self.margin = 0.0
        cal = train_days[-self.calib_days:] if self.calib_days and len(train_days) > self.calib_days + 2 else []
        if cal:
            fit_m = np.isin(G, cal, invert=True)
            ms = fit_quantile_models(X[fit_m], Y[fit_m], QUANTILES, **self.params)
            qs = np.sort(np.array([ms[q].predict(X[~fit_m]) for q in QUANTILES]), axis=0)
            y = Y[~fit_m]
            self.margin = conformal_margin(np.maximum(qs[0] - y, y - qs[2]), self.coverage)
        self.models = fit_quantile_models(X, Y, QUANTILES, **self.params)
        self.issue, self.n_train_days, self.n_rows, self.calibration_days = issue, len(train_days), len(Y), [str(d) for d in cal]
        return self

    def predict(self, S: SiteDays, day) -> dict:
        day = _day(day)
        if self.issue is None or day < self.issue:
            raise ValueError(f"the model was fitted as of {self.issue}: it cannot forecast {day} (future data)")
        i = S.idx(day)
        if i < MIN_LAG_DAYS:
            raise ValueError(f"{S.site_id} {day}: fewer than {MIN_LAG_DAYS} days of history")
        X, sc = _features(S, i)
        if X is None:
            raise ValueError(f"{S.site_id} {day}: no load in the previous seven days")
        qs = np.sort(np.array([self.models[q].predict(X) for q in QUANTILES]), axis=0)
        qs[0] -= self.margin
        qs[2] += self.margin
        qs = np.clip(qs * sc, 0, None)
        return dict(p10=qs[0], p50=qs[1], p90=qs[2])


# ---------------------------------------------------------------------------------------------- solar band
def _residual_quantiles(sites: dict, j_day, window_days: int):
    """Per hour of day, P10/P90 of (actual - point) / inverter rating over the `window_days` before j_day, pooled
    over the sites (they share the weather, so pooling adds samples, not independent days)."""
    Rs = []
    for T in sites.values():
        if T.pv_fc is None or T.pv is None or not T.pv_cap_kw or j_day not in T.dates:
            continue
        j = T.idx(j_day)
        lo = max(0, j - window_days)
        Rs.append((T.pv[lo:j] - T.pv_fc[lo:j]) / T.pv_cap_kw)
    R = np.vstack(Rs) if Rs else np.zeros((0, N))
    if R.shape[0] < 3:
        return None
    by_hour = R.reshape(R.shape[0], 24, N // 24).transpose(1, 0, 2).reshape(24, -1)      # hour x samples
    out = {}
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)                                  # an hour with no samples -> 0
        for qq in (0.1, 0.9):
            v = np.nanquantile(by_hour, qq, axis=1) if np.isfinite(by_hour).any() else np.zeros(24)
            out[qq] = np.repeat(np.nan_to_num(v), N // 24)
    return out


def solar_band(sites: dict, site_id: str, day, window_days: int = 14, calib_days: int = 4,
               coverage: float = TARGET_COVERAGE) -> dict | None:
    """P10/P50/P90 of solar around the site's point forecast (P50 = the point forecast): per-hour empirical error
    quantiles of the previous `window_days` (as a share of the inverter rating, pooled over the sites), widened by
    split-conformal calibration on the `calib_days` before the day (daylight intervals), clipped to [0, rating].
    Every input is dated before the day except the point forecast, which is issued before it."""
    S = sites[site_id]
    if S.pv_fc is None or S.pv is None or not S.pv_cap_kw:
        return None
    day = _day(day)
    i = S.idx(day)
    point = S.pv_fc[i]
    if np.isnan(point).any() or i < calib_days + 3:
        return None
    scores = []
    for j in range(i - calib_days, i):
        jd = S.dates[j]
        qb = _residual_quantiles(sites, jd, window_days)
        if qb is None:
            continue
        for T in sites.values():
            if T.pv_fc is None or T.pv is None or not T.pv_cap_kw or jd not in T.dates:
                continue
            k = T.idx(jd)
            pt, y = T.pv_fc[k], T.pv[k]
            lo, hi = pt + qb[0.1] * T.pv_cap_kw, pt + qb[0.9] * T.pv_cap_kw
            sc = np.maximum(lo - y, y - hi) / T.pv_cap_kw
            scores.extend(sc[(pt > 0) & np.isfinite(sc)].tolist())
    qb = _residual_quantiles(sites, day, window_days)
    if qb is None:
        return None
    m = conformal_margin(scores, coverage) if scores else 0.0
    cap = S.pv_cap_kw
    on = point > 0
    band = dict(p10=np.clip(point + (qb[0.1] - m) * cap, 0, cap) * on, p50=np.clip(point, 0, cap),
                p90=np.clip(point + (qb[0.9] + m) * cap, 0, cap) * on)
    band["p10"], band["p90"] = np.minimum(band["p10"], band["p50"]), np.maximum(band["p90"], band["p50"])
    band["conformal_margin"] = m
    return band


# ---------------------------------------------------------------------------------------------- service
def forecast_day(sites: dict, site_id: str, day, model: LoadForecaster | None = None) -> dict:
    """The planner's forecast for one site-day (issued 00:00 IST on the day): base_q10/q50/q90, pv_q10/q50/q90, temp_c."""
    day = _day(day)
    model = model or LoadForecaster().fit(sites, day)
    S = sites[site_id]
    ld = model.predict(S, day)
    pv = solar_band(sites, site_id, day)
    i = S.idx(day)
    out = dict(base_q10=ld["p10"], base_q50=ld["p50"], base_q90=ld["p90"],
               temp_c=S.temp_fc[i] if S.temp_fc is not None else np.full(N, 30.0),
               issue=f"{day} 00:00 IST", model=dict(version=VERSION, fitted_as_of=str(model.issue), train_days=model.n_train_days, train_rows=model.n_rows,
                                                    pooled_sites=sorted(sites),
                                                    conformal_margin=round(model.margin, 5), calibration_days=model.calibration_days),
               provenance=f"{VERSION}: LightGBM P10/P50/P90 (split-conformal, as of {day} 00:00 IST) on SYNTHETIC history")
    if pv is not None:
        out.update(pv_q10=pv["p10"], pv_q50=pv["p50"], pv_q90=pv["p90"])
    else:
        z = np.zeros(N) if S.pv_fc is None else np.nan_to_num(S.pv_fc[i])
        out.update(pv_q10=z, pv_q50=z, pv_q90=z)
        out["solar_note"] = "no solar band: no point forecast or fewer than 3 days of solar history"
    return out


# ---------------------------------------------------------------------------------------------- evaluation
def metrics(y: np.ndarray, p50: np.ndarray, p10=None, p90=None) -> dict:
    """y, p50 (and band): site-day x 96 arrays (kW). MAE kW, WAPE %, P10-P90 coverage %, daily-peak error kW and %."""
    y, p50 = np.asarray(y, float), np.asarray(p50, float)
    e = np.abs(y - p50)
    pk_y, pk_f = y.max(axis=1), p50.max(axis=1)
    out = dict(n_site_days=int(y.shape[0]), n_intervals=int(y.size), mae_kw=float(e.mean()),
               wape_pct=float(e.sum() / np.abs(y).sum() * 100), bias_kw=float((p50 - y).mean()),
               peak_mae_kw=float(np.abs(pk_f - pk_y).mean()), peak_bias_kw=float((pk_f - pk_y).mean()),
               peak_mape_pct=float((np.abs(pk_f - pk_y) / pk_y).mean() * 100))
    if p10 is not None and p90 is not None:
        p10, p90 = np.asarray(p10, float), np.asarray(p90, float)
        cov = float(((y >= p10) & (y <= p90)).mean())
        out.update(coverage_p10_p90_pct=cov * 100, band_width_kw=float((p90 - p10).mean()),
                   below_p10_pct=float((y < p10).mean() * 100), above_p90_pct=float((y > p90).mean() * 100),
                   coverage_verdict=("on target" if round(abs(cov - TARGET_COVERAGE) * 100, 9) <= COVERAGE_TOLERANCE * 100 else
                                     "under-covers" if cov < TARGET_COVERAGE else "over-covers"),
                   pinball_p10=_pinball(y, p10, 0.1), pinball_p90=_pinball(y, p90, 0.9))
    out["pinball_p50"] = _pinball(y, p50, 0.5)
    return out


def solar_metrics(y, p10, p50, p90) -> dict:
    """Solar: MAE and WAPE over all intervals, P10-P90 coverage over daylight intervals only (night is trivially
    covered), and daily energy error."""
    y, p10, p50, p90 = (np.asarray(a, float) for a in (y, p10, p50, p90))
    day = (y > 0) | (p50 > 0)
    e = np.abs(y - p50)
    cov = float(((y >= p10 - 1e-9) & (y <= p90 + 1e-9))[day].mean())
    ey, ef = y.sum(1) / 4, p50.sum(1) / 4
    return dict(n_site_days=int(y.shape[0]), mae_kw=float(e.mean()), wape_pct=float(e.sum() / max(y.sum(), 1e-9) * 100),
                bias_kw=float((p50 - y).mean()), daylight_coverage_p10_p90_pct=cov * 100,
                daylight_below_p10_pct=float((y < p10 - 1e-9)[day].mean() * 100),
                daylight_above_p90_pct=float((y > p90 + 1e-9)[day].mean() * 100),
                band_width_daylight_kw=float((p90 - p10)[day].mean()),
                coverage_verdict=("on target" if round(abs(cov - TARGET_COVERAGE) * 100, 9) <= COVERAGE_TOLERANCE * 100 else
                                  "under-covers" if cov < TARGET_COVERAGE else "over-covers"),
                daily_energy_mae_kwh=float(np.abs(ef - ey).mean()), daily_energy_bias_kwh=float((ef - ey).mean()))


def _pinball(y, q_pred, q):
    e = y - q_pred
    return float(np.mean(np.maximum(q * e, (q - 1) * e)))


def _baseline_band(S, i):
    with np.errstate(all="ignore"):
        W = S.load[i - 7:i]
        return np.nanquantile(W, 0.1, axis=0), np.nanquantile(W, 0.9, axis=0)


def evaluate(sites: dict, test_days: list, refit_every: int = 1, reference: dict | None = None, label: str = "",
             data_provenance: str = "SYNTHETIC", calib_days: int = 4, params=None, write: bool = True) -> dict:
    """Rolling-origin evaluation: for each test day d (in order) the model is fitted as of d 00:00 (refit every
    `refit_every` days, never on data from d or later) and compared with the 7-day same-hour mean on the same
    site-days. reference: optional {site_id: {date: dict(p10, p50, p90)}} of another forecast to report beside them."""
    test_days = sorted(_day(d) for d in test_days)
    acc = {k: dict(y=[], p50=[], p10=[], p90=[]) for k in ("service", "baseline_7day", "reference")}
    sol = {k: dict(y=[], p50=[], p10=[], p90=[]) for k in ("service", "baseline_7day", "reference")}
    model, fitted_on, per_day = None, None, []
    for d in test_days:
        if model is None or (d - fitted_on).days >= refit_every:
            model = LoadForecaster(calib_days=calib_days, params=params).fit(sites, d)
            fitted_on = d
        for sid, S in sites.items():
            if d not in S.dates:
                continue
            i = S.idx(d)
            y = S.load[i]
            if i < MIN_LAG_DAYS or np.isnan(y).any():
                continue
            f = model.predict(S, d)
            b = baseline_7day(S, d)
            bl, bh = _baseline_band(S, i)
            for k, v in (("service", f), ("baseline_7day", dict(p50=b, p10=bl, p90=bh))):
                acc[k]["y"].append(y)
                for q in ("p10", "p50", "p90"):
                    acc[k][q].append(v[q])
            r = (reference or {}).get(sid, {}).get(d)
            if r is not None:
                acc["reference"]["y"].append(y)
                for q in ("p10", "p50", "p90"):
                    acc["reference"][q].append(np.asarray(r[q], float))
            sb = solar_band(sites, sid, d)
            if sb is not None and not np.isnan(S.pv[i]).any() and i >= MIN_LAG_DAYS:
                with np.errstate(all="ignore"):
                    W = S.pv[i - 7:i]
                    bpv = dict(p50=np.nanmean(W, 0), p10=np.nanquantile(W, 0.1, 0), p90=np.nanquantile(W, 0.9, 0))
                cands = [("service", sb), ("baseline_7day", bpv)]
                if r is not None and "pv10" in r:
                    cands.append(("reference", dict(p10=r["pv10"], p50=r["pv50"], p90=r["pv90"])))
                for k, v in cands:
                    sol[k]["y"].append(S.pv[i])
                    for q in ("p10", "p50", "p90"):
                        sol[k][q].append(np.asarray(v[q], float))
            per_day.append(dict(site_id=sid, date=str(d), fitted_as_of=str(model.issue), mae_service=float(np.abs(y - f["p50"]).mean()),
                                mae_baseline=float(np.abs(y - b).mean()), peak=float(y.max()), peak_service=float(f["p50"].max()),
                                peak_baseline=float(b.max())))
    res = {}
    for k, a in acc.items():
        if a["y"]:
            res[k] = metrics(np.array(a["y"]), np.array(a["p50"]), np.array(a["p10"]), np.array(a["p90"]))
    s, b = res["service"], res["baseline_7day"]
    out = dict(
        run_id=None, version=VERSION, label=label, data_provenance=data_provenance,
        sites=sorted(sites), test_days=[str(d) for d in test_days], refit_every_days=refit_every, calib_days=calib_days,
        target_coverage_pct=TARGET_COVERAGE * 100, coverage_tolerance_pp=COVERAGE_TOLERANCE * 100,
        issue_rule="forecast for day d issued at 00:00 IST on d; models fitted and features computed from observations before d only",
        features=list(FEATURES), lightgbm=dict(LGB_PARAMS, **(params or {})),
        methods=dict(service="SuryaSetu forecasting service (LightGBM quantiles + split-conformal widening)",
                     baseline_7day="mandatory baseline: mean of the previous 7 days at the same quarter-hour; band = their P10-P90",
                     reference=(reference or {}).get("_label", "none")),
        results=res,
        solar={k: solar_metrics(np.array(a["y"]), np.array(a["p10"]), np.array(a["p50"]), np.array(a["p90"]))
               for k, a in sol.items() if a["y"]},
        skill=dict(mae_vs_baseline_pct=(1 - s["mae_kw"] / b["mae_kw"]) * 100,
                   wape_points_vs_baseline=b["wape_pct"] - s["wape_pct"],
                   peak_mae_vs_baseline_pct=(1 - s["peak_mae_kw"] / b["peak_mae_kw"]) * 100),
        verdict=dict(beats_baseline_mae=bool(s["mae_kw"] < b["mae_kw"]), beats_baseline_peak=bool(s["peak_mae_kw"] < b["peak_mae_kw"]),
                     coverage=s["coverage_verdict"]),
        per_site_day=per_day)
    out["run_id"] = "FC-" + hashlib.sha256(json.dumps(_fingerprint(sites, out), sort_keys=True, default=str).encode()).hexdigest()[:12].upper()
    if write:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUT_DIR / f"{out['run_id']}.json").write_text(json.dumps(out, indent=1, default=_json), encoding="utf-8")
        out["path"] = str((OUT_DIR / f"{out['run_id']}.json").relative_to(ROOT)).replace("\\", "/")
    return out


def _fingerprint(sites, out):
    h = hashlib.sha256()
    for sid in sorted(sites):
        S = sites[sid]
        h.update(sid.encode())
        for M in (S.load, S.pv, S.temp, S.temp_fc, S.pv_fc):
            if M is not None:
                h.update(np.ascontiguousarray(np.round(M, 6)).tobytes())
    return dict(data=h.hexdigest(), version=VERSION, test_days=out["test_days"], refit=out["refit_every_days"],
                calib=out["calib_days"], lgb=out["lightgbm"], label=out["label"])


def _json(x):
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, (np.floating, np.integer)):
        return x.item()
    return str(x)
