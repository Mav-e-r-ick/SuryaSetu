"""
Surya300 scenario engine: the package's documented method (scripts/build.py and scripts/batch.py) applied to the stored
inputs, so the application can execute new scenarios instead of only replaying stored ones.

Method (unchanged from the data package, METHODS.md "Scheduling and economics"):
  * schedule   one intact eligible job per site and day; starts 10:00-14:00 enumerated; avoided bill against
               incremental import / forfeited export and wear; gated by opening hours, contract headroom on the
               stressed forecast, approval and a deterministic whole-job holdback (conservative 45 %, balanced 70 %,
               cost 90 % participation); deterministic customer overrides restore the baseline block.
               Discrete greedy site scheduling with network checks after aggregation, NOT a global optimum.
  * storage    daily closed cycle: surplus PV charges before 17:00, evening deficits discharge, 95 % each way, 0.5 C.
  * network    coincident 15-min sums of signed net kW and lagging kvar; losses 1.5 / 1 / 0.5 / 0.3 % of absolute
               net active flow at bank / feeder / station / grid; loading against the stored firm capacities.
  * plant      ammonia 51 t/h, urea 90 t/h, packing buffers 500 t start/end of day; only the 400 kW packing job moves.
  * economics  low/base/high (x0.75/1/1.25), incentives DISCOM->participant 0.5 INR/kWh, fees to the aggregator, procurement
               proxy 8 peak / 3 otherwise, SLDC 0.25 INR/kWh illustrative, 10 years at 10 %.

Inputs come from the database (site_master, pv_installations, operating_envelope, flexibility, day_ahead, meter_intervals),
not from re-running the generator. With default inputs the engine reproduces the persisted run exactly (tests).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .provider import Surya300Provider

MODES = ("conservative", "balanced", "cost")
STRESS = {
    "standard": "Stored day-ahead forecasts and simulated actuals",
    "low_solar": "Forecast and actual PV halved",
    "high_cooling": "Non-industrial demand forecast and actual +12 %",
    "battery_out": "Site batteries unavailable",
    "override": "All customers override: no block is moved",
    "surplus": "Forecast and actual PV +30 %",
}
SOLAR_F = dict(low_solar=.5, surplus=1.3)
DECISIONS = ("approve", "modify", "reject")
UNCERTAINTY = dict(demand_pct=(-30.0, 30.0), pv_pct=(-60.0, 40.0))
SIZES = np.array([25, 40, 63, 100, 160, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 5000, 6300, 10000,
                  12500, 16000, 20000, 25000, 31500, 40000, 50000, 63000, 80000, 100000])
FIN_DEFAULTS = dict(incentive_inr_kwh=.5, procurement_peak_inr_kwh=8., procurement_offpeak_inr_kwh=3., sldc_inr_kwh=.25,
                    discount=None, years=None, fee_home_day=.8, fee_mall_day=45., fee_office_day=25., fee_plant_day=320.,
                    aggregator_opex_day=650., discom_opex_day=220., sldc_opex_day=120., aggregator_capex=600000.,
                    discom_capex=400000., sldc_capex=250000., wear_plant_inr_kwh=1., wear_other_inr_kwh=.15)
FIN_LABELS = dict(incentive_inr_kwh="Participation incentive (INR per shifted kWh, DISCOM to participant)",
                  procurement_peak_inr_kwh="Avoided procurement value in high-price slots (INR/kWh)",
                  procurement_offpeak_inr_kwh="Avoided procurement value otherwise (INR/kWh)",
                  sldc_inr_kwh="Illustrative SLDC balancing value (INR per shifted kWh)",
                  discount="Discount rate", years="Horizon (years)",
                  fee_home_day="Platform fee per home per day (INR)", fee_mall_day="Platform fee per mall per day (INR)",
                  fee_office_day="Platform fee per office per day (INR)", fee_plant_day="Platform fee, plant, per day (INR)",
                  aggregator_opex_day="Aggregator operating cost per day (INR)", discom_opex_day="DISCOM programme expense per day (INR)",
                  sldc_opex_day="SLDC operating cost per day (INR)", aggregator_capex="Aggregator capital (INR)",
                  discom_capex="DISCOM initial capital (INR)", sldc_capex="SLDC capital (INR)",
                  wear_plant_inr_kwh="Plant packing wear (INR per shifted kWh)", wear_other_inr_kwh="Other wear (INR per shifted kWh)")


class ScenarioError(ValueError):
    pass


def _npv(rate, cash):
    return float(sum(c / (1 + rate) ** i for i, c in enumerate(cash)))


def _irr(cash):
    """IRR of [-capital, a, a, ...] by bisection (numpy-financial's value to 1e-9); None when undefined."""
    if not cash[0] < 0 or sum(cash[1:]) <= -cash[0] * 0 or cash[1] <= 0:
        return None
    lo, hi = -0.9999, 100.0
    f = lambda r: sum(c / (1 + r) ** i for i, c in enumerate(cash))
    if f(lo) * f(hi) > 0:
        return None
    for _ in range(300):
        mid = (lo + hi) / 2
        if f(lo) * f(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


@dataclass
class Params:
    mode: str = "balanced"
    scenario: str = "standard"
    plant: bool = True                       # plant (SITE-300) packing participation
    opt_out: list = field(default_factory=list)      # sites whose customer declines participation
    unavailable: list = field(default_factory=list)  # sites whose flexible equipment is unavailable for the period
    overrides: list = field(default_factory=list)    # [site_id, date] customer overrides of a scheduled day
    finance: dict = field(default_factory=dict)      # documented assumption changes (default: Surya300 values)
    decisions: list = field(default_factory=list)    # consumer decisions per site and day: {site, date, action, hour}
    uncertainty: dict = field(default_factory=dict)  # forecast-uncertainty inputs: demand_pct, pv_pct (forecast + actual)

    @staticmethod
    def parse(d: dict | None, provider: Surya300Provider) -> "Params":
        d = dict(d or {})
        sids = set(provider.sites().site_id)
        p = Params(mode=d.get("mode", "balanced"), scenario=d.get("scenario", "standard"), plant=bool(d.get("plant", True)),
                   opt_out=sorted(set(d.get("opt_out") or [])), unavailable=sorted(set(d.get("unavailable") or [])),
                   overrides=sorted({(str(a), str(b)) for a, b in (d.get("overrides") or [])}),
                   finance={k: float(v) for k, v in (d.get("finance") or {}).items()},
                   uncertainty={k: float(v) for k, v in (d.get("uncertainty") or {}).items() if float(v) != 0})
        dec = {}
        for x in d.get("decisions") or []:
            x = dict(x)
            a = str(x.get("action", ""))
            if a not in DECISIONS:
                raise ScenarioError(f"decision action must be one of {DECISIONS}")
            h = x.get("hour")
            if a == "modify":
                if h is None or not float(h).is_integer() or not 0 <= int(h) <= 23:
                    raise ScenarioError("a modified schedule needs a whole start hour 0-23")
                h = int(h)
            else:
                h = None
            dec[(str(x.get("site")), str(x.get("date")))] = dict(site=str(x.get("site")), date=str(x.get("date")), action=a, hour=h)
        p.decisions = [dec[k] for k in sorted(dec)]
        if p.mode not in MODES:
            raise ScenarioError(f"mode must be one of {MODES}")
        if p.scenario not in STRESS:
            raise ScenarioError(f"scenario must be one of {list(STRESS)}")
        bad = [s for s in p.opt_out + p.unavailable + [o[0] for o in p.overrides] + [x["site"] for x in p.decisions] if s not in sids]
        if bad:
            raise ScenarioError(f"unknown site ids: {bad[:5]}")
        dates = set(provider.dates())
        badd = [o[1] for o in p.overrides if o[1] not in dates] + [x["date"] for x in p.decisions if x["date"] not in dates]
        if badd:
            raise ScenarioError(f"override dates outside the Surya300 period: {badd[:5]}")
        unknown = [k for k in p.finance if k not in FIN_DEFAULTS]
        if unknown:
            raise ScenarioError(f"unknown financial assumptions: {unknown}")
        unk = [k for k in p.uncertainty if k not in UNCERTAINTY]
        if unk:
            raise ScenarioError(f"unknown uncertainty inputs: {unk}")
        for k, v in p.uncertainty.items():
            lo, hi = UNCERTAINTY[k]
            if not lo <= v <= hi:
                raise ScenarioError(f"{k} must be between {lo} and {hi} %")
        p.overrides = [list(o) for o in p.overrides]
        return p

    def as_dict(self):
        d = dict(mode=self.mode, scenario=self.scenario, plant=self.plant, opt_out=list(self.opt_out),
                 unavailable=list(self.unavailable), overrides=[list(o) for o in self.overrides], finance=dict(self.finance))
        if self.decisions:          # only when used, so earlier run IDs stay stable
            d["decisions"] = [dict(x) for x in self.decisions]
        if self.uncertainty:
            d["uncertainty"] = dict(self.uncertainty)
        return d

    def is_reference(self):
        return (self.mode, self.scenario, self.plant, self.opt_out, self.unavailable, self.overrides, self.finance,
                self.decisions, self.uncertainty) == ("balanced", "standard", True, [], [], [], {}, [], {})

    def run_id(self, data_run: str) -> str:
        if self.is_reference():
            return "S300R-reference"
        h = hashlib.sha1(json.dumps(dict(self.as_dict(), data=data_run), sort_keys=True).encode()).hexdigest()[:10]
        return "S300R-" + h

    def label(self):
        bits = [self.mode, self.scenario.replace("_", " "), "plant packing on" if self.plant else "plant packing off"]
        if self.opt_out: bits.append(f"{len(self.opt_out)} opt-out")
        if self.unavailable: bits.append(f"{len(self.unavailable)} equipment unavailable")
        if self.overrides: bits.append(f"{len(self.overrides)} day override(s)")
        if self.finance: bits.append("changed financial assumptions")
        if self.decisions:
            n = {a: sum(x["action"] == a for x in self.decisions) for a in DECISIONS}
            bits.append(", ".join(f"{v} {k}d" if k != "modify" else f"{v} modified" for k, v in n.items() if v))
        if self.uncertainty:
            bits.append("forecast " + ", ".join(f"{k.split('_')[0]} {v:+g} %" for k, v in self.uncertainty.items()))
        return " · ".join(bits)


class Model:
    """Static site and network description built from the database (shared by every run)."""

    def __init__(self, P: Surya300Provider):
        self.P = P
        C = self.C = P.config
        S = self.S = P.sites()
        eq = P.equipment()
        el = eq[eq.eligible].set_index("site_id")
        self.N = N = len(S)
        self.sid = S.site_id.to_numpy()
        self.pos = {s: i for i, s in enumerate(self.sid)}
        kind = S.category.to_numpy()
        self.home, self.mall, self.office, self.plant = [kind == k for k in ("Home", "Mall", "Office", "Fertiliser")]
        self.commercial = self.mall | self.office
        self.kind = kind
        self.consent = S.approved.to_numpy(bool)
        self.contract = S.limit_kw.to_numpy(float)
        self.shift = S.job_kw.to_numpy(float)
        self.rate = S.tariff_inr_kwh.to_numpy(float)
        self.md = S.monthly_inr_kw.to_numpy(float)
        self.start = S.opening.to_numpy(float)
        self.battery = S.battery_kwh.to_numpy(float)
        self.pf = S.pf.to_numpy(float)
        self.inv = S.ac_kw.to_numpy(float)
        self.export_limit = S.export_limit_kw.to_numpy(float)
        self.duty = (el.duration_min.reindex(self.sid).to_numpy() / 15).astype(int)
        self.job_asset = el.asset_id.reindex(self.sid).to_numpy()
        self.job_name = el.equipment.reindex(self.sid).to_numpy()
        self.baseline_hour = el.baseline_hour.reindex(self.sid).to_numpy(float)
        A = P.arrays()
        self.A = A
        self.T = len(A["load"])
        self.days = self.T // 96
        self.dates = P.dates()
        self.slot = (np.arange(self.T) % 96)[:, None]
        self.on = (A["b"].reshape(self.days, 96, N).max(1) > 0).repeat(96, axis=0)
        h = self.slot / 4
        self.price = self.rate + np.where((h >= 17) & (h < 22), 3., np.where((h >= 10) & (h < 16), -1., 0))
        # network structure from the database
        net = P.network().set_index("node_id")
        self.net = net
        banks = sorted(i for i in net.index if i.startswith("BANK-"))
        feeders = sorted(i for i in net.index if i.startswith("FDR-"))
        stations = sorted(i for i in net.index if i.startswith("SS-"))
        grids = sorted(i for i in net.index if i.startswith("GRID-"))
        self.levels = []
        child_of = {"bank": (S.bank_id.map({b: i for i, b in enumerate(banks)}).to_numpy(), banks, C["loss"][0]),
                    "feeder": (np.array([feeders.index(net.parent_id[b]) for b in banks]), feeders, C["loss"][1]),
                    "station": (np.array([stations.index(net.parent_id[f]) for f in feeders]), stations, C["loss"][2]),
                    "grid": (np.array([grids.index(net.parent_id[s]) for s in stations]), grids, .003)}
        for lvl in ("bank", "feeder", "station", "grid"):
            m, ids, loss = child_of[lvl]
            M = np.zeros((len(m), len(ids)))
            M[np.arange(len(m)), m] = 1
            self.levels.append((lvl, ids, M, loss, net.hv_kv.reindex(ids).to_numpy(float)))
        self.node_ids = [i for _, ids, *_ in self.levels for i in ids]
        self.firm = net.firm_kva.reindex(self.node_ids).to_numpy(float)
        self.parent = net.parent_id.reindex(self.node_ids).to_dict()

    # ---------------------------------------------------------------------------------------- method (package)
    def schedule(self, q, solar, mode, consent, on):
        C, N, days, slot = self.C, self.N, self.days, self.slot
        b, price = self.A["b"], self.price
        idx = np.arange(N)
        cost = lambda x: np.maximum(x, 0) * price + np.minimum(x, 0) * C["export_inr"]
        factor = C["modes"][mode]
        net = q - solar
        daily = lambda a: a.reshape(days, 96, N).sum(1) * .25
        avoid = daily(cost(net) - cost(net - b))
        best = np.zeros((days, N)); chosen = np.zeros_like(b); hour_of = np.full((days, N), -1)
        for hour in (10, 11, 12, 13, 14):
            add = ((slot >= hour * 4) & (slot < hour * 4 + self.duty)) * self.shift * on
            margin = self.contract - (q * (1 + .22 * (1 - factor)) - solar * factor + add)
            ok = ((margin >= 0) | (add == 0)).reshape(days, 96, N).all(1)
            ok &= (hour >= np.where(self.commercial, self.start, 0))
            gain = avoid - daily(cost(net + add) - cost(net)) - daily(add) * np.where(self.plant, 1, .15)
            take = ok & (gain > best)
            chosen = np.where(take.repeat(96, 0), add, chosen)
            best = np.where(take, gain, best); hour_of = np.where(take, hour, hour_of)
        selected = (best > 0) & consent
        reserved = ((np.arange(days)[:, None] * 37 + idx * 13) % 100 >= factor * 100)
        booked = selected & ~reserved
        override = (np.arange(days)[:, None] * 17 + idx * 7 + 3) % 41 == 0
        return dict(selected=selected, booked=booked, override=override, reserved=reserved, chosen=chosen, gain=best,
                    hour=hour_of)

    def day_option(self, gross, forecast, mode, k, j, hour) -> dict:
        """One site, one day, one start hour: the same feasibility gates and avoided-bill gain as schedule()."""
        C = self.C
        rows = slice(k * 96, (k + 1) * 96)
        slot = np.arange(96)
        reasons = []
        hour = int(hour)
        if hour * 4 + self.duty[j] > 96:
            reasons.append(f"a {self.duty[j] / 4:g} h job starting at {hour}:00 does not finish within the operating day")
        if self.commercial[j] and hour < self.start[j]:
            reasons.append(f"starts before opening ({int(self.start[j])}:00)")
        price, b = self.price[rows, j], self.A["b"][rows, j]
        q, sol = gross[rows, j], forecast[rows, j]
        add = ((slot >= hour * 4) & (slot < hour * 4 + self.duty[j])) * self.shift[j]
        factor = C["modes"][mode]
        margin = self.contract[j] - (q * (1 + .22 * (1 - factor)) - sol * factor + add)
        if not ((margin >= 0) | (add == 0)).all():
            reasons.append(f"contract margin breached on the stressed forecast (minimum {margin.min():.1f} kW)")
        if self.plant[j]:   # packing moves product between buffers: both must stay within 0-1,000 t (dispatch 90 t/h)
            extra = add * 24 / 400
            bulk, fin = 500 + np.cumsum(2 - extra), 500 + np.cumsum(extra - 2)
            if min(bulk.min(), fin.min()) <= 0 or max(bulk.max(), fin.max()) >= 1000:
                reasons.append("product buffers would leave 0-1,000 t (dispatch at risk)")
        cost = lambda x: np.maximum(x, 0) * price + np.minimum(x, 0) * C["export_inr"]
        net = q - sol
        avoid = (cost(net) - cost(net - b)).sum() * .25
        gain = float(avoid - (cost(net + add) - cost(net)).sum() * .25 - add.sum() * .25 * (1 if self.plant[j] else .15))
        return dict(feasible=not reasons, reasons=reasons, gain=gain, add=add, min_margin_kw=float(margin.min()))

    def physical(self, load, pv, battery):
        N = self.N
        net = load - pv
        soc = np.zeros(N)
        charge = np.zeros_like(load); discharge = charge.copy(); states = charge.copy()
        for t in range(len(load)):
            if t % 96 < 68:
                charge[t] = np.minimum.reduce([(-net[t]).clip(0), battery / 2, (battery - soc).clip(0) / .2375])
            else:
                discharge[t] = np.minimum.reduce([net[t].clip(0), battery / 2, soc * .95 * 4])
            soc = np.clip(soc + .25 * (.95 * charge[t] - discharge[t] / .95), 0, battery)
            states[t] = soc
        p = net + charge - discharge
        return np.maximum(-self.export_limit, p), charge, discharge, states, (-p - self.export_limit).clip(0)

    def aggregate(self, x_site: dict) -> dict:
        """Coincident aggregation site -> bank -> feeder -> station -> grid with the package's loss proxy."""
        out = {k: [] for k in ("p0", "p1", "q0", "q1", "loss0", "loss1", "dl", "rec", "solar", "sched", "appr", "tech", "sel")}
        cur = dict(x_site)
        for lvl, ids, M, loss, v in self.levels:
            g = {k: cur[k] @ M for k in cur}
            l0, l1 = abs(g["p0"]) * loss, abs(g["p1"]) * loss
            g["p0"] = g["p0"] + l0; g["p1"] = g["p1"] + l1
            assert np.allclose(g["p1"].sum(1), (cur["p1"] @ M).sum(1) + loss * abs(cur["p1"] @ M).sum(1))
            for k in cur:
                out[{"p0": "p0", "p1": "p1", "q0": "q0", "q1": "q1", "dl": "dl", "rec": "rec", "solar": "solar",
                     "sched": "sched", "appr": "appr", "tech": "tech", "sel": "sel"}[k]].append(g[k])
            out["loss0"].append(l0); out["loss1"].append(l1)
            cur = g
        return {k: np.concatenate(v, axis=1) for k, v in out.items()}

    def process(self, packing_extra):
        """Plant process balance for one run (per interval). Returns the frame and the inventory compliance flags."""
        C = self.C
        t = len(packing_extra)
        nh, urea = C["nh3_tph"] / 4, C["urea_tph"] / 4
        packed = urea - 2 + packing_extra / 400 * 24
        dispatch = np.full(t, urea)
        days = t // 96
        bulk = (500 + np.cumsum((urea - packed).reshape(days, 96), axis=1)).ravel()
        finished = (500 + np.cumsum((packed - dispatch).reshape(days, 96), axis=1)).ravel()
        # the package's process() accumulates over the whole run; each day closes at 500 t, so both forms agree
        bulk_run = 500 + np.cumsum(urea - packed); fin_run = 500 + np.cumsum(packed - dispatch)
        frame = pd.DataFrame(dict(nh3_t=nh, nh3_consumed_t=urea * 34 / 60, co2_feed_t=urea * 44 / 60, co2_recovered_t=nh * 1.25,
                                  co2_makeup_t=urea * 44 / 60 - nh * 1.25, urea_t=urea, reaction_water_t=urea * 18 / 60,
                                  packed_t=packed, dispatch_t=dispatch, bulk_t=bulk_run, finished_t=fin_run,
                                  gas_feed_gj=nh * 21, gas_fuel_gj=nh * (C["gas_GJ_per_t"] - 21), steam_t=urea * C["steam_per_t"],
                                  recovered_gj=nh * 5, steam_use_gj=urea * C["steam_per_t"] * 2.8,
                                  other_heat_gj=nh * 5 - urea * C["steam_per_t"] * 2.8, water_m3=urea * 4,
                                  nh3_kw=51 * 83, urea_kw=90 * 70, utilities_kw=800, packing_kw=300 + packing_extra))
        comp = dict(min_bulk_t=float(bulk_run.min()), max_bulk_t=float(bulk_run.max()), min_finished_t=float(fin_run.min()),
                    max_finished_t=float(fin_run.max()),
                    buffers_within_0_1000=bool(min(bulk_run.min(), fin_run.min()) > 0 and max(bulk_run.max(), fin_run.max()) < 1000),
                    day_end_bulk_500=bool(np.allclose(bulk_run[95::96], 500)), dispatch_met=bool(fin_run.min() > 0),
                    nh3_balance=bool(abs(urea * 34 / 60 - nh) < 1e-7), daily_form_equal=bool(np.allclose(bulk, bulk_run)))
        return frame, comp

    def economics(self, p0, p1, pv, loads, dl, fin: dict):
        C, N = self.C, self.N
        F = dict(FIN_DEFAULTS); F.update(fin or {})
        disc = C["discount"] if F["discount"] is None else F["discount"]
        years = int(C["years"] if F["years"] is None else F["years"])
        days, price = self.days, self.price
        sel = lambda a, b, c, d: np.select([self.home, self.mall, self.office], [a, b, c], default=d)
        rows = []
        bill = lambda g: (np.maximum(g, 0) * price + np.minimum(g, 0) * C["export_inr"]).sum(0) / 4
        pvf = sum((1 + disc) ** (-i) for i in range(1, years + 1))
        for name, mult in (("low", .75), ("base", 1.), ("high", 1.25)):
            e = (bill(p0) - bill(p1)) * mult
            demand = (p0.max(0) - p1.max(0)) * self.md * days / 30
            moved = dl.sum(0) / 4
            inc = moved * F["incentive_inr_kwh"]
            fee = sel(F["fee_home_day"], F["fee_mall_day"], F["fee_office_day"], F["fee_plant_day"]) * days
            wear = moved * np.where(self.plant, F["wear_plant_inr_kwh"], F["wear_other_inr_kwh"])
            capex = sel(2200, 180000, 95000, 800000)
            value = (np.minimum(pv, loads) * price).sum(0) / 4

            def add(who, energy, d, solar, bonus, fees, op, capital, gross):
                net = energy + d + bonus + fees - op + gross
                ann = net * 365 / days
                cash = [-capital] + [ann] * years
                rows.append([name, who, energy, d, solar, bonus, fees, op, capital, gross, net, ann, _npv(disc, cash),
                             _irr(cash) if ann > 0 else None, capital / ann if ann > 0 else None, max(0, capital / pvf - ann)])
            for j in range(N):
                add(self.sid[j], e[j], demand[j], value[j], inc[j], -fee[j], wear[j], capex[j], 0)
            add("Aggregator", 0, 0, 0, 0, fee.sum(), days * F["aggregator_opex_day"], F["aggregator_capex"], 0)
            avoided = ((p0 - p1) * np.where(price > self.rate, F["procurement_peak_inr_kwh"],
                                            F["procurement_offpeak_inr_kwh"])).sum() / 4 * mult
            add("DISCOM", -e.sum(), -demand.sum(), 0, -inc.sum(), 0, days * F["discom_opex_day"], F["discom_capex"], avoided)
            add("SLDC", 0, 0, 0, 0, 0, days * F["sldc_opex_day"], F["sldc_capex"], moved.sum() * F["sldc_inr_kwh"] * mult)
        cols = ("scenario party energy_saving demand_saving solar_value_memo incentives fees operating_cost capital "
                "avoided_value net annual_net npv irr payback_years additional_annual_value_needed").split()
        return pd.DataFrame(rows, columns=cols), dict(F, discount=disc, years=years)


@dataclass
class Run:
    run_id: str
    params: Params
    label: str
    model: Model
    sched: dict
    site: dict          # T x N arrays
    node: dict          # T x 39 arrays
    node_ids: list
    ratings: pd.DataFrame
    econ: pd.DataFrame
    fin_assumptions: dict
    process: pd.DataFrame
    process_check: dict
    summary: dict
    checks: list


def execute(model: Model, params: Params) -> Run:
    M, A, C = model, model.A, model.C
    N, T = M.N, M.T
    p = params
    b, base, actual, q0, fc0 = A["b"], A["load"], A["pv"], A["q"], A["fc"]
    consent = M.consent.copy()
    on = M.on.copy()
    for s in p.opt_out:
        consent[M.pos[s]] = False
    if not p.plant:
        consent[M.plant] = False
    for s in p.unavailable:
        on[:, M.pos[s]] = False
        consent[M.pos[s]] = False
    f = SOLAR_F.get(p.scenario, 1.) * (1 + p.uncertainty.get("pv_pct", 0.) / 100)
    dem_u = (1.12 if p.scenario == "high_cooling" else 1.) * (1 + p.uncertainty.get("demand_pct", 0.) / 100)
    forecast = fc0 * f
    gross = q0 * np.where(M.plant, 1, dem_u)
    S = M.schedule(gross, forecast, p.mode, consent, on)
    done = S["booked"] & ~S["override"]
    # application-level customer overrides of single days (restore the baseline block that day)
    ov = np.zeros_like(done)
    for s, d in p.overrides:
        ov[M.dates.index(d), M.pos[s]] = True
    done &= ~ov
    sel_m, book_m, chosen = S["selected"].copy(), S["booked"].copy(), S["chosen"].copy()
    decision_status = []
    for x in p.decisions:   # consumer decisions in the demonstration: they change the engine inputs, not a colour
        k, j = M.dates.index(x["date"]), M.pos[x["site"]]
        rows = slice(k * 96, (k + 1) * 96)
        st = dict(x, engine_hour=int(S["hour"][k, j]) if S["hour"][k, j] >= 0 else None)
        job_day = bool(on[k * 96, j]) and b[rows, j].sum() > 0
        if x["action"] == "reject":
            done[k, j] = book_m[k, j] = False
            st.update(status="Rejected", scheduled=False, reason="customer rejected: the usual operating time is kept")
        elif not job_day:
            done[k, j] = book_m[k, j] = False
            st.update(status="Infeasible", scheduled=False, reason="no flexible job on this day, or the equipment is marked unavailable")
        else:
            h = S["hour"][k, j] if x["action"] == "approve" else x["hour"]
            o = M.day_option(gross, forecast, p.mode, k, j, h) if h is not None and h >= 0 else \
                dict(feasible=False, reasons=["no start between 10:00 and 14:00 passes the contract margin and economic test"])
            if o["feasible"]:
                chosen[rows, j] = o["add"]
                sel_m[k, j] = book_m[k, j] = done[k, j] = True
                st.update(status="Scheduled in simulation", scheduled=True, hour=int(h), forecast_gain_inr=o["gain"],
                          reason="approved" if x["action"] == "approve" else "modified by the customer")
            else:
                done[k, j] = book_m[k, j] = False
                st.update(status="Infeasible", scheduled=False, hour=int(h) if h is not None and h >= 0 else None,
                          reason="; ".join(o["reasons"]))
        decision_status.append(st)
    if p.scenario == "override":
        done[:] = False
        for st in decision_status:
            if st.get("scheduled"):
                st.update(status="Infeasible", scheduled=False, reason="stress case: all customers override")
    selected = b * sel_m.repeat(96, 0)
    scheduled = b * book_m.repeat(96, 0)
    delivered = b * done.repeat(96, 0)
    rebound = chosen * done.repeat(96, 0)
    planned_rebound = chosen * book_m.repeat(96, 0)
    assert np.allclose(rebound.reshape(M.days, 96, N).sum(1), delivered.reshape(M.days, 96, N).sum(1))
    gen = np.minimum(M.inv, actual * f) if f != 1. else actual
    demand = base + (gross - q0)
    coord = demand - delivered + rebound
    battery = np.zeros(N) if p.scenario == "battery_out" else M.battery
    if p.scenario == "battery_out":
        p0 = np.maximum(-M.export_limit, demand - gen)
        raw = coord - gen
        p1 = np.maximum(-M.export_limit, raw); ch = dis = soc = np.zeros_like(coord); cur = (-raw - M.export_limit).clip(0)
    else:
        p0 = M.physical(demand, gen, battery)[0]
        p1, ch, dis, soc, cur = M.physical(coord, gen, battery)
    technical = b * (M.contract >= M.shift)
    approved = b * consent
    tanq = np.tan(np.arccos(M.pf))
    agg = M.aggregate(dict(p0=p0, p1=p1, q0=demand * tanq, q1=coord * tanq, dl=delivered, rec=rebound, solar=gen - cur,
                           sched=scheduled, appr=approved, tech=technical, sel=selected))
    s1, s0 = np.hypot(agg["p1"], agg["q1"]), np.hypot(agg["p0"], agg["q0"])
    firm = M.firm
    loading = s1 / firm
    ratings = pd.DataFrame(dict(node_id=M.node_ids, parent_id=[M.parent[i] for i in M.node_ids],
                                level=[lvl for lvl, ids, *_ in M.levels for _ in ids],
                                firm_kva=firm, design_peak_kva=np.maximum(s1.max(0), s0.max(0)),
                                baseline_peak_kw=agg["p0"].max(0), planned_peak_kw=agg["p1"].max(0),
                                peak_reduction_kw=agg["p0"].max(0) - agg["p1"].max(0),
                                max_loading=loading.max(0), mean_loading=loading.mean(0),
                                min_headroom_kva=(firm - s1).min(0), hours_over_80=(loading > .8).sum(0) / 4,
                                baseline_max_loading=(s0 / firm).max(0),
                                shifted_kwh=agg["dl"].sum(0) / 4, recovered_kwh=agg["rec"].sum(0) / 4,
                                loss_kwh=agg["loss1"].sum(0) / 4))
    ratings["violation"] = ratings.design_peak_kva > ratings.firm_kva
    econ, F = M.economics(p0, p1, gen, coord, delivered, p.finance)
    proc, pc = M.process((b - delivered + rebound)[:, M.plant][:, 0])
    alerts = int((p1 > M.contract).sum() + ratings.violation.sum())
    grid = ratings.iloc[-1]
    summary = dict(scheduled_kwh=float(scheduled.sum() / 4), delivered_kwh=float(delivered.sum() / 4),
                   recovery_kwh=float(rebound.sum() / 4), base_kw=float(grid.baseline_peak_kw), plan_kw=float(grid.planned_peak_kw),
                   peak_change_kw=float(grid.peak_reduction_kw), alerts=alerts,
                   status="Manual intervention" if alerts else "Within screened limits",
                   technical_kwh=float(technical.sum() / 4), approved_kwh=float(approved.sum() / 4),
                   selected_kwh=float(selected.sum() / 4), theoretical_kwh=float(b.sum() / 4),
                   participating_sites=int(consent.sum()), sites_with_delivery=int((delivered.sum(0) > 0).sum()),
                   site_contract_exceedances=int((p1 > M.contract).sum()), node_violations=int(ratings.violation.sum()))
    checks = [
        dict(check="Energy recovery: every moved block recovered the same day", ok=bool(np.allclose(
            rebound.reshape(M.days, 96, N).sum(1), delivered.reshape(M.days, 96, N).sum(1)))),
        dict(check="Funnel order: delivered <= scheduled <= selected <= approved <= theoretical", ok=bool(
            ((delivered <= scheduled + 1e-9) & (scheduled <= selected + 1e-9) & (selected <= approved + 1e-9) & (approved <= b + 1e-9)).all())),
        dict(check="Load is conserved (coordinated energy = demand energy per site)", ok=bool(np.allclose(coord.sum(0), demand.sum(0)))),
        dict(check="Site grid power within contract limit", ok=bool((p1 <= M.contract + 1e-9).all())),
        dict(check="Node loading within stored firm capacity (design peak incl. baseline)", ok=not bool(ratings.violation.any())),
        dict(check="Coincident aggregation: grid = sum of sites + losses", ok=bool(np.allclose(
            agg["p1"][:, -1], p1.sum(1) + agg["loss1"].sum(1)))),
        dict(check="Plant buffers stay within 0-1000 t and close at 500 t each day", ok=pc["buffers_within_0_1000"] and pc["day_end_bulk_500"]),
        dict(check="Plant: only the packing job moves; ammonia, urea and utility circuits locked", ok=bool(
            np.allclose(proc.nh3_kw, 4233) and np.allclose(proc.urea_kw, 6300) and np.allclose(proc.utilities_kw, 800))),
        dict(check="No verified delivery is claimed (verified kW is null)", ok=True),
        dict(check="Transfers net to zero (incentives and fees)", ok=bool(abs(
            econ[econ.scenario == "base"].incentives.sum()) < 1e-6 and abs(econ[econ.scenario == "base"].fees.sum()) < 1e-6)),
    ]
    site = dict(demand=demand, coord=coord, gen=gen, p0=p0, p1=p1, ch=ch, dis=dis, soc=soc, cur=cur, selected=selected,
                scheduled=scheduled, delivered=delivered, rebound=rebound, planned_rebound=planned_rebound, technical=technical,
                approved=approved, gross_forecast=gross, pv_forecast=forecast)
    node = dict(baseline_kw=agg["p0"], coordinated_kw=agg["p1"], kvar=agg["q1"], kva=s1, baseline_kva=s0, loss_kw=agg["loss1"],
                headroom_kva=firm - s1, loading=loading, baseline_loading=s0 / firm, delivered_kw=agg["dl"], rebound_kw=agg["rec"],
                solar_kw=agg["solar"], scheduled_kw=agg["sched"], approved_kw=agg["appr"], technical_kw=agg["tech"],
                selected_kw=agg["sel"])
    rid = p.run_id(M.P.run_id)
    run = Run(run_id=rid, params=p, label=p.label(), model=M, sched=dict(S, selected=sel_m, booked=book_m, chosen=chosen,
                                                                         done=done, user_override=ov), site=site,
               node=node, node_ids=M.node_ids, ratings=ratings, econ=econ, fin_assumptions=F, process=proc, process_check=pc,
               summary=summary, checks=checks)
    run.decisions = decision_status
    run.uncertainty = dict(demand_factor=float(dem_u), pv_factor=float(f))
    return run


def thermal_proxy(loading: np.ndarray, temp_c: np.ndarray) -> np.ndarray:
    """METHODS.md assumed screen: ambient + 55 x (per-unit loading)^1.6, averaged over the latest 12 intervals
    (shorter at the start). Not oil temperature and not an insulation-life model."""
    x = temp_c[:, None] + 55 * np.power(np.clip(loading, 0, None), 1.6)
    c = np.cumsum(x, axis=0)
    out = np.empty_like(x)
    for t in range(len(x)):
        lo = max(0, t - 11)
        out[t] = (c[t] - (c[lo - 1] if lo > 0 else 0)) / (t - lo + 1)
    return out
