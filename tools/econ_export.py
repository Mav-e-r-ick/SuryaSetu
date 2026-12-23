"""
Stage 11D aggregate export (D1).

Re-runs the UNCHANGED Stage 11C final policy (`ChoiceRun`, all 7 cases) and the Stage 11C attribution rows, and:

  1. HASH GATE - each re-run case must reproduce the committed canonical hash in
     results/stage11c_final/reproducibility.json and the attribution node rows in comparison.json; otherwise the
     export stops and writes nothing.
  2. Writes AGGREGATES ONLY to results/stage11d/inputs/:
       * 96-block series: city import (GRID-33), every node, residential head, each site, BESS power/inventory,
         residential load by device kind (sum over all homes);
       * residential energy-storage changes by device kind; withdrawn-AC recovery kWh;
       * FDR-01 DT thermal loss-of-life hours (IEC 60076-7 model already in the repository);
       * household bill-change DISTRIBUTIONS (never per home) for every household retail-tariff case, by persona,
         participation state and transformer cohort (cohorts smaller than MIN_COHORT are merged);
       * programme counts (devices by kind and decision state, participating / withdrawn households).
     Per-home bills and per-home energy arrays exist only in memory (CEEW licence; owner decision Q3).

    python tools/econ_export.py
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from suryasetu import choice_sim as CH            # noqa: E402
from suryasetu import city_opt as CO               # noqa: E402
from suryasetu import consent as CS                # noqa: E402
from suryasetu import realdt as R                  # noqa: E402
from suryasetu.city_orch import node_metrics       # noqa: E402
from suryasetu.econ import tariffs as T             # noqa: E402
from suryasetu.econ.params import ParamSet          # noqa: E402
from suryasetu.simulate import flatten              # noqa: E402
from suryasetu.thermal import day_cycle             # noqa: E402
import choice_run as CR                             # noqa: E402  (scrub/canon/cases/node_row; read-only reuse)

OUT = ROOT / "results" / "stage11d" / "inputs"
COMMITTED = ROOT / "results" / "stage11c_final"
MIN_COHORT = 5
STORE_KINDS = ("pump", "geyser", "inverter", "ev")
DT_H = 0.25


class HashGateError(RuntimeError):
    pass


class CaptureRun(CH.ChoiceRun):
    """ChoiceRun with an observation hook only: `_outcomes` is called exactly as before and its result returned
    unchanged; the in-memory objects are kept for the aggregate export."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.captured = {}

    def _outcomes(self, case_id, share, led, policy, hrows, hinfo, srows, ex, rr, plans, pinfo, own, A, reg):
        out = super()._outcomes(case_id, share, led, policy, hrows, hinfo, srows, ex, rr, plans, pinfo, own, A, reg)
        self.captured[case_id] = dict(rr=rr, ex=ex, hrows=[dict(r) for r in hrows], srows=[dict(r) for r in srows])
        return out


# ---------------------------------------------------------------------------------------------- per-home (memory)
def home_vectors(rr, ref=None):
    """{(t, home): dict(kw=96 import, banked_kwh, kinds)} - IN MEMORY ONLY. Mirrors Engine 1's bill definition:
    own load = max(base - solar, 0); device power added; stored energy beyond the reference run credited."""
    out = {}
    refs = {} if ref is None else {t: r for t, (_, _, r) in zip(ref.tx_ids, ref.runs)}
    for t, (h, a, r) in zip(rr.tx_ids, rr.runs):
        devs = flatten(h)
        for home in h:
            own = np.clip(np.asarray(a.base_kw[home.idx], float) - np.asarray(a.solar_kw[home.idx], float), 0, None)
            out[(t, home.idx)] = dict(kw=own.copy(), banked_kwh=0.0, has_devices=bool(home.devices))
        rb = refs.get(t)
        for i, d in enumerate(devs):
            v = out[(t, d.home)]
            v["kw"] = v["kw"] + np.asarray(r.dev_kw[i], float)
            if rb is not None and (d.kind in STORE_KINDS or d.params.get("svc")):
                eff = d.params.get("eta", 1.0)
                v["banked_kwh"] += float(((r.dev_state[i, -1] - r.dev_state[i, 0])
                                          - (rb.dev_state[i, -1] - rb.dev_state[i, 0])) / eff)
    return out


