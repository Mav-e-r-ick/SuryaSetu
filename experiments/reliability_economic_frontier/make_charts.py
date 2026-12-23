"""
Charts for the reliability-economics experiment. Reads scenario_results.json and baseline_reproduction.json; re-solves
two diagnostic schedules (95 % / 90 % best effort) for chart 1 only. Writes charts/*.png and charts/chart_data.json.

Evidence encoding used on every chart:
  solid fill        MODELLED (production engine on the synthetic network)
  hatched fill      ASSUMED cost or parameter (programme registry, BESS cost route, reward rate, break-even)
  hollow / x marker NO FEASIBLE PLAN (diagnostic only, not an operating plan)
  dotted outline    HYPOTHETICAL (battery below FDR-01, reinforcement - not validated, no quotation)
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

import relecon as R  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE / "charts"
INK, MUTED, GRID = "#1f2933", "#6b7280", "#e5e7eb"
C = dict(unmanaged="#9ca3af", plan="#1d4ed8", flex="#0f766e", hybrid="#7c3aed", bess="#b45309", hyp="#be123c",
         reinf="#4b5563", A="#1d4ed8", B="#0f766e", cost="#b91c1c", rating="#111827")
FOOT = ("MODELLED: SuryaSetu production engine on the synthetic full-site network (one reference day, 20 Jun). "
        "MEASURED inputs: CEEW meters, NASA POWER, IEX prices. ASSUMED: participation, margins, portfolio, cost registry.")


def style(ax, title, xlabel=None, ylabel=None):
    ax.set_title(title, loc="left", fontsize=11, color=INK, fontweight="bold")
    if xlabel:
        ax.set_xlabel(xlabel, color=MUTED, fontsize=9)
    if ylabel:
        ax.set_ylabel(ylabel, color=MUTED, fontsize=9)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=8)


def save(fig, name, foot=FOOT):
    fig.text(0.01, 0.005, foot, fontsize=6.5, color=MUTED, ha="left", va="bottom", wrap=True)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(OUT / name, dpi=160)
    plt.close(fig)


def hhmm(ax):
    ax.set_xticks(range(0, 97, 12))
    ax.set_xticklabels([f"{h:02d}:00" for h in range(0, 25, 3)])


def main():
    OUT.mkdir(exist_ok=True)
    S = json.loads((HERE / "scenario_results.json").read_text())
    B = json.loads((HERE / "baseline_reproduction.json").read_text())
    data = {}
    L = 265.2

    # ------------------------------------------------------------------------------------------- 1 loading
    run = R.Runner(log=lambda *_: None)
    judge = R.judge_cfg()
    best = {}
    for m in (95.0, 90.0):
        rec = run.solve(R.with_(judge, margin_pct=m, bess=0, res_pct=100, name=f"relecon flex m{m:g} p100"),
                        economics_too=False)
        best[m] = np.abs(np.asarray(rec["raw"]["res"]["flows"]["FDR-01"], float)).tolist()
    un, op = B["fdr01_series_kw"]["unmanaged"], B["fdr01_series_kw"]["optimised"]
    data["chart1"] = dict(unmanaged=un, judge_optimised=op, best_effort_95=best[95.0], best_effort_90=best[90.0])
    fig, ax = plt.subplots(figsize=(10, 5.4))
    x = np.arange(96)
    ax.fill_between(x, L, np.maximum(un, L), color=C["cost"], alpha=0.15, lw=0, label="unmanaged overload 93.3 kWh")
    ax.plot(x, un, color=C["unmanaged"], lw=1.8, label="unmanaged (no SuryaSetu)")
    ax.plot(x, op, color=C["plan"], lw=2.2, label="judge plan 2bdbb2a7 (88 %, FEASIBLE)")
    ax.plot(x, best[95.0], color=C["hyp"], lw=1.3, ls="--",
            label="95 % margin, 100 % homes: NO FEASIBLE PLAN (diagnostic)")
    ax.axhline(L, color=C["rating"], lw=1.4)
    ax.text(58, L + 3, "rating 265.2 kW (MODELLED)", fontsize=8, color=C["rating"])
    for m, ls in ((95, (0, (4, 3))), (90, (0, (1, 3)))):
        ax.axhline(L * m / 100, color=MUTED, lw=1, ls=ls)
        ax.text(58, L * m / 100 - 9, f"{m} % target {L * m / 100:.2f} kW (ASSUMED)", fontsize=8, color=MUTED)
    hhmm(ax)
    ax.set_xlim(0, 96)
    ax.set_ylim(40, 330)
    style(ax, "FDR-01 loading: before, after, and when a 95 % margin is demanded", "time of day", "kW")
    ax.legend(fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2)
    save(fig, "1_fdr01_loading_before_after.png")

    # ------------------------------------------------------------------------------------------- 2 margins
    A = S["A_margins"]
    ms = ["100.0", "95.0", "90.0"]
    thr = [A[m]["threshold_participation_flex_pct"] for m in ms]
    res = [A[m]["min_exceedance_at_100pct_households_kwh"] for m in ms]
    tro = [A[m]["true_rating_overload_of_best_effort_kwh"] for m in ms]
    hb = [A[m]["hypothetical_downstream_bess"] for m in ms]
    data["chart2"] = dict(margins=ms, threshold=thr, residual=res, true_overload=tro,
                          hyp_bess=[h.get("ownership_route_a_rs_day_eq", {}).get("base") for h in hb])
    fig, axs = plt.subplots(1, 3, figsize=(12, 4.2))
    lab = ["100 %", "95 %", "90 %"]
    ax = axs[0]
    vals = [t if t is not None else 100 for t in thr]
    bars = ax.bar(lab, vals, color=[C["flex"] if t is not None else "white" for t in thr],
                  edgecolor=[C["flex"] if t is not None else C["hyp"] for t in thr], hatch=None)
    for b, t in zip(bars, thr):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 2 if t is not None else 40,
                f"{t} %" if t is not None else "not reachable:\n100 % of homes\nis not enough",
                ha="center", fontsize=7.5, color=INK if t is not None else C["hyp"])
    ax.set_ylim(0, 125)
    style(ax, "Household participation needed", "margin (ASSUMED)", "% of 234 homes (default order)")
    ax = axs[1]
    w = 0.38
    xi = np.arange(3)
    ax.bar(xi - w / 2, res, w, color=C["hyp"], label="shortfall below target, 100 % homes")
    ax.bar(xi + w / 2, tro, w, color="white", edgecolor=C["cost"], hatch="xx", label="overload above TRUE rating")
    for i in range(3):
        ax.text(xi[i] - w / 2, res[i] + 1.5, f"{res[i]:.1f}", ha="center", fontsize=8)
        ax.text(xi[i] + w / 2, tro[i] + 1.5, f"{tro[i]:.1f}", ha="center", fontsize=8)
    ax.set_xticks(xi)
    ax.set_xticklabels(lab)
    ax.legend(fontsize=7.5, frameon=False)
    style(ax, "What flexibility cannot do (kWh/day)", "margin (ASSUMED)", "kWh")
    ax = axs[2]
    hv = [h.get("ownership_route_a_rs_day_eq", {}).get("base", 0.0) if h.get("needed") else 0.0 for h in hb]
    hk = [h.get("nominal_kwh", 0.0) if h.get("needed") else 0.0 for h in hb]
    bars = ax.bar(lab, hv, color="white", edgecolor=C["hyp"], hatch="//", ls=":")
    for b, v, k, h in zip(bars, hv, hk, hb):
        ax.text(b.get_x() + b.get_width() / 2, v + 20, "not needed" if not h.get("needed") else f"₹{v:,.0f}/day-eq\n{k:.0f} kWh",
                ha="center", fontsize=8)
    ax.set_ylim(0, max(hv + [100]) * 1.35)
    style(ax, "HYPOTHETICAL battery below FDR-01", "margin (ASSUMED)", "₹/day-equivalent (route A base, ASSUMED)")
    save(fig, "2_margin_100_95_90_comparison.png")

    # ------------------------------------------------------------------------------------------- 3 participation vs rating
    pv = S["A_participation_vs_rating"]
    bo = S["D_best_targeted_order"]
    data["chart3"] = pv
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    for key, col, lbl in (("threshold_default", C["unmanaged"], "random enrolment (engine seed)"),
                          (f"threshold_{bo}", C["flex"], f"targeted enrolment ({bo.replace('_', ' ')})")):
        xs = [r["fdr01_rating_kw"] for r in pv]
        ys = [r[key] for r in pv]
        ax.plot([a for a, b in zip(xs, ys) if b is not None], [b for b in ys if b is not None], "o-", color=col, label=lbl, lw=2)
        for a, b in zip(xs, ys):
            if b is None:
                ax.scatter([a], [104 if key == "threshold_default" else 109], marker="x", color=col, s=50)
    ax.axhline(100, color=MUTED, lw=0.8, ls=":")
    ax.text(pv[0]["fdr01_rating_kw"], 106, "x = not reachable even at 100 % of homes", fontsize=8, color=MUTED)
    ax.axvline(L, color=C["rating"], lw=1)
    ax.text(L + 0.5, 5, "modelled rating\n265.2 kW", fontsize=8)
    ax.set_ylim(0, 118)
    ax.legend(fontsize=8, frameon=False, loc="upper right", bbox_to_anchor=(1, 0.9))
    style(ax, "Participation needed for zero FDR-01 overload vs FDR-01 rating", "FDR-01 rating (kW; scaled, ASSUMED)",
          "minimum household participation (%)")
    save(fig, "3_participation_vs_feeder_rating.png")

    # ------------------------------------------------------------------------------------------- 4 uncertainty
    Bq = S["B_robustness"]
    es0 = sorted(int(e) for e in Bq["mode1_fixed_judge_schedule"])
    es = sorted(es0 + [0])        # e = 0 is the planned case: every plan drawn is FEASIBLE there (0 kWh by the plan check)
    z = B["all_assets_true_rating"]["optimised"]["total_kwh"]

    def at(d, e, key=None):
        return z if e == 0 else (d[str(e)][key] if key else d[str(e)])
    data["chart4"] = Bq
    fig, ax = plt.subplots(figsize=(9.5, 4.6))
    m1 = Bq["mode1_fixed_judge_schedule"]
    ax.plot(es, [at(m1, e, "total_def_overload_kwh") for e in es], "s--", color=C["unmanaged"],
            label="(1) fixed judge schedule, whole FDR-01 flow × (1+e)")
    ax.plot(es, [at(m1, e, "base_def_overload_kwh") for e in es], "o-", color=C["plan"],
            label="(1) fixed judge schedule, household base load × (1+e)")
    m2 = Bq["mode2_margin_hedged_plans"]
    for mm in sorted(m2, key=float, reverse=True):
        v = m2[mm]
        if not v["approvable"] or float(mm) == 100.0:
            continue
        ax.plot(es, [at(v["overload_true_kwh_by_error"], e) for e in es], "-", lw=1.2, alpha=0.8,
                label=f"(2) plan hedged with {float(mm):g} % margin ({v['participation_pct']:g} % homes)")
    m3 = Bq["mode3_reoptimised"]
    ax.plot(es, [at(m3, e, "reoptimised_88pct_overload_kwh") for e in es], "^-", color=C["flex"],
            label="(3) re-optimised with demand known, 88 % homes")
    ax.plot(es, [at(m3, e, "reoptimised_100pct_overload_kwh") for e in es], "v-", color=C["hybrid"],
            label="(3) re-optimised with demand known, 100 % homes")
    ax.axvline(0, color=MUTED, lw=0.8)
    ax.legend(fontsize=7.5, frameon=False, loc="upper left")
    style(ax, "Residual FDR-01 overload under demand error (DETERMINISTIC STRESS TEST, not a forecast distribution)",
          "demand error e (%): + = demand above forecast", "kWh above the 265.2 kW rating")
    save(fig, "4_uncertainty_vs_residual_overload.png")

    # ------------------------------------------------------------------------------------------- 5 segment economics
    E = {k: v for k, v in S["E_segments"].items() if not k.startswith("_")}
    segs = sorted(E, key=lambda s: -E[s]["value_A_rs"])
    data["chart5"] = E
    fig, ax = plt.subplots(figsize=(10, 4.6))
    xi = np.arange(len(segs))
    val = [E[s]["value_A_rs"] for s in segs]
    rew = [E[s]["reward_share_rs"] + E[s]["transaction_share_rs"] for s in segs]
    prog = [E[s]["programme_or_ownership_rs_day_eq"] or 0.0 for s in segs]
    ax.bar(xi - 0.2, val, 0.4, color=C["A"], label="procurement value, basis A (MODELLED)")
    ax.bar(xi + 0.2, [-r for r in rew], 0.4, color="white", edgecolor=C["cost"], hatch="//",
           label="rewards + transaction share (ASSUMED rates)")
    ax.bar(xi + 0.2, [-p for p in prog], 0.4, bottom=[-r for r in rew], color="white", edgecolor=INK, hatch="xx",
           label="programme (households) / ownership (BESS-1), annualised (ASSUMED)")
    for i, s in enumerate(segs):
        net = E[s]["net_A_rs_day_eq"]
        ax.text(i, max(val[i], 0) + 80, f"net {net:+,.0f}" + ("" if E[s]["costs_complete"] else "\n(upper bound)"),
                ha="center", fontsize=7.5, color=INK)
        if E[s]["upstream_of_fdr01"]:
            ax.text(i, -max(rew[i] + prog[i], 0) - 450, "relieves\nFDR-01", ha="center", fontsize=7, color=C["flex"])
    ax.axhline(0, color=INK, lw=0.8)
    ax.set_ylim(top=max(val) * 1.4)
    ax.set_xticks(xi)
    ax.set_xticklabels([s.replace("_", " ") for s in segs], fontsize=8)
    ax.legend(fontsize=7.5, frameon=False, loc="lower left")
    style(ax, "Segment economics, judge run (₹/day; facility programme cost NOT COMPUTED → C&I nets are upper bounds)",
          None, "₹ per day / day-equivalent")
    save(fig, "5_segment_economics.png")

    # ------------------------------------------------------------------------------------------- 6 strategy cost
    rows = S["rows"]
    pick = {}
    for r in rows:
        if r["margin_pct"] == 100.0 and r["strategy"] in ("FLEX", "HYBRID", "BESS1_ONLY", "HOUSEHOLDS_ONLY", "C&I_ONLY"):
            pick[r["strategy"]] = r
    order = ["FLEX", "HYBRID", "HOUSEHOLDS_ONLY", "C&I_ONLY", "BESS1_ONLY"]
    data["chart6"] = pick
    fig, ax = plt.subplots(figsize=(10, 4.6))
    xi = np.arange(len(order))
    for j, (key, col, lbl) in enumerate((("net_value_A_rs_day_eq", C["A"], "net value, basis A (procurement)"),
                                         ("net_value_B_rs_day_eq", C["B"], "net value, basis B (ASSUMED portfolio)"))):
        v = [pick[s][key] for s in order]
        bars = ax.bar(xi + (j - 0.5) * 0.38, v, 0.38, color=col, label=lbl)
        for b, s in zip(bars, order):
            feas = pick[s]["plan_status"] == "FEASIBLE"
            if not feas:
                b.set_facecolor("white")
                b.set_edgecolor(col)
                b.set_hatch("..")
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + (60 if b.get_height() >= 0 else -260),
                    f"{b.get_height():,.0f}", ha="center", fontsize=7.5)
    ax.axhline(0, color=INK, lw=0.8)
    ax.set_xticks(xi)
    ax.set_xticklabels([s.replace("_", " ").replace("BESS1", "BESS-1") + "\n" +
                        ("FEASIBLE" if pick[s]["plan_status"] == "FEASIBLE"
                         else f"NO FEASIBLE PLAN\n({pick[s]['overload_true_kwh']:.1f} kWh over)") for s in order], fontsize=8)
    ax.legend(fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.45, 1.0))
    style(ax, "Flexibility vs BESS-1 vs hybrid at the 100 % rating (₹/day-eq; dotted = no feasible plan)", None,
          "net value ₹/day-equivalent (upper bound)")
    save(fig, "6_flexibility_vs_bess_vs_hybrid.png")

    # ------------------------------------------------------------------------------------------- 7 + 8 frontier
    F = S["F_points"]
    bo = S["D_best_targeted_order"]
    hyp = []
    for m in ("95.0", "90.0"):
        h = S["A_margins"][m]["hypothetical_downstream_bess"]
        r = next((x for x in S["rows"] if x["margin_pct"] == float(m) and x["strategy"].startswith("FLEX(100%)+HYP")), None)
        if h.get("needed") and r:
            c = h["ownership_route_a_rs_day_eq"]
            hyp.append(dict(margin=float(m), headroom=r["fdr01_min_headroom_kw"], net=r["net_value_A_rs_day_eq"],
                            lo=r["net_value_A_rs_day_eq"] + c["base"] - c["low"],
                            hi=r["net_value_A_rs_day_eq"] + c["base"] - c["high"], kwh=h["nominal_kwh"]))
    data["chart7_8"] = dict(points=F, hypothetical=hyp)
    hyb_rng = [p["net_value_A_rs_day_eq"] for p in F if p["strategy"].startswith("HYBRID") and p["plan_status"] == "FEASIBLE"]
    fig, axs = plt.subplots(1, 2, figsize=(12.5, 5))
    for ax, key, bl in ((axs[0], "net_value_A_rs_day_eq", "basis A (procurement)"),
                        (axs[1], "net_value_B_rs_day_eq", "basis B (ASSUMED portfolio)")):
        for oname, mk, col in (("default", "o", C["unmanaged"]), (bo, "D", C["flex"])):
            pts = sorted([p for p in F if p["strategy"] == f"FLEX order={oname}" and p["plan_status"] == "FEASIBLE"],
                         key=lambda p: p["fdr01_min_headroom_kw"])
            ax.plot([p["fdr01_min_headroom_kw"] for p in pts], [p[key] for p in pts], mk + "-", color=col, ms=6,
                    label=f"flexibility, {'random' if oname == 'default' else 'targeted (' + oname.replace('_', ' ') + ')'} order")
        inf = [p for p in F if p["strategy"].startswith("FLEX") and p["plan_status"] != "FEASIBLE"
               and p["strategy"].endswith("default")]
        ax.scatter([L * (1 - p["margin_pct"] / 100) for p in inf], [p[key] for p in inf], facecolors="none",
                   edgecolors=C["hyp"], marker="X", s=45, label="NO FEASIBLE PLAN (plotted at target headroom)")
        if key.startswith("net_value_A"):
            for h in hyp:
                ax.errorbar([h["headroom"]], [h["net"]], yerr=[[h["net"] - h["hi"]], [h["lo"] - h["net"]]], fmt="*",
                            ms=12, mfc="white", mec=C["hyp"], ecolor=C["hyp"], capsize=4, ls="none")
                ax.annotate(f"HYPOTHETICAL battery below FDR-01\n{h['margin']:g} % margin, {h['kwh']:.0f} kWh (cost low–high)",
                            (h["headroom"], h["net"]), fontsize=7, color=C["hyp"], xytext=(-10, 22),
                            textcoords="offset points", ha="center")
        else:
            ax.text(20, 400, "hypothetical battery:\nbasis B NOT COMPUTED", fontsize=7.5, color=C["hyp"], ha="center")
        ax.axhline(0, color=INK, lw=0.8)
        ax.legend(fontsize=7, frameon=False, loc="lower left")
        style(ax, f"Net value vs FDR-01 headroom: {bl}", "FDR-01 minimum headroom vs true 265.2 kW rating (kW)",
              "₹/day-equivalent (upper bound)")
    axs[0].text(0.62, 0.27, f"Hybrid (+BESS-1 ownership) is off this scale:\n{min(hyb_rng):,.0f} to {max(hyb_rng):,.0f} "
                "₹/day-eq (basis A)\nat the same headroom", transform=axs[0].transAxes, fontsize=7.5,
                color=C["hybrid"], ha="right")
    save(fig, "7_net_value_vs_headroom.png")

    # Pareto (basis A): non-dominated feasible plans, extended by the conditional hypothetical-battery points
    fig, ax = plt.subplots(figsize=(10.5, 5))
    cand = [(p["fdr01_min_headroom_kw"], p["net_value_A_rs_day_eq"], p["margin_pct"], p["residential_participation_pct"],
             p["strategy"]) for p in F if p["plan_status"] == "FEASIBLE"]
    front = [c for c in cand if not any((o[0] >= c[0] - 1e-6 and o[1] > c[1] + 1e-6) or
                                        (o[0] > c[0] + 1e-6 and o[1] >= c[1] - 1e-6) for o in cand)]
    front = sorted(set(front), key=lambda c: c[0])
    data["chart8_front"] = front
    for c in cand:
        if c not in front and c[1] > -2000:
            ax.scatter(c[0], c[1], c=GRID, edgecolors=MUTED, s=30, zorder=2)
    ax.plot([c[0] for c in front], [c[1] for c in front], "-o", color=C["A"], lw=2.2, zorder=3,
            label="Pareto frontier, FEASIBLE plans (existing resources)")
    tbl = "frontier points (margin · homes · headroom · net A)\n" + "\n".join(
        f"{c[2]:g} % · {c[3]:g} % · {abs(c[0]):.2f} kW · ₹{c[1]:,.0f}" for c in front)
    ax.text(0.57, 0.97, tbl, transform=ax.transAxes, fontsize=7.5, color=INK, va="top", family="monospace",
            bbox=dict(boxstyle="round,pad=0.4", fc="white", ec=GRID))
    if hyp:
        xs = [front[-1][0]] + [h["headroom"] for h in hyp]
        ys = [front[-1][1]] + [h["net"] for h in hyp]
        ax.plot(xs, ys, ":", color=C["hyp"], lw=1.6, label="extension with a HYPOTHETICAL battery below FDR-01 (conditional)")
        for h in hyp:
            ax.errorbar([h["headroom"]], [h["net"]], yerr=[[h["net"] - h["hi"]], [h["lo"] - h["net"]]], fmt="*", ms=13,
                        mfc="white", mec=C["hyp"], ecolor=C["hyp"], capsize=4)
            ax.annotate(f"{h['margin']:g} % margin: {h['kwh']:.0f} kWh battery,\n100 % homes; bar = cost low–high",
                        (h["headroom"], h["net"]), fontsize=7, color=C["hyp"], xytext=(-12, 12), textcoords="offset points",
                        ha="right")
    mf = S["F_max_feasible_margin"]
    ax.axvline(mf["headroom_kw"], color=MUTED, lw=0.8, ls="--")
    ax.text(mf["headroom_kw"] + 0.3, 1450, f"limit of existing resources:\n{mf['headroom_kw']:.2f} kW headroom "
            f"({mf['max_feasible_margin_pct']:g} % margin, 100 % homes)", fontsize=7.5, color=MUTED)
    ax.axhline(0, color=INK, lw=0.8)
    ax.set_ylim(-1250, 1650)
    ax.legend(fontsize=8, frameon=False, loc="lower left")
    style(ax, "Pareto frontier: FDR-01 headroom vs net value (basis A, ₹/day-eq, upper bound)",
          "FDR-01 minimum headroom vs true 265.2 kW rating (kW)", "net value ₹/day-equivalent")
    save(fig, "8_pareto_frontier.png", FOOT + " Reinforcement is not placed: no cost exists (break-even only). "
         "Hybrid (+BESS-1) plans are dominated (about ₹4,480/day-eq lower).")
    (OUT / "chart_data.json").write_text(json.dumps(R.jsonable(data), indent=1))
    print("charts written:", sorted(p.name for p in OUT.glob("*.png")))


if __name__ == "__main__":
    main()
