"""
Stage 11C (corrected revision): six-gate feasibility of one option for one customer asset.

Each gate returns PASS, FAIL, UNKNOWN or CONDITIONAL, with passed / failed / unknown conditions, explicit conditions
(each 'outstanding' = must be satisfied before the action may enter a plan, or 'operating' = attached to an action
that is permitted), informational notes, binding constraints and evidence.

  electrical       connection mapping; every rated element on the path (transformer, feeder head, primary feeder,
                   substation) has a declared limit; expected (planner-forecast) loading and headroom at each element;
                   supply availability; network relevance (is any element on the path expected to be congested?);
                   for a shift without planner control (EV charger delay) the destination period must not be more
                   loaded than the source at any rated element above its limit. The network decision for planned
                   options is the planner's. NOT assessed: voltage, reactive power, phase balance, protection,
                   power quality (no power flow is run).
  operational      the option keeps the asset's own requirements (comfort band <= 1 K for metered ACs; EV energy by
                   departure; a store's THEORETICAL single-store reduction potential under its own hard limits)
  safety_critical  protected and unclassified loads are never offered; an action relying on backup or islanding
                   fails unless the asset declares that capability (none does in Stage 11C)
  participation    the ACTUAL consent state at assessment time (and, for a pre-authorisation, its full check());
                   ELIGIBLE / OFFERED or a decision not yet actionable -> CONDITIONAL (outstanding: decision)
  economic         existing tariffs only. An invented incentive fails; a customer's declared maximum bill increase
                   is enforced when one is declared. Otherwise PASS with a note: the indicative bill impact is
                   reported ex post; full economic viability is Stage 11D. FEASIBLE never means profitable.
  data_confidence  provenance class of the customer's data (MEASURED, OFFICIAL_STATISTICS, INDUSTRY_BENCHMARK,
                   MODELLED_FROM_REAL_INPUTS -> PASS; SYNTHETIC_ASSUMED -> CONDITIONAL, operating condition
                   'validate before real use'; MISSING -> UNKNOWN); a store without an envelope -> UNKNOWN

Status, exactly one of: INFEASIBLE (a gate FAILs) / INSUFFICIENT_DATA (no FAIL, a gate UNKNOWN) /
FEASIBLE_WITH_CONDITIONS (all pass, at least one condition) / FEASIBLE (all pass, no condition).
`executable` = FEASIBLE, or FEASIBLE_WITH_CONDITIONS with no outstanding condition. Only an executable option may
enter a plan. engineering_validation_required = True on every result: nothing here is field-validated.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np

from . import city_opt as CO
from .config import BLOCKS, DT_H
from .customers import ELIGIBLE, INSUFFICIENT, PROTECTED, UNCLASSIFIED, UTILITY, classify_store, has_envelope
from .optimiser import LP
from .sectors import window

GATES = ("electrical", "operational", "safety_critical", "participation", "economic", "data_confidence")
STATUSES = ("FEASIBLE", "FEASIBLE_WITH_CONDITIONS", "INFEASIBLE", "INSUFFICIENT_DATA")
PASSING_PROVENANCE = ("MEASURED", "OFFICIAL_STATISTICS", "INDUSTRY_BENCHMARK", "MODELLED_FROM_REAL_INPUTS")
RESERVE = 0.03                       # = city_opt.NET_RESERVE: 'near the limit' threshold for relevance


@dataclass
class Gate:
    name: str
    outcome: str = "PASS"                  # PASS | FAIL | UNKNOWN | CONDITIONAL
    passed: list = field(default_factory=list)
    failed: list = field(default_factory=list)
    unknown: list = field(default_factory=list)
    conditions: list = field(default_factory=list)      # dict(text, kind: outstanding | operating)
    notes: list = field(default_factory=list)
    binding: list = field(default_factory=list)
    evidence: dict = field(default_factory=dict)

    def ok(self, c):
        self.passed.append(c)

    def fail(self, c, binding=None):
        self.failed.append(c)
        self.outcome = "FAIL"
        if binding:
            self.binding.append(binding)

    def unk(self, c):
        self.unknown.append(c)
        if self.outcome != "FAIL":
            self.outcome = "UNKNOWN"

    def cond(self, text, kind="operating"):
        assert kind in ("outstanding", "operating")
        self.conditions.append(dict(text=text, kind=kind))
        if self.outcome == "PASS":
            self.outcome = "CONDITIONAL"


@dataclass
class FeasibilityResult:
    option_id: str
    customer_id: str
    asset: str
    option_kind: str
    status: str
    executable: bool
    gates: dict
    passed_conditions: list
    failed_conditions: list
    unknown_conditions: list
    binding_constraints: list
    rejection_reasons: list
    conditions: list
    outstanding_conditions: list
    notes: list
    evidence_required: list
    consent_state: str = ""
    decision_status: str = ""
    customer_decision: str = "NOT_YET_DECIDED"
    network_decision: str = ""
    engineering_validation_required: bool = True

    def to_json(self):
        return asdict(self)


def _result(option, gates, network_decision, consent_state="", decision_status=""):
    g = {x.name: x for x in gates}
    assert set(g) == set(GATES), sorted(g)
    failed = [f"{x.name}: {c}" for x in gates for c in x.failed]
    unknown = [f"{x.name}: {c}" for x in gates for c in x.unknown]
    conds = [dict(c, gate=x.name) for x in gates for c in x.conditions]
    if any(x.outcome == "FAIL" for x in gates):
        status = "INFEASIBLE"
    elif any(x.outcome == "UNKNOWN" for x in gates):
        status = "INSUFFICIENT_DATA"
    elif conds:
        status = "FEASIBLE_WITH_CONDITIONS"
    else:
        status = "FEASIBLE"
    outstanding = [c for c in conds if c["kind"] == "outstanding"]
    executable = status == "FEASIBLE" or (status == "FEASIBLE_WITH_CONDITIONS" and not outstanding)
    ev_req = sorted(set(unknown)) + ["field validation of the asset's operating envelope (not done in Stage 11C)"]
    return FeasibilityResult(option.option_id, option.customer_id, option.asset, option.kind, status, executable,
                             {k: asdict(v) for k, v in g.items()}, [c for x in gates for c in x.passed], failed,
                             unknown, [b for x in gates for b in x.binding], failed, conds, outstanding,
                             [f"{x.name}: {n}" for x in gates for n in x.notes], ev_req,
                             consent_state=consent_state, decision_status=decision_status,
                             network_decision=network_decision)


def finalise(res: FeasibilityResult, decision: str):
    """Attach the customer's decision as recorded (never changes the technical gates)."""
    res.customer_decision = decision
    return res


