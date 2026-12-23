"""
Reliability-constrained economic optimisation experiment (isolated; read-only use of the production engine).

Nothing in suryasetu/ is modified. Every schedule is produced by the production solvers
(engine.run / ledger.solve_raw / stage13 feasibility-first LP / diagnose.min_violation). This module only:
  * builds configurations (participation, enrolment order, network margin via the engine's own
    `network.limit_scale_pct` setting with scope 'all'),
  * re-evaluates every schedule against the TRUE asset ratings (ctx.lims), never against the margin targets,
  * recomputes the energy, network, procurement and segment figures independently from flows and prices,
  * assembles the economics from the repository's own cost functions (programme, BESS route A, incentive budget).

Evidence labels used throughout:
  MEASURED   - recorded input data (CEEW meters, NASA POWER weather, IEX prices) as used by the engine
  MODELLED   - computed by the engine / this experiment from the synthetic full-site network
  ASSUMED    - a scenario parameter (participation, margin, portfolio, reward rate, reinforcement cost basis)
  NOT COMPUTED - no defensible input exists in the repository
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from suryasetu.experiments.fullsite import engine as EN            # noqa: E402
from suryasetu.experiments.remarket import adoption as RA          # noqa: E402
from suryasetu.experiments.remarket import ledger as LG            # noqa: E402
from suryasetu.experiments.stage11e import commercial as CM        # noqa: E402
from suryasetu.experiments.stage11e import network as NW           # noqa: E402
from suryasetu.experiments.stage13 import diagnose as DG           # noqa: E402
from suryasetu.experiments.stage13 import household as HH          # noqa: E402

DT_H = 0.25
EVE = (72, 92)          # 18:00-23:00, same window as engine.WIN["evening"]
DAY = (36, 68)          # 09:00-17:00, same window as engine.WIN["afternoon"]
JUDGE_RUN_ID = "2bdbb2a7df23e367"
TOL_KW = 1e-3           # same tolerance as ledger.overload / stage11e.network.check_limits
AT_LIMIT_REL = 1e-9     # same 'at limit' definition as fullsite.studio (flow / L >= 1 - 1e-9)
RES_DTS = ("DT-01", "DT-02", "DT-03")
SECTOR_SEGMENT = {v: k for k, v in EN.SECTOR_KEY.items()}          # 'institutional' -> 'hospital', ...


# ============================================================================================ configurations
def judge_cfg():
    """The judge configuration exactly as tools/judge_demo.py builds it (Stage 13 demo + the modelled customer's
    pump acceptance)."""
    cfg = json.loads(json.dumps(EN.public(dict(config=EN.validate(HH.DEMO)))))["config"]
    acc = dict(cfg, customer_decisions=[dict(dt="DT-02", home=48, kind="pump", decision="accept")],
               name=(cfg["name"] + " + Meena's decisions")[:80])
    return EN.validate(acc)


def with_(cfg, res_pct=None, margin_pct=None, bess=None, facilities=None, name=None, decisions=True):
    """Copy of cfg with residential participation, an all-asset network margin (engine setting, ASSUMED), BESS
    availability, and facility capacity shares (None = unchanged; 0 = facility flexibility off)."""
    c = copy.deepcopy(cfg)
    if res_pct is not None:
        c["segments"]["residential"]["participation_pct"] = float(res_pct)
    if margin_pct is not None and abs(margin_pct - 100.0) > 1e-9:
        c["network"] = dict(limit_scale_pct=float(margin_pct), scope="all")
    elif margin_pct is not None:
        c.pop("network", None)
    if bess is not None:
        c["segments"]["bess"]["availability_pct"] = float(bess)
    if facilities is not None:
        for s, k in (("hospital", "capacity_share_pct"), ("industrial", "capacity_share_pct"),
                     ("commercial", "capacity_share_pct"), ("water", "capacity_share_pct"),
                     ("ev_depot", "vehicle_participation_pct")):
            c["segments"][s][k] = float(facilities if not isinstance(facilities, dict) else facilities[s])
    if not decisions:
        c.pop("customer_decisions", None)          # strategies without households: no individual decision either
    if name:
        c["name"] = name[:80]
    return EN.validate(c)


class OrderedCtx:
    """Context manager: temporarily replace ctx.home_order (the enrolment order) inside this process only."""

    def __init__(self, ctx, order):
        self.ctx, self.order = ctx, order

    def __enter__(self):
        self.saved = self.ctx.home_order
        if self.order is not None:
            if sorted(self.order) != sorted(self.saved):
                raise ValueError("enrolment order must be a permutation of the eligible homes")
            self.ctx.home_order = list(self.order)
        return self.ctx

    def __exit__(self, *a):
        self.ctx.home_order = self.saved


def order_hash(order):
    return hashlib.sha256(json.dumps([list(x) for x in order]).encode()).hexdigest()[:12]


# ============================================================================================ evaluation
def true_overload(flows, lims):
    """Overload of every rated asset against its TRUE rating (not the margin target)."""
    rows, tot, ivs = {}, 0.0, np.zeros(96, bool)
    for a, L in lims.items():
        ex = np.clip(np.abs(np.asarray(flows[a], float)) - L, 0, None)
        if ex.max() > TOL_KW:
            rows[a] = dict(kwh=float(ex.sum() * DT_H), intervals=int((ex > TOL_KW).sum()), worst_kw=float(ex.max()))
            tot += float(ex.sum() * DT_H)
            ivs |= ex > TOL_KW
    return dict(by_asset=rows, total_kwh=tot, overloaded_intervals=int(ivs.sum()))


def margin_violation(flows, lims, margin_pct):
    """Exceedance of the margin target margin*L (kWh) - the quantity the planner was asked to respect."""
    f = margin_pct / 100.0
    rows, tot = {}, 0.0
    for a, L in lims.items():
        ex = np.clip(np.abs(np.asarray(flows[a], float)) - L * f, 0, None)
        if ex.max() > TOL_KW:
            rows[a] = dict(kwh=float(ex.sum() * DT_H), intervals=int((ex > TOL_KW).sum()), worst_kw=float(ex.max()))
            tot += float(ex.sum() * DT_H)
    return dict(by_asset=rows, total_kwh=tot)


def asset_table(flows, lims, margin_pct=100.0):
    out = {}
    for a, L in lims.items():
        x = np.abs(np.asarray(flows[a], float))
        out[a] = dict(limit_kw=L, target_kw=L * margin_pct / 100.0, peak_kw=float(x.max()),
                      max_utilisation_pct=float(100 * x.max() / L), min_headroom_kw=float(L - x.max()),
                      intervals_at_or_above_limit=int((x / L >= 1 - AT_LIMIT_REL).sum()),
                      intervals_within_0p1kw_of_limit=int((x >= L - 0.1).sum()))
    return out


def energy_figures(base_ss, opt_ss):
    """Independent recomputation of the SS-1 energy figures from the two import series."""
    b, s = np.asarray(base_ss, float), np.asarray(opt_ss, float)
    d = s - b
    dec, inc = float(np.clip(-d, 0, None).sum() * DT_H), float(np.clip(d, 0, None).sum() * DT_H)
    return dict(
        shifted_kwh=min(dec, inc), total_decrease_kwh=dec, total_increase_kwh=inc,
        evening_removed_kwh=float(np.clip(-d, 0, None)[EVE[0]:EVE[1]].sum() * DT_H),
        daytime_added_kwh=float(np.clip(d, 0, None)[DAY[0]:DAY[1]].sum() * DT_H),
        net_change_kwh=float(d.sum() * DT_H),
        evening_peak_unmanaged_kw=float(b[EVE[0]:EVE[1]].max()), evening_peak_optimised_kw=float(s[EVE[0]:EVE[1]].max()),
        evening_peak_reduction_kw=float(b[EVE[0]:EVE[1]].max() - s[EVE[0]:EVE[1]].max()),
        evening_peak_reduction_pct=float(100 * (b[EVE[0]:EVE[1]].max() - s[EVE[0]:EVE[1]].max()) / b[EVE[0]:EVE[1]].max()),
        site_energy_unmanaged_kwh=float(b.sum() * DT_H), site_energy_optimised_kwh=float(s.sum() * DT_H))


def procurement_figures(base_ss, opt_ss, price):
    b, s, p = (np.asarray(x, float) for x in (base_ss, opt_ss, price))
    d = s - b
    return dict(cost_unmanaged_rs=float((b * p).sum() * DT_H), cost_optimised_rs=float((s * p).sum() * DT_H),
                reduction_rs=float(((b - s) * p).sum() * DT_H),
                value_of_removed_energy_rs=float((np.clip(-d, 0, None) * p).sum() * DT_H),
                cost_of_added_energy_rs=float((np.clip(d, 0, None) * p).sum() * DT_H))


def segment_figures(raw, price, lims, base_flows):
    """Per-segment procurement value (Rs, P-DAM basis) and per-segment contribution to every constrained asset:
    change in the asset's energy during the intervals where the UNMANAGED flow exceeds 90 % of its rating."""
    net = raw["inp"].net
    p = np.asarray(price, float)
    seg = {}
    for d in LG.deltas(raw):
        s = SECTOR_SEGMENT.get(d["sector"], d["sector"])
        r = seg.setdefault(s, dict(delta_leaf={}, value_rs=0.0, abs_kwh=0.0))
        r["delta_leaf"][d["leaf"]] = r["delta_leaf"].get(d["leaf"], 0) + d["delta"]
        r["value_rs"] += float(-(d["delta"] * p).sum() * DT_H)
        r["abs_kwh"] += float(np.abs(d["delta"]).sum() * DT_H)
    stressed = {a: np.abs(np.asarray(base_flows[a], float)) >= 0.9 * L for a, L in lims.items()}
    out = {}
    for s, r in seg.items():
        fl = NW.aggregate(net, r["delta_leaf"])
        contrib = {}
        for a in lims:
            m = stressed[a]
            in_path = any(a in net.path_to_root(lf) for lf in r["delta_leaf"])
            contrib[a] = dict(electrically_upstream=bool(in_path),
                              energy_change_in_stressed_intervals_kwh=float(fl[a][m].sum() * DT_H) if m.any() else 0.0,
                              peak_change_kw=float(np.abs(fl[a]).max()))
        out[s] = dict(procurement_value_rs=r["value_rs"], shifted_abs_kwh_half=r["abs_kwh"] / 2.0,
                      net_energy_change_kwh=float(sum(np.asarray(v).sum() for v in r["delta_leaf"].values()) * DT_H),
                      contribution=contrib)
    return out