def bill(v, tariff):
    return tariff.bill(v["kw"]) - v["banked_kwh"] * tariff.normal_rs_kwh


def dist(x):
    x = np.asarray(x, float)
    if not x.size:
        return dict(n=0)
    return dict(n=int(x.size), mean=round(float(x.mean()), 4), median=round(float(np.median(x)), 4),
                p05=round(float(np.percentile(x, 5)), 4), p95=round(float(np.percentile(x, 95)), 4),
                min=round(float(x.min()), 4), max=round(float(x.max()), 4),
                better_off=int((x < -0.01).sum()), worse_off=int((x > 0.01).sum()),
                worse_off_over_rs1=int((x > 1.0).sum()), worse_off_over_rs10=int((x > 10.0).sum()),
                unchanged=int((np.abs(x) <= 0.01).sum()))


def merge_small(groups):
    big = {k: v for k, v in groups.items() if len(v) >= MIN_COHORT}
    small = [x for k, v in groups.items() if len(v) < MIN_COHORT for x in v]
    if small:
        big["other (merged cohorts with n<5)"] = small
    return big


def home_labels(hrows):
    lab = {}
    for r in hrows:
        k = (r["t"], r["home"])
        L = lab.setdefault(k, dict(persona=r["persona"] if r["participant"] else "non-participant", states=set(),
                                   t=r["t"]))
        L["states"].add(r["state"])
    for L in lab.values():
        s = L["states"]
        L["participation"] = ("withdrawn" if any(x.startswith("WITHDRAWN") for x in s) else
                              "accepted" if s & {"ACCEPTED", "OVERRIDDEN"} else
                              "expired" if "PENDING_EXPIRED" in s else
                              "infeasible" if "INFEASIBLE" in s else "declined_or_not_offered")
    return lab


def bill_distributions(rr, base, hrows, tariffs):
    """Household bill change distributions for homes with flexible devices (11C population) and DISCOM household
    revenue totals over ALL homes, per tariff case. Only aggregates leave this function."""
    vs, vb = home_vectors(rr, ref=base), home_vectors(base)
    lab = home_labels(hrows)
    flex = [k for k in vs if vs[k]["has_devices"]]
    out = {}
    for name, tf in tariffs.items():
        d = {k: bill(vs[k], tf) - bill(vb[k], tf) for k in flex}
        coh = defaultdict(lambda: defaultdict(list))
        for k, x in d.items():
            L = lab.get(k, dict(persona="unlabelled", participation="unlabelled", t=k[0]))
            coh["persona"][L["persona"]].append(x)
            coh["participation"][L["participation"]].append(x)
            coh["transformer"][L["t"]].append(x)
        out[name] = dict(
            tariff=dict(name=tf.name, source_ids=tf.source_ids, classification=tf.classification, notes=tf.notes),
            all_flex_homes=dist(list(d.values())),
            cohorts={g: {c: dist(v) for c, v in sorted(merge_small(m).items())} for g, m in sorted(coh.items())},
            revenue_all_homes_rs=dict(scenario=round(sum(bill(v, tf) for v in vs.values()), 4),
                                      counterfactual_unmanaged=round(sum(bill(v, tf) for v in vb.values()), 4)),
            homes_total=len(vs), homes_with_flexible_devices=len(flex))
    return out


# ---------------------------------------------------------------------------------------------- aggregates
def r6(x):
    return [round(float(v), 6) for v in np.asarray(x, float)]