# ------------------------------------------------------------------------------------------------ network context
@dataclass
class NetworkContext:
    """Planner-side information for the electrical gate (built from existing model data only):
    nodes     {node id: dict(limit_kw=float | None, expected_kw=array(96) | None, kind=str)}
    supply    {node id: bool array(96)} (absent = supplied all day; Stage 11C scenarios have no outage)
    scenario_note  e.g. 'S1_head, no fault'"""
    nodes: dict
    supply: dict = field(default_factory=dict)
    scenario_note: str = ""

    def headroom(self, nid):
        n = self.nodes.get(nid)
        if not n or n.get("limit_kw") is None or n.get("expected_kw") is None:
            return None
        return float(n["limit_kw"]) - np.asarray(n["expected_kw"], float)


def _electrical(profile, ctx, active=None, shift=None, rated=None):
    """active: bool(96) blocks the option may act in; shift: (source blocks, destination blocks, kW) for an action
    the planner does not control; rated: node ids on the path that must carry a declared limit."""
    g = Gate("electrical")
    if profile.mapping_status == INSUFFICIENT or not profile.network_node_id:
        g.unk("connection not mapped to a network node")
        return g
    path = [x for x in profile.network_path if x]
    g.ok(f"connection mapped: {' -> '.join(path)}")
    if ctx is None:
        g.unk("no network context: limits and expected loading not available")
        return g
    rated = rated if rated is not None else [n for n in path if n in ctx.nodes]
    relevant, ev = [], {}
    for nid in rated:
        n = ctx.nodes.get(nid)
        if n is None or n.get("limit_kw") is None:
            g.unk(f"{nid}: no declared limit")
            continue
        if n.get("expected_kw") is None:
            g.unk(f"{nid}: no expected loading")
            continue
        hr = ctx.headroom(nid)
        ev[nid] = dict(limit_kw=round(float(n["limit_kw"]), 2), min_headroom_kw=round(float(hr.min()), 2),
                       blocks_above_limit=int((hr < 0).sum()))
        if (hr < RESERVE * float(n["limit_kw"])).any():
            relevant.append(nid)
    for nid in path:
        if nid not in rated and nid in ctx.nodes and ctx.nodes[nid].get("limit_kw") is None:
            g.notes.append(f"{nid}: no rating declared in the configuration; not assessed")
    g.evidence = dict(path=path, nodes=ev, network_relevant_nodes=relevant)
    g.notes.append("active power only: voltage, reactive power, phase balance, protection and power quality "
                   "are not modelled")
    if relevant:
        g.ok(f"expected congestion on the path at {', '.join(relevant)}: flexibility is network-relevant")
    else:
        g.notes.append("no expected congestion on the path: no network benefit is credited")
    win = np.ones(BLOCKS, bool) if active is None else np.asarray(active, bool)
    for nid in path:
        sup = ctx.supply.get(nid)
        if sup is not None and not np.asarray(sup, bool)[win].all():
            g.fail(f"{nid} unsupplied during the option's active window", binding=f"supply at {nid}")
    if not ctx.supply:
        g.notes.append(f"supply available all day ({ctx.scenario_note or 'no outage in this scenario'})")
    if shift is not None:
        src, dst, kw = shift
        for nid in rated:
            hr = ctx.headroom(nid)
            if hr is None:
                continue
            exp = np.asarray(ctx.nodes[nid]["expected_kw"], float)
            lim = float(ctx.nodes[nid]["limit_kw"])
            d_over = dst & (exp + kw > lim)
            if d_over.any() and exp[dst].max() > exp[src].max() + 1e-9:
                fb = int(np.flatnonzero(d_over)[0])
                g.evidence.setdefault("shift_violations", []).append(
                    dict(node=nid, first_block=fb, time=f"{fb // 4:02d}:{fb % 4 * 15:02d}",
                         blocks=[int(x) for x in np.flatnonzero(d_over)], limit_kw=round(lim, 3)))
                g.fail(f"uncontrolled shift moves {kw:.2f} kW into a more loaded period at {nid} from block {fb} "
                       f"({fb // 4:02d}:{fb % 4 * 15:02d}) "
                       f"(destination peak {exp[dst].max():.1f} kW vs source {exp[src].max():.1f} kW, "
                       f"limit {lim:.1f} kW)", binding=f"{nid} limit")
        if not g.failed:
            g.ok("shift destination is not more loaded than its source above any limit")
    return g


