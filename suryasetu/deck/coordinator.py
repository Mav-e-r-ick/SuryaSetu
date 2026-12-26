"""A2 · Neighbourhood coordinator: the real-proof sites planned jointly within their bank, feeder and station limits.

    py -3 -m suryasetu.deck.coordinator                  # every package day (about 10 min)
    py -3 -m suryasetu.deck.coordinator --days 3         # the first 3 package days

Sites: the ten malls SITE-281..290, the home SITE-035 and the plant SITE-300, each on its Surya300 bank and feeder
(`provider.sites()`; nodes and limits from `provider.network()`).

1. Alone: each site is planned on its own by the one site optimiser (`business_plan.plan_day`). A plan that is not an
   approved operating schedule (NO FEASIBLE PLAN) dispatches nothing: the site stays on its usual schedule.
2. Network layer (new): the node load is the package's stored baseline of that node (`provider.node_day_stored`, every
   other customer on it included) plus each site's planned change (plan minus usual). Checks in every block:
     * hard limit: kVA <= firm kVA of each bank, feeder and station (kVA from the node's own kVA/kW ratio that block);
     * no-new-peak rule: a node's planned peak may not exceed its usual peak (A-DK-NB-01);
     * rebound: energy and kW the plans add to a node in blocks where they add load (reported, not hidden).
3. Coordination (A-DK-NB-02): while a node breaks a limit or the rule, the site under it that adds the most load in
   the offending blocks is held on its usual schedule (it dispatches nothing that day), and the node is checked
   again. The optimiser's own demand cap (`md_target`) cannot do this job: it binds only inside the billing window
   and never below the site's P90 guard level, while the new node peaks are rebound outside that window. Sites held
   back lose their own saving; that is the bill effect of coordination. What still breaks is reported as unresolved.

Reported apart: the network effect (node peaks, limit margins, rebound) and each site's bill effect (alone vs
coordinated). Active-power accounting with the package's kVA/kW ratio: not an AC power flow.
"""
from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd

from . import common as C

VERSION = "deck-neighbourhood/1"
DT = 0.25


def _prov():
    from ..s300 import provider as PR
    return PR.get()


def placement() -> pd.DataFrame:
    from ..s300 import business_plan as BP
    s = _prov().sites().set_index("site_id")
    n = _prov().network().set_index("node_id")
    rows = []
    for sid in BP.SITES:
        b, f = s.loc[sid, "bank_id"], s.loc[sid, "feeder_id"]
        rows.append(dict(site_id=sid, kind=BP.kind(sid), category=s.loc[sid, "category"], name=s.loc[sid, "display"],
                         bank_id=b, feeder_id=f, station_id=n.loc[f, "parent_id"],
                         bank_firm_kva=float(n.loc[b, "firm_kva"]), feeder_firm_kva=float(n.loc[f, "firm_kva"]),
                         station_firm_kva=float(n.loc[n.loc[f, "parent_id"], "firm_kva"])))
    return pd.DataFrame(rows)


def _series(res: dict) -> tuple[np.ndarray, np.ndarray, bool]:
    usual = np.asarray(res["site"]["usual_kw"], float)
    plan = np.asarray(res["site"]["plan_kw"], float)
    ok = bool(res.get("plan_status", {}).get("approved_operating_schedule"))
    return usual, (plan if ok else usual), ok


def _saving(res: dict, ok: bool) -> float:
    return float(res["money"].get("saving_q50", 0.0)) if ok else 0.0


def nodes_for(pl: pd.DataFrame) -> dict:
    n = _prov().network().set_index("node_id")
    out = {}
    for col, lev in (("bank_id", "bank"), ("feeder_id", "feeder"), ("station_id", "station")):
        for node, g in pl.groupby(col):
            out[node] = dict(level=lev, firm_kva=float(n.loc[node, "firm_kva"]), sites=g.site_id.tolist())
    return out


