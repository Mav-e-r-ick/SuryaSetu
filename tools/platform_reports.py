"""Regenerate the platform's stored showcase results and documentation figures.

    python tools/platform_reports.py            # scenarios + investments for the showcase sites, then figures

Writes results/platform/showcase_scenarios.json, results/platform/showcase_investments.json and the PNG figures in
docs/platform/figures/. Inputs: results/platform/demo_summary.json (run python -m suryasetu.platform.demo first) and a
platform database (rebuilt in a temporary file, so the running demo database is not touched). Every number in the
figures is read from those JSON files; nothing is typed in.
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")
OUT = ROOT / "results" / "platform"
FIG = ROOT / "docs" / "platform" / "figures"
INK, MUTED, GRID = "#1f2a37", "#6b7785", "#e6e9ee"
COL = {"A": "#9aa8b8", "B": "#c2410c", "C": "#d99a06", "D": "#7c3aed", "E_ideal": "#0f7a8a", "E_actual": "#1d4e89",
       "E_intraday_update": "#15803d"}
SITES = {"sit_meena": dict(budget_rs=150_000), "sit_orchid_arcade": dict(budget_rs=3_000_000),
         "sit_ganga_unit1": dict(budget_rs=15_000_000)}


def _style(ax, title, ylabel=None):
    ax.set_title(title, loc="left", fontsize=11, color=INK, fontweight="bold")
    if ylabel:
        ax.set_ylabel(ylabel, color=MUTED, fontsize=9)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=8)


def compute():
    from suryasetu.platform import app as A
    from suryasetu.platform import service as SV
    tmp = Path(tempfile.mkdtemp()) / "reports.db"
    db = A.ensure_db(tmp)
    sc, inv = {}, {}
    for sid, kw in SITES.items():
        t = time.time()
        sc[sid] = SV.scenarios(db, sid)
        print(f"{sid}: {len(sc[sid])} scenarios in {time.time() - t:.0f} s")
        t = time.time()
        inv[sid] = SV.investments(db, sid, **kw)
        print(f"{sid}: investments in {time.time() - t:.0f} s, best {inv[sid]['best']}")
    stamp = time.strftime("%Y-%m-%d %H:%M")
    (OUT / "showcase_scenarios.json").write_text(json.dumps(dict(generated=stamp, label="MODELLED", sites=sc)), encoding="utf-8")
    (OUT / "showcase_investments.json").write_text(json.dumps(dict(generated=stamp, label="MODELLED + ASSUMED costs",
                                                                   sites=inv), default=float), encoding="utf-8")


def figures():
    FIG.mkdir(parents=True, exist_ok=True)
    s = json.loads((OUT / "demo_summary.json").read_text(encoding="utf-8"))
    hh = np.arange(96) / 4
    thr = s["transformer"]["threshold_kw"]

    # 1 transformer loading by strategy
    fig, ax = plt.subplots(figsize=(10, 4.2), dpi=150)
    for k, v in s["strategies"].items():
        if k in ("A", "B", "D", "E_ideal", "E_actual"):
            ax.plot(hh, v["net_kw"], color=COL[k], lw=2.2 if k.startswith("E") else 1.2,
                    ls="--" if k == "A" else "-", label=f"{k}: {v['name']}")
    ax.axhline(thr, color="#b45309", lw=1, ls=":")
    ax.text(12.3, thr + 1.2, f"operating threshold {thr:.1f} kW (80 % of 160 kVA × 0.8 pf)", color="#b45309", fontsize=8)
    ax.set_xlim(0, 24)
    ax.set_xticks(range(0, 25, 3))
    _style(ax, "DT-01 loading on 19 Jun 2020: five strategies, same day and physics (MODELLED)", "kW")
    ax.set_xlabel("hour", color=MUTED, fontsize=9)
    ax.legend(fontsize=7, frameon=False, loc="lower left")
    fig.tight_layout()
    fig.savefig(FIG / "dt01_strategies.png")
    plt.close(fig)

    # 2 strategy KPIs
    keys = list(s["strategies"])
    st = s["strategies"]
    fig, axs = plt.subplots(1, 4, figsize=(14, 3.4), dpi=150)
    panels = (("peak_kw", "Peak load", "kW"), ("intervals_above_threshold", "15-min intervals above threshold", "count"),
              ("ev", "EV energy not delivered", "kWh"), ("ac", "AC comfort band used (within limits)", "K·h above own setting"))
    for ax, (f, t, u) in zip(axs, panels):
        vals = [st[k]["unmet_service"]["ev_kwh"] if f == "ev" else st[k]["unmet_service"]["ac_kelvin_blocks"] / 4
                if f == "ac" else st[k][f] for k in keys]
        ax.bar(range(len(keys)), vals, color=[COL[k] for k in keys])
        ax.set_xticks(range(len(keys)))
        ax.set_xticklabels([k.replace("_", "\n") for k in keys], fontsize=7)
        for i, v in enumerate(vals):
            ax.text(i, v, f"{v:.1f}" if isinstance(v, float) else str(v), ha="center", va="bottom", fontsize=7,
                    color=INK)
        _style(ax, t, u)
    axs[0].set_ylim(95, max(st[k]["peak_kw"] for k in keys) + 3)
    fig.tight_layout()
    fig.savefig(FIG / "dt01_strategy_kpis.png")
    plt.close(fig)

    # 3 flexibility funnel
    fx = s["flexibility"]["evening_kwh"]
    lab = ["Theoretical", "Controllable", "Approved plan", "Delivered (simulated)"]
    vals = [fx["theoretical"], fx["controllable"], fx["approved_plan"], fx["delivered"]]
    fig, ax = plt.subplots(figsize=(7, 3.2), dpi=150)
    ax.barh(lab[::-1], vals[::-1], color=["#1d4e89", "#0f7a8a", "#9aa8b8", "#cbd5e1"])
    for i, v in enumerate(vals[::-1]):
        ax.text(v + 1, i, f"{v:.1f} kWh", va="center", fontsize=8, color=INK)
    _style(ax, "Evening flexibility (18:00–23:00), DT-01: what each tier really holds", None)
    ax.grid(axis="x", color=GRID)
    ax.set_xlim(0, max(vals) * 1.2)
    fig.tight_layout()
    fig.savefig(FIG / "dt01_flexibility_funnel.png")
    plt.close(fig)

    # 4 participation
    p = s["participation"]
    fig, ax = plt.subplots(figsize=(6.5, 3.2), dpi=150)
    xs = [int(k) for k in p]
    ax.plot(xs, [p[k]["peak_kw"] for k in p], "o-", color="#1d4e89", label="peak kW")
    ax.axhline(st["A"]["peak_kw"], color="#9aa8b8", ls="--", lw=1)
    ax.text(26, st["A"]["peak_kw"] + 0.2, "no optimisation", fontsize=7, color=MUTED)
    ax2 = ax.twinx()
    ax2.bar(xs, [p[k]["evening_reduction_kwh"] for k in p], width=8, alpha=0.25, color="#0f7a8a")
    ax2.set_ylabel("evening reduction kWh (bars)", color=MUTED, fontsize=8)
    ax.set_xticks(xs)
    ax.set_xticklabels([f"{x} %" for x in xs])
    _style(ax, "Participation sensitivity (share of controllable devices)", "peak kW (line)")
    ax2.spines["top"].set_visible(False)
    fig.tight_layout()
    fig.savefig(FIG / "dt01_participation.png")
    plt.close(fig)

    # 5 DISCOM cases
    cs = s["discom"]["cases"]
    fig, ax = plt.subplots(figsize=(8, 3.4), dpi=150)
    lines = [("Energy value", "energy_value_rs_y", 1), ("Incentives", "incentives_rs_y", -1),
             ("Retail revenue change", "retail_revenue_change_rs_y", 1), ("Operating cost", "annual_operating_cost_rs", -1)]
    w = 0.2
    for j, case in enumerate(("low", "base", "high")):
        vals = [cs[case][f] * sg for _, f, sg in lines]
        ax.bar(np.arange(len(lines)) + (j - 1) * w, vals, w, label=f"{case} (NPV ₹{cs[case]['npv_rs']:,.0f})",
               color=["#cbd5e1", "#1d4e89", "#0f7a8a"][j])
    ax.axhline(0, color=INK, lw=0.8)
    ax.set_xticks(range(len(lines)))
    ax.set_xticklabels([n for n, _, _ in lines], fontsize=8)
    _style(ax, "DISCOM programme, DT-01: annual value lines kept separate (ASSUMED costs)", "₹ / year")
    ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    fig.savefig(FIG / "discom_cases.png")
    plt.close(fig)

    # 6 investments and 7 scenarios (if computed)
    ip = OUT / "showcase_investments.json"
    if ip.exists():
        inv = json.loads(ip.read_text(encoding="utf-8"))["sites"]["sit_meena"]
        o = [x for x in inv["options"] if x.get("appraisal")]
        fig, ax = plt.subplots(figsize=(8, 3.2), dpi=150)
        v = [x["appraisal"]["npv_rs"] for x in o]
        ax.barh([x["option"][2:] for x in o][::-1], v[::-1], color=["#15803d" if a > 0 else "#b91c1c" for a in v[::-1]])
        ax.axvline(0, color=INK, lw=0.8)
        for i, a in enumerate(v[::-1]):
            ax.text(a, i, f" ₹{a:,.0f} ", va="center", ha="left" if a > 0 else "right", fontsize=8, color=INK)
        _style(ax, "Meena's home: NPV of hardware options at 10 % (MODELLED, ASSUMED costs)", None)
        ax.grid(axis="x", color=GRID)
        fig.tight_layout()
        fig.savefig(FIG / "meena_investments_npv.png")
        plt.close(fig)
    sp = OUT / "showcase_scenarios.json"
    if sp.exists():
        sc = json.loads(sp.read_text(encoding="utf-8"))["sites"]["sit_meena"]
        rows = [x for x in sc if x.get("financial_impact") and x["status"] == "ok"
                and x["financial_impact"].get("saving_vs_today_rs") is not None]
        fig, ax = plt.subplots(figsize=(10, 6.5), dpi=150)
        cmap = {"solar": "#d99a06", "demand": "#1d4e89", "grid": "#7c3aed", "behaviour": "#0f7a8a", "economic": "#15803d"}
        ax.barh([f"{x['id']} {x['name']}" for x in rows][::-1],
                [x["financial_impact"]["saving_vs_today_rs"] for x in rows][::-1],
                color=[cmap[x["group"]] for x in rows][::-1])
        ax.axvline(0, color=INK, lw=0.8)
        ax.tick_params(axis="y", labelsize=7)
        _style(ax, "Meena's home: SuryaSetu saving vs today's schedule, by scenario (₹/day, MODELLED)", None)
        ax.grid(axis="x", color=GRID)
        fig.tight_layout()
        fig.savefig(FIG / "meena_scenarios.png")
        plt.close(fig)
    print("figures:", sorted(p.name for p in FIG.glob("*.png")))


def scenario_matrix():
    """docs/platform/SCENARIO_MATRIX.md from results/platform/showcase_scenarios.json (no hand-typed numbers)."""
    from suryasetu.platform import scenarios as SN
    j = json.loads((OUT / "showcase_scenarios.json").read_text(encoding="utf-8"))
    sc = j["sites"]
    cat = {c["id"]: c for c in SN.catalogue()}

    def money(v, unit=""):
        return ("−" if v < 0 else "") + f"₹{abs(v):,.2f}" if not unit else ("−" if v < 0 else "") + f"₹{abs(v):,.0f}{unit}"

    def sav(r):
        fi = r.get("financial_impact") or {}
        if r["status"] in ("NOT_COMPUTED", "infeasible"):
            return r["status"]
        if "saving_vs_today_rs" in fi:
            return money(fi["saving_vs_today_rs"])
        if "annual_saving_rs" in fi:
            return money(fi["annual_saving_rs"], "/y")
        return "see conclusion"
    m, o, g = ({r["id"]: r for r in sc[k]} for k in ("sit_meena", "sit_orchid_arcade", "sit_ganga_unit1"))
    L = ["# Scenario matrix", "",
         f"Generated {j['generated']} by `python tools/platform_reports.py`. Raw results are in "
         "`results/platform/showcase_scenarios.json`.",
         "All values are **MODELLED**. Day-equivalent bills are for 19 Jun 2020 under the ASSUMED tariffs.",
         "", "## How each scenario is built", "",
         "- **Inputs.** The perturbation, applied to the site's demo day.",
         "- **Baseline.** Today's habitual schedule (strategy A) on the same perturbed day.",
         "- **Output.** The SuryaSetu schedule (strategy E).",
         "- **Surprises** (SOL-D unexpected solar drop, DEM-S demand spike, BEH-M missing meter data) are evaluated "
         "with the plan made **before** the surprise.",
         "- **Failures** (rejection, override, device failure, communication loss, withdrawn consent) keep the affected "
         "devices on today's behaviour.",
         "- **GRD-O** (planned outage): nothing draws from the grid in either schedule, and grid-tied PV stops (no "
         "islanding).",
         "- **GRD-V** (voltage) is NOT_COMPUTED because there is no network impedance data; nothing is guessed.",
         "- **ECO-B / ECO-S** appraise a battery or extra solar for that site on four quarterly days with the device "
         "plan held fixed, on the demo day's base load: a quick estimate that can differ from the 12-day appraisal on the "
         "Investments page.",
         "- **ECO-PL / PH / I** read the DT-01 engine runs, so they are the same for every site.",
         "",
         "Every scenario returns inputs, assumptions, baseline, outputs, financial impact, constraints (new peak, "
         "comfort slack, infeasibility reasons), confidence and a conclusion.",
         "", "## Results: SuryaSetu saving vs today's schedule (₹/day unless marked /y)", "",
         "| ID | Group | Scenario | Inputs | Meena's home | Orchid Arcade | Ganga Foods | Confidence (Meena) |",
         "|---|---|---|---|---|---|---|---|"]
    for sid, c in cat.items():
        L.append(f"| {sid} | {c['group']} | {c['name']} | {c['inputs']} | {sav(m[sid])} | {sav(o[sid])} | "
                 f"{sav(g[sid])} | {m[sid].get('confidence', '')} |")
    for title, rows in (("Meena's home", m), ("Ganga Foods", g)):
        L += ["", f"## Conclusions for {title} (verbatim from the engine)", ""]
        L += [f"- **{sid}**: {rows[sid]['conclusion']}" for sid in cat]
    sv = lambda r, k: r[k]["financial_impact"]["saving_vs_today_rs"]
    L += ["", "## Reading the matrix (numbers from the table above)", "",
          f"- Meena's saving is robust to demand (₹{sv(m, 'DEM-H'):.0f}–{sv(m, 'DEM-L'):.0f}/day). It falls with solar "
          f"to ₹{sv(m, 'SOL-0'):.0f}/day with no solar, where only ToD timing is left, and rises to "
          f"₹{sv(m, 'ECO-H'):.0f}/day under higher peak prices.",
          f"- Behaviour matters more than weather. Rejection, withdrawn consent or a communication failure give "
          f"₹{sv(m, 'BEH-R'):.0f}, because devices keep today's behaviour. One override cuts Meena's saving to "
          f"₹{sv(m, 'BEH-O'):.0f}.",
          "- In the planned outage (GRD-O), SuryaSetu delivers device energy that today's schedule loses. A higher "
          "bill there is a different service, not a loss; the conclusion says so.",
          "- BEH-P (every flexible window narrowed to the evening) is infeasible at Meena's home and at Ganga Foods, "
          "and the engine names the device that cannot fit.",
          "- At Ganga Foods the saving does not depend on the export credit (ECO-XH/XL): gross metering sells all PV "
          "whatever the schedule, so only the absolute bill moves."]
    (ROOT / "docs" / "platform" / "SCENARIO_MATRIX.md").write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if "--figures-only" not in sys.argv:
        compute()
    figures()
    scenario_matrix()
