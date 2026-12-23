"""
Stage 11C independent audit: plain-Python checks on saved scenario JSON. It does NOT import suryasetu (the
transition table and rules are restated here from docs/STAGE11_CUSTOMER_SAFEGUARDS.md).

    python tools/audit_choice.py [results dir]     default results/stage11c_final -> <dir>/audit_report.json

Corrected revision: every household is evaluated (accepted, overridden, withdrawn, rejected, late / expired,
infeasible); decision timing, pending lifecycle, pre-authorisation limits (ex post) and executability are checked.
The original submission's results (results/stage11c) used an earlier schema; audit them with the tool at d2e9e73.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGES = ["Offer", "Feasibility", "Decision", "Eligibility", "Plan", "Execution", "Outcome"]
T = {"NOT_ENROLLED": {"ELIGIBLE", "INFEASIBLE"}, "ELIGIBLE": {"OFFERED", "PRE_AUTHORISED", "INFEASIBLE", "NOT_ENROLLED"},
     "OFFERED": {"ACCEPTED", "REJECTED", "EXPIRED", "INFEASIBLE"},
     "PRE_AUTHORISED": {"ACCEPTED", "OFFERED", "WITHDRAWN", "EXPIRED", "INFEASIBLE"},
     "ACCEPTED": {"WITHDRAWN", "OVERRIDDEN", "EXPIRED"}, "OVERRIDDEN": {"ACCEPTED", "EXPIRED", "WITHDRAWN"},
     "REJECTED": {"ELIGIBLE"}, "WITHDRAWN": {"ELIGIBLE"}, "EXPIRED": {"ELIGIBLE"}, "INFEASIBLE": {"ELIGIBLE"}}
PROTECTED = {("IND-1", "process pumps (intermediate tank)"), ("IND-1", "compressors (air receiver)"),
             ("IND-1", "motors (granulation line)"), ("COM-1", "refrigeration (cold rooms)")}
NO_FLEX_STATES = ("REJECTED", "PENDING_EXPIRED", "INFEASIBLE")


def t_abs(s):
    """'D-5 12:00' / 'D 07:00' / 'D+1 00:00' -> absolute 15-min block."""
    day, hm = s.split(" ")
    d = 0 if day == "D" else int(day[1:])
    h, m = hm.split(":")
    return d * 96 + int(h) * 4 + int(m) // 15


def audit_case(o, preauth):
    f = []
    cid = o["case"]
    led = o["ledger"]
    for oid, tr in led["trace"].items():
        if [s["stage"] for s in tr] != STAGES:
            f.append(f"{cid} {oid}: trace stages {[s['stage'] for s in tr]}")
            continue
        if "option" in tr[3] and tr[1].get("option") != tr[3]["option"]:
            f.append(f"{cid} {oid}: Feasibility assessed {tr[1].get('option')} but Eligibility {tr[3]['option']}")
        cls = tr[3].get("action_class")
        if cls is not None and (cls == "CONTINUE_NORMAL") != (tr[3].get("option") == "CONTINUE_NORMAL"):
            f.append(f"{cid} {oid}: action class {cls} inconsistent with option {tr[3].get('option')}")
        if cls is not None and cls != "CONTINUE_NORMAL" and cls.endswith("FLEXIBLE") and \
                (tr[3].get("in_day_ahead_plan") or tr[3].get("controllable") or tr[3].get("standing_setting")) and \
                cls not in ("ACCEPTED_FLEXIBLE", "PREAUTHORISED_FLEXIBLE", "UTILITY_FLEXIBLE", "OTHER_PERMITTED_FLEXIBLE"):
            f.append(f"{cid} {oid}: {cls} option in the plan")
    for c in led["consents"]:
        st, last = "NOT_ENROLLED", None
        for h in c["history"]:
            if h["frm"] != st or h["to"] not in T[h["frm"]]:
                f.append(f"{cid} {c['customer_id']}/{c['asset']}: invalid {h['frm']}->{h['to']}")
            if h.get("at") is not None and last is not None and h["at"] < last:
                f.append(f"{cid} {c['customer_id']}/{c['asset']}: time goes backwards")
            last = h.get("at", last)
            st = h["to"]
        if st != c["state"]:
            f.append(f"{cid} {c['customer_id']}/{c['asset']}: final state mismatch")
    for d in led["decisions"]:
        if d.get("effective_from") and t_abs(d["effective_from"]) < t_abs(d["sim_time"]):
            f.append(f"{cid} {d['decision_id']}: effective {d['effective_from']} before the decision {d['sim_time']}")
        if d["decision"] == "ACCEPTED" and t_abs(d["sim_time"]) > t_abs("D 00:00") and \
                d["decision_status"] not in ("PENDING", "EXPIRED"):
            f.append(f"{cid} {d['decision_id']}: accepted after the planning point but {d['decision_status']}")
        if d["decision_status"] == "PENDING":
            f.append(f"{cid} {d['decision_id']}: PENDING left open at the end of the simulated horizon")
    late = {d["offer_id"] for d in led["decisions"] if d["decision_status"] in ("PENDING", "EXPIRED")}
    for oid in late:
        el = [s for s in led["trace"][oid] if s["stage"] == "Eligibility"][0]
        if el.get("in_day_ahead_plan") or el.get("controllable") or el.get("standing_setting"):
            f.append(f"{cid} {oid}: late / expired decision in the plan")
    ctrl = set(o["sectors"]["controllable"])
    for r in o["sectors"]["decisions"]:
        k = f"{r['asset']}:{r['store']}"
        rule = r["executable"] and r["option"] != "CONTINUE_NORMAL"
        if rule != (k in ctrl) or rule != r["controllable"]:
            f.append(f"{cid} {k}: controllable flag inconsistent with executability")
        if r["controllable"] and r["feasibility"] not in ("FEASIBLE", "FEASIBLE_WITH_CONDITIONS"):
            f.append(f"{cid} {k}: controllable while {r['feasibility']}")
        if r["controllable"] and r["asset"] != "BESS-1" and r["consent_at_planning_point"] not in ("ACCEPTED",
                                                                                                    "PRE_AUTHORISED"):
            f.append(f"{cid} {k}: controllable with consent {r['consent_at_planning_point']}")
        if (r["asset"], r["store"]) in PROTECTED and k in ctrl:
            f.append(f"{cid} {k}: protected store controllable")
        if not r["controllable"]:
            ex = [s for s in led["trace"][r["offer_id"]] if s["stage"] == "Execution"][0]
            if not ex["own_control"] or abs(ex["energy_moved_vs_unmanaged_kwh"]) > 1e-9:
                f.append(f"{cid} {k}: not controllable but deviates from today's control")
        if r["basis"] == "PRE_AUTHORISATION" and r["controllable"]:
            pa = preauth.get(r["asset"])
            if pa is None:
                f.append(f"{cid} {k}: pre-authorised without a configured pre-authorisation")
            else:
                amax = pa["max_action"].get("shifted_energy_kwh")
                imax = pa["max_impact"].get("departure_shortfall_kwh")
                if amax is None or imax is None:
                    f.append(f"{cid} {k}: pre-authorisation bound missing")
                else:
                    if r["energy_moved_kwh"] > amax + 1e-6:
                        f.append(f"{cid} {k}: realised shift {r['energy_moved_kwh']} kWh > max action {amax}")
                    if r["short_kwh"] > imax + 1e-6:
                        f.append(f"{cid} {k}: realised shortfall {r['short_kwh']} kWh > max impact {imax}")
    # every household device (no household is skipped)
    res = o["residential"]
    n_ac = n_checked = 0
    for oid, tr in led["trace"].items():
        out, dec = tr[-1], tr[2]
        if "max_band_k" not in out:
            continue
        n_ac += 1
        state = dec.get("final_state")
        if out["max_band_k"] > 1.0 + 1e-9:
            f.append(f"{cid} {oid}: AC deviation above 1 K")
        if out.get("band_limit_k") is not None:
            n_checked += 1
            if out["max_band_k"] > out["band_limit_k"] + 1e-9:
                f.append(f"{cid} {oid}: AC deviation {out['max_band_k']} K above its limit {out['band_limit_k']} K")
        if state in NO_FLEX_STATES and out["k_hours"] > 1e-9:
            f.append(f"{cid} {oid}: {state} household has {out['k_hours']} K.h (no flexibility was permitted)")
        if state == "WITHDRAWN":
            if out.get("state_balance_error_kwh", 0.0) > 1e-9:
                f.append(f"{cid} {oid}: withdrawn AC state changed by more than its energy (stored state erased)")
            if out.get("start_stored_cooling_kwh", 0.0) > 1e-12 and out.get("withdrawn_mode") != "decay":
                f.append(f"{cid} {oid}: withdrawn AC with stored cooling not in decay mode")
            if out.get("debt_increase_blocks", 0) > 0:
                f.append(f"{cid} {oid}: withdrawn AC comfort debt increased on the measured day")
            if out.get("start_debt_k", 0) > 1e-9 and out.get("recovery_kwh") in (None, 0.0):
                f.append(f"{cid} {oid}: withdrawn AC carried debt but no recovery energy is recorded")
    if n_ac != sum(1 for k in led["trace"] if k.endswith(":ac")):
        f.append(f"{cid}: AC households missing from the comfort audit")
    ev = sum(1 for tr in led["trace"].values() if "ready" in tr[-1])
    evr = sum(1 for tr in led["trace"].values() if tr[-1].get("ready"))
    if (ev, evr) != (res["ev_total"], res["ev_ready"]):
        f.append(f"{cid}: EV counts {evr}/{ev} vs reported {res['ev_ready']}/{res['ev_total']}")
    if sum(res["device_states"].values()) != len(led["trace"]) - len(o["sectors"]["decisions"]):
        f.append(f"{cid}: device state count mismatch")
    if not o["canonical_assets_unchanged"]:
        f.append(f"{cid}: canonical assets mutated")
    if not res["non_participant_devices_identical_to_unmanaged"]:
        f.append(f"{cid}: a non-participant device differs from the unmanaged run")
    if o["participation_share"] == 0.0 and not all(res["bit_identical_to_unmanaged"].values()):
        f.append(f"{cid}: 0 % participation not bit-identical to unmanaged")
    if o["participation_share"] == 0.0 and res["enrolled_on_measured_day"] != 0:
        f.append(f"{cid}: devices enrolled at 0 %")
    summary = dict(ac_devices_audited=n_ac, ac_with_band_limit=n_checked,
                   withdrawn=res["withdrawn"], comfort=res["comfort"], bill=res["bill"])
    return f, summary


def main(res_dir=None):
    RES = Path(res_dir) if res_dir else ROOT / "results" / "stage11c_final"
    sc = json.loads((ROOT / "cities" / "choice_scenarios.json").read_text(encoding="utf-8"))
    preauth = {x["customer_id"]: x for x in sc["pre_authorisations"]}
    files = sorted(p for p in RES.glob("C*.json"))
    findings, checked, cases, summaries = [], [], {}, {}
    for p in files:
        o = json.loads(p.read_text(encoding="utf-8"))
        cases[o["case"]] = o
        fs, summ = audit_case(o, preauth)
        findings += fs
        summaries[o["case"]] = summ
        checked.append(o["case"])
    if "C2" in cases:
        if any(x.startswith("HOS-1:") for x in cases["C2"]["sectors"]["controllable"]):
            findings.append("C2: hospital store controllable despite refusal")
    if "C3" in cases:
        r = [x for x in cases["C3"]["sectors"]["decisions"] if x["asset"] == "IND-1" and x["store"].startswith("auxiliary")][0]
        if not (r["technical_status"] == "INFEASIBLE" and not r["controllable"]):
            findings.append("C3: factory auxiliary not technically INFEASIBLE under the process constraint")
        if r["feasibility_result"]["customer_decision"] != "ACCEPTED":
            findings.append("C3: the factory's acceptance is not recorded separately from the binding constraint")
    if "C4" in cases:
        r = [x for x in cases["C4"]["sectors"]["decisions"] if x["asset"] == "WTR-1"][0]
        if not (r["binding"] or r["feasibility"] == "INFEASIBLE"):
            findings.append("C4: water service requirement not recorded as binding")
    rep = json.loads((RES / "reproducibility.json").read_text(encoding="utf-8")) if (RES / "reproducibility.json").exists() else {}
    if rep and not rep.get("all_identical", False):
        findings.append("reproducibility: re-run not identical")
    nested = []
    for a, b in (("C1_p30", "C1_p60"), ("C1_p60", "C1_p90")):
        if a in cases and b in cases:
            sets = []
            for c in (a, b):
                sets.append({d["customer_id"] for d in cases[c]["ledger"]["decisions"]
                             if d["decision"] == "ACCEPTED" and d["customer_id"].startswith("RES-")})
            nested.append(sets[0] <= sets[1])
            if not sets[0] <= sets[1]:
                findings.append(f"participants of {a} not a subset of {b}")
    out = dict(results_dir=str(RES.relative_to(ROOT)), cases_checked=checked, findings=findings, clean=not findings,
               nested_participation=nested, reproducibility=rep.get("identical"), summaries=summaries)
    (RES / "audit_report.json").write_text(json.dumps(out, indent=1, sort_keys=True), encoding="utf-8")
    print(json.dumps(dict(cases=checked, findings=len(findings), clean=not findings)))
    for x in findings[:20]:
        print(" -", x)
    return 0 if not findings else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
