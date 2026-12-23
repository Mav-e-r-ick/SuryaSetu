"""
Stage 11C runner (corrected revision): unmanaged reference, C1 participation sweep (0 / 30 / 60 / 90 %), C2-C4,
an attribution of network effects, a comparison table and a full fresh re-run for reproducibility.

Writes results/stage11c_final/ (final acceptance-condition patch, branch stage11c-final-fixes; deterministic JSON;
run times only in runtime.json, excluded from the hashes). It refuses to write into results/stage11c/ (original
submission d2e9e73) or results/stage11c_corrected/ (corrected revision 6a4f32d), kept as historical evidence.
Raw meter data is never written: household outputs are model outputs and aggregates (no per-home metered kWh, no
meter identifiers).

    python tools/choice_run.py              # full run + reproducibility re-run
    python tools/choice_run.py --no-repro
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from suryasetu import choice_sim as CH          # noqa: E402
from suryasetu import city_opt as CO           # noqa: E402
from suryasetu import customers as CU          # noqa: E402
from suryasetu import realdt as R              # noqa: E402
from suryasetu.city_orch import node_metrics   # noqa: E402

OUT = ROOT / "results" / "stage11c_final"
PROTECTED_DIRS = (ROOT / "results" / "stage11c", ROOT / "results" / "stage11c_corrected")   # historical evidence
VOLATILE = ("runtime_s", "residential_run_reused")
NODES = ("FDR-01:DT-01", "FDR-01:DT-02", "FDR-01:DT-03", "FDR-01:head", "PF-1", "PF-2", "SS-1")


def log(*a):
    print(*a, flush=True)


def cases(sc):
    out = []
    for p in sc["scenarios"]["C1"]["participation"]:
        out.append((f"C1_p{int(round(p * 100)):02d}", p, {}, []))
    for cid in ("C2", "C3", "C4"):
        c = sc["scenarios"][cid]
        out.append((cid, c["participation"], c.get("facility_decisions", {}), c.get("requirements", [])))
    return out


def scrub(o):
    o = {k: v for k, v in o.items() if k not in VOLATILE}
    for d in o["ledger"]["trace"].values():
        for s in d:
            s.pop("kwh", None)
    return o


def canon(o):
    return CH.canonical_hash(scrub(o))


def node_row(nodes):
    return {n: dict(peak_kw=round(nodes[n]["peak_kw"], 1), overload_kwh=round(nodes[n].get("overload_kwh", 0.0), 2),
                    limit_kw=nodes[n].get("limit_kw")) for n in NODES if n in nodes}


def attribution(run):
    """Network effect attribution at 0 % residential participation (sector-only runs; residential = unmanaged):
    unmanaged sites; sites coordinated WITHOUT the utility battery; sites coordinated WITH it."""
    u = run.unmanaged()
    led = CH.CS.Ledger("ATTR", run.date)
    ctrl, reasons, pa, _ = run.sector_decisions(led, dict(run.sc["facility_decisions"]), [])
    A = [pa[a.id] for a in run.assets]
    out = {}
    for label, cs in (("sites_unmanaged", None), ("sites_coordinated_without_battery",
                                                  {x for x in ctrl if x[0] != "BESS-1"}),
                      ("sites_coordinated_with_battery", ctrl)):
        if cs is None:
            sec = {a.id: u["ex"][a.id][1] for a in run.assets}
        else:
            own = {a.id: {s.name for s in a.stores if (a.id, s.name) not in cs} for a in A}
            plans, _ = CO.plan(A, "coordinated", run.city.tariff, city=run.city,
                               background={run.cr.rnode: run.res_fc}, controllable=cs)
            sec = {a.id: CO.execute(a, plans[a.id], own_control=own[a.id])[1] for a in A}
        series = run.cr.node_series(sec, u["base"].tx_net())
        out[label] = node_row({k: dict(node_metrics(s, lim), type=t) for k, (s, lim, t) in series.items()})
    out["note"] = ("Residential load is the unmanaged run in all three rows, so these rows isolate the site and "
                   "utility-battery effects. The incremental residential participation effect is C1_p30/60/90 "
                   "minus C1_p00.")
    return out


def comparison(unm, res, attr):
    rows = {"Unmanaged": dict(
        customers=dict(ac_warm_k_hours=round(unm["ac_warm_k_hours"], 2), ev_ready=f"{unm['ev_ready']}/{unm['ev_n']}",
                       ev_short_kwh=round(unm["ev_short_kwh"], 3), enrolled_devices=0),
        network=node_row(unm["nodes"]))}
    for cid, o in res.items():
        r = o["residential"]
        ro = r["outcomes"]
        sa = o["sectors"]["outcomes"]["assets"]
        rows[cid] = dict(
            customers=dict(participation_share=o["participation_share"],
                           ac_warm_k_hours=round(ro["ac_warm_k_hours"], 2), ev_ready=f"{r['ev_ready']}/{r['ev_total']}",
                           ev_short_kwh=round(ro["ev_short_kwh"], 3), enrolled_devices=r["enrolled_on_measured_day"],
                           device_states=r["device_states"], comfort=r["comfort"], bill=r["bill"],
                           withdrawn=r["withdrawn"], ev_groups=r["ev_groups"], pump_service=r["pump_service"],
                           ac_individual_band_respected=r["ac_individual_band_respected"],
                           sector_services_met={k: v["all_service_constraints_met"] for k, v in sa.items()},
                           controllable_site_stores=len(o["sectors"]["controllable"]),
                           bit_identical_to_unmanaged=r["bit_identical_to_unmanaged"],
                           non_participants_identical=r["non_participant_devices_identical_to_unmanaged"]),
            feasibility=_feas_counts(o),
            network=node_row(o["network"]["nodes"]))
    rows["attribution"] = attr
    return rows


def _feas_counts(o):
    """Status counts at the planning point, split into CONTINUE_NORMAL assessments and flexible options."""
    from collections import Counter
    c, a = Counter(), Counter()
    for tr in o["ledger"]["trace"].values():
        el = [s for s in tr if s["stage"] == "Eligibility"][0]
        cls = el["action_class"]
        c[("continue_normal" if cls == "CONTINUE_NORMAL" else "flexible") + ":" + el["status"]] += 1
        a[cls] += 1
    return dict(status_by_kind=dict(sorted(c.items())), action_class=dict(sorted(a.items())))


def main(repro=True):
    assert all(OUT.resolve() != d.resolve() for d in PROTECTED_DIRS)
    OUT.mkdir(parents=True, exist_ok=True)
    t_all = time.time()
    rd = R.load_real(verbose=False)
    sc = CH.load_scenarios()
    run = CH.ChoiceRun(rd, log=log)
    u = run.unmanaged()
    ao = run.adapter.outcomes(u["base"], u["base"])
    sec_net = {aid: v[1] for aid, v in u["ex"].items()}
    useries = run.cr.node_series(sec_net, u["base"].tx_net())
    unm = dict(ac_warm_k_hours=ao["ac_warm_k_hours"], ev_n=ao["ev_n"], ev_ready=ao["ev_ready"],
               ev_short_kwh=ao["ev_short_kwh"],
               nodes={k: dict(node_metrics(s, lim), type=typ) for k, (s, lim, typ) in useries.items()})
    res, hashes, rt = {}, {}, {}
    for cid, share, fd, rq in cases(sc):
        log(f"{cid}: participation {share:.0%} ...")
        o = run.run_case(cid, share, fd, rq)
        res[cid] = o
        hashes[cid] = canon(o)
        rt[cid] = dict(runtime_s=o["runtime_s"], residential_run_reused=o["residential_run_reused"])
        (OUT / f"{cid}.json").write_text(json.dumps(scrub(o), indent=1, sort_keys=True, default=str), encoding="utf-8")
    attr = attribution(run)
    prof = run.profiles
    (OUT / "profiles.json").write_text(json.dumps(dict(
        summary=CU.summary(prof, run.cfg),
        facilities=[p.to_json() for p in prof if p.sector != "residential"],
        residential=[dict(customer_id=p.customer_id, connection_id=p.connection_id, transformer_id=p.transformer_id,
                          branch_id=p.branch_id, feeder_id=p.feeder_id, network_path=p.network_path,
                          available_assets=p.available_assets, flexible_assets=p.flexible_assets,
                          participation_status=p.participation_status, persona=p.persona,
                          representation_level=p.representation_level, population_weight=p.population_weight,
                          mapping_status=p.mapping_status,
                          provenance_class=p.data_provenance.get("provenance_class"))
                     for p in prof if p.sector == "residential"],
        unmapped_example=CU.unmapped_profile(run.city, run.cfg).to_json(),
        note="Per-home metered quantities and meter identifiers are deliberately not written (CEEW licence "
             "unverified)."), indent=1, sort_keys=True, default=str), encoding="utf-8")
    comp = comparison(unm, res, attr)
    (OUT / "comparison.json").write_text(json.dumps(comp, indent=1, sort_keys=True, default=str), encoding="utf-8")
    rep = dict(first_run=hashes)
    if repro:
        log("reproducibility: fresh re-run of every case ...")
        run2 = CH.ChoiceRun(rd, log=log)
        h2 = {}
        for cid, share, fd, rq in cases(sc):
            h2[cid] = canon(run2.run_case(cid, share, fd, rq))
        rep.update(second_run=h2, identical={k: hashes[k] == h2[k] for k in hashes},
                   all_identical=all(hashes[k] == h2[k] for k in hashes))
    (OUT / "reproducibility.json").write_text(json.dumps(rep, indent=1, sort_keys=True), encoding="utf-8")
    (OUT / "runtime.json").write_text(json.dumps(dict(cases=rt, unmanaged_s=round(u["runtime_s"], 1),
                                                      total_wall_s=round(time.time() - t_all, 1),
                                                      process_cpu_s=round(time.process_time(), 1)), indent=1), encoding="utf-8")
    log(json.dumps(rep.get("identical", {})), f"total {time.time() - t_all:.0f}s")


if __name__ == "__main__":
    main(repro="--no-repro" not in sys.argv)