def evaluate(ctx, raw, margin_pct=100.0, price_key="P-DAM"):
    """Everything about one schedule, judged against the TRUE ratings."""
    lims = ctx.lims                                   # true ratings, never the scaled targets
    price = ctx.prices[price_key]
    bf, rf = raw["base"]["flows"], raw["res"]["flows"]
    out = dict(
        overload_true=dict(unmanaged=true_overload(bf, lims), optimised=true_overload(rf, lims)),
        margin_target=dict(margin_pct=margin_pct, optimised=margin_violation(rf, lims, margin_pct),
                           unmanaged=margin_violation(bf, lims, margin_pct)),
        assets=dict(unmanaged=asset_table(bf, lims, margin_pct), optimised=asset_table(rf, lims, margin_pct)),
        energy=energy_figures(bf["SS-1"], rf["SS-1"]),
        procurement=procurement_figures(bf["SS-1"], rf["SS-1"], price),
        segments=segment_figures(raw, price, lims, bf))
    out["feasible_at_margin"] = out["margin_target"]["optimised"]["total_kwh"] <= 1e-3 + 1e-9
    out["feasible_at_true_rating"] = out["overload_true"]["optimised"]["total_kwh"] <= 1e-3 + 1e-9
    return out


# ============================================================================================ economics
def economics(ctx, raw, run_out, ev, incentive=None, portfolio=None):
    """Net value on two SEPARATE value bases (never added):
       A  procurement-cost basis: all site energy at the run price (P-DAM), engine definition
       B  market-position basis: ASSUMED contracted portfolio (take-or-pay conventional, contracted solar, DAM/G-DAM/RTM)
    Costs (both bases): verified-delivery rewards, transaction cost, residential programme (annualised),
    BESS-1 annualised ownership if BESS-1 participates. Facility programme cost: NOT COMPUTED (unknown) -> upper bound.
    Capacity value: NOT COMPUTED (no defensible mechanism). Losses are inside the energy accounting (not deducted
    again). Non-delivery is reported as explicit scenarios, never as an expected value."""
    ip = RA.incentive_params(incentive)
    eco = run_out["economics"]
    prog = eco["residential_programme_rs_day_eq"]
    bess_ann = eco["bess_annualised_rs_day_eq"]
    wear = eco["bess_throughput_wear_rs"]
    nd = LG.non_delivery(raw, ctx, portfolio)
    rows = {r["code"]: r for r in nd["scenarios"]}
    r100, r0 = rows["R100"], rows["R0"]
    verified = max(r100["evening_reduction_kwh"]["verified"], 0.0)
    requested_reward = verified * ip["delivery_reward_rs_per_verified_kwh"]
    transaction = verified * ip["transaction_rs_per_verified_kwh"]
    proc = LG.procurement(raw, ctx, portfolio)
    basis_a = ev["procurement"]["reduction_rs"]
    basis_b = proc["benefit"]["rs"]
    # BESS-only share of each basis (the value with zero customer response) - never paid to customers
    bess_only_b = r0["procurement"]["benefit_vs_baseline_rs"]

    def build(gross, bess_only):
        cust_value = gross - bess_only
        net_before_rewards = cust_value - prog - transaction
        cap = max(0.0, net_before_rewards * ip["max_customer_share_of_net_value"])
        paid = min(requested_reward, cap)
        system = gross - prog - transaction - paid - bess_ann
        return dict(gross_value_rs=gross, bess_only_value_rs=bess_only, customer_attributable_value_rs=cust_value,
                    residential_programme_rs_day_eq=prog, transaction_rs=transaction,
                    reward_requested_rs=requested_reward, reward_cap_rs=cap, reward_paid_rs=paid,
                    reward_pro_rata=(paid / requested_reward) if requested_reward > 1e-9 else 1.0,
                    bess_annualised_rs_day_eq=bess_ann,
                    net_system_value_before_bess_rs=gross - prog - transaction - paid,
                    net_system_value_rs_day_eq=system,
                    capacity_value="NOT COMPUTED: no defensible capacity mechanism",
                    facility_programme_cost="NOT COMPUTED: unknown -> net value is an UPPER BOUND")
    # BESS-only value on basis A: run a BESS-only response through the same ledger leaf transform
    bess_leaf = LG.leaves_with(raw, lambda d: d["delta"] if d["sector"] == "bess" else 0 * d["delta"])
    bess_imp = LG.site_import(raw, bess_leaf)
    bess_only_a = float(((LG.site_import(raw, raw["base"]["leaf"]) - bess_imp) * ctx.prices["P-DAM"]).sum() * DT_H)
    return dict(
        basis_A_procurement=build(basis_a, bess_only_a),
        basis_B_market_position=dict(build(basis_b, bess_only_b),
                                     conventional_change_kwh=proc["benefit"]["conventional_change_kwh"],
                                     take_or_pay_note="conventional energy treated as sunk (ASSUMED portfolio); if it "
                                                      "is not sunk, basis B overstates value by that energy's charge "
                                                      "(charge NOT AVAILABLE in the repository)"),
        never_add="Basis A and basis B are two views of the same physical change; they are never added.",
        verified_evening_kwh=verified, bess_throughput_wear_rs=wear,
        bill_changes_total_rs=eco["bill_changes_total_rs"],
        discom_position_upper_bound_rs_day_eq=eco["perspectives"]["discom_position_upper_bound_rs_day_eq"],
        non_delivery={c: dict(fdr01_or_total_overload_kwh=r["network"]["total_overload_kwh"],
                              overloaded_assets=r["network"]["overloaded_assets"],
                              market_benefit_rs=r["procurement"]["benefit_vs_baseline_rs"],
                              rtm_buy_kwh=r["procurement"]["rtm_buy_kwh"],
                              verified_kwh=r["evening_reduction_kwh"]["verified"])
                      for c, r in rows.items()},
        incentive_params=ip)


