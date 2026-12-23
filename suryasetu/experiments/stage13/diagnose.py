"""
Stage 13 step A: network feasibility diagnostic for the full-site synthetic network.

Answers, from the actual topology and limits (no rating raised, no demand removed, no constraint relaxed):
  which asset overloads and when; which scheduled resources sit downstream of it; whether BESS-1 is electrically able
  to help; the minimum overload any supported configuration can reach (the LP's own network stage); the residential
  participation needed for zero overload; the device kinds that matter; the asset rating at which an ASSUMED upgrade
  scenario would be feasible; and the hospital restoration check (kept separate from normal operation).

Run:  python -m suryasetu.experiments.stage13.diagnose   -> results/stage13/feasibility_diagnostic.json
"""
from __future__ import annotations

import copy
import json
import time
from pathlib import Path

import numpy as np

from suryasetu.experiments.fullsite import engine as EN
from suryasetu.experiments.stage11e import cityopt as CX
from suryasetu.feeder_opt import _solve

from . import feasible as FS

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "results/stage13/feasibility_diagnostic.json"


def min_violation(ctx, cfg):
    """Network stage only: the least total overload (kWh) any schedule of this configuration's resources can reach."""
    cfg = EN.validate(cfg)
    lims = EN.scaled_limits(ctx, cfg)
    inp, players, _f, base_inv = EN.scenario_inputs(ctx, cfg)
    if not players:
        base = CX.CityProblem(inp, []).solve("unmanaged")[0]
        return float(sum(np.clip(np.abs(base["flows"][a]) - L, 0, None).sum() * CX.DT_H for a, L in lims.items()))
    pr = FS.FeasibleProblem(inp, players, limits=lims, wear_rs_kwh=ctx.wear, store_adder=EN._widen_adder(base_inv))
    vi = pr._viol_idx()
    if not vi.size:
        return 0.0
    c = np.zeros(pr.lp.n)
    c[vi] = CX.DT_H
    r = _solve(pr.lp, c)
    if r.status != 0:
        raise CX.OptError(r.message)
    return float(r.fun)


def _with(cfg, res_pct=None, devices=None, network=None):
    c = copy.deepcopy(cfg)
    if res_pct is not None:
        c["segments"]["residential"]["participation_pct"] = res_pct
    if devices is not None:
        c["segments"]["residential"]["devices"] = devices
    if network is not None:
        c["network"] = network
    return c


def threshold(fn, lo, hi, tol_kwh=FS.TOL_KWH):
    """Smallest integer x in [lo, hi] with fn(x) <= tol (fn non-increasing), or None."""
    if fn(hi) > tol_kwh:
        return None
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if fn(mid) <= tol_kwh:
            hi = mid
        else:
            lo = mid
    return hi