def network_check(date: str, deltas: dict, nodes: dict) -> dict:
    p = _prov()
    out = {}
    for node, info in nodes.items():
        st = p.node_day_stored(node, date)
        base = st["baseline_kw"].to_numpy(float)
        kvar = st["kvar"].to_numpy(float)                  # reactive power held at the stored value (A-DK-NB-03)
        d = sum((deltas[s] for s in info["sites"] if s in deltas), np.zeros(96))
        plan = base + d
        kva = np.hypot(plan, kvar)
        base_kva = np.hypot(base, kvar)
        over = kva > info["firm_kva"] + 1e-6
        new_peak = plan.max() > base.max() + 0.5
        add = np.clip(d, 0, None)
        out[node] = dict(level=info["level"], sites=info["sites"], firm_kva=info["firm_kva"],
                         usual_peak_kw=float(base.max()), planned_peak_kw=float(plan.max()),
                         usual_peak_block=int(base.argmax()), planned_peak_block=int(plan.argmax()),
                         max_loading_pct=float(kva.max() / info["firm_kva"] * 100),
                         usual_max_loading_pct=float(base_kva.max() / info["firm_kva"] * 100),
                         blocks_over_limit=int(over.sum()), limit_holds=bool(not over.any()), new_peak=bool(new_peak),
                         rebound_kwh=float(add.sum() * DT), rebound_max_kw=float(add.max()),
                         removed_kwh=float(np.clip(-d, 0, None).sum() * DT),
                         offending_blocks=[int(b) for b in np.where(over | (plan > base.max() + 0.5))[0]],
                         loading_pct=(kva / info["firm_kva"] * 100).round(2).tolist(),
                         usual_loading_pct=(base_kva / info["firm_kva"] * 100).round(2).tolist())
    return out


def hold_back(date: str, usual: dict, plans: dict, nodes: dict, net=None, fixed: dict | None = None):
    """A-DK-NB-02: while a node breaks its limit or the no-new-peak rule, hold the site adding the most kW in the
    offending blocks on its usual schedule. `fixed`: extra node injections that are never held (a shared battery)."""
    fixed = fixed or {}
    check = lambda c: network_check(date, {**{k: c[k] - usual[k] for k in c}, **fixed}, nodes)
    net = net if net is not None else check(plans)
    coord = dict(plans)
    held = []
    actions = []
    for _ in range(len(plans)):
        bad = {n: v for n, v in net.items() if not v["limit_holds"] or v["new_peak"]}
        if not bad:
            break
        score = {}
        for n, v in bad.items():
            blocks = v["offending_blocks"] or [v["planned_peak_block"]]
            for s_ in v["sites"]:
                if s_ in held or s_ not in coord:
                    continue
                c = float((coord[s_] - usual[s_])[blocks].clip(min=0).max())
                if c > 0.05:
                    score[s_] = max(score.get(s_, 0.0), c)
        if not score:
            break
        s_ = max(score, key=score.get)
        coord[s_] = usual[s_]
        held.append(s_)
        actions.append(dict(site_id=s_, action="held on usual schedule", reason=", ".join(sorted(
            n for n, v in bad.items() if s_ in v["sites"])), added_kw_in_offending_blocks=round(score[s_], 1)))
        net = check(coord)
    return coord, held, actions, net


