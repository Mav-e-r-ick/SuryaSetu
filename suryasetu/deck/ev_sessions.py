"""A3 · SYNTHETIC EV charging sessions for the homes under one transformer (assumptions A-DK-EV-01..04).

Each EV home gets one vehicle with a usual pattern (`fleet`), and each day a session drawn from it (`day_sessions`):
arrival, declared departure, actual departure, energy needed and charger kW. The e-2W and e-rickshaw figures are the
replay's own (`realdt.EV_SPEC`, imported); the home e-car and the departure spread are new and ASSUMED.

Day convention (as in the replay, `realdt.ev_session_blocks`): one calendar day of 96 blocks; a session plugs in at
`arrive` in the evening and its blocks before `depart` stand for the following early morning (periodic steady state).
"""
from __future__ import annotations

import numpy as np

SHARES = (0.0, 0.05, 0.15, 0.30)
MIX = dict(e2w=0.60, e3w=0.20, car=0.20)                       # A-DK-EV-01
CAR = dict(p=3.3, need=(4.0, 10.0))                            # A-DK-EV-01: 3.3 kW home AC charger, 25-65 km/day
ARRIVE_H = dict(e2w=(17.5, 21.5), e3w=(20.0, 22.5), car=(17.5, 21.0))
DEPART_H = dict(e2w=(6.5, 9.0), e3w=(5.5, 7.5), car=(7.0, 9.0))
NO_SESSION_P = 0.10                                            # A-DK-EV-03: vehicle not charged at home that day
EARLY_P, EARLY_BLOCKS = 0.05, (2, 6)                           # A-DK-EV-04: leaves 30-90 min before it said


def _spec():
    from ..realdt import EV_SPEC
    return EV_SPEC


def fleet(n_homes: int, share: float, seed: int = 4417) -> dict:
    """{home: vehicle} for exactly round(share * n_homes) homes, nested: a home with an EV at 5 % has one at 15 %."""
    sp = _spec()
    order = np.random.default_rng(seed).permutation(n_homes)
    out = {}
    for h in sorted(order[: int(round(share * n_homes))].tolist()):
        r = np.random.default_rng(seed * 7919 + h)
        u = r.random()
        kind = "e2w" if u < MIX["e2w"] else ("e3w" if u < MIX["e2w"] + MIX["e3w"] else "car")
        p = dict(e2w=sp["p_e2w"], e3w=sp["p_e3w"], car=CAR["p"])[kind]
        need = r.uniform(*dict(e2w=sp["need_e2w"], e3w=sp["need_e3w"], car=CAR["need"])[kind])
        out[h] = dict(home=h, kind=kind, p_kw=float(p), need_kwh=float(need),
                      arrive=int(r.uniform(*ARRIVE_H[kind]) * 4), depart=int(r.uniform(*DEPART_H[kind]) * 4))
    return out


def day_sessions(fl: dict, day: int, seed: int = 4417) -> list[dict]:
    """The sessions of one day (day = day of the year, for the random draw). The driver declares departure and energy
    at plug-in (A-DK-EV-02); the actual departure is earlier on EARLY_P of sessions."""
    out = []
    for h, v in fl.items():
        r = np.random.default_rng((seed * 1_000_003 + h * 10_007 + day) % (2 ** 32))
        if r.random() < NO_SESSION_P:
            continue
        arrive = int(np.clip(v["arrive"] + r.integers(-3, 4), 68, 95))
        depart = int(np.clip(v["depart"] + r.integers(-2, 3), 16, 40))
        need = float(v["need_kwh"] * r.uniform(0.6, 1.4))
        early = int(r.integers(*EARLY_BLOCKS)) if r.random() < EARLY_P else 0
        out.append(dict(home=h, cp_id=f"DT4417-H{h:03d}-EV", kind=v["kind"], p_kw=v["p_kw"], arrive=arrive,
                        depart=depart, actual_depart=max(depart - early, 0), need_kwh=need, early_blocks=early))
    return sorted(out, key=lambda s: (s["arrive"], s["home"]))


def window(s: dict, depart: int | None = None) -> np.ndarray:
    """Blocks the vehicle is plugged in: arrival to midnight, then midnight to departure (the next morning)."""
    m = np.zeros(96, bool)
    m[s["arrive"]:] = True
    m[: s["depart"] if depart is None else depart] = True
    return m


def order(s: dict) -> np.ndarray:
    """The plugged-in blocks in time order (evening first, then the early morning)."""
    return np.r_[np.arange(s["arrive"], 96), np.arange(0, s["depart"])]
