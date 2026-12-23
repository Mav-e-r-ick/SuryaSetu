"""
City PoC acceptance check: the FDR-01 adapter reproduces the standalone Engine 2 (Stage 4B) runs bit for bit.
    python tools/city_adapter_check.py [feeder] [date]      (default s4b_head_tight 2020-06-20, a binding stress day)
Compares each adapter mode with (a) the Stage 4B cache (git-ignored; nets stored rounded to 4 dp) and (b) a direct
call of the same engine function at full precision. Writes results/city/adapter_check.json (no household data).
"""
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from suryasetu import feeder as F, feeder_opt as FO, realdt as R          # noqa: E402
from suryasetu.city_adapter import ResidentialFeederAdapter, _prototype  # noqa: E402

name = sys.argv[1] if len(sys.argv) > 1 else "s4b_head_tight"
date = sys.argv[2] if len(sys.argv) > 2 else "2020-06-20"
rd = R.load_real(verbose=False)
ad = ResidentialFeederAdapter(name, rd)
cache = None
for f in sorted((ROOT / "results" / "feeder_opt_cache").glob(f"*_{date}.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    if name in d.get("scenarios", []) and not f.name.startswith("oracle"):
        cache = d
out = dict(feeder=name, date=date, commit=subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                                         text=True).stdout.strip(), modes={})
P = _prototype()
for m in ("baseline", "tariff_diverse", "static_guarded", "coordinated"):
    t = time.time()
    rr = ad.run(date, m)
    net = F.Network(F.FeederConfig.load(name), rd)
    if m == "coordinated":
        runs, _ = FO.chain_feeder(net, pd.Timestamp(date), "coordinated", FO.shared_limits(net.cfg))
    else:
        runs = [P.chain(pd.Timestamp(date), m, dtx=net.dt[t_], cfg=net.txcfg[t_],
                        enrol=None if m == "baseline" else net.scen[t_].enrol_fn(net.dt[t_])) for t_ in rr.tx_ids]
    direct = all(np.array_equal(np.asarray(r.net_kw), rr.tx_net()[k]) and np.array_equal(r.dev_kw, a[2].dev_kw)
                 for (_, _, r), k, a in zip(runs, rr.tx_ids, rr.runs))
    rec = dict(direct_full_precision_identical=bool(direct), head_peak_kw=float(rr.head_net().max()),
               wall_s=round(time.time() - t, 1))
    if cache:
        src = cache["coordinated"][name]["tx"] if m == "coordinated" else cache["strategies"][m]
        rec["stage4b_cache_identical_4dp"] = all(np.array_equal(np.round(rr.tx_net()[k], 4), np.asarray(src[k]["net"]))
                                                 for k in rr.tx_ids)
    out["modes"][m] = rec
    print(m, rec, flush=True)
out["pass"] = all(v["direct_full_precision_identical"] and v.get("stage4b_cache_identical_4dp", True)
                  for v in out["modes"].values())
(ROOT / "results" / "city").mkdir(parents=True, exist_ok=True)
(ROOT / "results" / "city" / "adapter_check.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print("PASS" if out["pass"] else "FAIL")
