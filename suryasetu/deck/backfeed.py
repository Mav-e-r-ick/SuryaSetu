"""A5 · Rooftop backfeed and voltage screen (SCREENING ONLY), Surya300 PV on the LT and HV banks.

    py -3 -m suryasetu.deck.backfeed

SCREENING ONLY: an indicative radial calculation to say where to look, not a load flow, not a hosting-capacity study.

LT banks (the ten 63/100 kVA distribution transformers with 28 homes each): every home's net grid kW from the package
(`provider.site_day`: `baseline_grid_kw` usual, `grid_kw` with SuryaSetu; negative = export) feeds one radial trunk.
Homes are ordered by distance from their bank; segment k runs from home k-1 to home k, its length the extra straight-
line distance times a route factor. Voltage rise relative to the LT busbar, balanced three-phase, active power only:
    rise_k (%) = 100 * sum_{i<=k} R * L_i * P_i / V_LL^2   (P_i = net export flowing through segment i)
plus the transformer's own rise for reverse flow, R% * P_reverse / S_rated (A-DK-BF-01..03).
Flags: reverse flow (bank net < 0); indicative rise above 3 % (A-DK-BF-04).

HV banks (malls, offices, plant): reverse flow from the stored node load only (`provider.node_day_stored`); no voltage.
"""
from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd

from . import common as C

VERSION = "deck-backfeed/1"
V_LL = 415.0
R_OHM_KM = 0.77            # A-DK-BF-01: LT ABC 3x50 mm2 Al at 70 C
ROUTE = 1.3                # A-DK-BF-02
TX_R_PCT = 1.5             # A-DK-BF-03: distribution transformer resistance, % on its rating
RISE_FLAG_PCT = 3.0        # A-DK-BF-04
LT_MAX_KVA = 250.0
LABEL = "SCREENING ONLY"


def trunk(homes: pd.DataFrame, bank_xy) -> tuple[np.ndarray, np.ndarray]:
    """Order of homes along the radial and each segment's length (km)."""
    d = np.hypot(homes.x_km.to_numpy() - bank_xy[0], homes.y_km.to_numpy() - bank_xy[1])
    order = np.argsort(d)
    seg = np.diff(np.r_[0.0, d[order]]) * ROUTE
    return order, seg


def rise_pct(export_kw: np.ndarray, seg_km: np.ndarray, bank_kva: float) -> np.ndarray:
    """export_kw: (homes in trunk order, 96) net export (+) or import (-). Returns (homes, 96) rise in % of V_LL."""
    flow = np.cumsum(export_kw[::-1], axis=0)[::-1]                      # kW through segment k = homes k.. end
    drop = (R_OHM_KM * seg_km[:, None] * flow * 1000.0) / V_LL ** 2 * 100.0
    tx = TX_R_PCT * flow[0].clip(min=0) / bank_kva                       # reverse flow through the transformer
    return np.cumsum(drop, axis=0) + tx[None, :]


def lt_bank_day(prov, bank: str, homes: pd.DataFrame, date: str, bank_xy, bank_kva: float) -> dict:
    order, seg = trunk(homes, bank_xy)
    ids = homes.site_id.to_numpy()[order]
    out = {}
    for col, key in (("baseline_grid_kw", "usual"), ("grid_kw", "suryasetu")):
        net = np.array([prov.site_day(s, date)[col].to_numpy(float) for s in ids])     # import + / export -
        exp = -net
        r = rise_pct(exp, seg, bank_kva)
        bank_net = net.sum(axis=0)
        out[key] = dict(bank_net_kw=bank_net.round(2), reverse_blocks=int((bank_net < 0).sum()),
                        max_reverse_kw=float(max(-bank_net.min(), 0.0)), reverse_kwh=float(np.clip(-bank_net, 0, None).sum() * 0.25),
                        max_rise_pct=float(r.max()), rise_blocks=int((r.max(axis=0) > RISE_FLAG_PCT).sum()),
                        far_end_rise_pct=r[-1].round(3), worst_home=str(ids[int(r.max(axis=1).argmax())]))
    return out