def _rated(profile, ctx):
    """Path elements that must carry a declared limit (nodes marked required in the context)."""
    if ctx is None:
        return []
    return [n for n in profile.network_path if n and n in ctx.nodes and ctx.nodes[n].get("required", True)]


# ------------------------------------------------------------------------------------------------ common gates
def _economic(option, profile):
    g = Gate("economic")
    if option.params.get("incentive_rs"):
        g.fail("an incentive or payment is not part of any existing tariff (not modelled in 11C)")
        return g
    cap = (profile.consent_preferences or {}).get("max_bill_increase_rs_day")
    if cap is not None:
        v = option.params.get("indicative_bill_change_rs_day")
        if v is None:
            g.unk("customer declared a maximum bill increase but no indicative bill change is available")
        elif v > float(cap) + 1e-9:
            g.fail(f"indicative bill change Rs {v:.2f}/day exceeds the customer's maximum Rs {cap:.2f}/day",
                   binding="customer cost limit")
        else:
            g.ok(f"indicative bill change within the customer's maximum (Rs {cap:.2f}/day)")
    else:
        g.ok("existing tariff only; no payment assumed; no economic constraint declared by the customer")
    g.notes.append("indicative bill impact at the existing tariff is reported ex post; full economic viability "
                   "is Stage 11D; FEASIBLE does not mean the customer saves money")
    return g


