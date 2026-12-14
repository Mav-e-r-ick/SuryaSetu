"""
City PoC (Workstream B): adapter from the city model to the accepted residential feeder engine (Engine 2, Stage 4A-4D).

The adapter does NOT re-implement anything. It calls exactly the code paths the Stage 4B comparison used
(tools/feeder_compare.run_unit):
  baseline, tariff_diverse, static_guarded, independent -> run_prototype.chain per transformer
  coordinated                                            -> feeder_opt.chain_feeder(net, d, "coordinated", shared_limits)
and adds one city mode:
  coordinated_parent -> the same call with ONE extra SharedLimit over all FDR-01 transformers: the time-of-day
                        capacity that the parent nodes (primary feeder, substation) leave for FDR-01 after the city's
                        planned non-residential loads. With no parent limit it is the 'coordinated' call itself.

Acceptance (tests/test_city_adapter.py): for the same configuration, date and seeds, every mode reproduces the
standalone Stage 4B run bit for bit (and the git-ignored Stage 4B cache, which stores nets rounded to 4 dp).

Labels: households REAL (CEEW 2020 meters, repeated: ~80 % of energy from copies), EV / PV / devices MODELLED,
feeder SYNTHETIC. Active-power accounting only.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from . import feeder as F
from . import feeder_opt as FO
from .config import BLOCKS, DT_H
from .simulate import flatten

ROOT = Path(__file__).resolve().parents[1]
MODES = ("baseline", "tariff_diverse", "static_guarded", "independent", "coordinated", "coordinated_parent")


def _prototype():
    """run_prototype (Engine 1's runner) holds the accepted per-transformer chain(); imported, not copied."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import run_prototype as P
    return P


def ev_readiness(h, r):
    """Same definition as tools/strategy_compare.ev_readiness (energy held at departure vs the morning's need)."""
    n = ready = 0
    short = 0.0
    for i, d in enumerate(flatten(h)):
        if d.kind != "ev":
            continue
        pr = d.params
        dep = pr["depart_block"]
        due = pr.get("need_due", pr["need_kwh"])
        gap = max(0.0, due - (r.dev_state[i, dep] + r.dev_kw[i, dep] * DT_H))
        n += 1
        ready += gap <= 0.01
        short += gap
    return n, ready, short


@dataclass
class ResidentialRun:
    feeder: str
    date: str
    mode: str
    tx_ids: list
    runs: list                       # per transformer (homes, inputs, RunResult)
    wall_s: float
    feeder_run: object = None        # feeder_opt.FeederRun for coordinated modes
    parent_limit: list | None = None
    extra: dict = field(default_factory=dict)

    def tx_net(self):
        return {t: np.asarray(r.net_kw, float) for t, (_, _, r) in zip(self.tx_ids, self.runs)}

    def head_net(self):
        return sum(np.asarray(r.net_kw, float) for _, _, r in self.runs)


class ResidentialFeederAdapter:
    """FDR-01 (or any Engine 2 feeder configuration) as one primary-feeder branch of the city."""

    def __init__(self, feeder_name: str, rd):
        self.name = feeder_name
        self.rd = rd
        self.cfg = F.FeederConfig.load(feeder_name)

    def network(self):
        return F.Network(F.FeederConfig.load(self.name), self.rd)

    def limits(self):
        return FO.shared_limits(self.cfg)

    def forecast_head(self, date):
        """Expected unmanaged FDR-01 head load for the city planner (kW, 96), built only from the residential
        engine's own planner inputs:
          base   the deployable persistence forecast of the non-device load (mean of the previous 7 days,
                 realdt.persistence_forecast, Stage 2-4B);
          devices each device's planner forecast as Engine 2 itself treats a NON-enrolled device in
                 feeder_opt.run_feeder_day: AC ac_baseline(device, planner temperature), otherwise b_fc if the
                 device has one, else its baseline profile (as Engine 2 does; EV sessions are modelled).
        The planner temperature is the day's temperature, Engine 2's convention."""
        from . import realdt as R
        from .twin import ac_baseline, ac_warm_start
        net = self.network()
        d = pd.Timestamp(date)
        tot = np.zeros(BLOCKS)
        for t in net.cfg.transformers:
            dt = net.dt[t.id]
            homes, act = dt.day(d)
            tot += R.persistence_forecast(dt, d)
            for dv in flatten(homes):
                if dv.kind == "ac" and not dv.params.get("svc"):
                    tot += ac_baseline(dv, act.temp, ac_warm_start(dv, act.temp))[0]
                else:
                    tot += np.asarray(dv.params.get("b_fc", dv.baseline_kw), float)
        return tot

    def run(self, date, mode, parent_limit_kw=None, net=None, supply=None, household_policy=None):
        """supply: Stage 11B, optional {transformer id: boolean (96,)} supply availability on the measured day
        (None = the accepted behaviour, bit for bit).
        household_policy: Stage 11C, optional callable (transformer id, day, homes) -> dict(enrolled=..., [overrides])
        passed to Engine 2 as its existing household hook, which chain_feeder applies on EVERY chained day (warm-up
        days and the measured day), so enrolment and standing customer settings are consistent across the warm-up.
        Coordinated modes only. None = the accepted behaviour, bit for bit."""
        if mode not in MODES:
            raise ValueError(mode)
        if household_policy is not None and mode not in ("coordinated", "coordinated_parent"):
            raise ValueError("household_policy applies to the coordinated modes only")
        import time
        t0 = time.time()
        d = pd.Timestamp(date)
        net = net or self.network()
        tids = [t.id for t in net.cfg.transformers]
        fr, pl = None, None
        if mode in ("coordinated", "coordinated_parent"):
            lim = FO.shared_limits(net.cfg)
            if mode == "coordinated_parent" and parent_limit_kw is not None:
                pl = np.asarray(parent_limit_kw, float)
                if pl.shape != (BLOCKS,):
                    raise ValueError("parent limit must have 96 values")
                head = net.cfg.head_limit_kw()
                if (pl < head - 1e-9).any():           # only a genuinely tighter parent limit is added
                    lim = lim + [FO.SharedLimit(f"parent:{net.cfg.feeder.id}", tuple(range(len(tids))), head,
                                                float(net.cfg.feeder.head_capacity_kva),
                                                float(net.cfg.feeder.head_power_factor),
                                                limit_kw_t=tuple(float(x) for x in pl))]
                else:
                    pl = None
            kw = {} if household_policy is None else dict(household_fn=household_policy)
            runs, fr = FO.chain_feeder(net, d, "coordinated", lim, supply=supply, **kw)
        else:
            P = _prototype()
            runs = []
            for t in tids:
                dt, cfg, sc = net.dt[t], net.txcfg[t], net.scen[t]
                enrol = sc.enrol_fn(dt)
                sp = None if supply is None else supply.get(t)
                kw = {} if sp is None else dict(supply=sp)
                if mode == "baseline":
                    runs.append(P.chain(d, "baseline", dtx=dt, cfg=cfg, enrol=None, **kw))
                elif mode == "independent":
                    runs.append(P.chain(d, "suryasetu", dtx=dt, cfg=cfg, enrol=enrol, **kw))
                else:
                    runs.append(P.chain(d, mode, dtx=dt, cfg=cfg, enrol=enrol, **kw))
        return ResidentialRun(self.name, str(d.date()), mode, tids, runs, time.time() - t0, fr,
                              None if pl is None else pl.tolist())

    def outcomes(self, rr: ResidentialRun, base: ResidentialRun):
        """Customer outcomes of one run against the unmanaged run of the same inputs: EV readiness, AC comfort,
        and the household ToD-bill change per home with flexible devices (Engine 1's definition: worse off if the
        bill rises by more than Rs 0.01/day; materially if by more than Rs 1/day)."""
        P = _prototype()
        net = self.network()
        ev_n = ev_ready = 0
        ev_short = 0.0
        warm = 0.0
        delta = []
        for t, (h, a, r), (hb, ab, rb) in zip(rr.tx_ids, rr.runs, base.runs):
            n, k, s = ev_readiness(h, r)
            ev_n += n
            ev_ready += k
            ev_short += s
            cfg = net.txcfg[t]
            m = P.day_metrics(cfg, h, a, r, base=rb)
            mb = P.day_metrics(cfg, hb, ab, rb)
            warm += m["warm_k_hours"]
            flex = [x.idx for x in h if x.devices]
            delta += list(np.asarray(m["bills"])[flex] - np.asarray(mb["bills"])[flex])
        dlt = np.asarray(delta, float)
        hist_edges = [-1e9, -5, -1, -0.01, 0.01, 1, 5, 1e9]
        return dict(ev_n=int(ev_n), ev_ready=int(ev_ready), ev_short_kwh=float(ev_short),
                    ac_warm_k_hours=float(warm),
                    homes_with_devices=int(dlt.size),
                    bill_change_rs_day=dict(mean=float(dlt.mean()) if dlt.size else 0.0,
                                            median=float(np.median(dlt)) if dlt.size else 0.0,
                                            p05=float(np.percentile(dlt, 5)) if dlt.size else 0.0,
                                            p95=float(np.percentile(dlt, 95)) if dlt.size else 0.0,
                                            max=float(dlt.max()) if dlt.size else 0.0),
                    worse_off=int((dlt > 0.01).sum()), worse_off_material=int((dlt > 1.0).sum()),
                    better_off=int((dlt < -0.01).sum()),
                    bill_change_histogram=dict(edges=["<-5", "-5..-1", "-1..-0.01", "~0", "0.01..1", "1..5", ">5"],
                                               counts=np.histogram(dlt, hist_edges)[0].tolist()))