def run(force: bool = False, progress=print) -> dict:
    from ..s300 import provider as PR
    prov = PR.get()
    sites, net = prov.sites(), prov.network().set_index("node_id")
    dates = [str(d)[:10] for d in prov.dates()]
    banks = net[net.level == "bank"]
    lt = banks[banks.firm_kva <= LT_MAX_KVA].index.tolist()
    hv = banks[banks.firm_kva > LT_MAX_KVA].index.tolist()
    inputs = dict(version=VERSION, v=V_LL, r=R_OHM_KM, route=ROUTE, tx_r=TX_R_PCT, flag=RISE_FLAG_PCT, dates=dates,
                  package=getattr(prov, "run_id", "S300"))
    rid = C.run_id("BF", inputs)
    folder = C.RESULTS / rid
    if (folder / "statement.json").exists() and not force:
        return C.jload(folder / "statement.json")
    t = time.time()
    rows, heat_rev, heat_rise = [], {}, {}
    for b in lt:
        hs = sites[sites.bank_id == b]
        xy = (float(hs.bank_x.iloc[0]), float(hs.bank_y.iloc[0]))
        hr_rev = np.zeros((2, 24)); hr_rise = np.zeros((2, 24))
        for d in dates:
            x = lt_bank_day(prov, b, hs, d, xy, float(net.loc[b, "firm_kva"]))
            for k, (mode, v) in enumerate(x.items()):
                rev = np.clip(-v["bank_net_kw"], 0, None).reshape(24, 4).max(axis=1)
                hr_rev[k] = np.maximum(hr_rev[k], rev)
                hr_rise[k] = np.maximum(hr_rise[k], v["far_end_rise_pct"].reshape(24, 4).max(axis=1))
                rows.append(dict(bank=b, level="LT", date=d, mode=mode, homes=len(hs), pv_homes=int((hs.dc_kwp > 0).sum()),
                                 pv_kwp=float(hs.dc_kwp.sum()), firm_kva=float(net.loc[b, "firm_kva"]),
                                 reverse_hours=v["reverse_blocks"] / 4, max_reverse_kw=v["max_reverse_kw"], reverse_kwh=v["reverse_kwh"],
                                 max_rise_pct=v["max_rise_pct"], rise_flag_hours=v["rise_blocks"] / 4, worst_home=v["worst_home"]))
        heat_rev[b] = dict(usual=hr_rev[0].round(2).tolist(), suryasetu=hr_rev[1].round(2).tolist())
        heat_rise[b] = dict(usual=hr_rise[0].round(3).tolist(), suryasetu=hr_rise[1].round(3).tolist())
        progress(f"[deck A5] {b}: {time.time() - t:.0f} s")
    for b in hv:
        hr = np.zeros(24)
        for d in dates:
            st = prov.node_day_stored(b, d)
            for mode, col in (("usual", "baseline_kw"), ("suryasetu", "coordinated_kw")):
                v = st[col].to_numpy(float)
                if mode == "usual":
                    hr = np.maximum(hr, np.clip(-v, 0, None).reshape(24, 4).max(axis=1))
                rows.append(dict(bank=b, level="HV", date=d, mode=mode, homes=int((sites.bank_id == b).sum()), pv_homes=None,
                                 pv_kwp=float(sites[sites.bank_id == b].dc_kwp.sum()), firm_kva=float(net.loc[b, "firm_kva"]),
                                 reverse_hours=float((v < 0).sum() / 4), max_reverse_kw=float(max(-v.min(), 0.0)),
                                 reverse_kwh=float(np.clip(-v, 0, None).sum() * 0.25), max_rise_pct=None, rise_flag_hours=None, worst_home=None))
        heat_rev[b] = dict(usual=hr.round(2).tolist())
    df = pd.DataFrame(rows)
    g = df.groupby(["bank", "level", "mode"]).agg(days=("date", "nunique"), pv_kwp=("pv_kwp", "first"), firm_kva=("firm_kva", "first"),
                                                 days_reverse=("reverse_hours", lambda s: int((s > 0).sum())),
                                                 reverse_hours=("reverse_hours", "sum"), max_reverse_kw=("max_reverse_kw", "max"),
                                                 reverse_kwh=("reverse_kwh", "sum"), max_rise_pct=("max_rise_pct", "max"),
                                                 rise_flag_hours=("rise_flag_hours", "sum")).reset_index()
    flags = []
    for _, r in g[g["mode"] == "usual"].iterrows():
        if r.days_reverse:
            flags.append(dict(bank=r.bank, kind="reverse flow", severity="info" if r.max_reverse_kw < 0.2 * r.firm_kva else "check",
                              text=f"reverse flow on {r.days_reverse} of {r.days} days, up to {r.max_reverse_kw:,.0f} kW ({r.max_reverse_kw / r.firm_kva * 100:.0f} % of firm)"))
        if r.level == "LT" and (r.rise_flag_hours or 0) > 0:
            flags.append(dict(bank=r.bank, kind="voltage rise", severity="check",
                              text=f"indicative rise above {RISE_FLAG_PCT:.0f} % for {r.rise_flag_hours:.1f} h, up to {r.max_rise_pct:.2f} %"))
    st = dict(run_id=rid, version=VERSION, generated=time.strftime("%Y-%m-%d %H:%M"), inputs=inputs, label=LABEL,
              banner=f"{LABEL} · SYNTHETIC SITES AND PV · indicative radial model, not a load flow",
              labels=dict(pv="SYNTHETIC (Surya300 package PV)", network="SYNTHETIC (Surya300 banks)", model="ASSUMED (A-DK-BF-01..04)",
                          suryasetu="SIMULATED_EXECUTION (package coordinated schedule)"),
              banks=g.to_dict(orient="records"), flags=flags, heat=dict(reverse_kw=heat_rev, far_end_rise_pct=heat_rise),
              lt_banks=lt, hv_banks=hv, command="py -3 -m suryasetu.deck.backfeed")
    folder.mkdir(parents=True, exist_ok=True)
    df.to_csv(folder / "bank_days.csv", index=False)
    C.jdump(folder / "statement.json", st)
    from . import reports
    reports.backfeed(st)
    return st


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true")
    st = run(ap.parse_args(argv).force)
    print(f"{st['run_id']} ({LABEL}): {len(st['flags'])} flags")


if __name__ == "__main__":
    main()
