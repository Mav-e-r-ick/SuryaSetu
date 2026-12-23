"""
Stage 11B closure audit: re-run every saved scenario/method, compare with the saved outputs, and reconcile
denominator, depot EV sessions, hospital energy balance, residential comfort and interruption accounting.
    python tools/stage11b_closure_audit.py      ->  results/stage11/closure/*.json
Does not overwrite results/stage11/reliability or results/stage11/audit.
"""
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from suryasetu import grid_reliability as GR                       # noqa: E402
from suryasetu import realdt as R                                  # noqa: E402
from suryasetu.config import BLOCKS, DT_H                          # noqa: E402
from suryasetu.reliability_sim import METHODS, ReliabilitySim      # noqa: E402
from suryasetu.simulate import flatten                             # noqa: E402
from tools.reliability_run import default                          # noqa: E402

RAW = ROOT / "results" / "stage11" / "reliability"
OUT = ROOT / "results" / "stage11" / "closure"
MATERIAL_KH = 1.0       # ASSUMED threshold: a household's AC warm-band use rising by > 1 K.h in the day is "material"
T0 = time.time()


def log(m):
    print(f"[{time.time() - T0:6.0f}s] {m}", flush=True)


def canon(r):
    r = json.loads(json.dumps(r, default=default))
    r.pop("runtime_s", None)
    r.pop("provenance", None)
    return r


def h(r):
    return hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()[:16]