def _participation(consent_state, decision_status=None, utility=False, preauth=None, option_kind=None):
    """Assesses (never changes) the consent state. preauth = (covered, reasons) when the consent basis is a
    pre-authorisation: then every limit of PreAuthorisation.check() must hold. CONTINUE_NORMAL needs no consent."""
    g = Gate("participation")
    if option_kind == "CONTINUE_NORMAL":
        g.ok("no flexibility requested: the asset keeps its own control; no consent needed")
        return g
    if utility:
        g.ok("utility-owned resource: no customer consent needed; its operating constraints bind (D5)")
        return g
    st = consent_state or "NOT_ENROLLED"
    if st in ("NOT_ENROLLED", "REJECTED", "WITHDRAWN", "EXPIRED", "INFEASIBLE"):
        g.fail(f"consent {st}", binding="consent")
    elif preauth is not None:
        ok, why = preauth
        if ok and st in ("PRE_AUTHORISED", "ACCEPTED"):
            g.ok("pre-authorised: within every limit of the pre-authorisation")
        elif ok:
            g.cond(f"consent {st}: pre-authorisation not yet applied", "outstanding")
        else:
            g.fail("pre-authorisation does not cover the offer: " + "; ".join(why), binding="pre-authorisation")
    elif st == "PRE_AUTHORISED":
        g.fail("pre-authorised state without a pre-authorisation check (fail closed)", binding="pre-authorisation")
    elif st in ("ACCEPTED", "OVERRIDDEN"):
        if decision_status in (None, "ACTIONABLE", "DECIDED"):
            g.ok(f"consent {st}")
            if st == "OVERRIDDEN":
                g.notes.append("household override is honoured in its window")
        else:
            g.cond(f"decision {decision_status}: not actionable at this planning point", "outstanding")
    else:   # ELIGIBLE, OFFERED
        g.cond(f"consent {st}: customer decision required before the planning point", "outstanding")
    return g


def _data(profile, gate=None):
    g = gate or Gate("data_confidence")
    cls = (profile.data_provenance or {}).get("provenance_class", "MISSING")
    if cls in PASSING_PROVENANCE:
        g.ok(f"provenance {cls}")
    elif cls == "SYNTHETIC_ASSUMED":
        g.ok("provenance SYNTHETIC_ASSUMED (disclosed; not measured evidence)")
        g.cond("synthetic operating envelope: site validation required before any real-world use", "operating")
    else:
        g.unk(f"provenance {cls}")
    if profile.mapping_status == INSUFFICIENT:
        g.unk("no network mapping")
    return g


# ------------------------------------------------------------------------------------------------ residential
def assess_residential(option, profile, dev=None, dt=None, date=None, consent_state=None, decision_status=None,
                       ctx=None, active=None):
    from .options import ev_delay_shift, ev_delay_shortfall
    k = option.kind
    shift = None
    if k.startswith("EV_DELAY_") and dt is not None and dev is not None:
        shift = ev_delay_shift(dt, dev.home, date, option.params["delay_blocks"])
    rated = _rated(profile, ctx)
    gates = [_electrical(profile, ctx, active=active, shift=shift, rated=rated)]
    op = Gate("operational")
    sc = Gate("safety_critical")
    sc.ok("household base load is never dispatched; only the existing device is affected")
    if k == "CONTINUE_NORMAL":
        op.ok("no change to the device")
    elif k.startswith("AC_BAND_"):
        b = option.params["band_k"]
        if b > 1.0 + 1e-12:
            op.fail(f"comfort band {b} K exceeds the 1 K individual limit (D2)", binding="AC individual band <= 1 K")
        elif dev is not None and not dev.params.get("svc"):
            op.ok(f"modelled AC: tmax = tset + {b} K")
            op.cond("modelled AC: the band is a soft planner target and is not clamped by the room physics",
                    "operating")
        else:
            op.ok(f"metered (svc) AC: individual instantaneous limit {b} K enforced in planner and physics")
            op.notes.append("daily K.h of band use is reported, not hard-enforced")
    elif k == "PUMP_PRESHIFT":
        op.ok("pump runs only ahead of use (borrow 0): water service never later than today")
    elif k.startswith("EV_DELAY_"):
        kk = option.params["delay_blocks"]
        short = ev_delay_shortfall(dt, dev.home, date, kk) if dt is not None else None
        op.evidence = dict(screening_shortfall_kwh=short)
        if short is None:
            op.unk("EV session data unavailable")
        elif short > 0.01:
            op.fail(f"a {15 * kk}-min delay would leave {short:.2f} kWh undelivered by 07:30 (usual pattern)",
                    binding="EV departure energy")
        else:
            op.ok(f"usual-pattern energy deliverable by 07:30 after a {15 * kk}-min delay")
            op.notes.append("realised arrival and energy vary daily; delivered energy is decided by physics")
    elif k == "EV_COORDINATED":
        op.ok("Engine 2 departure-energy guarantee applies")
    else:
        op.fail(f"unknown option {k}")
    gates += [op, sc, _participation(consent_state, decision_status, option_kind=k), _economic(option, profile),
              _data(profile)]
    nd = ("delegated to the Engine 2 coordinated planner (shared feeder limits, per-transformer caps)"
          if k in ("AC_BAND_0.5K", "AC_BAND_1.0K", "PUMP_PRESHIFT", "EV_COORDINATED") else
          "no planner action (standing household setting)" if k.startswith("EV_DELAY_") else "no action")
    return _result(option, gates, nd, consent_state or "", decision_status or "")


