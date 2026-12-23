"""
Stage 4A: unmanaged (baseline) full-year active-power accounting for every feeder configuration.

    python tools/feeder_run.py                 # all configs in feeders/
    python tools/feeder_run.py uc_ev_mix       # one config

Writes results/feeder/<name>.json (summary, config, inventory, SHA-256 of every array, git commit) and keeps the
arrays in results/feeder_cache/<name>.npz (git-ignored: derived from CEEW meters).

ACTIVE-POWER ACCOUNTING ONLY. No voltage, losses, reactive flow or unbalance physics. No strategy or optimiser is run
(Stage 4B). Labels: households REAL (CEEW 2020 meters, repeated), EV/PV/devices MODELLED, feeder SYNTHETIC.
"""
from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from suryasetu import feeder as F  # noqa: E402
from suryasetu import realdt as R  # noqa: E402
from suryasetu.config import DT_H  # noqa: E402

OUT = ROOT / "results" / "feeder"
CACHE = ROOT / "results" / "feeder_cache"
T0 = time.time()


def sha(a):
    return hashlib.sha256(np.ascontiguousarray(a, dtype=np.float64).tobytes()).hexdigest()


def run_year(name):
    rd = R.load_real(verbose=False)
    cfg = F.FeederConfig.load(name)
    net = F.Network(cfg, rd)
    problems = net.check()
    if problems:
        raise RuntimeError(f"{name}: structural problems {problems[:5]}")
    txs = [t.id for t in cfg.transformers]
    brs = [b.id for b in cfg.branches]
    D = len(rd.dates)
    TX = np.zeros((len(txs), D, 96))
    PH = np.zeros((len(txs), 3, D, 96))
    BR = np.zeros((len(brs), D, 96))
    HEAD = np.zeros((D, 96))
    COMP = np.zeros((len(txs), 5, D))                   # daily kWh: base, pv(<0), ev, ac, pump
    bal, eng = 0.0, 0.0
    for di, d in enumerate(rd.dates):
        fd = net.day(d)
        for k, t in enumerate(txs):
            TX[k, di], PH[k, :, di] = fd.transformer[t], fd.phase[t]
            c = fd.components[t]
            COMP[k, :, di] = [c[x].sum() * DT_H for x in ("base", "pv", "ev", "ac", "pump")]
        for k, b in enumerate(brs):
            BR[k, di] = fd.branch[b]
        HEAD[di] = fd.head
        bal = max(bal, fd.balance_residual_kw())
        eng = max(eng, max(fd.engine_check_max_abs_kw.values()))
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(CACHE / f"{name}.npz", tx=TX, phase=PH, branch=BR, head=HEAD, comp=COMP,
                        dates=np.array([str(x.date()) for x in rd.dates]))
    return summarise(cfg, net, rd, TX, PH, BR, HEAD, COMP, bal, eng)


def _peak_hour(a):
    return float(np.median(a.argmax(1)) / 4)