def residential_aggregates(rr, net):
    kinds = defaultdict(lambda: np.zeros(96))
    own = np.zeros(96)
    store = defaultdict(float)
    lol = {}
    for t, (h, a, r) in zip(rr.tx_ids, rr.runs):
        for home in h:
            own += np.asarray(a.base_kw[home.idx], float) - np.asarray(a.solar_kw[home.idx], float)
        for i, d in enumerate(flatten(h)):
            kinds[d.kind] += np.asarray(r.dev_kw[i], float)
            if d.kind in STORE_KINDS or d.params.get("svc"):
                store[d.kind] += float((r.dev_state[i, -1] - r.dev_state[i, 0]) / d.params.get("eta", 1.0))
        cfg = net.txcfg[t]
        K = np.abs(np.asarray(r.net_kw, float)) / cfg.dt.power_factor / cfg.dt.rating_kva
        lol[t] = round(float(day_cycle(K, a.temp, cfg.dt)["loss_of_life_h"]), 6)
    return dict(head_kw=r6(rr.head_net()), base_minus_solar_kw=r6(own),
                device_kw_by_kind={k: r6(v) for k, v in sorted(kinds.items())},
                stored_energy_change_kwh_by_kind={k: round(v, 6) for k, v in sorted(store.items())},
                dt_loss_of_life_h=lol)


def site_aggregates(ex, assets):
    """Per site: net power and, per store, power, end-of-block inventory and the inventory metadata needed to
    express an end-of-day inventory difference as energy (units per kWh, start inventory)."""
    meta = {a.id: {s.name: s for s in a.stores} for a in assets}
    out = {}
    for aid, (st, net) in sorted(ex.items()):
        out[aid] = dict(net_kw=r6(net), stores={n: dict(
            p_kw=r6(o["p"]), s=r6(o["s"]) if "s" in o else None, kind=meta[aid][n].kind, unit=meta[aid][n].unit,
            eff_units_per_kwh=float(meta[aid][n].eff), s0=float(meta[aid][n].s0)) for n, o in sorted(st.items())})
    return out


def node_series_json(run, sec_net, tx_net):
    s = run.cr.node_series(sec_net, tx_net)
    return {k: dict(kw=r6(v[0]), limit_kw=v[1], type=v[2], metrics={m: (round(x, 6) if isinstance(x, float) else x)
                                                                       for m, x in node_metrics(v[0], v[1]).items()})
            for k, v in sorted(s.items())}


def programme_counts(hrows):
    by = Counter((r["kind"], r["state"]) for r in hrows)
    hh = defaultdict(set)
    for r in hrows:
        hh[r["state"]].add(r["customer_id"])
    participants = {r["customer_id"] for r in hrows if r["participant"]}
    return dict(devices_by_kind_state={f"{k}|{s}": n for (k, s), n in sorted(by.items())},
                households_by_state={s: len(v) for s, v in sorted(hh.items())},
                participating_households=len(participants),
                households_in_event=len({r["customer_id"] for r in hrows if r["state"] in ("ACCEPTED", "OVERRIDDEN")}),
                note="devices 'installed' = ACCEPTED, OVERRIDDEN, WITHDRAWN* (enrolled before withdrawal); "
                     "PENDING_EXPIRED households incurred acquisition but no installation")