# ------------------------------------------------------------------------------------------------ sector stores
def reduction_potential(st, hours):
    """THEORETICAL single-store reduction potential: kWh by which a store's consumption in the screening window can
    be reduced below its expected unmanaged schedule while keeping every HARD service constraint of the store itself
    (inventory bounds with the planning reserve, quotas, recovery, ramps). An LP on the store alone: it is NOT a
    network-feasible schedule, an accepted action, an executed response or a guaranteed saving.
    Returns (potential kWh, reference kWh, status)."""
    win = window(*hours)
    ref = CO._ref(st)
    lp = LP()
    h = CO._add_store(lp, st, np.zeros(BLOCKS), 0.0, p_ref=None, cost_on=False)
    c = np.zeros(lp.n)
    for idx, coef in h["terms"]:
        c[np.asarray(idx)[win]] += coef * DT_H
    r = CO._solve(lp, c)
    ref_kwh = float(ref[win].sum() * DT_H)
    if r.status != 0:
        return 0.0, ref_kwh, "no feasible schedule within the service constraints"
    return max(ref_kwh - float(r.fun), 0.0), ref_kwh, "ok"


def assess_store(option, profile, asset, store, cfg, consent_state=None, decision_status=None, planning_store=None,
                 scenario_note=None, ctx=None, preauth=None):
    """planning_store: the bounded copy used for planning (scenario process / service requirement), if any.
    preauth: (covered, reasons) from PreAuthorisation.check() when the consent basis is a pre-authorisation."""
    cl, why = classify_store(cfg, asset.id, store)
    active = np.asarray(store.p_max, float) > 0
    gates = [_electrical(profile, ctx, active=active, rated=_rated(profile, ctx))]
    sc = Gate("safety_critical")
    if cl == PROTECTED:
        sc.fail(f"protected: {why}", binding="protected load")
    elif cl == UNCLASSIFIED:
        sc.fail("unclassified store: not on the flexibility allowlist", binding="allowlist")
    else:
        sc.ok(f"allowlist {cl}: {why}")
        if asset.sector == "institutional":
            sc.cond("clinical staff may override at any time; critical loads stay on the essential bus", "operating")
    if option.params.get("requires_backup") or option.params.get("requires_islanding"):
        if not (asset.meta.get("grid_forming") and asset.meta.get("islanding_switch")):
            sc.fail("the action relies on backup / islanding capability that the asset does not declare",
                    binding="unsupported operating mode")
    dc = _data(profile)
    if not has_envelope(store):
        dc.unk("store has no explicit operating envelope / service requirement")
    else:
        dc.ok("explicit inventory bounds and service requirement")
    op = Gate("operational")
    if option.kind == "CONTINUE_NORMAL":
        op.ok("today's control")
    elif cl in (ELIGIBLE, UTILITY) and has_envelope(store):
        st = planning_store or store
        hrs = cfg["screening_window_hours"]
        pot, ref_kwh, msg = reduction_potential(st, hrs)
        pot0 = reduction_potential(store, hrs)[0] if planning_store is not None else pot
        op.evidence = dict(window_hours=hrs, reference_kwh=round(ref_kwh, 3), reduction_potential_kwh=round(pot, 3),
                           reduction_potential_without_scenario_requirement_kwh=round(pot0, 3), lp=msg,
                           meaning="theoretical single-store reduction potential under the store's own limits")
        if store.kind == "battery":
            op.ok("battery: charge/discharge within power, energy and end-of-day state of charge")
            op.notes.append("grid-following: no outage backup (Stage 11B)")
        elif msg != "ok":
            op.fail(f"{store.name}: {msg}", binding=scenario_note or store.service)
        elif ref_kwh < float(cfg["min_reduction_kwh"]):
            op.ok(f"no expected consumption in {hrs[0]:02d}:00-{hrs[1]:02d}:00; may be re-planned within its own "
                  f"window and constraints")
        elif pot < float(cfg["min_reduction_kwh"]):
            op.fail(f"no reduction possible in {hrs[0]:02d}:00-{hrs[1]:02d}:00 within the service constraints "
                    f"({pot:.2f} kWh < {cfg['min_reduction_kwh']} kWh)", binding=scenario_note or store.service)
        else:
            op.ok(f"{pot:.1f} kWh theoretically reducible in {hrs[0]:02d}:00-{hrs[1]:02d}:00 within its own limits")
            if planning_store is not None:
                op.cond(f"planned with the scenario requirement: {scenario_note}", "operating")
                if pot < pot0 - 1e-6:
                    op.binding.append(f"{scenario_note} (reduces potential {pot0:.1f} -> {pot:.1f} kWh)")
    else:
        op.ok("no change offered")
    part = _participation(consent_state, decision_status, utility=(cl == UTILITY), preauth=preauth,
                          option_kind=option.kind)
    gates += [op, sc, part, _economic(option, profile), dc]
    nd = "city coordinated LP (node limits, minimum intervention)" if option.kind != "CONTINUE_NORMAL" else "no action"
    return _result(option, gates, nd, consent_state or "", decision_status or "")