def home_warm(rr):
    """Per-home AC warm-band use (K.h) rebuilt from device states with the physics() unmet rules; checked against the
    engine's own aggregate."""
    out, chk = {}, []
    for t, (homes, act, r) in zip(rr.tx_ids, rr.runs):
        tot = 0.0
        for i, d in enumerate(flatten(homes)):
            if d.kind != "ac":
                continue
            s = r.dev_state[i, 1:]
            if d.params.get("svc"):
                kb = np.clip(-s, 0, None) * d.params.get("k_per_kwh", 0.0)
            else:
                occ = np.asarray(d.params["occ"], bool)[(np.arange(BLOCKS) + 1) % BLOCKS]
                kb = np.where(occ, np.clip(s - d.params["tmax"], 0, None), 0.0)
            out[(t, d.home)] = out.get((t, d.home), 0.0) + float(kb.sum() * DT_H)
            tot += float(kb.sum())
        chk.append(abs(tot - r.unmet["ac_kelvin_blocks"]))
    return out, max(chk)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    rd = R.load_real(verbose=False)
    sim = ReliabilitySim(rd, log=log)
    scen = list(sim.rel["scenarios"])
    repro, ev_tab, hosp, comfort, acct = {}, {}, {}, {}, {}
    warm_cache = {}
    for m in METHODS:
        for s in scen:
            r = sim.run(s, m)
            L = sim.last
            saved = json.loads((RAW / f"{s}__{m}.json").read_text(encoding="utf-8"))
            a, b = canon(r), canon(saved)
            repro[f"{s}__{m}"] = dict(identical=a == b, hash_rerun=h(a), hash_saved=h(b),
                                      input_signature=r["input_signature"],
                                      input_signature_saved=saved["input_signature"],
                                      engine2_rerun_with_supply_mask=r["residential_service"]["engine2_rerun"],
                                      engine2_reused="no-fault run of the same method (FDR-01 fully supplied)"
                                      if not r["residential_service"]["engine2_rerun"] else None)
            log(f"{s} {m}: identical {a == b}")
            # ---- residential comfort, per home
            if m not in warm_cache:
                warm_cache[m] = home_warm(L["nofault"]["res"])
            wf, err = home_warm(L["rr"])
            w0, err0 = warm_cache[m]
            if "unmanaged" not in warm_cache:
                warm_cache["unmanaged"] = home_warm(sim.nofault("unmanaged")["res"])
            inc = np.array([wf[k] - w0[k] for k in wf])
            comfort[f"{s}__{m}"] = dict(
                warm_k_hours=round(sum(wf.values()), 2), warm_k_hours_nofault_same_method=round(sum(w0.values()), 2),
                increment_due_to_outage=round(float(inc.sum()), 2),
                warm_k_hours_unmanaged_nofault=round(sum(warm_cache["unmanaged"][0].values()), 2),
                homes_with_ac=len(wf), homes_material_outage_increment=int((inc > MATERIAL_KH).sum()),
                max_home_outage_increment_k_hours=round(float(inc.max()), 2) if inc.size else 0.0,
                homes_material_vs_unmanaged=int(sum(wf[k] - warm_cache["unmanaged"][0][k] > MATERIAL_KH for k in wf)),
                rebuild_check_max_abs_k_blocks=max(err, err0))
            # ---- hospital energy balance
            g = next(x for x in L["gm"].groups if x.id == "HOS-1")
            off = ~L["supply"][g.node]
            a_h = sim.by_id["HOS-1"]
            crit = sum(f.kw for f in a_h.fixed if f.protected)
            nonc_fixed = sum((f.kw for f in a_h.fixed if not f.protected), np.zeros(BLOCKS))
            if off.any():
                bks = [x for x in L["gm"].backup if x["node"] == g.node and x.get("serves") == "critical"]
                en = sim.rel["scenarios"][s].get("backup_enabled", ())
                dg_only = GR.dispatch_backup([x for x in bks if x["type"] == "diesel_generator"], crit, off, en)
                allb = GR.dispatch_backup(bks, crit, off, en)
                dg = dg_only["served_kw"]
                bat = allb["served_kw"] - dg
                dgl = next((x for x in allb["logs"] if x["type"] == "diesel_generator"), None)
                cfg = next(x for x in bks if x["type"] == "diesel_generator")
                rated = cfg["rated_kva"] * cfg["power_factor"]
                fc = cfg["fuel_curve"]
                fuel_re = float(sum((fc["intercept_l_per_h_per_kw_rated"] * rated + fc["slope_l_per_h_per_kw"] * p)
                                    * DT_H for p in dg if p > 0))
                cd = float(crit[off].sum() * DT_H)
                rec = next(x for x in r["records"] if x["customer_group"] == "HOS-1")
                crit_uns = float(np.clip(crit - allb["served_kw"], 0, None)[off].sum() * DT_H)
                batl = next((x for x in allb["logs"] if x["type"] == "battery" and x.get("island_capable")), None)
                bc = next((x for x in bks if x["type"] == "battery"), None)
                comps = {k: v for k, v in r["sector_service"]["HOS-1"]["components"].items()}
                hosp[f"{s}__{m}"] = dict(
                    grid_interruption=[rec["start"], rec["end"], rec["duration_min"]],
                    changeover_momentary=[dict(time=x["time"], seconds=x["duration_s"]) for x in r["momentary"]],
                    critical_demand_window_kwh=round(cd, 2), dg_served_kwh=round(float(dg.sum() * DT_H), 2),
                    battery_served_kwh=round(float(bat.sum() * DT_H), 2), critical_unserved_kwh=round(crit_uns, 2),
                    balance_error_kwh=round(cd - float(dg.sum() * DT_H) - float(bat.sum() * DT_H) - crit_uns, 9),
                    dg_max_kw=round(float(dg.max()), 2), dg_rating_kw=rated,
                    dg_fuel_used_l=dgl["fuel_used_l"], dg_fuel_recomputed_l=round(fuel_re, 2),
                    dg_exhausted_at=dgl["exhausted_at"],
                    battery_check=None if not batl else dict(
                        served_kwh=round(batl["served_kwh"], 2),
                        energy_drawn_kwh=round((bc["energy_kwh"] * bc["soc_start"] - batl["soc_end_kwh"]), 2),
                        served_equals_drawn_x_eff=abs(batl["served_kwh"] - (bc["energy_kwh"] * bc["soc_start"]
                                                                            - batl["soc_end_kwh"]) * bc["eff_discharge"]) < 1e-6,
                        soc_end_kwh=batl["soc_end_kwh"], reserve_kwh=batl["reserve_kwh"],
                        max_kw=round(float(bat.max()), 2)),
                    noncritical_unserved_kwh=round(rec["unserved_kwh"] - crit_uns, 2),
                    ens_record_kwh=round(rec["unserved_kwh"], 2),
                    critical_availability_window=r["metrics"]["critical"]["HOS-1"]["availability_window"],
                    discretionary_service_breaches=[k for k, v in comps.items()
                                                    if not (v["bounds_ok"] and v.get("requirements_met", True)
                                                            and v.get("recovery_met", True))],
                    breaches_in_nofault=[k for k, v in comps.items() if not v["bounds_ok_nofault"]],
                    noncritical_fixed_load="none: every fixed hospital load is declared critical; discretionary "
                                           "loads are the HVAC, laundry and hot-water stores")
            # ---- depot EV sessions (R1)
            if s == "R1":
                a_d = sim.by_id["DEP-1"]
                ex, ex0 = L["sec_exec"]["DEP-1"][0], L["nofault"]["exec"]["DEP-1"][0]
                sup = L["supply"]["DT-T1"]
                rows = []
                for st in a_d.stores:
                    o, o0 = ex[st.name], ex0[st.name]
                    order = st.steps()
                    t_f = 56
                    # energy in the battery at the fault (14:00): only if the session includes block 56
                    k_f = int(np.where(order == t_f)[0][0]) if t_f in order else None
                    rows.append(dict(
                        vehicle=st.name, arrive=GR.hhmm(st.meta["arrive_block"]),
                        depart=GR.hhmm(st.meta["depart_block"]), late_blocks=st.meta["late_blocks"],
                        required_kwh=round(o["need_kwh"], 2), charger_kw=st.meta["charger_kw"],
                        plugged_in_at_fault=k_f is not None,
                        energy_at_fault_kwh=None if k_f is None else round(float(o["s"][k_f - 1] if k_f > 0 else 0), 2),
                        blocks_unsupplied_while_plugged=int((~sup[order]).sum()),
                        energy_delivered_after_restoration_kwh=round(float(
                            o["p"][[t for t in order if t >= 88 or t < st.meta["depart_block"]]].sum() * DT_H
                            * st.eff), 2),
                        held_at_departure_kwh=o["held_kwh"], ready=o["ready"], short_kwh=o["short_kwh"],
                        held_nofault_kwh=o0["held_kwh"], ready_nofault=o0["ready"]))
                ev_tab[m] = rows
            # ---- interruption / energy accounting
            gross, bk = L["gross"], L["backup_kw"]
            errs = []
            for x in r["records"]:
                sl = slice(x["start_block"], x["end_block"])
                e = np.asarray(gross[x["customer_group"]], float)[sl]
                if x["customer_group"] in bk:
                    e = np.clip(e - np.asarray(bk[x["customer_group"]], float)[sl], 0, None)
                if abs(float(e.sum() * DT_H) - x["unserved_kwh"]) > 1e-6:
                    errs.append(x["record_id"])
            tf = r["transfer"]
            tcheck = None
            if tf and tf["picked"]:
                exp = sim.expected_node_kw(L["nofault"])
                win = slice(tf["t_switch"], L["restoration"]["t_end"])
                moved = sum(exp[n] for n in tf["picked"])[win]
                tie = sim.rel["ties"][0]
                tcheck = dict(transferred_expected_max_kw=round(float(moved.max()), 1),
                              tie_limit_kw=tie["capacity_kva"] * tie["power_factor"],
                              pf1_expected_with_transfer_max_kw=round(float((exp["PF-1"][win] + moved).max()), 1),
                              pf1_limit_kw=sim.city.nodes["PF-1"].limit_kw,
                              realised_pf1_overload=[c for c in r["congestion"] if c["component"] == "PF-1"],
                              not_transferred=tf["not_transferred"])
            acct[f"{s}__{m}"] = dict(ens_record_recompute_errors=errs, tie_transfer=tcheck,
                                     momentary_excluded=all(x["type"] == "sustained" for x in r["records"]),
                                     audit_match=r["audit_match"])
    # validity of reusing the no-fault Engine 2 run: an all-supplied mask must reproduce it exactly
    reuse = {}
    for m in METHODS:
        nf = sim.nofault(m)["res"]
        rr = sim.adapter.run(sim.date, METHODS[m]["residential"], supply={t: np.ones(BLOCKS, bool) for t in nf.tx_ids})
        reuse[m] = all(np.array_equal(a[2].net_kw, b[2].net_kw) and np.array_equal(a[2].dev_state, b[2].dev_state)
                       for a, b in zip(nf.runs, rr.runs))
        log(f"reuse check {m}: {reuse[m]}")
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    meta = dict(commit=commit, generated=time.strftime("%Y-%m-%d %H:%M"), cpu_s=round(time.process_time(), 1),
                seeds=dict(assets={a["id"]: a["seed"] for a in sim.city.assets},
                           depot_schedule_seed=next(a for a in sim.city.assets if a["id"] == "DEP-1")["params"]["schedule_seed"],
                           engine2="deterministic (enrolment seeds in the feeder configuration)"))
    for name, obj in [("reproducibility", dict(meta=meta, runs=repro, engine2_reuse_valid=reuse,
                                               all_identical=all(v["identical"] for v in repro.values()))),
                      ("depot_ev_R1", ev_tab), ("hospital_balance", hosp), ("residential_comfort",
                                                                             dict(threshold_k_hours=MATERIAL_KH, runs=comfort)),
                      ("accounting", acct)]:
        (OUT / f"{name}.json").write_text(json.dumps(obj, indent=1, default=default), encoding="utf-8")
    log(f"done; all identical {all(v['identical'] for v in repro.values())}; CPU {time.process_time():.0f}s")
