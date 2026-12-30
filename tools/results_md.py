"""Write RESULTS.md from the latest results/*.json , so the numbers in the docs are never stale.

    python tools/results_md.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"


def load(n):
    p = RES / n
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def L(v):
    return f"₹{v / 1e5:.2f} L"


def ledger(c):
    if not c:
        return "_(ledger not built)_\n"
    out = ["| Status | Claim | Deck | Prototype |", "|---|---|---|---|"]
    for x in c["claims"]:
        out.append(f"| {x['status']} | {x['claim']} | {x['deck']} | {x['prototype'].replace('|', '/')} |")
        for s in x.get("superseded", []):
            out.append(f"| _previously {s['old_status']}_ | _(revised {s['date']})_ | | _Previously reported: "
                       f"{s['old_prototype'].replace('|', '/')}. Why revised: {s['reason'].replace('|', '/')}_ |")
    out.append("")
    out.append("Counts: " + ", ".join(f"{k} {v}" for k, v in sorted(c["counts"].items())))
    return "\n".join(out) + "\n"


def main():
    demo, ann, evh, pilot = load("p_demo.json"), load("p_annual.json"), load("p_ev.json"), load("p_pilot.json")
    md = ["# Results (generated)", "", "Written by `python tools/results_md.py` from `results/*.json`. Do not edit by hand.", "",
          "> **Scope of this file.** It is the October 2026 prototype claims ledger for the DT #4417 replay. \"Real homes\" "
          "here means modelled homes whose load is a recorded CEEW meter profile (84 meters, repeated to 251 homes). DT #4417 "
          "is a modelled transformer: the meters are not shown to share any physical transformer, and no transformer-side "
          "measurement exists. The current project status, the full-site network results and the submission claims are in "
          "`README.md`, `docs/RESULTS_AND_FINDINGS.md` and `docs/submission/PROJECT_STATUS_REGISTER.md`.", ""]
    md += ["## SuryaSetu · Challenge 03 · DT #4417", ""]
    if demo:
        M, m = demo["mv"], demo["meta"]
        md += [f"Demo night {m['date']}: {m['homes']} real homes, re-planned every {m['replan_minutes']} min. "
               f"Day peak {M['baseline']['peak_kw']:.0f} → {M['suryasetu']['peak_kw']:.0f} kW ({M['baseline']['peak_loading_pct']:.0f}% → "
               f"{M['suryasetu']['peak_loading_pct']:.0f}% of rating); evening (18–23 h) peak cut {M['peak_reduction_kw']:.0f} kW; "
               f"{M['evening_kwh_shifted']:.0f} kWh out of 6–11 PM; insulation ageing −{M['loss_of_life_reduction_pct']:.0f}%; "
               f"DISCOM purchase saving ₹{M['discom_purchase_saving_rs_day']:.0f}/day, net of ToD and credits ₹{M['discom_net_after_tod_and_credit_rs_day']:.0f}/day.", ""]
    if ann:
        A, E = ann["annual"], ann["economics"]
        ek = E["ev_only_kit"]
        md += [f"Year ({A['days']} real days of 2020, re-plan {ann['meta']['replan_minutes']} min): peak cut {A['peak_cut_kw_mean']:.1f} kW mean "
               f"({A['peak_cut_pct_mean']:.0f}%), {A['peak_cut_kw_top20']:.1f} kW on the heaviest fifth; {A['into_solar_kwh_day_mean']:.0f} kWh/day into solar hours; "
               f"purchase saving {L(A['saving_iex_rs_yr'])}/yr at real IEX 2024 prices, net of ToD and credits {L(A['discom_net_after_tod_rs_yr'])}. "
               f"EV-only kit ₹{ek['kit']['capex_rs'] / 1e5:.2f} L: payback "
               + (f"{ek['payback_months_bottom_up']:.0f}" if ek.get('payback_months_bottom_up') else "none") + " months (SuryaSetu's fee starts once the kit is repaid; "
               + (f"{ek['payback_months_after_fee']:.0f}" if ek.get('payback_months_after_fee') else "none") + " if it ran from day one).", ""]
    if evh and evh.get("variants"):
        md += ["| EV case | Mean peak cut on heaviest days | Worst loading without → with |", "|---|---|---|"]
        md += [f"| {int(v['share'] * 100)}% · {v['variant']} | {v['peak_cut_kw_mean']:.1f} kW | {v['base_max_pct']:.0f}% → {v['ss_max_pct']:.0f}% |" for v in evh["variants"]]
        md += [""]
    if pilot:
        t = pilot["total"]
        md += [f"Pilot cluster: {t['dts']} DTs, {t['homes']:,} real homes; above nameplate on their worst real day {t['overloaded_without']} → {t['overloaded_with']}.", ""]
    md += ["### Claims ledger (Challenge 03)", "", ledger(load("claims.json"))]
    (ROOT / "RESULTS.md").write_text("\n".join(md), encoding="utf-8")
    print("wrote RESULTS.md")


if __name__ == "__main__":
    main()
