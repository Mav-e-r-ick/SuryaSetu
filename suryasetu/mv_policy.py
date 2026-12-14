"""
M&V operating policy (approved 29 Nov 2026 after Stage 3.5). Presentation and eligibility only.

This module does NOT change any calculation. The Stage 1 event-day estimator in `mv_design.py` is unchanged. This
module decides which events may be PRESENTED as certified transformer-level reductions, and it records what that
decision needs.

Policy
  1. Transformer-level M&V eligibility is restricted to events committed DAY-AHEAD using a documented forecast.
  2. Each event records the forecast, the event-selection timestamp, the event window and the selection rule.
  3. Intraday-triggered and realised-peak-selected events are never presented as certified transformer-level
     reductions. (Stage 3.5: Stage 1 bias -3.2 kW and 50 % coverage for intraday triggers; -9.7 kW and 0 % for
     realised-peak selection; SIMULATED.)
  4. Same-day pre-event adjustments are not used for settlement (Stage 3.5: +3 to +9 kW over-credit on managed days).
  5. Household randomised holdout is a PROPOSED PILOT METHOD, not a validated commercial settlement method.
  6. Validation results are SIMULATED. Day-ahead eligibility does not mean field validation; the 96 % day-ahead
     campaign coverage is a simulation result.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, time, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
VALIDATED_WINDOW = (time(18, 0), time(23, 59))      # mv_design.W_START (18:00) to end of day

SELECTION_RULES = ("day_ahead_forecast", "intraday_trigger", "realised_peak", "random", "manual")
SETTLEMENT_METHODS = ("transformer_event_day", "household_holdout", "same_day_adjusted")
DATA_SOURCES = ("SIMULATED", "FIELD")

ELIGIBLE = "ELIGIBLE_TRANSFORMER_MV"
NOT_CERTIFIABLE = "NOT_CERTIFIABLE_TRANSFORMER_MV"
NOT_FOR_SETTLEMENT = "NOT_FOR_SETTLEMENT"
PILOT_ONLY = "PROPOSED_PILOT_METHOD"


@dataclass
class ForecastRecord:
    model: str                       # e.g. "suryasetu.forecast P50, persistence + weather"
    version: str                     # git commit or model version
    issued_at: str                   # ISO 8601 with offset
    target_date: str                 # YYYY-MM-DD (local)
    forecast_peak_kw: float
    forecast_peak_time: str          # HH:MM local
    inputs: str = ""                 # e.g. "IMD day-ahead Tmax/Tmin; last 7 days of DT meter"


@dataclass
class EventRecord:
    event_id: str
    transformer_id: str
    event_date: str                  # YYYY-MM-DD (local, IST)
    window_start: str                # HH:MM local
    window_end: str                  # HH:MM local
    selection_rule: str
    selected_at: str                 # ISO 8601 with offset: when the event was committed
    settlement_method: str
    data_source: str
    forecast: ForecastRecord | None = None
    notes: str = ""

    def to_dict(self):
        return asdict(self)


@dataclass
class Eligibility:
    status: str
    label: str
    reasons: list = field(default_factory=list)

    @property
    def certified_transformer_mv(self) -> bool:
        return self.status == ELIGIBLE


def _ts(s):
    t = datetime.fromisoformat(s)
    if t.tzinfo is None:
        raise ValueError(f"timestamp {s!r} has no UTC offset")
    return t


def _hm(s):
    return datetime.strptime(s, "%H:%M").time()


def check_record(r: EventRecord) -> list:
    """Structural problems with the record itself (missing or malformed fields)."""
    err = []
    if r.selection_rule not in SELECTION_RULES:
        err.append(f"selection_rule {r.selection_rule!r} not in {SELECTION_RULES}")
    if r.settlement_method not in SETTLEMENT_METHODS:
        err.append(f"settlement_method {r.settlement_method!r} not in {SETTLEMENT_METHODS}")
    if r.data_source not in DATA_SOURCES:
        err.append(f"data_source {r.data_source!r} must be SIMULATED or FIELD")
    try:
        datetime.strptime(r.event_date, "%Y-%m-%d")
        if _hm(r.window_end) <= _hm(r.window_start):
            err.append("window_end must be after window_start")
        _ts(r.selected_at)
    except ValueError as e:
        err.append(str(e))
    if not r.event_id or not r.transformer_id:
        err.append("event_id and transformer_id are required")
    return err


def classify(r: EventRecord) -> Eligibility:
    """Apply the operating policy. Never changes an estimate; decides only how it may be presented."""
    sim = r.data_source == "SIMULATED"
    tag = "SIMULATED" if sim else "FIELD DATA, METHOD VALIDATED IN SIMULATION ONLY"
    bad = check_record(r)
    if bad:
        return Eligibility(NOT_CERTIFIABLE, f"Incomplete event record ({tag})", bad)
    if r.settlement_method == "same_day_adjusted":
        return Eligibility(NOT_FOR_SETTLEMENT, f"Same-day adjusted estimate, not for settlement ({tag})",
                           ["policy 4: same-day pre-event adjustments are not used for settlement"])
    if r.settlement_method == "household_holdout":
        return Eligibility(PILOT_ONLY, f"Household holdout, proposed pilot method, not validated for commercial "
                                       f"settlement ({tag})", ["policy 5"])
    reasons = []
    if r.selection_rule != "day_ahead_forecast":
        reasons.append(f"policy 1/3: selection rule {r.selection_rule!r} is not a day-ahead forecast commitment")
    if r.forecast is None:
        reasons.append("policy 2: no forecast recorded")
    day_start = datetime.combine(datetime.strptime(r.event_date, "%Y-%m-%d").date(), time(0, 0), IST)
    if _ts(r.selected_at) >= day_start:
        reasons.append(f"policy 1: committed at {r.selected_at}, not before the event day ({day_start.isoformat()})")
    if r.forecast is not None:
        f = r.forecast
        try:
            if f.target_date != r.event_date:
                reasons.append(f"forecast target date {f.target_date} differs from event date {r.event_date}")
            if _ts(f.issued_at) > _ts(r.selected_at):
                reasons.append("forecast issued after the event was selected")
            if not f.model or not f.version:
                reasons.append("forecast model and version must be recorded")
        except ValueError as e:
            reasons.append(f"forecast record: {e}")
    if _hm(r.window_start) < VALIDATED_WINDOW[0] or _hm(r.window_end) > VALIDATED_WINDOW[1]:
        reasons.append("event window lies outside the validated 18:00-24:00 window of the Stage 1 method")
    if reasons:
        return Eligibility(NOT_CERTIFIABLE, f"Not a certified transformer-level reduction ({tag})", reasons)
    return Eligibility(ELIGIBLE, f"Eligible for transformer-level M&V: day-ahead committed with recorded forecast "
                                 f"({tag}; eligibility is not field validation)", [])