def summarise(cfg, net, rd, TX, PH, BR, HEAD, COMP, bal, eng):
    txs = [t.id for t in cfg.transformers]
    D = TX.shape[1]
    out_tx = {}
    within_all = np.ones((D, 96), bool)
    any_over = np.zeros((D, 96), bool)
    for k, t in enumerate(cfg.transformers):
        L = F.transformer_loading(TX[k], t)
        within_all &= L <= t.capacity_limit_pu
        any_over |= L > t.capacity_limit_pu
        P = F.phase_loading(PH[k], t)                       # (3, D, 96)
        pk = L.argmax(1)
        ph_at_peak = PH[k][:, np.arange(D), pk]             # (3, D) kW at each day's transformer peak
        ratio = ph_at_peak.max(0) / np.maximum(ph_at_peak.mean(0), 1e-9)
        e = COMP[k].sum(1)
        out_tx[t.id] = dict(
            max_loading_pct=float(L.max() * 100), mean_loading_pct=float(L.mean() * 100),
            mean_daily_max_pct=float(L.max(1).mean() * 100),
            hours_above_80=F.hours_above(L, 0.8), hours_above_90=F.hours_above(L, 0.9),
            hours_above_100=F.hours_above(L, 1.0), hours_above_limit=F.hours_above(L, t.capacity_limit_pu),
            days_peak_above_limit=int((L.max(1) > t.capacity_limit_pu).sum()),
            peak_kw=float(TX[k].max()), median_peak_hour=_peak_hour(TX[k]),
            reverse_flow_hours=float((TX[k] < 0).sum() * DT_H), min_kw=float(TX[k].min()),
            phase_max_loading_pct={p: float(P[i].max() * 100) for i, p in enumerate(F.PHASES)},
            phase_peak_share_ratio_mean=float(ratio.mean()),
            energy_mwh_yr=dict(base=e[0] / 1e3, pv=e[1] / 1e3, ev=e[2] / 1e3, ac=e[3] / 1e3, pump=e[4] / 1e3,
                               net=float(TX[k].sum() * DT_H / 1e3),
                               import_=float(np.clip(TX[k], 0, None).sum() * DT_H / 1e3),
                               export=float(-np.clip(TX[k], None, 0).sum() * DT_H / 1e3)))
    U = F.head_utilisation(HEAD, cfg.feeder)
    tx_peaks = TX.max(axis=(1, 2))
    daily_coinc = HEAD.max(1) / np.maximum(TX.max(2).sum(0), 1e-9)
    head = dict(
        peak_kw=float(HEAD.max()), peak_kva=float(F.head_kva(HEAD, cfg.feeder).max()),
        capacity_kva=cfg.feeder.head_capacity_kva, max_utilisation_pct=float(U.max() * 100),
        mean_utilisation_pct=float(U.mean() * 100),
        hours_above_capacity=F.hours_above(U, 1.0), hours_above_90pct=F.hours_above(U, 0.9),
        hours_above_80pct=F.hours_above(U, 0.8), days_above_capacity=int((U.max(1) > 1).sum()),
        hours_head_over_while_all_tx_within=float(((U > 1) & within_all).sum() * DT_H),
        hours_some_tx_over_while_head_within=float(((U <= 1) & any_over).sum() * DT_H),
        median_peak_hour=_peak_hour(HEAD), reverse_flow_hours=float((HEAD < 0).sum() * DT_H),
        coincidence_factor_annual=float(HEAD.max() / tx_peaks.sum()),
        coincidence_factor_daily_mean=float(daily_coinc.mean()),
        energy_import_mwh_yr=float(np.clip(HEAD, 0, None).sum() * DT_H / 1e3),
        energy_export_mwh_yr=float(-np.clip(HEAD, None, 0).sum() * DT_H / 1e3))
    branch = {b.id: dict(peak_kw=float(BR[k].max()), transformers=cfg.transformers_under(b.id),
                         median_peak_hour=_peak_hour(BR[k])) for k, b in enumerate(cfg.branches)}
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                                capture_output=True, text=True).stdout.strip())
    return dict(
        label="SIMULATED, ACTIVE-POWER ACCOUNTING (lossless; no voltage, losses, reactive flow or unbalance). "
              "Unmanaged load. " + cfg.data_label,
        name=cfg.name, description=cfg.description, git_commit=commit, working_tree_dirty=dirty,
        days=int(D), config=cfg.to_dict(), inventory=net.inventory(), transformers=out_tx, branches=branch,
        head=head, accounting_checks=dict(max_balance_residual_kw=bal, max_engine_difference_kw=eng),
        array_sha256=dict(transformer=sha(TX), phase=sha(PH), branch=sha(BR), head=sha(HEAD)))


def main(names):
    OUT.mkdir(parents=True, exist_ok=True)
    with mp.get_context("fork").Pool(2) as pool:
        for s in pool.imap_unordered(run_year, names):
            (OUT / f"{s['name']}.json").write_text(json.dumps(s, indent=1), encoding="utf-8")
            h = s["head"]
            print(f"[{time.time() - T0:6.0f}s] {s['name']:22s} head peak {h['peak_kva']:.0f} kVA "
                  f"({h['max_utilisation_pct']:.0f}% of {h['capacity_kva']:.0f}); "
                  + "; ".join(f"{k} {v['max_loading_pct']:.0f}%" for k, v in s["transformers"].items()), flush=True)


if __name__ == "__main__":
    names = sys.argv[1:] or sorted(p.stem for p in F.FEEDER_DIR.glob("*.json"))
    main(names)
