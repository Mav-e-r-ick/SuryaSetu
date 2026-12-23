"""
PPT-BCE-01 independent audit: recomputes from the saved outputs and the raw IEX CSV (plain pandas; it does not call
the experiment's market, optimiser or economics code) and checks internal consistency. Exits non-zero on failure.

    python tools/rf_audit.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "renewable_flexibility_experiment"
REQ = ("data_provenance", "reference_period", "source_year", "price_market_type", "geographic_scope", "assumptions",
       "temporal_resolution", "energy_balance", "physical_constraints", "evidence_class", "uncertainty", "limitations")
FAIL = []


def ok(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        FAIL.append(name)


def load(p):
    return json.loads((OUT / p).read_text(encoding="utf-8"))


def main():
    man = load("manifest.json")
    for f, h in man["files"].items():
        ok(f"manifest hash {f}", hashlib.sha256((OUT / f).read_bytes()).hexdigest() == h)
    for f in man["files"]:
        if f.endswith(".json") and not f.startswith(("data_audit/", "market_profiles/", "renewable_profiles/")):
            d = load(f)
            ok(f"envelope {f}", all(k in d for k in REQ), str([k for k in REQ if k not in d]))
    # deck arithmetic from first principles
    kw = 150 * 0.3
    kwh = kw * 2.45
    gross = kwh * 300 * 5
    net = gross - 12000
    b = load("business_case_reconciliation.json")["deck"]
    ok("deck 45 kW", abs(b["flexible_kw"] - 45) < 1e-9)
    ok("deck 110.25 kWh", abs(b["shifted_kwh_day"] - 110.25) < 1e-9)
    ok("deck 1,65,375 gross", abs(b["gross_rs_year"] - 165375) < 1e-6 and abs(gross - 165375) < 1e-6)
    ok("deck 1,53,375 net", abs(b["net_rs_year"] - net) < 1e-6)
    ok("deck payback 9.39 months", abs(b["payback_months"] - 120000 / net * 12) < 1e-3)
    ok("deck national 4.5 GW", abs(b["national"]["flex_gw"] - 4.5) < 1e-9)
    ok("deck national 3.31 TWh", abs(b["national"]["shifted_twh"] - 3.3075) < 1e-6)
    ok("deck national 1,654 crore", abs(b["national"]["value_crore"] - 1653.75) < 1e-6)
    # cases: identities and orderings
    tr = load("transformer_results.json")
    C = tr["primary"]["cases"]
    for k in ("B", "C", "D", "G", "H"):
        e = C[k]["energy"]
        ok(f"{k} S=min(D,I)", abs(e["shifted_kwh"] - min(e["decrease_kwh"], e["increase_kwh"])) < 1e-3)
        ok(f"{k} N=I-D", abs(e["net_change_kwh"] - (e["increase_kwh"] - e["decrease_kwh"])) < 1e-3)
        p = C[k]["procurement"]
        ok(f"{k} delta = scenario - baseline", abs(p["delta_procurement"] - (p["scenario_cost"] - p["baseline_cost"]))
           < 1e-2)
        ok(f"{k} identity", abs(p["delta_procurement"] - (-p["gross_arbitrage_value"] + p["extra_energy_cost"])) < 1e-2)
        ok(f"{k} no saving claimed with N>0", not (C[k]["energy_saved"] and e["net_change_kwh"] > 0))
        rest = sum(v["restoration_required_kwh"] for v in C[k]["terminal"].values())
        ok(f"{k} terminal restored", rest <= 1e-3, f"{rest}")
    ok("C cheapest without peak cap (C <= D cost)",
       C["C"]["procurement"]["scenario_cost"] <= C["D"]["procurement"]["scenario_cost"] + 1e-3)
    ok("B lowest evening peak", C["B"]["evening_peak_kw"] <= min(C[k]["evening_peak_kw"] for k in "CDH") + 1e-3)
    ok("D respects peak cap", C["D"]["evening_peak_kw"] <= C["D"]["peak_cap_kw"] + 1e-4)
    ok("G cost <= D cost (battery adds an option)",
       C["G"]["procurement"]["scenario_cost"] + C["G"]["battery_wear_rs"] <= C["D"]["procurement"]["scenario_cost"] +
       1e-3)
    ok("H not better than C on cost", C["H"]["procurement"]["scenario_cost"] >= C["C"]["procurement"]["scenario_cost"]
       - 1e-3)
    ok("E physical <= deck", C["E"]["physical"]["max_evening_kwh_removable"] <= 110.25 + 1e-6)
    ok("loading <= rating", all(C[k]["max_loading_of_rating"] <= 1 + 1e-6 for k in "BCDGH"))
    for k in ("C", "D", "G"):
        L = tr["economics_views"][k]["ledgers"]
        ok(f"{k} ledger transfers cancel", abs(L["discom_day_benefit"] + L["customers_day_benefit"] +
                                              C[k]["procurement"]["delta_procurement"]) < 1e-3)
    # national derating
    nat = load("national_sensitivity/national_scaling.json")["national"]
    for c, v in nat["physical"].items():
        f = v["factors"]
        der = np.prod([f[k] for k in ("participation", "availability", "coincidence", "technical_success",
                                      "acceptance", "heterogeneity")])
        ok(f"national {c} derate product", abs(der - v["derate"]) < 1e-3)
        ok(f"national {c} < 100 % simultaneity", v["derate"] < 0.999)
        ok(f"national {c} deliverable <= theoretical", v["deliverable_coincident_gw"] <= v["theoretical_gw"] + 1e-9)
    em = load("national_sensitivity/national_scaling.json")["emissions"]
    ok("0.92 not used", em["legacy_0_92"] == "REJECTED" and "0.92" not in em["factor_used"])
    ok("marginal not computed", em["marginal"]["status"] == "NOT_COMPUTED")
    # payback gate
    s = load("national_sensitivity/sensitivity.json")["payback"]
    ok("annual NOT_COMPUTED", s["annual"]["status"] == "NOT_COMPUTED")
    ok("300-day flagged", "CONDITIONAL" in s["conditional_300_day"]["one_day"]["label"])
    pb = s["conditional_300_day"]["replay_mean"]
    ok("replay payback arithmetic", abs(pb["payback"]["months"] - 120000 / (pb["value"] - 12000) * 12) < 1e-2)
    # independent market recomputation from the raw CSV: June DAM 18-23 vs 10-16 means
    raw = pd.read_csv(ROOT / "data/external/iexinsider/IEX_Market_Data.csv", usecols=["TYPE", "Date", "Time_Block",
                                                                                  "MCP (Rs./kWh)"])
    dam = raw[raw.TYPE == "DAM"].copy()
    dam["d"] = pd.to_datetime(dam.Date)
    dam["h"] = dam.Time_Block.str.slice(0, 2).astype(int)
    jun = dam[dam.d.dt.month == 6]
    ev = jun[jun.h.between(18, 22)]["MCP (Rs./kWh)"].mean()
    so = jun[jun.h.between(10, 15)]["MCP (Rs./kWh)"].mean()
    ok("raw CSV: June DAM evening (18-23) above solar (10-16)", ev > so, f"{ev:.2f} vs {so:.2f} INR/kWh")
    pp = load("price_profiles.json")
    ok("price_profiles: DAM evening mean > solar mean (summer)",
       pp["periods"]["DAM"]["summer"]["evening"]["mean"] > pp["periods"]["DAM"]["summer"]["solar"]["mean"])
    ok("G-DAM labelled as reference", "NOT TOTAL_DISCOM_PROCUREMENT_COST" in pp["price_market_type"])
    acc = load("reconciliation/accounting_checks.json")
    ok("accounting all ok", acc["all_ok"] and all(c["ok"] for c in acc["checks"]), f"{acc['n_checks']} checks")
    # no raw curves / per-home arrays in public files
    for f in man["files"]:
        if f.endswith(".json"):
            txt = (OUT / f).read_text(encoding="utf-8")
            ok(f"no meter ids {f}", "meter_id" not in txt)
    print(f"\n{'AUDIT PASSED' if not FAIL else 'AUDIT FAILED'}: {len(FAIL)} failures")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
