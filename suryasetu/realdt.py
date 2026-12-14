"""
DT #4417 built from REAL homes.

Every household on the transformer is a real Indian home: its 15-minute smart-meter reading comes from the CEEW
dataset (Mathura 38 homes + Bareilly 46 homes, 2020). Nothing in a meter reading is scaled or edited.

  * baseline load of each home    = its real meter reading. A meter-day under 0.2 kWh is a dead meter (no reading),
                                    not a home's day: it is replaced by the same meter's nearest earlier live day
                                    (<= 14 days back) or, if there is none, the nearest LATER live day (<= 14 days
                                    ahead; 2.99 % of meter-days - a future-data path for forecasts, see
                                    suryasetu/asof.py). Copies of a home are the same meter 1-7 days EARLIER: their
                                    day is already in the feeder's own recent history (replay; not independent homes).
                                    [wording corrected 30 Nov 2026, Stage 4D audit]
  * what SuryaSetu may move       = two components split out of that whole-home reading by a HEURISTIC (households.py,
                                    no appliance-level ground truth to validate it against):
        AC-like load  -> device kind "ac": a sustained draw >= 0.9 kW; pre-cool store (~20%/h loss) and a 1 K comfort
                         band whose borrowed cooling must be paid back (it does not decay away)
        short spikes  -> device kind "pump": spikes >= 0.5 kW, 50% assumed to be pumps/geysers, the rest fixed
    Pumps/geysers may only run EARLIER than the household used them, never later; an AC is adjusted only while the
    household runs it. Pre-runs never exceed the appliance rating.
  * EV charging (15% of homes)    = MODELLED: there are no EVs in the 2020 meters. 25% e-rickshaws (1.2 kW), the rest
                                    e-2W (0.6 kW); arrival, energy and midday parking vary day to day, and the planner
                                    sees only each vehicle's usual pattern until it plugs in
  * rooftop PV (15% of homes)     = MODELLED from REAL NASA POWER irradiance
  * weather                       = REAL NASA POWER (mean of Mathura and Bareilly)
  * prices                        = REAL IEX DAM: 2024 for the year replay, 2025 for the demo day (same calendar date)

JOINED BY CALENDAR DATE (red-team M4): 2020 loads (a COVID-lockdown year), 2024/2025 prices and the 2025-26 Grid-India
mix are matched on month and day only, so weekday, weather and price are each real but not jointly real.

The transformer keeps the deck's rating (250 kVA). Real homes use less than the deck assumed, so the DT serves the
number of real homes that loads it the way the deck describes (see size_homes). The demo day (19 Jun 2020) was chosen
as a real heatwave night on which the forecast flags this DT; its loading was not tuned to match a deck number.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import BLOCKS, DT_H, Config, block_of
from .households import ac_like_homes, decompose_fast
from .twin import DayInputs, Device, Home

YEAR = 2020
DEMO_DAY = "2020-06-19"             # a real heatwave evening (Tmax 43 C); the forecast flags DT #4417 for it
PRICE_YEAR_DEMO = 2025              # demo day priced at the latest real IEX DAM curve for the same date
PRICE_YEAR_ANNUAL = 2024            # the year is priced at IEX DAM 2024, the latest complete calendar year
PUMP_PRE = (42, 60)                 # offline rule: each pump/geyser runs ahead in its own 30-min slot, 10:30-15:00
LOSS_AC = 1 - 0.80 ** DT_H          # a pre-cooled room keeps ~80% of its stored cooling per hour
AC_KWH_PER_K = 0.22                 # [ASSUME] room thermal mass ~0.65 kWh_th/K at COP 3 -> 0.22 kWh-electric per kelvin
AC_STORE_KWH = 3 * AC_KWH_PER_K     # pre-cool at most 3 K below the household's own setting
AC_BORROW_KWH = 1 * AC_KWH_PER_K    # during the peak the room may float at most 1 K above it (deck: "AC <= 27 C")
AC_P_MAX = 1.6                      # [ASSUME] 1.5-ton split AC electrical draw (the decomposition caps AC at 1.6 kW)
AC_FC_Q = float(__import__("os").environ.get("AC_FC_Q", 0.3))   # pre-cool only for AC use seen on most recent days
ENROL_AC_KWH_DAY = 0.3              # enrolment rule (see RealDT.has_ac)
ENROL_PUMP_KWH_DAY = 0.1
PUMP_STORE_KWH = 1.0
PUMP_LOSS = 0.001                   # [ASSUME] per 15 min: tank water ~0, geyser heat ~0.2%; ~9% of a full store per day                # [ASSUME] tank / geyser headroom, kWh-electric
PUMP_P_MAX = 2.0                    # [ASSUME] pump or geyser element
BURST_SHIFTABLE = 0.5               # [ASSUME] share of short spikes that are pumps/geysers (rest: irons, kettles)
EV_SHARE = 0.15                     # [MODELLED] homes charging an EV
EV_E3W_SHARE = 0.25                 # [MODELLED] share of EV homes with an e-rickshaw (1.2 kW); the rest e-2W (0.6 kW)
EV_STOCHASTIC = True                # each day's arrival / energy / midday parking varies (hidden from the planner)
DEAD_KWH = 0.2                      # a meter-day below this is a dead meter (no reading), not a home's day
PV_SHARE = 0.15                     # [MODELLED] homes with 3 kWp rooftop PV


@dataclass
class RealData:
    meters: list                     # meter ids (84)
    city: list
    ac: np.ndarray                   # (days, 96, meters) kW
    burst: np.ndarray
    resid: np.ndarray
    total: np.ndarray
    dates: pd.DatetimeIndex
    temp: np.ndarray                 # (days, 96)
    irr: np.ndarray                  # (days, 96) GHI / 1000
    prices: dict                     # date -> 96 Rs/kWh (IEX 2024, same calendar day)
    ac_homes: set = field(default_factory=set)
    summaries: dict = field(default_factory=dict)
    prices_latest: dict = field(default_factory=dict)   # date -> IEX 2025 same calendar day, where available
    src: np.ndarray = None           # (days, meters) the day index actually used (dead meter-days replaced)
    live: np.ndarray = None          # (days, meters) bool, the meter reported a real day


def load_real(verbose=True) -> RealData:
    from .households import summary
    from .realdata import ceew_city, iex_dam, supply_off, weather
    cols, city, A, Bs, R, T = [], [], [], [], [], []
    summ, acl = {}, set()
    for c in ("Mathura", "Bareilly"):
        p = ceew_city(c, f"{YEAR}-01-01", f"{YEAR + 1}-01-01")
        ac, b, r = decompose_fast(p)
        summ[c] = summary(p, ac, b, r, supply_off(p))
        acl |= set(ac_like_homes(ac))
        for m in p.columns:
            cols.append(m)
            city.append(c)
            A.append(ac[m].to_numpy())
            Bs.append(b[m].to_numpy())
            R.append(r[m].to_numpy())
            T.append(p[m].fillna(0).to_numpy())
    nd = len(A[0]) // BLOCKS
    shape = lambda L: np.stack(L, axis=1).reshape(nd, BLOCKS, len(L)).astype(np.float32)
    w1, w2 = weather("Mathura", YEAR), weather("Bareilly", YEAR)
    temp = ((w1.temp_air.to_numpy() + w2.temp_air.to_numpy()) / 2).reshape(nd, BLOCKS)
    irr = np.clip((w1.ghi.to_numpy() + w2.ghi.to_numpy()) / 2 / 1000.0, 0, 1).reshape(nd, BLOCKS)
    P = iex_dam()
    dates = pd.date_range(f"{YEAR}-01-01", periods=nd, freq="D")
    prices = {d.date(): P.loc[pd.Timestamp(PRICE_YEAR_ANNUAL, d.month, d.day)].to_numpy() for d in dates}
    prices_latest = {}
    for d in dates:
        k = pd.Timestamp(PRICE_YEAR_DEMO, d.month, min(d.day, 28 if d.month == 2 else d.day))
        if k in P.index:
            prices_latest[d.date()] = P.loc[k].to_numpy()
    if verbose:
        print(f"[real] {len(cols)} real homes ({len(acl)} with AC-like load), {nd} days of {YEAR}")
    rd = RealData(cols, city, shape(A), shape(Bs), shape(R), shape(T), dates, temp, irr, prices, acl, summ)
    rd.prices_latest = prices_latest
    # dead meter-days (red-team H1): a day under DEAD_KWH is a meter that did not report, not a home with no load.
    # Replace it with the same meter's nearest EARLIER live day (<= 14 days back); if none, the nearest later one.
    daily = rd.total.sum(axis=1) * DT_H
    live = daily >= DEAD_KWH
    src = np.tile(np.arange(nd)[:, None], (1, len(cols)))
    for m in range(len(cols)):
        for d in np.where(~live[:, m])[0]:
            back = [k for k in range(d - 1, max(d - 15, -1), -1) if live[k, m]]
            fwd = [k for k in range(d + 1, min(d + 15, nd)) if live[k, m]]
            src[d, m] = back[0] if back else (fwd[0] if fwd else d)
    rd.src, rd.live = src, live
    if verbose:
        print(f"[real] dead meter-days replaced: {(~live).mean() * 100:.0f}% of meter-days")
    return rd


@dataclass
class RealDT:
    rd: RealData
    cfg: Config
    picks: list                      # (meter index, day shift) per home
    ev: dict                         # home -> ev spec
    pv: set
    meena: int
    # Stage 3 scenario knobs. Every default equals the value that was hard-coded before, so a RealDT built
    # without them is identical to the accepted DT #4417.
    pv_kwp: float = 3.0                 # [MODELLED] rooftop size per PV home
    pv_derate: float = 0.78             # [ASSUME] system derate applied to GHI
    depart_block: int = block_of(7, 30)  # EV departure
    flex_ac: bool = True                # AC-like load may be controlled (else it stays in the fixed load)
    flex_pump: bool = True              # pump/geyser spikes may be controlled
    burst_share: float = BURST_SHIFTABLE  # [ASSUME] share of short spikes that are pumps/geysers
    home_scale: np.ndarray = None       # (n,) bounded multiplicative variation per home (diversity); None = 1
    home_roll: np.ndarray = None        # (n,) circular time shift per home in blocks (diversity); None = 0
    temp_offset_c: float = 0.0          # operating assumption: ambient offset used by thermal/AC physics
    # Stage 4D: as-of (decision-time) HISTORY view for forecast inputs (suryasetu/asof.py). OFF by default: with
    # asof=False every method below is byte-identical to the accepted Stage 2-4B behaviour.
    asof: bool = False

    @property
    def n(self):
        return len(self.picks)

    def _day_idx(self, d, shift, m, hist=False):
        """Copies of a home use the same home on an EARLIER day (shift < 0); dead meter-days are replaced.
        hist=True with self.asof: the as-of HISTORY view - backward-only imputation, and MISSING (-1) instead of the
        start-of-year later-day path (Stage 4D, issues L1/L2)."""
        nd = self.rd.ac.shape[0]
        if hist and self.asof:
            from .asof import MISSING, history_src
            k = d + shift
            if k < 0 or k >= nd:
                return MISSING
            return int(history_src(self.rd)[k, m])
        k = d + shift
        if k < 0:                             # first week of the year only: no earlier day exists, use the later one
            k = d - shift
        k = int(np.clip(k, 0, nd - 1))
        return int(self.rd.src[k, m]) if self.rd.src is not None else k

    def day(self, date, price=None, scale=1.0, ev_share=None, view="realised"):
        """Homes (with that day's devices) and DayInputs for one real day.

        Each AC-like / spike device carries the household's real use that day (`b`, what physics must serve) and
        the optimiser's forecast of it (`b_fc`: AC = the 30th percentile (AC_FC_Q) of the same home's previous 7 days,
        pump/geyser = their mean; wording corrected 30 Nov 2026), so the
        optimiser never sees a household's actual use in advance.

        Stage 4D (only when self.asof): forecast-history inputs (`b_fc`) use the as-of history view; view="history"
        returns the day as the data system had recorded it (backward-only imputation; MISSING homes contribute 0).
        The realised day (view="realised", the default) is unchanged in every case."""
        if view not in ("realised", "history"):
            raise ValueError(view)
        if view == "history" and not self.asof:
            raise ValueError("view='history' requires RealDT.asof = True")
        d = int(np.clip((pd.Timestamp(date) - self.rd.dates[0]).days, 0, len(self.rd.dates) - 1))
        hrs = np.arange(BLOCKS) * DT_H
        homes, base, sol = [], np.zeros((self.n, BLOCKS)), np.zeros((self.n, BLOCKS))
        evs = self.ev if ev_share is None else ev_fleet(self.n, ev_share, depart_block=self.depart_block)
        for i, (m, sh) in enumerate(self.picks):
            k = self._day_idx(d, sh, m, hist=(view == "history"))
            # the planner's forecast: the same home's own previous 7 days (dead days replaced), never the day itself
            if self.asof:                       # Stage 4D as-of history: backward-only, MISSING days dropped
                past = [q for q in (self._day_idx(d - j, sh, m, hist=True) for j in range(1, 8)) if q >= 0]
            else:
                past = [self._day_idx(max(d - j, 0), sh, m) for j in range(1, 8)]
            f = scale * (1.0 if self.home_scale is None else float(self.home_scale[i]))
            sh_t = 0 if self.home_roll is None else int(self.home_roll[i])
            rl = (lambda x: x) if sh_t == 0 else (lambda x: np.roll(x, sh_t, axis=-1))
            if k < 0:                           # history view only: no recorded day yet for this meter
                ac = bu = rs = np.zeros(BLOCKS)
            else:
                ac = rl(self.rd.ac[k, :, m].astype(float)) * f
                bu = rl(self.rd.burst[k, :, m].astype(float)) * f
                rs = rl(self.rd.resid[k, :, m].astype(float)) * f
            if past:
                hist_ac = rl(self.rd.ac[past, :, m].astype(float))
                ac_fc = (hist_ac.mean(0) if AC_FC_Q < 0 else np.quantile(hist_ac, AC_FC_Q, axis=0)) * f
                bs_fc = rl(self.rd.burst[past, :, m].astype(float)).mean(0) * f * self.burst_share
            else:                               # as-of only: no history yet -> no flexibility assumed
                ac_fc = np.zeros(BLOCKS)
                bs_fc = np.zeros(BLOCKS)
            base[i] = rs + bu * (1 - self.burst_share) + (0 if self.has_ac[m] else ac) + \
                (0 if self.has_burst[m] else bu * self.burst_share)
            mid = self.rd.meters[m]
            name = "Meena" if i == self.meena else f"Home {i:03d}"
            h = Home(idx=i, name=name, base_scale=1.0, rooftop_kwp=self.pv_kwp if i in self.pv else 0.0,
                     rules={"meter": mid, "city": self.rd.city[m], "day_shift": sh, "uid": f"{mid}#{i:03d}"})
            if self.has_ac[m]:
                h.devices.append(Device("ac", i, AC_P_MAX, dict(
                    svc=True, b=ac, b_fc=ac_fc, cap=AC_STORE_KWH, borrow=AC_BORROW_KWH, k_per_kwh=1 / AC_KWH_PER_K,
                    loss=LOSS_AC,
                    avail=ac_fc > 0, only_when_on=True, pre=None), ac.copy()))
            bs = bu * self.burst_share
            if self.has_burst[m]:
                slot = PUMP_PRE[0] + (7 * i) % (PUMP_PRE[1] - PUMP_PRE[0] - 1)
                h.devices.append(Device("pump", i, max(PUMP_P_MAX, float(bs.max()), float(bs_fc.max())), dict(
                    svc=True, b=bs, b_fc=bs_fc, cap=PUMP_STORE_KWH, loss=PUMP_LOSS, avail=np.ones(BLOCKS, bool),
                    pre=(slot, slot + 2)), bs.copy()))
            if i in evs:
                # today's session refills today's trip; this morning's departure needed YESTERDAY's trip energy,
                # and the early-hours charging on this day is the tail of yesterday evening's session
                e = ev_day(evs[i], i, d) if EV_STOCHASTIC else evs[i]
                pev = ev_day(evs[i], i, d - 1) if EV_STOCHASTIC else evs[i]
                ev_base = ev_session_blocks(e)[0] + ev_session_blocks(pev)[1]
                h.devices.append(Device("ev", i, e["p"], dict(
                    need_kwh=e["need"], need_due=pev["need"], avail=e["avail"], need_fc=evs[i]["need"],
                    avail_fc=evs[i]["avail"], depart_block=self.depart_block, three_wheeler=e["p"] > 1, alap=True),
                    ev_base))
            if i in self.pv:
                sol[i] = self.pv_derate * self.pv_kwp * self.rd.irr[d]
            homes.append(h)
        temp = self.rd.temp[d].astype(float) + self.temp_offset_c
        irr = self.rd.irr[d].astype(float)
        pr = price if price is not None else self.rd.prices[self.rd.dates[d].date()]
        return homes, DayInputs(temp, irr, np.asarray(pr, float), base, sol)

    @property
    def has_ac(self):
        """Which real meters get a SuryaSetu controller (enrolment rule, decided on the meter's own year):
        an AC controller if the home uses >= 0.3 kWh/day of AC-like load on average, a pump/geyser relay if it has
        >= 0.1 kWh/day of shiftable spikes. Other homes' AC and spikes stay in the uncontrolled load."""
        if not hasattr(self, "_has_ac"):
            nd = self.rd.ac.shape[0]
            self._has_ac = (self.rd.ac.sum(axis=(0, 1)) * DT_H / nd >= ENROL_AC_KWH_DAY) & bool(self.flex_ac)
            self._has_burst = (self.rd.burst.sum(axis=(0, 1)) * DT_H / nd * self.burst_share >= ENROL_PUMP_KWH_DAY) \
                & bool(self.flex_pump)
        return self._has_ac

    @property
    def has_burst(self):
        self.has_ac
        return self._has_burst

    def provenance(self):
        return dict(
            homes=self.n, real_meters=len(self.rd.meters),
            repeats=self.n - len(set(m for m, _ in self.picks)),
            ac_controllers=int(sum(self.has_ac[m] for m, _ in self.picks)),
            pump_relays=int(sum(self.has_burst[m] for m, _ in self.picks)),
            ac_homes=sum(1 for m, _ in self.picks if self.rd.meters[m] in self.rd.ac_homes),
            ev_homes=len(self.ev), pv_homes=len(self.pv), e3w=int(sum(1 for e in self.ev.values() if e["p"] > 1)),
            dead_meter_days_pct=float((~self.rd.live).mean() * 100) if self.rd.live is not None else 0.0,
            meena_meter=self.rd.meters[self.picks[self.meena][0]], meena_city=self.rd.city[self.picks[self.meena][0]])


def _ev_profile(p, need, arrive):
    base = np.zeros(BLOCKS)
    left, k = need, arrive
    while left > 1e-9:
        e = min(p * DT_H, left)
        base[k % BLOCKS] += e / DT_H
        left -= e
        k += 1
    return base


EV_SPEC = dict(p_e2w=0.6, p_e3w=1.2, need_e2w=(1.5, 2.5), need_e3w=(5.0, 7.0), arrive_h=(18.0, 21.5),
               midday_p_e2w=0.4, midday_p_e3w=0.6)


def ev_fleet(n_homes, share, seed=11, e3w_share=None, spec=None, depart_block=30):
    """Exactly round(share * n) EV homes, nested across shares. [MODELLED] e-2W 1.5-2.5 kWh/day at 0.6 kW,
    e-rickshaw 5-7 kWh/day at 1.2 kW (EV_E3W_SHARE of EV homes), usual arrival 18:00-21:30, departure 07:30,
    some parked at home at midday. This is each vehicle's USUAL pattern; ev_day() varies it day by day."""
    e3w = EV_E3W_SHARE if e3w_share is None else e3w_share
    sp = dict(EV_SPEC, **(spec or {}))
    rng = np.random.default_rng(seed)
    order = rng.permutation(n_homes)
    out = {}
    for h in sorted(order[: int(round(share * n_homes))].tolist()):
        r = np.random.default_rng(seed * 1000 + h)
        three = r.random() < e3w
        p = sp["p_e3w"] if three else sp["p_e2w"]
        need = r.uniform(*sp["need_e3w"]) if three else r.uniform(*sp["need_e2w"])
        arrive = int(r.uniform(*sp["arrive_h"]) * 4)
        midday = bool(r.random() < (sp["midday_p_e3w"] if three else sp["midday_p_e2w"]))
        avail = np.zeros(BLOCKS, bool)
        avail[arrive:] = True
        avail[:depart_block] = True
        if midday:
            avail[48:64] = True
        out[h] = dict(p=p, need=need, avail=avail, base=_ev_profile(p, need, arrive), arrive=arrive, midday=midday,
                      depart=depart_block)
    return out


def ev_day(e: dict, home: int, day: int) -> dict:
    """One day of one EV (red-team C2): arrival +/- 45 min, energy x0.6-1.4, parked at home at midday only 70% as
    often as usual. The planner is never shown this in advance: it plans on the usual pattern until the EV plugs in."""
    r = np.random.default_rng(home * 10_007 + day + 1_000_000)
    arrive = int(np.clip(e["arrive"] + r.integers(-3, 4), 68, 94))
    need = float(e["need"] * r.uniform(0.6, 1.4))
    midday = bool(e["midday"] and r.random() < 0.7)
    avail = np.zeros(BLOCKS, bool)
    avail[arrive:] = True
    avail[:e.get("depart", 30)] = True
    if midday:
        avail[48:64] = True
    return dict(p=e["p"], need=need, avail=avail, base=_ev_profile(e["p"], need, arrive), arrive=arrive, midday=e["midday"],
                depart=e.get("depart", 30))


def ev_session_blocks(e: dict):
    """Split an EV's charging session into the part after it arrives (this evening) and the part that runs past
    midnight (blocks before its arrival time, i.e. the early hours of the next day)."""
    eve, wrap = e["base"].copy(), e["base"].copy()
    eve[: e["arrive"]] = 0.0
    wrap[e["arrive"]:] = 0.0
    return eve, wrap


def build(rd: RealData, cfg: Config, n_homes: int, seed=4417, ev_share=EV_SHARE, pv_share=PV_SHARE,
          demo_date=None, assignment="cycle", shift_max=7, ev_spec=None, ev_e3w_share=None, ev_seed=11,
          depart_block=block_of(7, 30), scale_bound=0.0, jitter_blocks=0, diversity_seed=None, meter_subset=None,
          **knobs):
    """Assign n households to real meters from the 84.

    assignment="cycle" (the accepted DT #4417): each real meter is used once before any is repeated; a repeat is the
    SAME meter on an earlier day (1..shift_max days back), so it is not an independent household.
    assignment="resample": meters drawn with replacement (some meters may not appear; repeats as above).
    Diversity (both optional, bounded, off by default): each home's whole load is multiplied by a factor uniform in
    [1 - scale_bound, 1 + scale_bound] and shifted in time by an integer number of blocks in [-jitter, +jitter].
    meter_subset (Stage 4A, optional): indices of the real meters this transformer may draw from (a feeder gives each
    transformer its own meters so no household sits on two transformers). None = all 84 meters, identical draws.
    knobs: RealDT fields (pv_kwp, pv_derate, flex_ac, flex_pump, burst_share, temp_offset_c)."""
    if assignment not in ("cycle", "resample"):
        raise ValueError(f"assignment must be 'cycle' or 'resample', not {assignment!r}")
    rng = np.random.default_rng(seed)
    nm = len(rd.meters)
    pool = np.arange(nm) if meter_subset is None else np.asarray(sorted(set(int(m) for m in meter_subset)))
    if len(pool) == 0 or pool.min() < 0 or pool.max() >= nm:
        raise ValueError("meter_subset must hold valid meter indices")
    npool = len(pool)
    picks, seen = [], {}
    if assignment == "cycle":
        order = list(pool[rng.permutation(npool)])
        while len(picks) < n_homes:
            for m in order:
                if len(picks) >= n_homes:
                    break
                k = seen.get(m, 0)
                seen[m] = k + 1
                shift = 0 if k == 0 else -int(rng.integers(1, shift_max + 1))   # copies: the same home EARLIER
                picks.append((int(m), shift))
            order = list(pool[rng.permutation(npool)])
    else:
        for m in pool[rng.choice(npool, n_homes, replace=True)]:
            k = seen.get(int(m), 0)
            seen[int(m)] = k + 1
            picks.append((int(m), 0 if k == 0 else -int(rng.integers(1, shift_max + 1))))
    pv = set(rng.choice(n_homes, int(round(pv_share * n_homes)), replace=False).tolist())
    ev = ev_fleet(n_homes, ev_share, seed=ev_seed, e3w_share=ev_e3w_share, spec=ev_spec, depart_block=depart_block)
    # Meena: a real AC home with spikes on the demo day, not an EV home
    d = int((pd.Timestamp(demo_date or DEMO_DAY) - rd.dates[0]).days)
    out = RealDT(rd, cfg, picks, ev, pv, 0, depart_block=depart_block, **knobs)
    if scale_bound > 0 or jitter_blocks > 0:
        dr = np.random.default_rng(seed + 1 if diversity_seed is None else diversity_seed)
        out.home_scale = 1.0 + dr.uniform(-scale_bound, scale_bound, n_homes) if scale_bound > 0 else None
        out.home_roll = dr.integers(-jitter_blocks, jitter_blocks + 1, n_homes) if jitter_blocks > 0 else None
    cand = [i for i, (m, sh) in enumerate(picks) if sh == 0 and out.has_ac[m] and out.has_burst[m]
            and (rd.live is None or rd.live[d, m])                     # Meena's meter reports on the demo day
            and rd.ac[d, :, m].sum() > 2 and rd.burst[d, :, m].sum() > 0 and i not in ev and i not in pv]
    out.meena = cand[0] if cand else 0
    return out


def baseline_net(dt: "RealDT", date):
    """DT net load (kW) on a real day if nobody shifts anything: real meters + modelled EVs - modelled PV."""
    from .simulate import flatten
    homes, inp = dt.day(date)
    n = inp.base_kw.sum(0) - inp.solar_kw.sum(0)
    for dv in flatten(homes):
        n = n + dv.baseline_kw
    return n


def size_homes(rd: RealData, cfg: Config, target=0.98, lo=150, hi=400, n_days=40, seed=4417, ev_share=EV_SHARE):
    """Number of real homes the deck's 250 kVA transformer can carry before its worst real 15-min block of
    the year reaches `target` of nameplate (DISCOMs load a DT up to its rating on the peak day). Checked on the
    `n_days` heaviest real days."""
    kva = cfg.dt.rating_kva * cfg.dt.power_factor
    days = np.argsort(rd.total.sum(axis=2).max(axis=1))[-n_days:]

    def worst(n):
        dt = build(rd, cfg, n, seed=seed, ev_share=ev_share)
        return max(float(baseline_net(dt, rd.dates[i]).max()) for i in days) / kva

    while hi - lo > 5:
        mid = (lo + hi) // 2
        if worst(mid) < target:
            lo = mid
        else:
            hi = mid
    best = lo
    for n in range(lo + 1, hi + 1):
        if worst(n) < target:
            best = n
    return best, worst(best)


def real_history(dt: RealDT, end_date, n_days=56):
    """The DT's own 15-min history for the n days before end_date, built from the real meters (what an RDSS DT
    meter would have recorded before SuryaSetu): uncontrolled load and total load, with real weather and prices."""
    out = []
    for d in pd.date_range(pd.Timestamp(end_date) - pd.Timedelta(days=n_days), pd.Timestamp(end_date) - pd.Timedelta(days=1)):
        homes, inp = dt.day(d)
        total = baseline_net(dt, d)
        out.append(dict(date=str(d.date()), tmax=float(inp.temp.max()), tmin=float(inp.temp.min()), cloud=0.0,
                        weekend=bool(d.dayofweek >= 5), temp=inp.temp, irr=inp.irr, price=inp.price,
                        uncontrolled=inp.base_kw.sum(0) - inp.solar_kw.sum(0), total=total))
    return out


def persistence_forecast(dt: RealDT, date, scale=1.0, ev_share=None, days=7):
    """Planning forecast without ML for the year replay: the uncontrolled load = mean of the same DT's previous
    `days` real days (scaled like the day itself). Conservative: it does not know today's weather."""
    acc = np.zeros(BLOCKS)
    for k in range(1, days + 1):
        _, inp = dt.day(pd.Timestamp(date) - pd.Timedelta(days=k), scale=scale, ev_share=ev_share)
        acc += inp.base_kw.sum(0) - inp.solar_kw.sum(0)
    return acc / days
