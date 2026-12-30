"""A6 · Evening voltage drop, phase imbalance and rebound per bank (SCREENING ONLY), Surya300 banks.

    py -3 -m suryasetu.deck.lt_screen

Companion to A5 (backfeed.py), on the same radial model and the same 28 days, for the three checks the red-team panel
said were missing: active-power-only screens miss voltage drop and phase imbalance, and the planner's rebound is only
"monitored".

LT banks (ten 63/100 kVA transformers, 28 homes each), usual and with SuryaSetu:
  * Voltage drop at the far end of the trunk, balanced three-phase, active power only (same R, route factor and
    transformer resistance as A5). Flag above 5 % (A-DK-LT-01, ASSUMED screening line; CEA supply-code limits for LT
    are typically ±6 %).
  * Phase imbalance: homes are single-phase, connected in rotation R, Y, B along the trunk (A-DK-LT-02, ASSUMED; the
    real assignment is in the DISCOM's GIS). Imbalance = (max phase kW - mean) / mean at the bank, in the evening
    peak block; flag above 20 % (A-DK-LT-03, ASSUMED).
  * Rebound: blocks where the SuryaSetu load exceeds that day's usual peak (a new peak), the largest increase over
    usual outside 17:00-22:00, and the highest loading after 22:00 as % of firm kVA (pf 0.9, A-DK-LT-04).
HV banks (malls, offices, plant): rebound only, from the stored node load.

SCREENING ONLY: not a load flow, no protection model; it says where to look.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from . import backfeed as BF
from . import common as C

VERSION = "deck-ltscreen/1"
DROP_FLAG_PCT = 5.0        # A-DK-LT-01
IMB_FLAG_PCT = 20.0        # A-DK-LT-03
PF = 0.9                   # A-DK-LT-04
EVE = slice(68, 88)        # 17:00-22:00
LABEL = "SCREENING ONLY"


def _rebound(base: np.ndarray, ss: np.ndarray, firm_kva: float) -> dict:
    day_peak = base.max()
    new_peak_blocks = int((ss > day_peak + 0.5).sum())
    outside = np.r_[0:68, 88:96]
    inc = float((ss - base)[outside].max())
    late = ss[88:96].max() / PF / firm_kva * 100
    return dict(new_peak_blocks=new_peak_blocks, max_increase_kw=inc, late_loading_pct=float(late),
                peak_loading_usual_pct=float(day_peak / PF / firm_kva * 100), peak_loading_ss_pct=float(ss.max() / PF / firm_kva * 100))


def lt_day(prov, homes: pd.DataFrame, date: str, bank_xy, kva: float) -> dict:
    order, seg = BF.trunk(homes, bank_xy)
    ids = homes.site_id.to_numpy()[order]
    phase = np.arange(len(ids)) % 3
    out, nets = {}, {}
    for col, key in (("baseline_grid_kw", "usual"), ("grid_kw", "suryasetu")):
        net = np.array([prov.site_day(s, date)[col].to_numpy(float) for s in ids])        # import + / export -
        nets[key] = net.sum(axis=0)
        r = BF.rise_pct(-net, seg, kva)                                                     # negative = drop
        drop = float(max(-r.min(), 0.0))
        pb = int(nets[key][EVE].argmax()) + EVE.start
        ph = np.array([net[phase == k, pb].sum() for k in range(3)])
        imb = float((ph.max() - ph.mean()) / ph.mean() * 100) if ph.mean() > 0.5 else 0.0
        out[key] = dict(max_drop_pct=drop, drop_blocks=int((-r.min(axis=0) > DROP_FLAG_PCT).sum()), imbalance_pct=imb)
    out["rebound"] = _rebound(nets["usual"], nets["suryasetu"], kva)
    return out


def run(force: bool = False, progress=print) -> dict:
    from ..s300 import provider as PR
    prov = PR.get()
    sites, net = prov.sites(), prov.network().set_index("node_id")
    dates = [str(d)[:10] for d in prov.dates()]
    banks = net[net.level == "bank"]
    lt = banks[banks.firm_kva <= BF.LT_MAX_KVA].index.tolist()
    hv = banks[banks.firm_kva > BF.LT_MAX_KVA].index.tolist()
    inputs = dict(version=VERSION, drop_flag=DROP_FLAG_PCT, imb_flag=IMB_FLAG_PCT, pf=PF, dates=dates,
                  backfeed=BF.VERSION, package=getattr(prov, "run_id", "S300"))
    rid = C.run_id("LT", inputs)
    folder = C.RESULTS / rid
    if (folder / "statement.json").exists() and not force:
        return C.jload(folder / "statement.json")
    t, rows = time.time(), []
    for b in lt:
        hs = sites[sites.bank_id == b]
        xy = (float(hs.bank_x.iloc[0]), float(hs.bank_y.iloc[0]))
        kva = float(net.loc[b, "firm_kva"])
        for d in dates:
            x = lt_day(prov, hs, d, xy, kva)
            rows.append(dict(bank=b, level="LT", date=d, firm_kva=kva,
                             drop_usual=x["usual"]["max_drop_pct"], drop_ss=x["suryasetu"]["max_drop_pct"],
                             drop_flag_h_usual=x["usual"]["drop_blocks"] / 4, drop_flag_h_ss=x["suryasetu"]["drop_blocks"] / 4,
                             imb_usual=x["usual"]["imbalance_pct"], imb_ss=x["suryasetu"]["imbalance_pct"], **x["rebound"]))
        progress(f"[deck A6] {b}: {time.time() - t:.0f} s")
    for b in hv:
        kva = float(net.loc[b, "firm_kva"])
        for d in dates:
            st = prov.node_day_stored(b, d)
            rb = _rebound(st["baseline_kw"].to_numpy(float), st["coordinated_kw"].to_numpy(float), kva)
            rows.append(dict(bank=b, level="HV", date=d, firm_kva=kva, **rb))
    df = pd.DataFrame(rows)
    agg = dict(days=("date", "nunique"), firm_kva=("firm_kva", "first"), new_peak_blocks=("new_peak_blocks", "sum"),
               days_with_new_peak=("new_peak_blocks", lambda s: int((s > 0).sum())), max_increase_kw=("max_increase_kw", "max"),
               late_loading_max_pct=("late_loading_pct", "max"), peak_usual_pct=("peak_loading_usual_pct", "max"),
               peak_ss_pct=("peak_loading_ss_pct", "max"))
    g = df.groupby(["bank", "level"]).agg(**agg).reset_index()
    ltd = df[df.level == "LT"]
    lts = ltd.groupby("bank").agg(drop_usual=("drop_usual", "max"), drop_ss=("drop_ss", "max"),
                                  drop_flag_h_usual=("drop_flag_h_usual", "sum"), drop_flag_h_ss=("drop_flag_h_ss", "sum"),
                                  imb_usual=("imb_usual", "max"), imb_ss=("imb_ss", "max"),
                                  imb_days_flag_usual=("imb_usual", lambda s: int((s > IMB_FLAG_PCT).sum())),
                                  imb_days_flag_ss=("imb_ss", lambda s: int((s > IMB_FLAG_PCT).sum()))).reset_index()
    g = g.merge(lts, on="bank", how="left")
    tot = dict(banks=len(g), days=len(dates),
               bank_days_with_new_peak=int((df.new_peak_blocks > 0).sum()), bank_days=int(len(df)),
               max_late_loading_pct=float(df.late_loading_pct.max()),
               max_peak_usual_pct=float(df.peak_loading_usual_pct.max()), max_peak_ss_pct=float(df.peak_loading_ss_pct.max()),
               lt_max_drop_usual=float(ltd.drop_usual.max()), lt_max_drop_ss=float(ltd.drop_ss.max()),
               lt_drop_flag_h_usual=float(ltd.drop_flag_h_usual.sum()), lt_drop_flag_h_ss=float(ltd.drop_flag_h_ss.sum()),
               lt_max_imb_usual=float(ltd.imb_usual.max()), lt_max_imb_ss=float(ltd.imb_ss.max()),
               lt_mean_imb_usual=float(ltd.imb_usual.mean()), lt_mean_imb_ss=float(ltd.imb_ss.mean()))
    st = dict(run_id=rid, version=VERSION, generated=time.strftime("%Y-%m-%d %H:%M"), inputs=inputs, label=LABEL,
              banner=f"{LABEL} · SYNTHETIC SITES · indicative radial model, not a load flow; phase assignment ASSUMED",
              labels=dict(network="SYNTHETIC (Surya300 banks)", model="ASSUMED (A-DK-LT-01..04, A-DK-BF-01..03)",
                          suryasetu="SIMULATED_EXECUTION (package coordinated schedule)"),
              totals=tot, banks=g.to_dict(orient="records"), command="py -3 -m suryasetu.deck.lt_screen")
    folder.mkdir(parents=True, exist_ok=True)
    df.to_csv(folder / "bank_days.csv", index=False)
    C.jdump(folder / "statement.json", st)
    return st


def guard_hv(force: bool = False) -> dict:
    """Apply the per-bank rebound cap (suryasetu/rebound_guard.py) to every HV bank-day of the package schedule."""
    from ..s300 import provider as PR
    from .. import rebound_guard as RG
    st = run()
    folder = C.RESULTS / st["run_id"]
    if (folder / "guard.json").exists() and not force:
        return C.jload(folder / "guard.json")
    prov = PR.get()
    net = prov.network().set_index("node_id")
    rows = []
    for b in st["inputs"].get("hv", []) or [x["bank"] for x in st["banks"] if x["level"] == "HV"]:
        kva = float(net.loc[b, "firm_kva"])
        for d in st["inputs"]["dates"]:
            x = prov.node_day_stored(b, d)
            u, c = x["baseline_kw"].to_numpy(float), x["coordinated_kw"].to_numpy(float)
            g = RG.guard(u, c, kva)
            if g["blocks_over_before"]:
                rows.append(dict(bank=b, date=d, blocks_over_before=g["blocks_over_before"], blocks_over_after=g["blocks_over_after"],
                                 over_kw=round(g["peak_before_kw"] - g["cap_kw"], 2), moved_later_kwh=round(g["moved_later_kwh"], 2),
                                 unserved_kwh=round(g["unserved_kwh"], 3),
                                 evening_reduction_kept=bool(np.allclose(g["kw"][EVE], np.minimum(c[EVE], g["cap_kw"])))))
    out = dict(run_id=st["run_id"], label="SIMULATED_EXECUTION (package schedule) · ASSUMED cap (A-RG-01)", rule="no block above the usual day peak (and at most 100 % of firm kVA at pf 0.9); clipped kWh re-landed in the next blocks with headroom",
               bank_days_flagged=len(rows), bank_days_after=sum(r["blocks_over_after"] > 0 for r in rows),
               moved_later_kwh=round(sum(r["moved_later_kwh"] for r in rows), 2), unserved_kwh=round(sum(r["unserved_kwh"] for r in rows), 3), rows=rows)
    C.jdump(folder / "guard.json", out)
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    s = run(force=a.force)
    print(s["run_id"], s["totals"])
    print(guard_hv(force=a.force))
