"""
WP5 — outputs of a backtest run: results/hackathon/backtest/<run_id>/
    daily.parquet          one row per reporting day (twins, plans, forecast, comfort, day cost)
    intervals.parquet      15-min series of both twins (baseline year: baseline only)
    monthly.csv            bills by line item, true saving, verified range, demand, energy split, flags
    savings_statement.json the statement: labels, verified range, truth, CO2, placebo, ledger, DISCOM view, limits
    ledger.json            the typed flows (suryasetu/econ/flows.py) and their reconciliation
    plans.json             plan run ids per day (day-ahead, 12:00 and 17:00 re-plans) and diagnostics
    mv_report.md           the M&V report
    charts/*.png           monthly saving with its verified range, peak demand, energy split, placebo, a sample week
Static images: one light mode; axis and direct labels stand in for a table view (the numbers are in monthly.csv).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import mv as MV
from . import runner as BR

# chart tokens (dataviz reference palette, light surface; slots 1-2 validated as an adjacent pair)
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
S1, S2, S3, CRIT = "#257de0", "#f47230", "#00b894", "#dc3c3d"
GRAY = "#9c9c9c"


def _json(x):
    if isinstance(x, dict):
        return {str(k): _json(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_json(v) for v in x]
    if isinstance(x, np.ndarray):
        return [_json(v) for v in x.tolist()]
    if isinstance(x, (np.floating, float)):
        return None if not np.isfinite(x) else round(float(x), 4)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    return x


def statement(sim: dict, a: dict, co2: dict, led: dict, dv: dict, folder: str, command: str) -> dict:
    cfg, tv, mon, d = sim["cfg"], sim["tariff"], a["monthly"], sim["daily"]
    base_bill = float(mon.baseline_bill_inr.sum())
    ver = a["verified"]["total_inr"]
    bad = [dict(month=r.month, true_saving_inr=r.true_saving_inr, verified_p10_inr=r.mv_saving_p10_inr,
                verified_p90_inr=r.mv_saving_p90_inr, flags=r.flags) for r in mon.itertuples() if r.flags]
    true_lines = {c: float(mon[f"true_saving_{c}_inr"].sum()) for c in MV.LINES if abs(mon[f"true_saving_{c}_inr"].sum()) > 0.5}
    src = tv.source
    noun = sim.get("noun", "mall")
    fp = sim["truth"].fingerprint
    model = {"mall": fp["mall"]} if "mall" in fp else {"model": fp["site"]}
    comfort = None if sim.get("mall") is None else dict(
        band_c=list(sim["mall"].comfort_c),
        baseline_degree_hours_above=float(d.baseline_above_band_ch.sum()), managed_degree_hours_above=float(d.managed_above_band_ch.sum()),
        baseline_degree_hours_below=float(d.baseline_below_band_ch.sum()), managed_degree_hours_below=float(d.managed_below_band_ch.sum()),
        baseline_mean_open_c=float(d.baseline_mean_open_c.mean()), managed_mean_open_c=float(d.managed_mean_open_c.mean()),
        days_managed_hotter_max=int((d.managed_max_open_c > d.baseline_max_open_c + 0.05).sum()))
    job = None
    if sim.get("job") is not None:
        j, on = sim["job"], d[d.job_on]
        job = dict(asset_id=j["asset_id"], name=j["name"], kw=float(j["kw"]), duration_h=float(j["duration_h"]),
                   baseline_start_h=float(j["baseline_start_h"]), days_with_job=int(len(on)),
                   days_planned=int((on.plan_status == "FEASIBLE").sum()),
                   mean_planned_start_h=None if on.job_start_h.dropna().empty else float(on.job_start_h.dropna().mean()),
                   start_hours=sorted({float(x) for x in on.job_start_h.dropna()}),
                   moved_kwh=float(d.shifted_kwh.sum()), package_window=j.get("window"),
                   shift_cost_inr_kwh=float(j.get("shift_cost_inr_kwh", 0.0)),
                   shift_cost_inr=float(d.shifted_kwh.sum()) * float(j.get("shift_cost_inr_kwh", 0.0)),
                   saving_net_of_shift_cost_inr=a["true_total_inr"] - float(d.shifted_kwh.sum()) * float(j.get("shift_cost_inr_kwh", 0.0)),
                   note="the job runs at its baseline hour on the days the package scheduled it; the plan may move it within its window")
    return dict(
        run_id=sim["run_id"], banner=sim["banner"], labels=sim["labels"], version=BR.VERSION, command=command,
        folder=folder, config=cfg.__dict__ if hasattr(cfg, "__dict__") else dict(cfg),
        tariff=dict(id=tv.id, provenance=tv.provenance, source=None if src is None else src.__dict__),
        site=dict(site_id=cfg.site_id, name=sim["site"].labels.get("site_name"), contract_demand=sim["contract_demand"],
                  contract_unit=sim["contract_unit"], contract_note=sim["site"].labels.get("contract_note"),
                  kind=sim.get("kind", "Mall"), locked_note=sim["site"].labels.get("locked_note"), **model),
        period=dict(baseline_year=f"{cfg.pre_start}..{sim['truth'].dates[sim['truth'].idx(cfg.start) - 1]}",
                    reporting_year=f"{cfg.start}..{cfg.end}", reporting_days=int(len(d))),
        headline=dict(
            verified_saving_inr=ver,
            verified_saving_pct_of_baseline_bill={k: v / base_bill * 100 for k, v in ver.items()},
            simulated_true_saving_inr=a["true_total_inr"],
            simulated_true_saving_pct=a["true_total_inr"] / base_bill * 100,
            true_inside_verified_range=a["true_inside"],
            estimator=a["verified"]["method"],
            uncalibrated_saving_inr=a["verified"]["uncalibrated"]["total_inr"],
            baseline_bill_inr=base_bill, managed_bill_inr=float(mon.managed_bill_inr.sum()),
            wording=(f"Verified saving (IPMVP Option C style, P10-P50-P90) on a SYNTHETIC {noun} with the REAL tariff and "
                     f"SIMULATED execution. It is not a measured saving of a real {noun}."),
            mv_warnings=MV.warnings(a),
            device_meter_saving_inr=None if a.get("option_b") is None else a["option_b"]["total_inr"]),
        option_b=a.get("option_b"),
        by_line_item=dict(simulated_true_inr=true_lines, verified_inr=a["verified"]["by_line_inr"],
                          uncalibrated_inr=a["verified"]["uncalibrated"]["by_line_inr"],
                          placebo_bias_p50_inr=a["placebo"].get("by_line_p50_inr", {})),
        energy=dict(baseline_import_kwh=float(mon.baseline_import_kwh.sum()), managed_import_kwh=float(mon.managed_import_kwh.sum()),
                    net_import_avoided_kwh=float(mon.net_import_avoided_kwh.sum()),
                    verified_kwh=a["verified"]["kwh"],
                    shifted_kwh=float(mon.shifted_kwh.sum()), avoided_kwh=float(mon.avoided_kwh.sum()),
                    rebound_kwh=float(mon.rebound_kwh.sum()),
                    definitions=dict(shifted="energy moved in time, per day min(added, removed): never called saved",
                                     avoided="per day, energy removed beyond energy added (managed vs baseline twin)",
                                     rebound="per day, energy added beyond energy removed",
                                     net_import_avoided="baseline minus managed grid import over the year (avoided - rebound, at the meter)")),
        demand=[dict(month=r.month, baseline_window_md=r.baseline_window_md, managed_window_md=r.managed_window_md,
                     avoided_true=r.md_avoided_true, verified=dict(p10=r.mv_md_avoided_p10, p50=r.mv_md_avoided_p50,
                                                                   p90=r.mv_md_avoided_p90),
                     baseline_billing_demand=r.baseline_billing_demand, managed_billing_demand=r.managed_billing_demand)
                for r in mon.itertuples()],
        co2=co2, comfort=comfort, job=job,
        placebo=a["placebo"], baseline_model=a["baseline_model"],
        estimator_check=dict(true_inside_verified_range=a["true_inside"], simulated_true_saving_inr=a["true_total_inr"],
                             verified_p50_inr=ver["p50"], note="simulation only: a pilot has no twin"),
        plans=dict(days=int(len(d)), feasible_days=int((d.plan_status == "FEASIBLE").sum()),
                   fallback_days=int(d.plan_status.str.startswith("NO FEASIBLE").sum()),
                   no_job_days=int((d.plan_status == "NO JOB TODAY").sum()), replans_ok=int(d.replans_ok.sum()),
                   replans_failed=int(d.replans_failed.sum())),
        forecast=dict(mae_kw=float(d.forecast_mae_kw.mean()), p10_p90_coverage=float(d.forecast_coverage.mean()),
                      note="day-ahead service (WP3) against the baseline twin's load"),
        bad_months=bad,
        ledger=dict(ok=led["ok"], checks=led["checks"], flows=len(led["flows"]),
                    customer_net_cost_inr=led["customer_net_cost_inr"], discom_net_cost_inr=led["discom_net_cost_inr"]),
        discom_procurement_view={k: v for k, v in dv.items() if k != "flows"},
        limits=limits(sim))


def limits(sim: dict) -> list:
    if sim.get("mall") is not None:
        return LIMITS
    noun = sim["noun"]
    out = [
        f"The {noun} is SYNTHETIC: Surya300 attributes and equipment, and a load drawn from the package's one-year volume set "
        "(package days of the same season and day type, A-BT-15). No real site was measured; the saving does not predict any "
        f"real {noun}'s saving.",
        "Execution is SIMULATED: the job runs exactly where the plan puts it. Only the job is planned; every device the "
        "package locks stays in the base load (A-BT-17).",
        "Weather is REAL_PUBLIC (NASA POWER grid cells); it drives solar output, the forecaster and the M&V model, but the "
        "package load itself was generated on the package's own synthetic weather.",
        "The forecaster learns from the baseline twin's load; in the field this baseline must be reconstructed from the meter "
        "and the asset logs.",
        "Bills exclude the fuel adjustment charge and electricity duty (published separately; not in the order).",
    ]
    if sim["kind"] == "Home":
        out.append("The home's only lever is the solar-hours rebate (Rs 0.50/kWh, p.301): LT I (B) has no peak surcharge and no "
                   "demand charge, and the rebate needs a smart meter (A-TAR-12). Homes with rooftop solar are not backtested "
                   "because export settlement is outside the tariff schedule (A-TAR-04).")
    else:
        out.append("Contract demand is sized on the baseline year (A-OPT-02). The packing block is re-timed only within the "
                   "package's approved window (A-BT-18); the plant's process loads never move.")
    out.append("No outages are simulated, so no diesel is avoided. IEX prices cover only part of the year and appear only in the "
               "separate DISCOM procurement view.")
    return out


LIMITS = [
    "The mall is SYNTHETIC (Surya300 attributes, WP4 model calibrated to the package load). No real mall was measured; "
    "the saving does not predict any real mall's saving.",
    "Execution is SIMULATED: the same mall model generates the outcome and is used by the planner, so the plan meets a "
    "building that behaves exactly as modelled. Only load noise and weather-forecast error separate plan and outcome.",
    "Weather is REAL_PUBLIC (NASA POWER grid cells); the day-ahead weather forecast is the actual weather plus a daily "
    "error (A-BT-03), not an archived forecast.",
    "The forecaster learns from the baseline twin's load; in the field this baseline must be reconstructed from the meter "
    "and the asset logs.",
    "Bills exclude the fuel adjustment charge and electricity duty (published separately; not in the order).",
    "Contract demand is sized on the baseline year (A-OPT-02), and the order's history floor for the first reporting months "
    "uses the FY2025-26 rule on the baseline year's demand.",
    "The usual controller starts cooling at opening (as the package load does); the early-start sensitivity run shows how "
    "much of the saving depends on that.",
    "No outages are simulated, so no diesel is avoided. IEX prices cover only part of the year and appear only in the "
    "separate DISCOM procurement view.",
]


# ---------------------------------------------------------------------------------------------- charts
def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(AXIS)
    ax.tick_params(colors=INK2, labelsize=8, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def charts(sim: dict, a: dict, folder: Path) -> list:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 9, "text.color": INK,
                         "axes.labelcolor": INK2, "axes.titlecolor": INK, "axes.titlesize": 10, "axes.titleweight": "bold"})
    out = folder / "charts"
    out.mkdir(parents=True, exist_ok=True)
    mon = a["monthly"]
    x = np.arange(len(mon))
    lab = [pd.Timestamp(m + "-01").strftime("%b %y") for m in mon.month]
    files = []
    foot = sim["banner"]

    def save(fig, name):
        fig.text(0.01, 0.01, foot, color=INK2, fontsize=7)
        p = out / name
        fig.savefig(p, dpi=150, facecolor="white")
        plt.close(fig)
        files.append(str(p.relative_to(folder)))

    # 1 monthly saving: simulated truth (bars) and the verified P10-P90 range (whisker, P50 dot)
    fig, ax = plt.subplots(figsize=(8.5, 3.8))
    _style(ax)
    t = mon.true_saving_inr / 1e3
    ax.bar(x, t, width=0.55, color=S1, label="simulated true saving (twin)", zorder=2)
    ax.vlines(x + 0.32, mon.mv_saving_p10_inr / 1e3, mon.mv_saving_p90_inr / 1e3, color=S2, linewidth=2, zorder=3,
              label="verified range P10-P90 (M&V)")
    ax.plot(x + 0.32, mon.mv_saving_p50_inr / 1e3, "o", color=S2, markersize=5, markeredgecolor="white", zorder=4,
            label="verified P50")
    ax.axhline(0, color=AXIS, linewidth=0.8)
    for i, r in enumerate(mon.itertuples()):
        if r.true_saving_inr < 0:
            ax.annotate("bad month", (i, t.iloc[i]), xytext=(0, -12), textcoords="offset points", ha="center",
                        color=CRIT, fontsize=7)
    ax.set_xticks(x, lab)
    ax.set_ylabel("₹ thousand per month")
    ax.set_title(f"{sim['cfg'].site_id}: bill saving by month")
    ax.legend(frameon=False, fontsize=8, loc="upper left", ncols=3)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    save(fig, "monthly_saving.png")

    # 2 peak demand per month (billing window)
    fig, ax = plt.subplots(figsize=(8.5, 3.6))
    _style(ax)
    ax.plot(x, mon.baseline_window_md, "-o", color=S1, linewidth=2, markersize=5, markeredgecolor="white", label="baseline")
    ax.plot(x, mon.managed_window_md, "-o", color=S2, linewidth=2, markersize=5, markeredgecolor="white", label="managed")
    cd = sim["contract_demand"]
    if cd:
        ax.axhline(cd, color=GRAY, linewidth=1, linestyle=(0, (4, 3)))
        ax.text(len(mon) - 0.6, cd, f"contract demand {cd:.0f} {sim['contract_unit']}", color=INK2, fontsize=7, va="bottom", ha="right")
    ax.set_xticks(x, lab)
    if sim["tariff"].demand is not None:
        ax.set_ylabel(f"maximum demand, {sim['contract_unit']} (30 min, 06-22 h)")
        ax.set_title("Maximum demand in the billing window")
    else:
        ax.set_ylabel("highest 30-min import, kW")
        ax.set_title("Highest 30-min import (not billed: the tariff has no demand charge)")
    ax.legend(frameon=False, fontsize=8, loc="lower left", ncols=2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    save(fig, "peak_demand.png")

    # 3 energy split: shifted, avoided, rebound (small multiples, each on its own scale)
    fig, axs = plt.subplots(1, 3, figsize=(10, 3.2), sharex=True)
    for ax, col, name, c in zip(axs, ("shifted_kwh", "avoided_kwh", "rebound_kwh"),
                                ("shifted (moved in time, not saved)", "avoided", "rebound (extra energy)"), (GRAY, S3, S2)):
        _style(ax)
        ax.bar(x, mon[col] / 1e3, width=0.6, color=c, zorder=2)
        ax.set_title(name, fontsize=9)
        ax.set_xticks(x[::2], lab[::2])
        ax.set_ylabel("MWh per month")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    save(fig, "energy_split.png")

    # 4 placebo: annual "saving" on non-event days next to the reporting year's verified saving
    fig, ax = plt.subplots(figsize=(8.5, 3.4))
    _style(ax)
    pl, vs = a["annual_placebo_inr"] / 1e5, a["annual_verified_inr"] / 1e5
    lo, hi = min(pl.min(), vs.min(), 0), max(pl.max(), vs.max(), a["true_total_inr"] / 1e5)
    bins = np.linspace(lo, hi, 40)
    ax.hist(pl, bins=bins, color=GRAY, alpha=0.9, label="placebo: baseline year, no SuryaSetu action", zorder=2)
    ax.hist(vs, bins=bins, color=S1, alpha=0.9, label="reporting year: verified saving (calibrated)", zorder=2)
    ax.axvline(0, color=INK, linewidth=1)
    ax.axvline(a["true_total_inr"] / 1e5, color=S2, linewidth=2)
    ax.text(a["true_total_inr"] / 1e5, ax.get_ylim()[1] * 0.92, " simulated true saving", color=INK, fontsize=7)
    ax.set_xlabel("annual saving, ₹ lakh (bootstrap replicates)")
    ax.set_ylabel("replicates")
    ax.set_title("Placebo test: what the uncalibrated estimator finds where nothing was done")
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    save(fig, "placebo.png")

    # 5 a sample week: the week with the largest true saving in energy charges
    d = sim["daily"].copy()
    d["sv"] = d.baseline_energy_inr - d.managed_energy_inr
    wk = d.sv.rolling(7).sum().idxmax()
    first = pd.Timestamp(d.date.iloc[max(wk - 6, 0)])
    iv = sim["intervals"]
    w = iv[(iv.ts >= first) & (iv.ts < first + pd.Timedelta(days=7))]
    if sim.get("mall") is None:
        fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 5), sharex=True, gridspec_kw=dict(height_ratios=(3, 2)))
        _style(a1)
        _style(a2)
        a1.plot(w.ts, w.baseline_import_kw, color=S1, linewidth=1.2, label="baseline")
        a1.plot(w.ts, w.managed_import_kw, color=S2, linewidth=1.2, label="managed")
        a1.set_ylabel("grid import, kW")
        a1.set_title(f"Sample week from {first:%d %b %Y}: grid import and the {sim['job']['name'].lower()}")
        a1.legend(frameon=False, fontsize=8, loc="upper left", ncols=2)
        a2.plot(w.ts, w.baseline_job_kw, color=S1, linewidth=1.2)
        a2.plot(w.ts, w.managed_job_kw, color=S2, linewidth=1.2)
        a2.set_ylabel(f"{sim['job']['name']}, kW")
        fig.tight_layout(rect=(0, 0.04, 1, 1))
        save(fig, "sample_week.png")
        return files
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 5), sharex=True, gridspec_kw=dict(height_ratios=(3, 2)))
    _style(a1)
    _style(a2)
    a1.plot(w.ts, w.baseline_import_kw, color=S1, linewidth=1.2, label="baseline")
    a1.plot(w.ts, w.managed_import_kw, color=S2, linewidth=1.2, label="managed")
    a1.set_ylabel("grid import, kW")
    a1.set_title(f"Sample week from {first:%d %b %Y}: grid import and zone temperature")
    a1.legend(frameon=False, fontsize=8, loc="upper left", ncols=2)
    lo_c, hi_c = sim["mall"].comfort_c
    a2.axhspan(lo_c, hi_c, color=GRID, zorder=0)
    a2.plot(w.ts, w.baseline_zone_c, color=S1, linewidth=1.2)
    a2.plot(w.ts, w.managed_zone_c, color=S2, linewidth=1.2)
    a2.set_ylabel("zone, °C (band shaded)")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    save(fig, "sample_week.png")
    return files


# ---------------------------------------------------------------------------------------------- report
def _inr(v):
    return f"₹{v:,.0f}"


def markdown(st: dict, mon: pd.DataFrame, charts_: list, sens: dict | None = None) -> str:
    h, pl, e, c = st["headline"], st["placebo"], st["energy"], st["co2"]
    noun = {"Mall": "mall", "Home": "home", "Fertiliser": "plant"}.get(st["site"].get("kind", "Mall"), "site")
    mdu = "kVA" if st["site"]["contract_unit"] == "kVA" else "kW"
    v = h["verified_saving_inr"]
    L = [f"# Backtest {st['run_id']}: {st['site']['site_id']}, {st['period']['reporting_year']}", "",
         f"**{st['banner']}**", ""]
    L += [f"- {k}: {t}" for k, t in st["labels"].items()]
    src = st["tariff"]["source"] or {}
    L += [f"- tariff: {st['tariff']['id']}, {src.get('commission', '')} {src.get('order_no', '')} ({src.get('page_ref', '')})", "",
          "## Result", "",
          f"| | P10 | P50 | P90 |", "|---|---|---|---|",
          f"| Verified bill saving, year (M&V) | {_inr(v['p10'])} | {_inr(v['p50'])} | {_inr(v['p90'])} |",
          f"| as % of the baseline bill ({_inr(h['baseline_bill_inr'])}) | {h['verified_saving_pct_of_baseline_bill']['p10']:.2f} % | "
          f"{h['verified_saving_pct_of_baseline_bill']['p50']:.2f} % | {h['verified_saving_pct_of_baseline_bill']['p90']:.2f} % |", "",
          f"Simulated true saving (twin; a pilot never sees this): **{_inr(h['simulated_true_saving_inr'])}** "
          f"({h['simulated_true_saving_pct']:.2f} % of the bill), "
          f"{'inside' if h['true_inside_verified_range'] else 'OUTSIDE'} the verified P10-P90 range.", "",
          h["wording"], "",
          "How the range is made: a per-block regression of the meter on weather, fitted on the baseline year, gives the "
          "adjusted baseline; each replicate refits it on resampled baseline days, adds a day of residual noise and is "
          "billed with the tariff engine; the same estimator run on the baseline year itself (the placebo, where nothing "
          "was done) gives its own error, and each reporting replicate subtracts a placebo replicate of the same calendar "
          f"month. Without that calibration the estimate would be {_inr(h['uncalibrated_saving_inr']['p10'])} / "
          f"{_inr(h['uncalibrated_saving_inr']['p50'])} / {_inr(h['uncalibrated_saving_inr']['p90'])}"
          + (": too high, mainly in the demand charge." if noun == "mall" else "."), ""]
    if h.get("mv_warnings"):
        L += ["**Whole-meter warnings** (raised from data a pilot also has):", ""] + [f"- {w}" for w in h["mv_warnings"]] + [""]
    ob = st.get("option_b")
    if ob:
        q, dv = ob["total_inr"], ob["device"]
        L += ["## Device-meter verification (IPMVP Option B)", "",
              f"| | P10 | P50 | P90 |", "|---|---|---|---|",
              f"| Bill saving, year, on the device's own meter | {_inr(q['p10'])} | {_inr(q['p50'])} | {_inr(q['p90'])} |", "",
              f"- Method: {ob['method']}. {dv['name']} ({dv['kw']:g} kW) ran on {dv['reporting_days_with_run']} reporting days "
              f"({dv['reporting_device_kwh']:,.0f} kWh on its meter); usual start from {dv['baseline_days_with_run']} baseline-year "
              f"days: {', '.join(f'{k} h x {n}' for k, n in dv['usual_start_h'].items())}; meter accuracy +-{ob['meter_accuracy'] * 100:g} % "
              f"(A-BT-19); {ob['replicates']} replicates.",
              f"- Simulated truth {'inside' if ob['true_inside'] else 'OUTSIDE'} this range.",
              f"- Assumption: {ob['assumption']}.",
              f"- {ob['note']}", ""]
    bl = st["by_line_item"]
    L += ["## Saving by bill line", "", "| Line | Simulated true | Verified P10 / P50 / P90 | Placebo bias (P50, removed) |",
          "|---|---|---|---|"]
    for k in bl["verified_inr"]:
        t, q, pb = bl["simulated_true_inr"].get(k, 0.0), bl["verified_inr"][k], bl["placebo_bias_p50_inr"].get(k, 0.0)
        if max(abs(t), abs(q["p50"])) < 1:
            continue
        L.append(f"| {k} | {_inr(t)} | {_inr(q['p10'])} / {_inr(q['p50'])} / {_inr(q['p90'])} | {_inr(pb)} |")
    L += ["", "The energy and wheeling lines scale with kWh. The kWh effect here is a fraction of a per cent of the "
              f"{noun}'s consumption, below what a whole-meter model can resolve from one baseline year (the model's error "
              "from one year to the next is of the same size), so those lines carry most of the width of the range. The "
              "ToD and demand lines come from the load shape and are verified much more tightly."]
    L += ["", "## Month by month", "",
          f"| Month | Baseline bill | True saving | Verified P10 / P50 / P90 | MD avoided ({mdu}, true) | Avoided kWh | Rebound kWh | Shifted kWh | Flags |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in mon.itertuples():
        L.append(f"| {r.month} | {_inr(r.baseline_bill_inr)} | {_inr(r.true_saving_inr)} | {_inr(r.mv_saving_p10_inr)} / "
                 f"{_inr(r.mv_saving_p50_inr)} / {_inr(r.mv_saving_p90_inr)} | {r.md_avoided_true:.0f} | {r.avoided_kwh:,.0f} | "
                 f"{r.rebound_kwh:,.0f} | {r.shifted_kwh:,.0f} | {r.flags or '-'} |")
    L += ["", "Bad months are shown as they came out: a month whose managed bill is higher, or whose verified range "
              "includes zero, is flagged and kept in every total.", "",
          "## Energy", "",
          f"- Net grid import avoided over the year: **{e['net_import_avoided_kwh']:,.0f} kWh** "
          f"(verified P10 / P50 / P90: {e['verified_kwh']['p10']:,.0f} / {e['verified_kwh']['p50']:,.0f} / {e['verified_kwh']['p90']:,.0f} kWh).",
          f"- Avoided {e['avoided_kwh']:,.0f} kWh, rebound {e['rebound_kwh']:,.0f} kWh (daily, managed vs baseline twin).",
          f"- Shifted {e['shifted_kwh']:,.0f} kWh: energy moved in time. It is not a saving and carries no CO₂ claim.", "",
          "## CO₂", "",
          f"- Grid: {c['net_import_avoided_kwh']:,.0f} kWh × {c['grid_factor_tco2_mwh']['base']} tCO₂/MWh ({c['method']['base']}) = "
          f"**{c['grid_tco2']['base']:.1f} tCO₂** (BM {c['grid_tco2']['low']:.1f}, OM {c['grid_tco2']['high']:.1f}).",
          f"- Diesel: {c['diesel_litres_avoided']:.0f} L avoided × {c['diesel_factor_kg_l']} kg/L = {c['diesel_tco2']:.1f} tCO₂ (no outages simulated).",
          f"- {c['note']}", "",
          "## Placebo test (non-event days)", "",
          f"- {pl['note']}",
          f"- Annual placebo \"saving\": P10 {_inr(pl['annual_inr']['p10'])}, P50 {_inr(pl['annual_inr']['p50'])}, "
          f"P90 {_inr(pl['annual_inr']['p90'])}; rule: {pl['rule']}. **{'PASSED' if pl['passed'] else 'FAILED'}.**",
          f"- Monthly placebo ranges containing zero: {pl['months_with_zero_inside']} of {pl['months']}.",
          f"- Baseline model: {', '.join(st['baseline_model']['features'])}, fitted on {st['baseline_model']['fitted_on']}; "
          f"out-of-sample daily CV(RMSE) {st['baseline_model']['lomo_daily_cvrmse_pct']:.1f} %, "
          f"NMBE {st['baseline_model']['lomo_daily_nmbe_pct']:+.2f} %.", ""]
    cm = st["comfort"]
    if cm is not None:
        L += ["## Comfort", "",
              f"- Band {cm['band_c'][0]}-{cm['band_c'][1]} °C while open. Degree-hours above the band: baseline "
              f"{cm['baseline_degree_hours_above']:,.0f}, managed {cm['managed_degree_hours_above']:,.0f}; below: "
              f"{cm['baseline_degree_hours_below']:,.0f} / {cm['managed_degree_hours_below']:,.0f}.",
              f"- Mean open-hours temperature: baseline {cm['baseline_mean_open_c']:.2f} °C, managed {cm['managed_mean_open_c']:.2f} °C; "
              f"days with a hotter managed maximum: {cm['days_managed_hotter_max']}.", ""]
    jb = st.get("job")
    if jb is not None:
        hrs = ", ".join(f"{int(x):02d}:{int(round(x % 1 * 60)):02d}" for x in jb["start_hours"]) or "-"
        L += ["## The flexible job", "",
              f"- {jb['name']} ({jb['kw']:g} kW for {jb['duration_h']:g} h, usual start {int(jb['baseline_start_h']):02d}:00): "
              f"scheduled by the package on {jb['days_with_job']} of {st['period']['reporting_days']} days; planned on "
              f"{jb['days_planned']} of them.",
              f"- Planned start times: {hrs}; energy moved {jb['moved_kwh']:,.0f} kWh (shifted, not saved).",
              f"- Operating cost of moving it (the package's shift cost, {jb['shift_cost_inr_kwh']:g} Rs/kWh, ASSUMED by the package): "
              f"{_inr(jb['shift_cost_inr'])}; simulated true bill saving net of it: {_inr(jb['saving_net_of_shift_cost_inr'])}. "
              "The bill saving above is before this cost.",
              f"- Locked devices: {st['site'].get('locked_note') or '-'}.", ""]
    p = st["plans"]
    L += ["## Plans and forecast", "",
          f"- {p['feasible_days']} of {p['days']} days planned (FEASIBLE), {p['fallback_days']} on usual control "
          f"(no feasible plan)" + (f", {p['no_job_days']} with no job to plan" if p.get("no_job_days") else "") +
          f"; re-plans {p['replans_ok']} succeeded, {p['replans_failed']} kept the previous plan.",
          f"- Day-ahead load forecast: MAE {st['forecast']['mae_kw']:.{0 if st['forecast']['mae_kw'] >= 10 else 2}f} kW, "
          f"P10-P90 coverage {st['forecast']['p10_p90_coverage'] * 100:.1f} %.", "",
          "## Ledger", "",
          f"- {st['ledger']['flows']} transfer flows customer → DISCOM (suryasetu/econ/flows.py). "
          + "; ".join(f"{x['check']}: {'ok' if x['ok'] else 'FAILED'}" for x in st["ledger"]["checks"]) + ".", ""]
    dv = st["discom_procurement_view"]
    L += [f"## DISCOM procurement view (separate; not a saving to the {noun})", ""]
    if dv.get("available"):
        L += [f"- {dv['label']}: {dv['days_with_prices']} of {dv['days']} days ({dv['first']}..{dv['last']}), "
              f"value {_inr(dv['value_inr'])}.", f"- {dv['note']}", ""]
    else:
        L += [f"- {dv.get('note', 'not available')}", ""]
    if sens:
        L += ["## Sensitivity: a better-run baseline (cooling starts 1 h before opening)", "",
              f"- Run {sens['run_id']}: verified P10 / P50 / P90 {_inr(sens['p10'])} / {_inr(sens['p50'])} / {_inr(sens['p90'])}; "
              f"simulated true saving {_inr(sens['true'])}; placebo {'passed' if sens['placebo'] else 'FAILED'}.", ""]
    L += ["## Limits", ""] + [f"- {x}" for x in st["limits"]] + ["", "## Charts", ""] + [f"![{c}]({c})" for c in charts_]
    L += ["", "## Reproduce", "", f"```\n{st['command']}\n```", "",
          "The run id is a hash of the configuration, the tariff file, the weather, the package calibration and the code "
          "versions: the same inputs give the same id and the same numbers."]
    return "\n".join(L) + "\n"


def write(sim: dict, n_boot: int | None = None, command: str = "", out_dir: Path | None = None, sens: dict | None = None) -> dict:
    """Write the run folder. n_boot defaults to the run's configuration (it is part of the run id)."""
    n_boot = n_boot or sim["cfg"].n_boot
    folder = Path(out_dir or BR.OUT_DIR) / sim["run_id"]
    folder.mkdir(parents=True, exist_ok=True)
    a = MV.analyse(sim, n_boot=n_boot)
    rel = str(folder.relative_to(BR.ROOT)) if folder.is_relative_to(BR.ROOT) else str(folder)
    co2 = MV.co2(a["monthly"])
    led = MV.ledger(sim, a["monthly"], rel.replace("\\", "/"))
    dv = MV.discom_view(sim)
    st = statement(sim, a, co2, led, dv, rel.replace("\\", "/"), command)
    sim["daily"].to_parquet(folder / "daily.parquet", index=False)
    iv = sim["intervals"].copy()
    for c in iv.columns:
        if iv[c].dtype == float:
            iv[c] = iv[c].astype("float32")
    iv.to_parquet(folder / "intervals.parquet", index=False, compression="zstd")
    a["monthly"].to_csv(folder / "monthly.csv", index=False, float_format="%.2f")
    (folder / "savings_statement.json").write_text(json.dumps(_json(st), indent=1, ensure_ascii=False), encoding="utf-8")
    (folder / "ledger.json").write_text(json.dumps(_json(dict(flows=led["flows"], checks=led["checks"],
                                                              discom_procurement_view=dv.get("flows", []))), indent=1,
                                                   ensure_ascii=False), encoding="utf-8")
    (folder / "plans.json").write_text(json.dumps(_json(sim["plans"]), indent=0), encoding="utf-8")
    ch = charts(sim, a, folder)
    (folder / "mv_report.md").write_text(markdown(st, a["monthly"], ch, sens), encoding="utf-8")
    return dict(folder=folder, statement=st, analysis=a)
