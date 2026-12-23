"""
Explicit scenario inputs (Stage 3).

A Scenario is the complete, documented description of one transformer neighbourhood. Transformer loading is an
OUTPUT, calculated from the simulated net load; nothing in a scenario picks the number of homes to reach a target
loading. (realdt.size_homes, which chose 251 homes so the worst block reached 98% of 250 kVA, is kept only to
document how the original scenario's home count was first set.)

Schema (all fields have defaults equal to the accepted DT #4417; see scenarios/*.json):

  name, description
  transformer:  rating_kva (> 0), power_factor (0, 1]
  households:   n_homes  OR  homes_per_kva   (exactly one; n = round(homes_per_kva * rating_kva))
                assignment  "cycle" | "resample"        how households map to the 84 real CEEW meters
                shift_max_days (1-14)                    a repeated meter is the same meter 1..shift_max days earlier
                scale_bound (0-0.5)                      bounded per-home load multiplier in [1-b, 1+b]
                jitter_blocks (0-4)                      per-home circular time shift in [-j, +j] 15-min blocks
  ev:           share (0-1), e3w_share (0-1), p_e2w_kw, p_e3w_kw (> 0), need_e2w_kwh, need_e3w_kwh ([lo, hi]),
                arrive_h ([lo, hi] within 12-24), depart_h (0-12)
  pv:           share (0-1), kwp (>= 0), derate (0-1]
  flexible:     ac (bool), pump (bool), burst_share (0-1)
  enrolment:    share (0-1) of homes with controllable devices that take part (non-participants keep today's
                behaviour in every strategy)
  operating:    temp_offset_c (-5..5), price_year (2023-2025), weather "NASA POWER 2020" (fixed)
  seeds:        assignment, ev_fleet, enrolment, diversity
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from .config import BLOCKS, DT_H, Config

SCENARIO_DIR = Path(__file__).resolve().parents[1] / "scenarios"


@dataclass
class Scenario:
    name: str = "original_dt4417"
    description: str = "Accepted DT #4417: 250 kVA, 251 households from 84 real meters (cycle assignment)"
    rating_kva: float = 250.0
    power_factor: float = 0.8
    n_homes: int | None = 251
    homes_per_kva: float | None = None
    assignment: str = "cycle"
    shift_max_days: int = 7
    scale_bound: float = 0.0
    jitter_blocks: int = 0
    ev_share: float = 0.15
    ev_e3w_share: float = 0.25
    ev_p_e2w_kw: float = 0.6
    ev_p_e3w_kw: float = 1.2
    ev_need_e2w_kwh: tuple = (1.5, 2.5)
    ev_need_e3w_kwh: tuple = (5.0, 7.0)
    ev_arrive_h: tuple = (18.0, 21.5)
    ev_depart_h: float = 7.5
    pv_share: float = 0.15
    pv_kwp: float = 3.0
    pv_derate: float = 0.78
    flex_ac: bool = True
    flex_pump: bool = True
    burst_share: float = 0.5
    enrolment: float = 1.0
    temp_offset_c: float = 0.0
    price_year: int = 2024
    seeds: dict = field(default_factory=lambda: dict(assignment=4417, ev_fleet=11, enrolment=2026, diversity=4418))

    # ------------------------------------------------------------------ derived
    @property
    def homes(self) -> int:
        return int(self.n_homes) if self.n_homes is not None else int(round(self.homes_per_kva * self.rating_kva))

    @property
    def density(self) -> float:
        return self.homes / self.rating_kva

    # ------------------------------------------------------------------ validation
    def validate(self) -> "Scenario":
        err = []

        def rng_(name, v, lo, hi, lo_open=False):
            if v is None or not np.isfinite(v) or (v <= lo if lo_open else v < lo) or v > hi:
                err.append(f"{name}={v!r} outside {'(' if lo_open else '['}{lo}, {hi}]")

        rng_("rating_kva", self.rating_kva, 0, 5000, lo_open=True)
        rng_("power_factor", self.power_factor, 0, 1, lo_open=True)
        if (self.n_homes is None) == (self.homes_per_kva is None):
            err.append("give exactly one of n_homes or homes_per_kva")
        if self.n_homes is not None:
            if int(self.n_homes) != self.n_homes:
                err.append(f"n_homes={self.n_homes!r} is not an integer")
            rng_("n_homes", self.n_homes, 1, 2000)
        if self.homes_per_kva is not None:
            rng_("homes_per_kva", self.homes_per_kva, 0, 8, lo_open=True)
            if self.homes_per_kva > 0 and self.homes < 1:
                err.append("homes_per_kva x rating_kva gives no homes")
        if self.assignment not in ("cycle", "resample"):
            err.append(f"assignment={self.assignment!r} must be 'cycle' or 'resample'")
        rng_("shift_max_days", self.shift_max_days, 1, 14)
        rng_("scale_bound", self.scale_bound, 0, 0.5)
        rng_("jitter_blocks", self.jitter_blocks, 0, 4)
        for k in ("ev_share", "ev_e3w_share", "pv_share", "burst_share", "enrolment"):
            rng_(k, getattr(self, k), 0, 1)
        rng_("ev_p_e2w_kw", self.ev_p_e2w_kw, 0, 22, lo_open=True)
        rng_("ev_p_e3w_kw", self.ev_p_e3w_kw, 0, 22, lo_open=True)
        for k in ("ev_need_e2w_kwh", "ev_need_e3w_kwh"):
            lo, hi = getattr(self, k)
            if not (0 < lo <= hi <= 60):
                err.append(f"{k}={getattr(self, k)!r} must satisfy 0 < lo <= hi <= 60")
        lo, hi = self.ev_arrive_h
        if not (12 <= lo <= hi < 24):
            err.append(f"ev_arrive_h={self.ev_arrive_h!r} must lie within [12, 24)")
        rng_("ev_depart_h", self.ev_depart_h, 0, 12, lo_open=True)
        rng_("pv_kwp", self.pv_kwp, 0, 20)
        rng_("pv_derate", self.pv_derate, 0, 1, lo_open=True)
        rng_("temp_offset_c", self.temp_offset_c, -5, 5)
        if self.price_year not in (2023, 2024, 2025):
            err.append(f"price_year={self.price_year!r} must be 2023, 2024 or 2025 (IEX DAM data held)")
        if err:
            raise ValueError(f"scenario {self.name!r}: " + "; ".join(err))
        return self

    # ------------------------------------------------------------------ persistence
    def to_dict(self):
        d = asdict(self)
        for k, v in d.items():
            if isinstance(v, tuple):
                d[k] = list(v)
        return d

    def save(self, path=None):
        path = Path(path or SCENARIO_DIR / f"{self.name}.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=1) + "\n", encoding="utf-8")
        return path

    @classmethod
    def from_dict(cls, d):
        known = set(cls.__dataclass_fields__)
        extra = set(d) - known
        if extra:
            raise ValueError(f"unknown scenario fields: {sorted(extra)}")
        d = dict(d)
        for k in ("ev_need_e2w_kwh", "ev_need_e3w_kwh", "ev_arrive_h"):
            if k in d:
                d[k] = tuple(d[k])
        s = cls(**d)
        s.seeds = dict(cls().seeds, **(d.get("seeds") or {}))
        return s.validate()

    @classmethod
    def load(cls, name_or_path):
        p = Path(name_or_path)
        if not p.suffix:
            p = SCENARIO_DIR / f"{name_or_path}.json"
        return cls.from_dict(json.loads(p.read_text(encoding="utf-8")))

    # ------------------------------------------------------------------ build
    def config(self) -> Config:
        cfg = Config()
        cfg.dt.rating_kva = float(self.rating_kva)
        cfg.dt.power_factor = float(self.power_factor)
        cfg.fleet.homes = self.homes
        return cfg

    def build(self, rd, meter_subset=None):
        """(RealDT, Config) for this scenario, from the real meter data `rd` (realdt.load_real).
        meter_subset: optional meter indices (set by a feeder so transformers do not share households)."""
        from . import realdt as R
        self.validate()
        cfg = self.config()
        if self.price_year != R.PRICE_YEAR_ANNUAL:
            raise ValueError("only IEX 2024 prices are joined into RealData today (price_year=2024)")
        dep = int(round(self.ev_depart_h * 4))
        dt = R.build(rd, cfg, self.homes, seed=self.seeds["assignment"], ev_share=self.ev_share,
                     pv_share=self.pv_share, assignment=self.assignment, shift_max=self.shift_max_days,
                     ev_spec=dict(p_e2w=self.ev_p_e2w_kw, p_e3w=self.ev_p_e3w_kw, need_e2w=tuple(self.ev_need_e2w_kwh),
                                  need_e3w=tuple(self.ev_need_e3w_kwh), arrive_h=tuple(self.ev_arrive_h)),
                     ev_e3w_share=self.ev_e3w_share, ev_seed=self.seeds["ev_fleet"], depart_block=dep,
                     scale_bound=self.scale_bound, jitter_blocks=self.jitter_blocks,
                     diversity_seed=self.seeds["diversity"], pv_kwp=self.pv_kwp, pv_derate=self.pv_derate,
                     flex_ac=self.flex_ac, flex_pump=self.flex_pump, burst_share=self.burst_share,
                     temp_offset_c=self.temp_offset_c, meter_subset=meter_subset)
        return dt, cfg

    def enrolled_homes(self, dt) -> np.ndarray:
        """Boolean (n,) mask of participating homes: a seeded share of the homes that have a controllable device
        (an EV, AC controller or pump relay)."""
        homes, _ = dt.day(dt.rd.dates[0])
        eligible = np.array([bool(h.devices) for h in homes])
        out = np.zeros(len(homes), bool)
        idx = np.where(eligible)[0]
        k = int(round(self.enrolment * len(idx)))
        if k:
            out[np.random.default_rng(self.seeds["enrolment"]).choice(idx, k, replace=False)] = True
        return out

    def enrol_fn(self, dt):
        """Function homes -> device mask for run_prototype.chain(enrol=...); None when everyone takes part."""
        if self.enrolment >= 1.0:
            return None
        mask = self.enrolled_homes(dt)
        from .simulate import flatten
        return lambda hs: np.array([mask[d.home] for d in flatten(hs)])


# ---------------------------------------------------------------------- loading (calculated, never set)
def loading(net_kw, rating_kva, power_factor) -> np.ndarray:
    """Per-unit transformer loading of each 15-min block: |net kW| / pf / rating kVA."""
    return np.abs(np.asarray(net_kw, float)) / power_factor / rating_kva


def loading_summary(nets, rating_kva, power_factor, days_per_year=None) -> dict:
    """nets: (days, 96) net kW. Hours above thresholds are annualised when days_per_year is given."""
    K = loading(np.atleast_2d(nets), rating_kva, power_factor)
    yr = (days_per_year or K.shape[0]) / K.shape[0]
    daily_max = K.max(axis=1)
    return dict(
        days=int(K.shape[0]), max_pct=float(K.max() * 100), mean_pct=float(K.mean() * 100),
        mean_daily_max_pct=float(daily_max.mean() * 100),
        hours_above_80=float((K > 0.8).sum() * DT_H * yr), hours_above_90=float((K > 0.9).sum() * DT_H * yr),
        hours_above_100=float((K > 1.0).sum() * DT_H * yr),
        days_peak_above_80=int((daily_max > 0.8).sum()), days_peak_above_100=int((daily_max > 1.0).sum()),
        peak_hour_share_18_22=float(((K.argmax(1) >= 72) & (K.argmax(1) < 88)).mean()),
        peak_hour_share_22_01=float(((K.argmax(1) >= 88) | (K.argmax(1) < 4)).mean()))


def baseline_year(dt, cfg, dates=None):
    """Unmanaged net load for every day (cheap: no optimiser). Returns (dates, (D, 96) net kW)."""
    from .simulate import run_day
    dates = list(dt.rd.dates) if dates is None else list(dates)
    out = np.zeros((len(dates), BLOCKS))
    for i, d in enumerate(dates):
        h, a = dt.day(d)
        out[i] = run_day(cfg, h, a, "baseline").net_kw
    return dates, out