def wjson(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    txt = json.dumps(obj, indent=1, sort_keys=True, default=str)
    path.write_text(txt, encoding="utf-8")
    return hashlib.sha256(txt.encode()).hexdigest()


def main():
    t0 = time.time()
    P = ParamSet.load()
    rep = json.loads((COMMITTED / "reproducibility.json").read_text(encoding="utf-8"))["first_run"]
    comp = json.loads((COMMITTED / "comparison.json").read_text(encoding="utf-8"))
    rd = R.load_real(verbose=False)
    sc = CH.load_scenarios()
    run = CaptureRun(rd, log=lambda *a: print(*a, flush=True))
    net = run.adapter.network()
    hh_tariffs = T.household_cases(P)
    eng = net.txcfg[net.cfg.transformers[0].id].tariff        # Engine 1 tariff: reproduces the 11C aggregates
    hh_tariffs["ENGINE1_11C"] = T.tod_tariff("Engine 1 household ToD (Stage 11C bill definition)", eng.normal_rs_kwh,
                                             eng.solar_discount, eng.peak_premium, solar=eng.solar_hours,
                                             peak=eng.peak_hours, src="Engine 1 TariffCfg")
    u = run.unmanaged()
    base = u["base"]
    hashes, gate = {}, {}
    sec_u = {a: v[1] for a, v in u["ex"].items()}
    hashes["E1_unmanaged"] = wjson(OUT / "E1_unmanaged.json", dict(
        case="E1_unmanaged", residential=residential_aggregates(base, net), sites=site_aggregates(u["ex"], run.assets),
        nodes=node_series_json(run, sec_u, base.tx_net()), counts=None))
    # attribution rows (residential unmanaged): sites without / with the utility battery
    led = CS.Ledger("ATTR", run.date)
    ctrl, reasons, pa, _ = run.sector_decisions(led, dict(run.sc["facility_decisions"]), [])
    A = [pa[a.id] for a in run.assets]
    for label, cs, cid in (("sites_coordinated_without_battery", {x for x in ctrl if x[0] != "BESS-1"}, "E2_sites_no_bess"),
                           ("sites_coordinated_with_battery", ctrl, "E3_sites_with_bess")):
        own = {a.id: {s.name for s in a.stores if (a.id, s.name) not in cs} for a in A}
        plans, _ = CO.plan(A, "coordinated", run.city.tariff, city=run.city, background={run.cr.rnode: run.res_fc},
                           controllable=cs)
        ex = {a.id: CO.execute(a, plans[a.id], own_control=own[a.id]) for a in A}
        sec = {a: v[1] for a, v in ex.items()}
        nodes = node_series_json(run, sec, base.tx_net())
        row = CR.node_row({k: dict(node_metrics(np.asarray(v["kw"]), v["limit_kw"]), type=v["type"])
                           for k, v in nodes.items()})
        want = comp["attribution"][label]
        ok = json.loads(json.dumps(row, sort_keys=True)) == json.loads(json.dumps(want, sort_keys=True))
        gate[cid] = dict(check="attribution node rows equal results/stage11c_final/comparison.json", ok=ok)
        if not ok:
            raise HashGateError(f"{cid}: attribution rows differ from the committed Stage 11C comparison")
        hashes[cid] = wjson(OUT / f"{cid}.json", dict(case=cid, residential=residential_aggregates(base, net),
                                                     sites=site_aggregates(ex, run.assets), nodes=nodes, counts=None))
    for cid, share, fd, rq in CR.cases(sc):
        print(f"{cid}: participation {share:.0%} ...", flush=True)
        o = run.run_case(cid, share, fd, rq)
        h = CR.canon(o)
        ok = h == rep[cid]
        gate[cid] = dict(check="canonical hash equals results/stage11c_final/reproducibility.json first_run",
                         rerun=h, committed=rep[cid], ok=ok)
        if not ok:
            raise HashGateError(f"{cid}: re-run hash {h} != committed {rep[cid]}")
        cap = run.captured[cid]
        rr, ex, hrows = cap["rr"], cap["ex"], cap["hrows"]
        sec = {a: v[1] for a, v in ex.items()}
        hashes[cid] = wjson(OUT / f"{cid}.json", dict(
            case=cid, participation_share=share, residential=residential_aggregates(rr, net),
            sites=site_aggregates(ex, run.assets), nodes=node_series_json(run, sec, rr.tx_net()),
            counts=programme_counts(hrows),
            household_bills=bill_distributions(rr, base, hrows, hh_tariffs),
            withdrawn_recovery_kwh=o["residential"]["withdrawn"]["recovery_kwh"]))
        run.captured.pop(cid)
    man = dict(schema="11D-export-1", generated=time.strftime("%Y-%m-%d %H:%M"), runtime_s=round(time.time() - t0, 1),
               hash_gate=gate, files=hashes, parameter_file_sha256=P.sha256, min_cohort=MIN_COHORT,
               note="aggregates only; no per-home bills or per-home energy arrays are written (CEEW licence, Q3); "
                    "no IEX price array is written")
    (OUT / "export_manifest.json").write_text(json.dumps(man, indent=1, sort_keys=True), encoding="utf-8")
    print(json.dumps({k: v["ok"] for k, v in gate.items()}), f"{time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