def run(ctx=None, cfg=None):
    t0 = time.time()
    ctx = ctx or EN.Context()
    cfg = EN.validate(cfg or EN.PRESETS["base_mixed"])
    net = ctx.inp.net
    o = EN.run(ctx, dict(cfg, mode="feasibility_first"))
    p = o["plan"]
    base_cfg = EN.validate(cfg)
    inp, _pl, _f, _b = EN.scenario_inputs(ctx, base_cfg)
    base = CX.CityProblem(inp, []).solve("unmanaged")[0]
    hourly = lambda x: [round(float(np.mean(x[h * 4:(h + 1) * 4])), 1) for h in range(24)]
    assets = {}
    for a, L in ctx.lims.items():
        ex = np.abs(base["flows"][a]) - L
        if (ex > FS.TOL_KW).any():
            bad = np.flatnonzero(ex > FS.TOL_KW)
            assets[a] = dict(limit_kw=L, unmanaged_peak_kw=float(np.abs(base["flows"][a]).max()),
                             unmanaged_overload_kwh=float(np.clip(ex, 0, None).sum() * CX.DT_H),
                             unmanaged_intervals=[f"{t // 4:02d}:{(t % 4) * 15:02d}" for t in bad],
                             unmanaged_ranges=_ranges(ex > FS.TOL_KW),
                             unmanaged_hourly_kw=hourly(base["flows"][a]),
                             path_to_root=net.path_to_root(a),
                             downstream=[d for d in net.descendants(a)],
                             bess_downstream="BESS-1" in net.descendants(a),
                             bess_path=net.path_to_root("BESS-1"),
                             upgrade_ratio_for_unmanaged=float(np.abs(base["flows"][a]).max() / L))
    res_pct = cfg["segments"]["residential"]["participation_pct"]
    mv = lambda pct, dev=None, nw=None: min_violation(ctx, _with(cfg, pct, dev, nw))
    alldev = dict(ac=True, pump=True, ev=True)
    part = {p_: mv(p_) for p_ in (0, 20, 40, 60, 80, 85, 87, 88, 90, 100)}
    thr = threshold(lambda x: mv(x), 0, 100)
    kinds = {}
    for k in ("ac", "pump", "ev"):
        d = dict(alldev, **{k: False})
        kinds[f"without_{k}"] = mv(100, d)
    up = {}
    for a in assets:
        up[a] = dict(
            at_current_participation=threshold(lambda s: mv(res_pct, None, dict(limit_scale_pct=s, scope=a)), 100, 150),
            unmanaged=float(np.ceil(assets[a]["upgrade_ratio_for_unmanaged"] * 100)))
    # restoration (separate) at the threshold configuration
    from suryasetu.experiments.fullsite import studio as ST
    restoration = {}
    for label, pct in (("current", res_pct), ("threshold", thr)):
        if pct is None:
            continue
        oo = EN.run(ctx, _with(dict(cfg, mode="feasibility_first"), pct))
        oo["run_id"] = EN.config_hash(EN.validate(_with(dict(cfg, mode="feasibility_first"), pct)))
        rr = ST.reliability(ctx, oo)["tie_transfer"]
        restoration[label] = {k: dict(unmanaged=v["unmanaged"]["feasible"], optimised=v["optimised"]["feasible"],
                                      healthy_feeder_excess_kw=v["optimised"]["max_excess_kw"]["healthy_feeder"])
                              for k, v in rr.items()}
    cls = classify(p, thr, kinds, up, assets)
    out = dict(
        generated="results of suryasetu.experiments.stage13.diagnose.run (synthetic network; not TPDDL topology)",
        config=cfg, overloaded_unmanaged=assets, current_plan=dict(status=p["status"], network=p["network"]),
        min_overload_by_residential_participation_pct={str(k): v for k, v in part.items()},
        residential_participation_threshold_pct=thr,
        min_overload_at_100pct_without_kind=kinds,
        assumed_upgrade_threshold_pct=up, restoration=restoration, classification=cls,
        runtime_s=time.time() - t0)
    return out


def _ranges(mask):
    from .household import _ranges as R
    return R(mask)


def classify(plan, thr, kinds, up, assets):
    ev = []
    if plan["status"] == "FEASIBLE":
        return dict(code="A", name="Solvable through better scheduling of existing flexibility",
                    evidence=["the feasibility-first LP reaches zero overload with the configured participation"])
    for a, r in assets.items():
        ev.append(f"{a} overloads in the UNMANAGED case ({r['unmanaged_overload_kwh']:.1f} kWh, peak "
                  f"{r['unmanaged_peak_kw']:.0f} kW vs {r['limit_kw']:.1f} kW) in {len(r['unmanaged_intervals'])} "
                  f"intervals: {', '.join(r['unmanaged_ranges'])} (night: the late-evening tail and after midnight)")
        if not r["bess_downstream"]:
            ev.append(f"BESS-1 sits on {' -> '.join(r['bess_path'][1:4])}, not below {a}: it cannot relieve {a} (not C)")
    ev.append(f"at the configured participation the least possible overload is "
              f"{plan['network']['total_overload_kwh']:.1f} kWh (the LP's own network stage), so better scheduling alone "
              f"is not enough (not A)")
    if thr is not None:
        ev.append(f"with {thr} % of eligible households enrolled (AC, pump, EV) the least overload is zero (B)")
        ev.append("without household AC or EV, even 100 % participation leaves "
                  f"{kinds['without_ac']:.1f} / {kinds['without_ev']:.1f} kWh; pumps are not needed "
                  f"({kinds['without_pump']:.3f} kWh without them)")
    for a, u in up.items():
        if u["at_current_participation"]:
            ev.append(f"alternatively an ASSUMED upgrade of {a} to {u['at_current_participation']} % of its rating is "
                      f"feasible at the configured participation ({u['unmanaged']:.0f} % with no flexibility) (D)")
    return dict(code="B" if thr is not None else "D", secondary="D",
                name="Solvable only with additional confirmed resources (primary); network upgrade is the alternative",
                evidence=ev)


def main():
    out = run()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(EN.public(out), indent=1), encoding="utf-8")
    print(json.dumps(out["classification"], indent=1))
    print(OUT)


if __name__ == "__main__":
    main()