def day(date: str, pl: pd.DataFrame | None = None) -> dict:
    from ..s300 import business_plan as BP
    pl = placement() if pl is None else pl
    nodes = nodes_for(pl)
    alone, usual, plans, ok = {}, {}, {}, {}
    for sid in pl.site_id:
        r = BP.plan_day(sid, date)
        u, x, k = _series(r)
        alone[sid], usual[sid], plans[sid], ok[sid] = r, u, x, k
    deltas = {s: plans[s] - usual[s] for s in plans}
    net_alone = network_check(date, deltas, nodes)
    coord, held, actions, net = hold_back(date, usual, plans, nodes, net_alone)
    sites = []
    for sid in pl.site_id:
        sites.append(dict(site_id=sid, kind=BP.kind(sid), alone_status=alone[sid].get("plan_status", {}).get("status"),
                          coordinated_status="HELD ON USUAL SCHEDULE" if sid in held else alone[sid].get("plan_status", {}).get("status"),
                          alone_saving_inr=_saving(alone[sid], ok[sid]),
                          coordinated_saving_inr=0.0 if sid in held else _saving(alone[sid], ok[sid]),
                          re_planned=sid in held,
                          alone_peak_kw=float(plans[sid].max()), coordinated_peak_kw=float(coord[sid].max()),
                          usual_peak_kw=float(usual[sid].max())))
    for s in sites:
        s["bill_effect_of_coordination_inr"] = s["coordinated_saving_inr"] - s["alone_saving_inr"]
    unresolved = [n for n, v in net.items() if not v["limit_holds"] or v["new_peak"]]
    return dict(date=date, sites=sites, network_alone=net_alone, network_coordinated=net, actions=actions,
                unresolved=unresolved, limits_hold_every_block=all(v["limit_holds"] for v in net.values()),
                series=dict(usual={s: usual[s].round(2).tolist() for s in usual},
                            alone={s: plans[s].round(2).tolist() for s in plans},
                            coordinated={s: coord[s].round(2).tolist() for s in coord}))


def _day_worker(date: str) -> dict:
    return day(date)


def run(n_days: int | None = None, force: bool = False, progress=print, workers: int = 4) -> dict:
    from ..s300 import business_plan as BP
    days = BP.package_days()[: n_days or None]
    pl = placement()
    inputs = dict(version=VERSION, days=days, sites=list(pl.site_id), rule="hold the largest contributor",
                  package=_prov().run_id if hasattr(_prov(), "run_id") else "S300")
    rid = C.run_id("NB", inputs)
    folder = C.RESULTS / rid
    if (folder / "statement.json").exists() and not force:
        return C.jload(folder / "statement.json")
    t = time.time()
    if workers > 1 and len(days) > 1:
        import multiprocessing as mp
        with mp.get_context("spawn").Pool(workers) as p:
            out = p.map(_day_worker, days, chunksize=1)
    else:
        out = [day(d, pl) for d in days]
    for d in out:
        progress(f"[deck A2] {d['date']}: limits hold {d['limits_hold_every_block']}, unresolved {d['unresolved']}, "
                 f"{len(d['actions'])} sites held")
    progress(f"[deck A2] {len(out)} days, {time.time() - t:.0f} s")
    st = summarise(rid, inputs, pl, out)
    C.jdump(folder / "days.json", out)
    C.jdump(folder / "statement.json", st)
    from . import reports
    reports.neighbourhood(st)
    return st


