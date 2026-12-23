"""Record the outputs of the pre-WP1 bill helpers on seeded random inputs (tests/fixtures/legacy_bill_cases.json).

Run once BEFORE routing product/tariff.py, platform/balance.py and econ/tariffs.py through suryasetu/tariff/engine.py;
tests/test_tariff_engine.py then checks that the routed helpers reproduce every recorded value.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from suryasetu.econ import tariffs as ET  # noqa: E402
from suryasetu.platform import balance as BAL  # noqa: E402
from suryasetu.product import tariff as TF  # noqa: E402

OUT = ROOT / "tests" / "fixtures" / "legacy_bill_cases.json"


def product_tariffs(rng):
    out = []
    for kind in ("flat", "tod", "slab", "custom"):
        for scheme in ("none", "net_metering", "net_billing", "gross"):
            t = dict(kind=kind, name=f"{kind}-{scheme}", fixed_inr_month=float(rng.choice([0, 150, 2500])),
                     export=dict(scheme=scheme, rate=float(rng.choice([0, 2.5, 3.1]))))
            if kind == "flat":
                t["flat_rate"] = float(rng.uniform(4, 10))
            elif kind in ("tod", "custom"):
                cuts = sorted(rng.choice(np.arange(1, 24), size=3, replace=False).tolist())
                edges = [0] + cuts + [24]
                t["blocks"] = [dict(start=edges[i], end=edges[i + 1], rate=float(rng.uniform(3, 12))) for i in range(4)]
            else:
                t["slabs"] = [dict(upto_kwh=100, rate=3.5), dict(upto_kwh=300, rate=6.0), dict(upto_kwh=None, rate=8.5)]
            basis = str(rng.choice(["kW", "kVA"]))
            t["demand"] = dict(basis=basis, rate_inr_month=float(rng.choice([0, 250, 400])),
                               contract_kw=float(rng.choice([0, 50, 120])) or None, floor_pct=float(rng.choice([0, 75])))
            t["power_factor"] = dict(pf=None if rng.random() < .4 else float(rng.uniform(.8, 1)), threshold=.9, penalty_pct=2.0,
                                     incentive_threshold=.95, incentive_pct=1.0)
            out.append(TF.validate(t))
    return out


def main():
    rng = np.random.default_rng(20261223)
    cases = dict(product=[], platform_day=[], platform_month=[], econ=[])
    for t in product_tariffs(rng):
        for days in (1, 2):
            n = 96 * days
            load = rng.gamma(2, 20, n)
            pv = np.clip(np.tile(np.sin(np.linspace(0, np.pi, 96)) * rng.uniform(0, 80), days) - rng.uniform(0, 5, n), 0, None)
            with_net = rng.random() < .3
            net = (load - pv - rng.uniform(-5, 5, n)) if with_net else None
            r = TF.bill(t, load, pv, net_kw=net)
            cases["product"].append(dict(tariff=t, load=load.tolist(), pv=pv.tolist(), net=None if net is None else net.tolist(), out=r))
    for tid, t in BAL._tariffs().items():
        for _ in range(3):
            imp = rng.gamma(2, 1.5, 96)
            exp = np.clip(rng.normal(0, 1, 96), 0, None)
            load = imp + rng.uniform(0, 1, 96)
            pv = exp + rng.uniform(0, 1, 96)
            mk = float(rng.choice([80, 250, 600]))
            ck = float(rng.choice([2, 5, 40]))
            mdk = None if rng.random() < .5 else float(rng.uniform(1, 20))
            try:
                r = BAL.settle_day(imp, exp, t, mk, ck, max_demand_kva=mdk, pv_kw=pv, load_kw=load)
            except ValueError as e:
                r = dict(error=str(e))
            cases["platform_day"].append(dict(tid=tid, imp=imp.tolist(), exp=exp.tolist(), load=load.tolist(), pv=pv.tolist(),
                                              monthly_kwh=mk, connected_kw=ck, md=mdk, out=r))
            ik, ek = float(rng.uniform(20, 900)), float(rng.uniform(0, 400))
            md2 = float(rng.uniform(0, 30))
            r2 = BAL.monthly_bill(t, ik, ek, ck, md2)
            cases["platform_month"].append(dict(tid=tid, import_kwh=ik, export_kwh=ek, connected_kw=ck, md=md2, out=r2))
    for _ in range(5):
        rt = ET.tod_tariff("t", float(rng.uniform(4, 9)), float(rng.uniform(0, 2)), float(rng.uniform(0, 3)))
        kw = rng.gamma(2, 3, 96)
        cases["econ"].append(dict(rate=rt.rate.tolist(), kw=kw.tolist(), out=rt.bill(kw)))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(cases), encoding="utf-8")
    print({k: len(v) for k, v in cases.items()}, "->", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