# ============================================================================================ runs
class Runner:
    """One Context; production run + raw schedule for each configuration, cached by config hash (+ order hash)."""

    def __init__(self, ctx=None, log=print):
        t0 = time.time()
        self.ctx = ctx or EN.Context()
        self.true_lims = dict(self.ctx.lims)
        self.cache = {}
        self.log = log
        self.log(f"context built in {time.time() - t0:.1f}s")

    def solve(self, cfg, order=None, economics_too=True, ctx=None, tag=""):
        """ctx: an alternative context (e.g. demand_ctx) - its ratings must equal the true ratings."""
        cfg = EN.validate(cfg)
        key = EN.config_hash(cfg) + ("" if order is None else ":" + order_hash(order)) + (":" + tag if tag else "")
        if key in self.cache:
            return self.cache[key]
        if ctx is not None and (ctx is not self.ctx) and not tag:
            raise ValueError("a non-default context needs a cache tag")
        t0 = time.time()
        with OrderedCtx(ctx or self.ctx, order) as ctx:
            out = EN.run(ctx, cfg)
            raw = LG.solve_raw(ctx, cfg)
            assert self.ctx.lims == self.true_lims and ctx.lims == self.true_lims, "true ratings must never change"
            margin = cfg.get("network", {}).get("limit_scale_pct", 100.0)
            ev = evaluate(ctx, raw, margin, cfg["price"])
            eco = economics(ctx, raw, out, ev) if economics_too else None
        # sanity: production run and raw schedule are the same schedule
        d = max(float(np.max(np.abs(np.asarray(out["series"]["asset_kw"][a]["optimised"], float) -
                                    np.abs(np.asarray(raw["res"]["flows"][a], float))))) for a in self.true_lims)
        rec = dict(run_id=EN.config_hash(cfg), order=None if order is None else order_hash(order), cfg=cfg,
                   plan_status=(out.get("plan") or {}).get("status"), engine=out, raw=raw, ev=ev, eco=eco,
                   engine_vs_raw_max_diff_kw=d, solve_s=time.time() - t0)
        self.cache[key] = rec
        self.log(f"  solved {rec['run_id']} {cfg['name'][:50]!r} margin={margin} "
                 f"res={cfg['segments']['residential']['participation_pct']} status={rec['plan_status']} "
                 f"({rec['solve_s']:.1f}s)")
        return rec

    def min_violation(self, cfg, order=None, ctx=None):
        """Least total exceedance (kWh) of the configuration's network targets that any schedule can reach."""
        with OrderedCtx(ctx or self.ctx, order) as c:
            return DG.min_violation(c, cfg)

    def threshold(self, cfg, order=None, lo=0, hi=100, ctx=None):
        """Smallest integer residential participation (%) with zero margin violation, or None (never relaxed)."""
        return DG.threshold(lambda p: self.min_violation(with_(cfg, res_pct=p), order, ctx), lo, hi)


def demand_ctx(ctx, e_pct):
    """Copy of the context in which the NON-CONTROLLABLE household base load of DT-01/02/03 is (1+e) x the reference
    day (deterministic stress; controllable devices, facilities and PV unchanged). The original ctx is untouched."""
    import dataclasses
    c = copy.copy(ctx)
    c.inp = copy.copy(ctx.inp)
    c.inp.res = {t: dataclasses.replace(rr, base_kw=np.asarray(rr.base_kw, float) * (1 + e_pct / 100.0))
                 for t, rr in ctx.inp.res.items()}
    return c


def household_base_fdr01(ctx):
    """Non-controllable household base load below FDR-01 (kW, 96): sum of DT-01/02/03 base_kw."""
    return sum((np.asarray(ctx.inp.res[t].base_kw, float) for t in RES_DTS), np.zeros(96))


def jsonable(x):
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, np.ndarray):
        return [jsonable(v) for v in x.tolist()]
    if isinstance(x, (np.floating,)):
        return float(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    return x
