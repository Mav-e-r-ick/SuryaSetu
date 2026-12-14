"""
Stage 11C: consent state machine, decision records, pre-authorisation and the audit trace.

States: NOT_ENROLLED, ELIGIBLE, OFFERED, ACCEPTED, REJECTED, PRE_AUTHORISED, WITHDRAWN, EXPIRED, OVERRIDDEN,
INFEASIBLE. Only the transitions in TRANSITIONS are valid; any other raises ConsentError and is never applied.
The day-ahead planning point is 00:00 of the measured day (block 0). An acceptance recorded after it has decision
status PENDING (a processing status, not a consent state): the asset keeps its normal behaviour, and the decision is
carried to the next planning point while its offer is valid, otherwise closed as EXPIRED with a reason.
Simulation timeline (corrected revision): the SYNTHETIC cohort's standing programme enrolment is decided at D-5 12:00
and effective from D-4 00:00 (before the first warm-up day); measured-day withdrawals carry their own time. The audit trace of each offer runs
Offer -> Feasibility -> Decision -> Eligibility -> Plan -> Execution -> Outcome.
All customer decisions in Stage 11C are SYNTHETIC (personas or scenario settings); none is real customer feedback.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

STATES = ("NOT_ENROLLED", "ELIGIBLE", "OFFERED", "ACCEPTED", "REJECTED", "PRE_AUTHORISED", "WITHDRAWN", "EXPIRED",
          "OVERRIDDEN", "INFEASIBLE")
TRANSITIONS = {
    "NOT_ENROLLED": {"ELIGIBLE", "INFEASIBLE"},
    "ELIGIBLE": {"OFFERED", "PRE_AUTHORISED", "INFEASIBLE", "NOT_ENROLLED"},
    "OFFERED": {"ACCEPTED", "REJECTED", "EXPIRED", "INFEASIBLE"},
    "PRE_AUTHORISED": {"ACCEPTED", "OFFERED", "WITHDRAWN", "EXPIRED", "INFEASIBLE"},
    "ACCEPTED": {"WITHDRAWN", "OVERRIDDEN", "EXPIRED"},
    "OVERRIDDEN": {"ACCEPTED", "EXPIRED", "WITHDRAWN"},
    "REJECTED": {"ELIGIBLE"},
    "WITHDRAWN": {"ELIGIBLE"},
    "EXPIRED": {"ELIGIBLE"},
    "INFEASIBLE": {"ELIGIBLE"},
}
TRACE_STAGES = ("Offer", "Feasibility", "Decision", "Eligibility", "Plan", "Execution", "Outcome")
PLANNING_POINT_BLOCK = 0            # 00:00 day-ahead planning point of the measured day


class ConsentError(ValueError):
    pass


def hhmm(b):
    return f"{int(b) // 4 % 24:02d}:{int(b) % 4 * 15:02d}"


# ------------------------------------------------------------------------------------------------ simulation time
# One simulation clock, local time of the reference city (IST, no daylight saving). A time is (day offset relative to
# the measured day D, block 0..95); 'D-1 20:00' is (-1, 80). Absolute block = day * 96 + block.
WARMUP_DAYS = 4
COHORT_DECISION = (-(WARMUP_DAYS + 1), 48)        # D-5 12:00: standing programme enrolment decided (SYNTHETIC cohort)
COHORT_EFFECTIVE = (-WARMUP_DAYS, 0)              # effective from D-4 00:00, i.e. before the first warm-up day
PLANNING_POINT = (0, PLANNING_POINT_BLOCK)        # D 00:00 day-ahead planning point of the measured day
DAY_END = (1, 0)                                  # D+1 00:00 = end of the simulated horizon


def t_abs(t):
    return int(t[0]) * 96 + int(t[1])


def t_str(t):
    d = int(t[0])
    return f"{'D' if d == 0 else (f'D{d:+d}')} {hhmm(t[1])}"


def effective_planning_point(t):
    """First day-ahead planning point (00:00) at or after time t: a decision can only enter a plan made after it."""
    d, b = int(t[0]), int(t[1])
    return (d, 0) if b == 0 else (d + 1, 0)


def resolve_pending(decided_at, valid_until, planning_point):
    """Lifecycle of an accepted decision at a planning point (decision status, not consent state).
    ACTIONABLE  decided at or before the planning point, offer still valid there
    PENDING     decided after this planning point, offer valid at a later planning point (carried forward)
    EXPIRED     the offer is no longer valid at the first planning point the decision could enter"""
    first = effective_planning_point(decided_at)
    if t_abs(first) >= t_abs(valid_until):
        return "EXPIRED", f"offer valid until {t_str(valid_until)}; earliest planning point {t_str(first)}"
    if t_abs(first) <= t_abs(planning_point):
        return "ACTIONABLE", f"decided {t_str(decided_at)}, at or before the planning point {t_str(planning_point)}"
    return "PENDING", (f"decided {t_str(decided_at)}, after the planning point {t_str(planning_point)}; "
                       f"carried to {t_str(first)} (offer valid until {t_str(valid_until)})")


def withdrawal_effect(withdrawn_at, planning_point=PLANNING_POINT):
    """When a withdrawal stops control. Before (or at) the planning point: the asset is excluded from that plan.
    After it: Engine 2 cannot change enrolment within a day, so the household takes control at the withdrawal time
    through the existing one-tap override until 24:00, and the asset is excluded from the next plan."""
    if t_abs(withdrawn_at) <= t_abs(planning_point):
        return dict(mode="excluded_from_plan", from_block=0)
    if int(withdrawn_at[0]) != int(planning_point[0]):
        raise ConsentError("withdrawal after the simulated day")
    return dict(mode="household_override_until_day_end", from_block=int(withdrawn_at[1]))


# ------------------------------------------------------------------------------------------------ pre-authorisation
# Metric used for each asset category; a pre-authorisation must bound exactly these (fail closed otherwise).
ACTION_METRIC = {"ev": "shifted_energy_kwh", "thermal": "shifted_energy_kwh", "tank": "shifted_energy_kwh",
                 "buffer": "shifted_energy_kwh", "production": "shifted_energy_kwh",
                 "res_ac": "band_k", "res_ev_delay": "delay_blocks", "res_pump": "shifted_energy_kwh"}
IMPACT_METRIC = {"ev": "departure_shortfall_kwh", "thermal": "service_bound_breach_blocks",
                 "tank": "service_bound_breach_blocks", "buffer": "service_bound_breach_blocks",
                 "production": "quota_shortfall_kwh", "res_ac": "comfort_deviation_k",
                 "res_ev_delay": "departure_shortfall_kwh", "res_pump": "water_shortfall_kwh"}


# Sign convention: every Stage 11C action and impact metric is a NON-NEGATIVE MAGNITUDE (energy shifted, band
# width, delay length, shortfall, breach count). No signed metric is defined, so a negative value is invalid.
METRIC_DOMAIN = {"shifted_energy_kwh": ("kWh", False), "band_k": ("K", False), "delay_blocks": ("blocks", True),
                 "departure_shortfall_kwh": ("kWh", False), "service_bound_breach_blocks": ("blocks", True),
                 "quota_shortfall_kwh": ("kWh", False), "comfort_deviation_k": ("K", False),
                 "water_shortfall_kwh": ("kWh", False)}


def _valid(metric, x):
    """(value, None) or (None, reason): finite, non-negative, integral where the metric counts blocks."""
    if isinstance(x, bool):
        return None, "boolean is not a magnitude"
    v = _num(x)
    if v is None:
        return None, "missing, non-numeric, NaN or infinite"
    if v < 0:
        return None, f"negative ({v:g}); {metric} is a non-negative magnitude"
    if METRIC_DOMAIN.get(metric, ("", False))[1] and abs(v - round(v)) > 1e-9:
        return None, f"not a whole number of blocks ({v:g})"
    return v, None


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and abs(v) != float("inf") else None


@dataclass
class PreAuthorisation:
    """A standing authorisation. It covers an offer ONLY when every condition holds (check()); anything else needs an
    explicit offer. Fails closed: a missing or non-numeric bound, or an unknown asset category, is not covered.
    Window semantics (conservative): the offer's whole active window [b0, b1) must lie inside the permission window
    [h0*4, h1*4) of the day; overlap is not enough. Times are simulation-local (IST)."""
    customer_id: str
    assets: list                        # asset selectors: "name:<store name>" or "kind:<store kind>"
    scope: list                         # option kinds covered, e.g. ["COORDINATED_SCHEDULE"]
    window_hours: tuple                 # (h0, h1), 0 <= h0 < h1 <= 24
    max_action: dict                    # {metric: limit}, metric per ACTION_METRIC
    max_impact: dict                    # {metric: limit}, metric per IMPACT_METRIC
    scenarios: list
    effective_from: str                 # ISO date (inclusive)
    expiry: str                         # ISO date (inclusive)
    withdrawn: bool = False
    withdrawn_at: str | None = None

    def check(self, customer_id, asset_name, category, option_kind, scenario, date, offer_window, action, impact):
        """(covered, reasons). offer_window: (b0, b1) blocks of the day; action / impact: {metric: proposed value}."""
        why = []
        d = str(date)[:10]
        if customer_id != self.customer_id:
            why.append("different customer")
        if not any(a == f"name:{asset_name}" or a == f"kind:{category}" for a in (self.assets or [])):
            why.append(f"asset {asset_name} not in scope")
        if option_kind not in (self.scope or []):
            why.append(f"option {option_kind} not in scope")
        if scenario not in (self.scenarios or []):
            why.append(f"scenario {scenario} not covered")
        if self.withdrawn:
            why.append(f"withdrawn{' at ' + self.withdrawn_at if self.withdrawn_at else ''}")
        if not self.effective_from or d < self.effective_from:
            why.append(f"not yet effective on {d}")
        if not self.expiry or d > self.expiry:
            why.append(f"expired ({self.expiry})")
        try:
            h0, h1 = (float(x) for x in self.window_hours)
            b0, b1 = (int(x) for x in offer_window)
            if not (0 <= h0 < h1 <= 24) or b1 <= b0:
                why.append("invalid window")
            elif b0 < h0 * 4 or b1 > h1 * 4:
                why.append(f"offer window {hhmm(b0)}-{hhmm(b1) if b1 < 96 else '24:00'} outside permission "
                           f"{h0:g}-{h1:g} h")
        except (TypeError, ValueError):
            why.append("window missing or not interpretable")
        for kind, table, lim, prop in (("action", ACTION_METRIC, self.max_action, action),
                                       ("impact", IMPACT_METRIC, self.max_impact, impact)):
            m = table.get(category)
            if m is None:
                why.append(f"no {kind} metric defined for category {category}")
                continue
            extra = sorted(set(prop or {}) - {m})
            if extra:
                why.append(f"proposed {kind} carries {extra}: incompatible with {m} ({METRIC_DOMAIN[m][0]})")
            if (lim or {}).get(m) is None:
                why.append(f"max {kind} bound '{m}' missing")
                continue
            L, e1 = _valid(m, lim.get(m))
            if e1:
                why.append(f"max {kind} bound '{m}' invalid: {e1}")
                continue
            if (prop or {}).get(m) is None:
                why.append(f"proposed {kind} '{m}' missing")
                continue
            v, e2 = _valid(m, prop.get(m))
            if e2:
                why.append(f"proposed {kind} '{m}' invalid: {e2}")
            elif v > L + 1e-9:
                why.append(f"{kind} {m} {v:.4g} exceeds the maximum {L:.4g}")
        return (not why), why

    def covers(self, *a, **k):
        raise ConsentError("covers() is replaced by check(): every limit must be evaluated")

    def to_json(self):
        return asdict(self)


@dataclass
class DecisionRecord:
    decision_id: str
    customer_id: str
    offer_id: str
    asset: str
    scenario: str
    planning_window: str
    decision: str                       # ACCEPTED | REJECTED | PRE_AUTHORISED | WITHDRAWN | OVERRIDDEN | PENDING | ...
    consent_basis: str                  # EXPLICIT_OFFER | PRE_AUTHORISATION | UTILITY_RESOURCE | NONE
    sim_time: str                       # date + hh:mm of the decision (simulated)
    reason: str
    restrictions: dict
    resulting_availability: str         # what the planner may do with the asset on the measured day
    decision_status: str = "DECIDED"    # DECIDED | ACTIONABLE | PENDING | EXPIRED | CLOSED (processing status)
    effective_from: str = ""            # simulation time the decision can first act (a planning point)
    effective_until: str = ""           # end of the decision's validity
    closure_reason: str = ""

    def to_json(self):
        return asdict(self)


@dataclass
class Consent:
    """Consent state of one (customer, asset) pair with its full history."""
    customer_id: str
    asset: str
    state: str = "NOT_ENROLLED"
    history: list = field(default_factory=list)

    def to(self, new, sim_time, reason="", at=None):
        """Transition at simulation time sim_time (string) / at = (day offset, block). Invalid -> ConsentError,
        state and history unchanged. Times must not go backwards."""
        if new not in STATES:
            raise ConsentError(f"unknown state {new}")
        if new not in TRANSITIONS[self.state]:
            raise ConsentError(f"{self.customer_id}/{self.asset}: {self.state} -> {new} is not a valid transition")
        a = None if at is None else t_abs(at)
        if a is not None and self.history and self.history[-1].get("at") is not None and a < self.history[-1]["at"]:
            raise ConsentError(f"{self.customer_id}/{self.asset}: transition at {sim_time} is earlier than the last")
        self.history.append(dict(frm=self.state, to=new, sim_time=sim_time, reason=reason, at=a))
        self.state = new
        return self

    def state_at(self, t):
        """Consent state in force at simulation time t (transitions at or before t)."""
        st = self.history[0]["frm"] if self.history else self.state
        for h in self.history:
            if h.get("at") is None or h["at"] <= t_abs(t):
                st = h["to"]
            else:
                break
        return st


class Ledger:
    """Consent states, decision records and the per-offer audit trace for one scenario run."""

    def __init__(self, scenario, date):
        self.scenario, self.date = scenario, str(date)
        self.consents: dict = {}
        self.decisions: list = []
        self.trace: dict = {}
        self._n = 0

    def consent(self, customer_id, asset, initial="NOT_ENROLLED"):
        k = (customer_id, asset)
        if k not in self.consents:
            self.consents[k] = Consent(customer_id, asset, initial)
        return self.consents[k]

    def step(self, offer_id, stage, **data):
        if stage not in TRACE_STAGES:
            raise ValueError(stage)
        tr = self.trace.setdefault(offer_id, [])
        done = [s["stage"] for s in tr]
        if stage in done:
            raise ConsentError(f"{offer_id}: stage {stage} recorded twice")
        exp = TRACE_STAGES[len(done)]
        if stage != exp:
            raise ConsentError(f"{offer_id}: trace out of order ({stage} after {done[-1] if done else 'nothing'})")
        tr.append(dict(stage=stage, **data))

    def decide(self, customer_id, offer_id, asset, decision, basis, at, reason, restrictions=None,
               valid_until=DAY_END, planning_point=PLANNING_POINT, effective_from=None):
        """Record a decision taken at simulation time `at` = (day offset, block). For an acceptance the decision
        status follows resolve_pending(): ACTIONABLE (in the plan at `planning_point`), PENDING (after it; carried
        while the offer is valid) or EXPIRED (no valid planning point left). Other decisions are DECIDED."""
        self._n += 1
        status, why = ("DECIDED", "")
        if decision == "ACCEPTED":
            status, why = resolve_pending(at, valid_until, planning_point)
        eff = effective_from if effective_from is not None else effective_planning_point(at)
        avail = _availability(decision) if status in ("DECIDED", "ACTIONABLE") else \
            f"{status}: not in the day-ahead plan of {t_str(planning_point)}; normal behaviour ({why})"
        rec = DecisionRecord(f"{self.scenario}:D{self._n:05d}", customer_id, offer_id, asset, self.scenario,
                             f"{self.date} 00:00-24:00 (day-ahead at {t_str(planning_point)})", decision, basis,
                             t_str(at), reason, restrictions or {}, avail, decision_status=status,
                             effective_from=t_str(eff), effective_until=t_str(valid_until), closure_reason=why)
        self.decisions.append(rec)
        return rec

    def close(self, rec, at, status, reason):
        """Close a PENDING decision (e.g. EXPIRED when the offer validity ends); the reason is recorded."""
        if rec.decision_status != "PENDING":
            raise ConsentError(f"{rec.decision_id}: only a PENDING decision can be closed ({rec.decision_status})")
        rec.decision_status, rec.closure_reason = status, f"{reason} at {t_str(at)}"
        return rec

    def to_json(self):
        return dict(scenario=self.scenario, date=self.date,
                    consents=[dict(customer_id=c.customer_id, asset=c.asset, state=c.state, history=c.history)
                              for c in self.consents.values()],
                    decisions=[d.to_json() for d in self.decisions], trace=self.trace,
                    state_counts={s: sum(c.state == s for c in self.consents.values()) for s in STATES})


def _availability(decision):
    return {"ACCEPTED": "controllable within the accepted option's limits",
            "PRE_AUTHORISED": "controllable within the pre-authorised scope",
            "UTILITY_RESOURCE": "utility-dispatched within its operating constraints",
            "REJECTED": "normal behaviour (own control)", "WITHDRAWN": "normal behaviour (own control)",
            "OVERRIDDEN": "household override: normal behaviour in the override window",
            "EXPIRED": "normal behaviour (own control)", "INFEASIBLE": "normal behaviour (own control)"}.get(
        decision, "normal behaviour (own control)")