ACTION_CLASSES = ("CONTINUE_NORMAL", "ACCEPTED_FLEXIBLE", "PREAUTHORISED_FLEXIBLE", "UTILITY_FLEXIBLE",
                  "OTHER_PERMITTED_FLEXIBLE", "NOT_YET_AUTHORISED_FLEXIBLE", "NOT_AUTHORISED_FLEXIBLE",
                  "INFEASIBLE_FLEXIBLE", "INSUFFICIENT_DATA_FLEXIBLE")


def action_class(res: FeasibilityResult, basis=None):
    """Reporting class of an assessed option at the planning point (no effect on any decision):
    CONTINUE_NORMAL (no flexible action authorised), *_FLEXIBLE classes for an assessed flexible option.
    NOT_AUTHORISED_FLEXIBLE = technically passing gates but consent / pre-authorisation fails;
    INFEASIBLE_FLEXIBLE = an electrical, operational, safety, economic or data gate fails."""
    if res.option_kind == "CONTINUE_NORMAL":
        return "CONTINUE_NORMAL"
    if res.status == "INSUFFICIENT_DATA":
        return "INSUFFICIENT_DATA_FLEXIBLE"
    if res.status == "INFEASIBLE":
        technical = [n for n, g in res.gates.items() if g["outcome"] == "FAIL" and n != "participation"]
        return "INFEASIBLE_FLEXIBLE" if technical else "NOT_AUTHORISED_FLEXIBLE"
    if not res.executable:
        return "NOT_YET_AUTHORISED_FLEXIBLE"
    if basis == "PRE_AUTHORISATION":
        return "PREAUTHORISED_FLEXIBLE"
    if basis == "UTILITY_RESOURCE":
        return "UTILITY_FLEXIBLE"
    if res.consent_state in ("ACCEPTED", "OVERRIDDEN"):
        return "ACCEPTED_FLEXIBLE"
    return "OTHER_PERMITTED_FLEXIBLE"
