"""
Independent Stage 11D economic audit. Recomputes key values from the inputs with its own code (no import of the
econ ledgers/tariffs) and compares them with the saved outputs. It reports differences and never modifies a result.

    python tools/econ_audit.py [results/stage11d]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DT = 0.25


def tod(normal, solar_disc, peak_prem, solar=(9, 17), peak=(18, 23)):
    r = np.full(96, normal)
    r[solar[0] * 4:solar[1] * 4] *= 1 - solar_disc
    r[peak[0] * 4:peak[1] * 4] *= 1 + peak_prem
    return r


def main(out=ROOT / "results" / "stage11d"):
    out = Path(out)
    inp = out / "inputs"
    sc = json.loads((ROOT / "cities" / "economic_scenarios.json").read_text(encoding="utf-8"))
    findings, checks = [], 0

    def cmp(name, got, want, tol):
        nonlocal checks
        checks += 1
        if abs(got - want) > tol:
            findings.append(dict(check=name, saved=got, recomputed=want, diff=got - want))

    ex = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in inp.glob("*.json") if p.stem != "export_manifest"}
    shape = np.ones(96)
    shape[72:92] = 1.25
    shape[36:68] = 0.75
    ptod = 4.25 * shape / shape.mean()
    ci = tod(8.0, 0.2, 0.2, peak=(18, 22))
    for s in sc["normal_operation"]:
        S, C = ex[s["scenario"]], ex[s["counterfactual"]]
        imp_s, imp_c = np.asarray(S["nodes"]["GRID-33"]["kw"]), np.asarray(C["nodes"]["GRID-33"]["kw"])
        N = (imp_s - imp_c).sum() * DT
        for basis, price in (("P-FLAT", np.full(96, 4.25)), ("P-TOD", ptod)):
            d = json.loads((out / "scenarios" / f"{s['id']}__{basis}.json").read_text(encoding="utf-8"))
            cmp(f"{s['id']} {basis} net energy change", d["physical"]["decomposition"]["net_change_kwh"], N, 1e-3)
            proc = ((imp_s - imp_c) * price).sum() * DT
            pf = next(f for f in d["flows"] if f["id"] == "procurement")
            cmp(f"{s['id']} {basis} procurement delta", pf["amount_rs"]["base"], proc, 1e-2)
            sb = lambda E: sum((np.clip(np.asarray(v["net_kw"]), 0, None) * ci).sum() * DT
                               for k, v in E["sites"].items() if k != "BESS-1")
            sf = next(f for f in d["flows"] if f["id"] == "site_bills")
            cmp(f"{s['id']} {basis} site bills delta", sf["amount_rs"]["base"], sb(S) - sb(C), 1e-2)
            hf = next(f for f in d["flows"] if f["id"] == "household_bills")
            rv = lambda E: (E["household_bills"]["ASSUMED_base"]["revenue_all_homes_rs"]["scenario"]
                            if "household_bills" in E else
                            ex["C1_p00"]["household_bills"]["ASSUMED_base"]["revenue_all_homes_rs"]["counterfactual_unmanaged"])
            cmp(f"{s['id']} {basis} household bills delta", hf["amount_rs"]["base"], rv(S) - rv(C), 1e-2)
            tr = sum(f["amount_rs"]["base"] * (1 if f["payer"] != "EXTERNAL" else 0) for f in d["flows"]
                     if f["kind"] == "TRANSFER")
            res = sum(f["amount_rs"]["base"] for f in d["flows"] if f["kind"] == "RESOURCE"
                      and f["temporal_basis"] == "SCENARIO_DAY")
            cmp(f"{s['id']} {basis} society day = resource flows",
                d["society_ledger"]["scenario_day_resource_cost"]["net_cost"]["base"], res, 1e-2)
            checks += 1
            if any(f["kind"] == "TRANSFER" and (f["payer"] == "EXTERNAL" or f["payee"] == "EXTERNAL")
                   for f in d["flows"]):
                findings.append(dict(check=f"{s['id']} transfer leaves the economy"))
            checks += 1
            if not all(c["ok"] for c in d["reconciliation"]):
                findings.append(dict(check=f"{s['id']} {basis} reconciliation",
                                     failed=[c["check"] for c in d["reconciliation"] if not c["ok"]]))
    # BESS losses vs committed Stage 11C
    c11 = json.loads((ROOT / "results" / "stage11c_final" / "C1_p60.json").read_text(encoding="utf-8"))
    p = np.asarray(c11["sectors"]["outcomes"]["assets"]["BESS-1"]["components"]["battery"]["p_kw"])
    d = json.loads((out / "scenarios" / "E3__P-FLAT.json").read_text(encoding="utf-8"))
    b = d["physical"]["components"]["bess_scenario"]
    cmp("BESS charge kWh vs Stage 11C C1_p60", b["charge_kwh"], np.clip(p, 0, None).sum() * DT, 0.05)
    cmp("BESS discharge kWh vs Stage 11C C1_p60", b["discharge_kwh"], np.clip(-p, 0, None).sum() * DT, 0.05)
    # reliability vs committed Stage 11B
    for s in sc["reliability"]:
        d = json.loads((out / "scenarios" / f"{s['id']}__reliability.json").read_text(encoding="utf-8"))
        a = json.loads((ROOT / "results" / "stage11" / "reliability" /
                        f"{s['scenario_case']}__{s['scenario_method']}.json").read_text(encoding="utf-8"))["metrics"]["ens_kwh"]
        c = json.loads((ROOT / "results" / "stage11" / "reliability" /
                        f"{s['counterfactual_case']}__{s['counterfactual_method']}.json").read_text(encoding="utf-8"))["metrics"]["ens_kwh"]
        cmp(f"{s['id']} ENS delta vs Stage 11B", d["physical"]["delta"]["ens_kwh"], a - c, 2e-3)
    rep = dict(checks=checks, findings=findings, clean=not findings,
               note="independent recomputation from inputs; results are never modified by this audit")
    (out / "audits").mkdir(parents=True, exist_ok=True)
    (out / "audits" / "econ_audit.json").write_text(json.dumps(rep, indent=1, sort_keys=True, default=float), encoding="utf-8")
    print(json.dumps(dict(checks=checks, findings=len(findings), clean=not findings)))
    return rep


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "stage11d")
