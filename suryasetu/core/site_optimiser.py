"""
The one site optimiser.

One implementation: the mixed-integer programme in suryasetu/product/planner.py (HiGHS via scipy.optimize.milp). This
module is its entry point for sites billed under an official tariff order (suryasetu/tariff): it builds the planner
context from a Site, a day's forecast and the month-to-date demand state, gives every run a deterministic id, and
offers the rolling re-plan and the strategy comparison. The objective uses the bill engine's own terms — ToD energy on
kVAh, wheeling, export (if the order credits it), diesel in outages, battery wear — and the month's demand charge:

    min  Σ price_t · g_t · Δt  − export  + diesel  + wear
         + rate · (B − B⁰)                  B ≥ pct · MD_j (window blocks j),  B ≥ B⁰ = billing demand owed already
         + rate · 1.5 · (E − E⁰)            E ≥ MD_j − CD (contract excess, any hour)
    where MD_j is the 30-minute demand of block j computed on the P90 demand − P10 solar import (the demand guard):
    the plan pays for, and commits to, a demand level M* = B / pct that holds even in the stressed case.

Hard caps (contract demand, optional demand target) apply to the P90 case in future intervals. When they cannot be met
the plan is reported as NO FEASIBLE PLAN with a diagnostic (suryasetu/core/plan_status.py); nothing is relaxed and
nothing is dispatched.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field

import numpy as np

from ..product import planner as PL
from ..tariff import engine as TE
from ..tariff.model import TariffVersion

VERSION = "site-optimiser/1"
PLAN_FIELDS = ("asset_id", "name", "type", "rated_kw", "params", "flex_enabled", "essential", "flex_class")
STRATEGIES = {"A": "usual operation (no optimisation)", "B": "ToD energy only (blind to demand charges, no guard)",
              "C": "energy + demand charge with the P90 demand guard (SuryaSetu)"}


@dataclass
class Site:
    site_id: str
    assets: list
    tariff: TariffVersion
    contract_demand: float | None = None   # in contract_unit
    contract_unit: str = "kVA"
    pf: float | None = None                # site average power factor (kVAh tariffs need it)
    open: tuple = (9, 21)
    md_target: float | None = None         # optional hard demand level (tariff demand unit)
    contract_hard: bool = True
    diesel: dict | None = None             # dict(cost_inr_kwh, capacity_kw, provenance)
    provenance: str = "SYNTHETIC"
    labels: dict = field(default_factory=dict)

    @property
    def contract(self):
        """Contract demand in the tariff's demand unit (the order's kW→kVA conversion if needed)."""
        return TE.contract_in_unit(self.tariff, self.contract_demand, self.contract_unit)


def _canon(x):
    if isinstance(x, dict):
        return {str(k): _canon(v) for k, v in sorted(x.items(), key=lambda kv: str(kv[0]))}
    if isinstance(x, (list, tuple)):
        return [_canon(v) for v in x]
    if isinstance(x, np.ndarray):
        return [_canon(v) for v in x.tolist()]
    if isinstance(x, (float, np.floating)):
        return round(float(x), 6)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if x is None or isinstance(x, (int, str)):
        return x
    return str(x)


def run_id(site: Site, day, forecast: dict, state, **opts) -> str:
    """Deterministic id of a plan run: the same inputs always give the same id; any changed input gives a new one."""
    assets = [{f: a.get(f) for f in PLAN_FIELDS} for a in site.assets]      # what the optimiser reads (no timestamps)
    payload = dict(v=VERSION, site=dict(id=site.site_id, assets=assets, tariff=site.tariff.id, contract=site.contract,
                                        pf=site.pf, open=site.open, md_target=site.md_target, hard=site.contract_hard,
                                        diesel=site.diesel),
                   day=str(day)[:10], forecast={k: forecast[k] for k in sorted(forecast)},
                   state=asdict(state) if state is not None else None, opts=opts)
    h = hashlib.sha256(json.dumps(_canon(payload), separators=(",", ":"), sort_keys=True).encode()).hexdigest()
    return "PLAN-" + h[:16].upper()


def context(site: Site, day, forecast: dict, state: TE.MonthState | None = None, objective: str = "full",
            actual: dict | None = None, outage=None) -> dict:
    f = {k: np.asarray(forecast[k], float) for k in ("base_q10", "base_q50", "base_q90", "pv_q10", "pv_q50", "pv_q90")}
    return dict(**f, temp_c=np.asarray(forecast.get("temp_c", np.full(PL.N, 30.0)), float), open=site.open,
                tariff_version=site.tariff, date=str(day)[:10], pf=site.pf, contract=site.contract,
                month_state=state or TE.MonthState(), md_target=site.md_target, contract_hard=site.contract_hard,
                objective=objective, actual=actual, outage=outage, diesel=site.diesel,
                **{k: np.asarray(forecast[k], float) for k in ("ghi_wm2", "qv_g_kg") if forecast.get(k) is not None})


def optimise(site: Site, day, forecast: dict, state: TE.MonthState | None = None, objective: str = "full",
             actual: dict | None = None, outage=None) -> dict:
    """Plan one day (96 x 15 min) for the site. Returns the planner result with run_id, provenance and plan_status."""
    state = state or TE.MonthState()
    rid = run_id(site, day, forecast, state, objective=objective, actual=actual, outage=outage)
    res = PL.plan(context(site, day, forecast, state, objective, actual, outage), site.assets)
    res.update(run_id=rid, site_id=site.site_id, date=str(day)[:10], optimiser=VERSION,
               provenance=dict(site=site.provenance, tariff=site.tariff.provenance, forecast=forecast.get("provenance", "SYNTHETIC"),
                               execution="NOT EXECUTED (plan)", **site.labels))
    return res


def replan(site: Site, from_ts, actuals: dict, *, forecast: dict, previous: dict | None = None,
           state: TE.MonthState | None = None, objective: str = "full", outage=None) -> dict:
    """Rolling re-plan of the rest of the day from `from_ts` (IST, 15-minute boundary).

    actuals: load_kw and pv_kw for the intervals before from_ts (measured, or SIMULATED in the backtest), optionally
    asset_kw {asset_id: kW} for what each asset actually drew and zone_c {asset_id: deg C}, the measured zone temperature
    of a mall chiller plant at from_ts. Assets without a measurement are taken to have followed
    `previous` (the plan being revised), else their usual schedule. Executed intervals are fixed; the month's demand
    variable sees them as facts, and hard caps apply only to blocks that end after from_ts."""
    ts = str(from_ts)
    day = ts[:10]
    hh, mm = (int(v) for v in ts[11:16].split(":"))
    if mm % 15:
        raise ValueError("re-plans start on a 15-minute boundary")
    k = hh * 4 + mm // 15
    if not 0 < k < PL.N:
        raise ValueError("from_ts must fall inside the planned day (after 00:00, before 24:00)")
    akw = dict(actuals.get("asset_kw") or {})
    if previous is not None:
        for r in previous["assets"]:
            akw.setdefault(r["asset_id"], np.asarray(r["plan_kw"], float))
    load = np.asarray(actuals["load_kw"], float)
    pv = np.asarray(actuals["pv_kw"], float)
    if len(load) < k or len(pv) < k:
        raise ValueError(f"actuals must cover the {k} intervals before {from_ts}")
    act = dict(until=k, load_kw=load[:k], pv_kw=pv[:k], asset_kw={a: np.asarray(v, float)[:k] for a, v in akw.items()})
    if actuals.get("zone_c"):
        act["zone_c"] = {a: float(v) for a, v in actuals["zone_c"].items()}
    res = optimise(site, day, forecast, state, objective, act, outage)
    res["replan"] = dict(from_ts=ts, fixed_intervals=k, previous_run_id=None if previous is None else previous.get("run_id"))
    return res


def compare(site: Site, day, forecast: dict, state: TE.MonthState | None = None) -> dict:
    """Strategies A-C on the same day, all priced by the same bill engine (day cost, guarded at P90 for demand)."""
    full = optimise(site, day, forecast, state, "full")
    eo = optimise(site, day, forecast, state, "energy_only")
    out = {}
    for key, res, which in (("A", full, "usual"), ("B", eo, "plan"), ("C", full, "plan")):
        m = res["money"]
        c50, g = m[f"{which}_cost"], m[f"{which}_guarded"]
        d = res.get("demand") or {}
        out[key] = dict(name=STRATEGIES[key], run_id=res["run_id"], plan_status=res["plan_status"]["status"],
                        day_cost_p50_inr=round(c50["total_inr"], 2), energy_inr=round(c50["energy_inr"], 2),
                        demand_increase_p50_inr=round(c50["demand_increase_inr"] + c50["excess_increase_inr"], 2),
                        day_cost_guarded_inr=round(g["total_inr"], 2),
                        demand_increase_p90_inr=round(g["demand_increase_inr"] + g["excess_increase_inr"], 2),
                        p50_window_md=d.get("usual_p50_window_md" if which == "usual" else "p50_window_md"),
                        shifted_kwh=0.0 if which == "usual" else res["energy"]["shifted_kwh"],
                        avoided_kwh=0.0 if which == "usual" else res["energy"]["avoided_kwh"])
    for key in out:
        out[key]["saving_vs_A_p50_inr"] = round(out["A"]["day_cost_p50_inr"] - out[key]["day_cost_p50_inr"], 2)
        out[key]["saving_vs_A_guarded_inr"] = round(out["A"]["day_cost_guarded_inr"] - out[key]["day_cost_guarded_inr"], 2)
    return dict(site_id=site.site_id, date=str(day)[:10], tariff=site.tariff.id, strategies=out,
                note="Shifted energy is not saved energy. Savings are bill differences under the official tariff; "
                     "the guarded figure prices demand on P90 demand − P10 solar.")
