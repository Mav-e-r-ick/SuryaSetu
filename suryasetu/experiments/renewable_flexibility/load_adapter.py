"""
Benchmark transformer inputs from the EXISTING Engine 2 residential model (read-only use; nothing is changed).

`realdt.build(rd, Config(), 150)` builds the 150-home, 250 kVA transformer whose rating and home count come from the
original deck (`config.py` [DECK]); households are the 84 CEEW Uttar Pradesh meters (cycle assignment, seed 4417),
EVs and rooftop PV are modelled shares. On 2020-06-20 its net peak is ~112 kW (00:00), not the deck's 180 kW evening
peak - so two benchmarks are kept apart:

  EXISTING_ENGINE_RESULT        the engine's 150-home DT exactly as built
  NORMALISED_150_HOME_BENCHMARK the same homes and devices; each home's non-flexible own load scaled by one factor so
                                that the evening (18-23) unmanaged peak equals 180 kW (SYNTHETIC; explicit factor)

Per-home quantities stay in memory (CEEW licence); only aggregates leave this module.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import BLOCKS, DT_H

SIM_DATE = "2020-06-20"
PF_FALLBACK = 0.80                 # config.TransformerCfg.power_factor [ASSUME]: 250 kVA -> 200 kW
RATING_KVA = 250.0
TARGET_EVENING_PEAK_KW = 180.0


@dataclass
class Benchmark:
    name: str
    n_homes: int
    fixed_kw: np.ndarray            # non-flexible load (own load - PV, plus devices not enrolled), 96
    devices: list                   # dicts: kind, home, p_max, base_kw(96), params
    own_by_home: np.ndarray         # (homes, 96) IN MEMORY ONLY (bill distribution)
    scale: float
    rating_kw: float
    meta: dict

    def baseline_import(self):
        return self.fixed_kw + sum(d["base_kw"] for d in self.devices)


def _devices(homes):
    from suryasetu.simulate import flatten
    out = []
    for d in flatten(homes):
        out.append(dict(kind=d.kind, home=int(d.home), p_max=float(d.p_max),
                        base_kw=np.asarray(d.baseline_kw, float).copy(), params=dict(d.params)))
    return out


def build_existing(rd=None, date=SIM_DATE):
    from suryasetu import realdt as R
    from suryasetu.config import Config
    rd = rd or R.load_real(verbose=False)
    cfg = Config()
    n_homes = cfg.fleet.homes
    dt = R.build(rd, cfg, n_homes)
    homes, inp = dt.day(date)
    devs = _devices(homes)
    own = np.asarray(inp.base_kw, float) - np.asarray(inp.solar_kw, float)
    fixed = own.sum(0)
    rating, pf = cfg.dt.rating_kva, cfg.dt.power_factor
    meta = dict(source="Engine 2 realdt.build(rd, Config(), 150) - existing model, unchanged",
                rating_kva_deck=rating, homes_deck=n_homes, pf_assumed=pf, rating_kw=rating * pf, date=date,
                meters="84 CEEW Mathura/Bareilly meters (Uttar Pradesh, 2020), cycle assignment",
                temp_max_c=float(np.max(inp.temp)), evidence="EXISTING_ENGINE_RESULT")
    return Benchmark("EXISTING_ENGINE_RESULT", len(homes), fixed, devs, own, 1.0, rating * pf, meta), rd


def normalise(b: Benchmark, target=TARGET_EVENING_PEAK_KW, window=(72, 92)):
    """Scale every home's non-flexible own load by one factor k so the unmanaged evening peak equals `target`."""
    dev = sum(d["base_kw"] for d in b.devices)
    lo, hi = 0.1, 20.0
    for _ in range(80):
        k = 0.5 * (lo + hi)
        pk = (b.fixed_kw * k + dev)[window[0]:window[1]].max()
        lo, hi = (k, hi) if pk < target else (lo, k)
    k = 0.5 * (lo + hi)
    meta = dict(b.meta, evidence="NORMALISED_150_HOME_BENCHMARK", own_load_scale=k,
                note="SYNTHETIC: non-flexible own load scaled to reach the deck's 180 kW evening peak; flexible devices "
                     "and their physics unchanged; not the same physical asset as the engine DT")
    return Benchmark("NORMALISED_150_HOME_BENCHMARK", b.n_homes, b.fixed_kw * k, b.devices, b.own_by_home * k, k,
                     b.rating_kw, meta)


def inventory_summary(b: Benchmark):
    """Aggregate flexible-asset inventory (no per-home data)."""
    out = {}
    for kind in sorted({d["kind"] for d in b.devices}):
        ds = [d for d in b.devices if d["kind"] == kind]
        base = sum(d["base_kw"] for d in ds)
        e = lambda a, z: float(base[a:z].sum() * DT_H)
        row = dict(count=len(ds), p_max_total_kw=float(sum(d["p_max"] for d in ds)),
                   baseline_kwh_day=float(base.sum() * DT_H), baseline_kwh_18_23=e(72, 92),
                   baseline_kw_at_evening_peak=float(base[72:92].max()))
        if kind in ("ac", "pump", "geyser"):
            row.update(store_cap_kwh_total=float(sum(d["params"].get("cap", 0) for d in ds)),
                       borrow_kwh_total=float(sum(d["params"].get("borrow", 0) for d in ds)),
                       loss_per_15min=float(np.mean([d["params"].get("loss", 0) for d in ds])))
        if kind == "ev":
            av = np.mean([np.asarray(d["params"]["avail"], float) for d in ds], axis=0)
            row.update(need_kwh_total=float(sum(d["params"]["need_due"] for d in ds)),
                       share_available_09_17=float(av[36:68].mean()), depart="07:30")
        out[kind] = row
    return out
