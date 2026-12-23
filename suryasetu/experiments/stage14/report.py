"""
Stage 14 runner: audit, reconstruction, validation, experiments, figures and the transformer evidence report.

    python -m suryasetu.experiments.stage14.report

Writes AGGREGATE outputs only:
  results/stage14/transformer_evidence.json      every number in the report
  docs/stage14_figures/*.png                      figures (sums over 44 or 84 homes; no household series)
  docs/STAGE14_TRANSFORMER_EVIDENCE.md            the report
Per-household data are never written outside results/stage14_cache/ (git-ignored).
"""
from __future__ import annotations

import json
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from . import audit as AU  # noqa: E402
from . import data as D  # noqa: E402
from . import experiments as EX  # noqa: E402
from . import reconstruct as RC  # noqa: E402

OUT = D.ROOT / "results/stage14/transformer_evidence.json"
FIG = D.ROOT / "docs/stage14_figures"
DOC = D.ROOT / "docs/STAGE14_TRANSFORMER_EVIDENCE.md"
G, S, B, R, K = "#176B45", "#E98A2B", "#3279B8", "#BE3E3E", "#1B2A35"


def _jsonable(o):
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return _jsonable(o.tolist())
    return o


def figures(M, agg, rec, series, ex):
    FIG.mkdir(parents=True, exist_ok=True)
    days = M["days"]
    t96 = np.arange(96) / 4
    # 1 recorded vs modelled baseline, one week, 15-min axis
    d0 = int(np.flatnonzero(days == pd.Timestamp("2020-06-15"))[0])
    rr, mm = rec["series"]["recorded"][d0:d0 + 7].ravel(), rec["series"]["modelled"][d0:d0 + 7].ravel()
    x = pd.date_range("2020-06-15", periods=7 * 96, freq="15min")
    f, a = plt.subplots(figsize=(11, 3.6))
    a.plot(x, rr, color=K, lw=1, label="recorded aggregate (84 meters, as stored)")
    a.plot(x, mm, color=S, lw=1, label="SuryaSetu modelled baseline (dead meter-days imputed)")
    a.set_ylabel("kW"); a.set_title("Aggregate metered-household demand, 15-June to 21-June 2020 (15-min) — not transformer loading")
    a.legend(loc="upper left", fontsize=8); f.tight_layout(); f.savefig(FIG / "01_recorded_vs_modelled_week.png", dpi=130); plt.close(f)
    # 2 daily energy comparison
    f, a = plt.subplots(figsize=(11, 3.4))
    a.plot(days, rec["series"]["recorded"].sum(1) * D.DT_H, color=K, lw=1, label="recorded")
    a.plot(days, rec["series"]["modelled"].sum(1) * D.DT_H, color=S, lw=1, label="modelled baseline")
    a.set_ylabel("kWh/day"); a.set_title("Daily energy, 84 meters, 2020"); a.legend(fontsize=8)
    f.tight_layout(); f.savefig(FIG / "02_daily_energy.png", dpi=130); plt.close(f)
    # 3 validation: actual vs model, one week of the validation period (scored intervals only)
    v = series["validation"]
    k0 = int(np.flatnonzero(days[v["days"]] >= pd.Timestamp("2020-08-03"))[0])
    y, yh, ok = v["y"][k0:k0 + 7].ravel(), v["yh"][k0:k0 + 7].ravel(), v["valid"][k0:k0 + 7].ravel()
    x = pd.date_range(days[v["days"][k0]], periods=7 * 96, freq="15min")
    f, a = plt.subplots(figsize=(11, 3.6))
    a.plot(x, np.where(ok, y, np.nan), color=K, lw=1, label="actual (44-meter panel, scored intervals)")
    a.plot(x, yh, color=B, lw=1, label="baseline demand model (day-ahead)")
    a.set_ylabel("kW"); a.set_title("Validation period (unseen): actual vs modelled, 15-min"); a.legend(fontsize=8)
    f.tight_layout(); f.savefig(FIG / "03_validation_week.png", dpi=130); plt.close(f)
    # 4 error distribution (validation intervals)
    e = (v["yh"] - v["y"])[v["valid"] & ~np.isnan(v["yh"])]
    f, a = plt.subplots(figsize=(6, 3.4))
    a.hist(e, bins=60, color=B, alpha=.8); a.axvline(0, color=K, lw=1)
    a.set_xlabel("model - actual (kW)"); a.set_title("Error distribution, validation intervals")
    f.tight_layout(); f.savefig(FIG / "04_error_distribution.png", dpi=130); plt.close(f)
    # 5 peaks: daily max and evening max over scored intervals
    f, axs = plt.subplots(1, 2, figsize=(10, 3.8))
    for a, sl, ttl in ((axs[0], slice(0, 96), "Daily peak"), (axs[1], slice(*RC.EVE), "Evening (18-23) peak")):
        ok = v["valid"][:, sl].mean(1) >= 0.9
        ya = np.where(v["valid"][:, sl], v["y"][:, sl], np.nan)
        yb = np.where(v["valid"][:, sl], v["yh"][:, sl], np.nan)
        pa, pb = np.nanmax(ya[ok], 1), np.nanmax(yb[ok], 1)
        a.scatter(pa, pb, s=10, color=B); lim = [0, max(pa.max(), pb.max()) * 1.05]
        a.plot(lim, lim, color=K, lw=.8); a.set_xlabel("actual kW"); a.set_ylabel("modelled kW")
        a.set_title(f"{ttl} (validation days, >= 90 % scored, n={ok.sum()})", fontsize=9)
    f.tight_layout(); f.savefig(FIG / "05_peaks.png", dpi=130); plt.close(f)
    # 6 alternative schedules
    for day, dd in ex["days"].items():
        sc = dd["scenarios"]
        f, a = plt.subplots(figsize=(10, 3.8))
        hrs = np.arange(24)
        a.plot(hrs, dd["recorded_aggregate_kw_hourly"], color="#999", lw=1, ls=":", label="recorded aggregate")
        a.plot(hrs, sc["A"]["baseline"]["hourly_kw"], color=K, lw=1.6, label="A modelled baseline")
        for c, col in (("F", G), ("G", B), ("I", R)):
            a.plot(hrs, sc[c]["scenario"]["hourly_kw"], color=col, lw=1.3, label=f"{c} {sc[c]['name'][:38]}")
        a.axhline(EX.LIMIT_KW, color=R, lw=.8, ls="--", label=f"ASSUMED limit {EX.LIMIT_KW:.0f} kW")
        a.set_xticks(range(0, 24, 3)); a.set_xlabel("hour"); a.set_ylabel("kW (hourly mean)")
        a.set_title(f"Counterfactual schedules, representative transformer, {day}", fontsize=10)
        a.legend(fontsize=7, ncol=2); f.tight_layout(); f.savefig(FIG / f"06_schedules_{day}.png", dpi=130); plt.close(f)


def build():
    t0 = time.time()
    au = AU.run()
    M = RC.matrices()
    agg = RC.aggregate(M)
    rec = RC.reconstruction(M, agg)
    sens = RC.sensitivity(agg)
    val, series = RC.validate(M)
    ex = EX.run()
    figures(M, agg, rec, series, ex)
    a = agg["p_kw"]
    out = dict(
        audit=au, aggregate=dict(label=agg["label"], peak_kw=float(a.max()), mean_kw=float(a.mean()),
                                 energy_mwh_2020=float(a.sum() * D.DT_H / 1000),
                                 mean_reporting_meters=float(agg["reporting_meters"].mean()),
                                 min_reporting_meters=int(agg["reporting_meters"].min()),
                                 mean_dead_meters=float(agg["dead_meters"].mean()),
                                 mean_outage_meters=float(agg["outage_meters"].mean())),
        reconstruction=rec["modelled_vs_recorded"], sensitivity=sens, validation=val, experiments=ex,
        runtime_s=time.time() - t0)
    out = _jsonable(out)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    o = build()
    print(json.dumps(o["audit"]["classification"], indent=1))
    print(OUT, f"{o['runtime_s']:.0f} s")