def summarise(rid, inputs, pl, out) -> dict:
    sites = pd.DataFrame([dict(date=d["date"], **s) for d in out for s in d["sites"]])
    nodes_a = pd.DataFrame([dict(date=d["date"], node=n, **{k: v for k, v in x.items() if not isinstance(v, list)})
                            for d in out for n, x in d["network_alone"].items()])
    nodes_c = pd.DataFrame([dict(date=d["date"], node=n, **{k: v for k, v in x.items() if not isinstance(v, list)})
                            for d in out for n, x in d["network_coordinated"].items()])
    by_site = sites.groupby("site_id").agg(kind=("kind", "first"), alone_saving_inr=("alone_saving_inr", "sum"),
                                           coordinated_saving_inr=("coordinated_saving_inr", "sum"),
                                           days_held=("re_planned", "sum"),
                                           days_alone_infeasible=("alone_status", lambda s: int((s != "FEASIBLE").sum()))).reset_index()
    by_site["bill_effect_of_coordination_inr"] = by_site.coordinated_saving_inr - by_site.alone_saving_inr

    def node_tab(df):
        return df.groupby("node").agg(level=("level", "first"), firm_kva=("firm_kva", "first"),
                                      usual_max_loading_pct=("usual_max_loading_pct", "max"), max_loading_pct=("max_loading_pct", "max"),
                                      days_new_peak=("new_peak", "sum"), blocks_over_limit=("blocks_over_limit", "sum"),
                                      rebound_kwh=("rebound_kwh", "sum"), rebound_max_kw=("rebound_max_kw", "max"),
                                      removed_kwh=("removed_kwh", "sum"),
                                      peak_change_kw_mean=("planned_peak_kw", "mean")).reset_index()
    na, nc = node_tab(nodes_a), node_tab(nodes_c)
    for df, src in ((na, nodes_a), (nc, nodes_c)):
        df["usual_peak_kw_mean"] = df.node.map(src.groupby("node").usual_peak_kw.mean())
        df["peak_change_kw_mean"] = df.peak_change_kw_mean - df.usual_peak_kw_mean
    return dict(run_id=rid, version=VERSION, generated=time.strftime("%Y-%m-%d %H:%M"), inputs=inputs,
                banner="SYNTHETIC SITES · REAL TARIFF · SIMULATED EXECUTION",
                labels=dict(sites="SYNTHETIC (Surya300 package, read-only)", tariff="REAL_PUBLIC (MERC TPC-D FY2025-26)",
                            network="SYNTHETIC (Surya300 network limits) · active-power accounting, not AC power flow",
                            plans="SIMULATED_EXECUTION", rules="ASSUMED (A-DK-NB-01..03)"),
                placement=pl.to_dict(orient="records"), days=len(out),
                limits_hold_every_block=bool(all(d["limits_hold_every_block"] for d in out)),
                limits_hold_alone_every_block=bool(all(v["limit_holds"] for d in out for v in d["network_alone"].values())),
                days_unresolved=int(sum(bool(d["unresolved"]) for d in out)),
                days_with_coordination=int(sum(bool(d["actions"]) for d in out)),
                network_effect=dict(alone=na.to_dict(orient="records"), coordinated=nc.to_dict(orient="records"),
                                    days_new_peak_alone=int(nodes_a.new_peak.sum()), days_new_peak_coordinated=int(nodes_c.new_peak.sum())),
                bill_effect=by_site.to_dict(orient="records"),
                actions=[dict(date=d["date"], **a) for d in out for a in d["actions"]],
                new_peak_hours=_peak_hours(out),
                command="py -3 -m suryasetu.deck.coordinator")


def _peak_hours(out) -> dict:
    """When the bank-level new peaks of the alone plans fall, against when the bank's usual peak falls."""
    import collections
    new, usual, excess = collections.Counter(), collections.Counter(), []
    for d in out:
        for n, v in d["network_alone"].items():
            if v["new_peak"] and v["level"] == "bank":
                new[v["planned_peak_block"] // 4] += 1
                usual[v["usual_peak_block"] // 4] += 1
                excess.append(v["planned_peak_kw"] - v["usual_peak_kw"])
    e = np.asarray(excess or [0.0])
    return dict(new_peak_hour={int(k): int(v) for k, v in sorted(new.items())},
                usual_peak_hour={int(k): int(v) for k, v in sorted(usual.items())},
                excess_kw_median=float(np.median(e)), excess_kw_max=float(e.max()), bank_days=len(excess))


def rebuild(rid: str) -> dict:
    """Re-summarise a finished run from its days.json (no re-planning) and regenerate its report."""
    folder = C.RESULTS / rid
    old = C.jload(folder / "statement.json")
    out = C.jload(folder / "days.json")
    st = summarise(rid, old["inputs"], pd.DataFrame(old["placement"]), out)
    st["generated"] = old["generated"]
    C.jdump(folder / "statement.json", st)
    from . import reports
    reports.neighbourhood(st)
    return st


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=int, default=None)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    st = run(a.days, a.force, workers=a.workers)
    print(f"{st['run_id']}: {st['days']} days; limits hold every block: {st['limits_hold_every_block']}; "
          f"new peaks alone {st['network_effect']['days_new_peak_alone']} -> coordinated {st['network_effect']['days_new_peak_coordinated']}")


if __name__ == "__main__":
    main()
