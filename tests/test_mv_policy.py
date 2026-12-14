"""M&V operating policy (approved after Stage 3.5): eligibility and labelling only; no calculation changes."""
from dataclasses import replace

import pytest

from suryasetu import mv_policy as P


def _fc(**kw):
    d = dict(model="suryasetu.forecast P50", version="145d787", issued_at="2026-06-18T16:00:00+05:30",
             target_date="2026-06-19", forecast_peak_kw=186.0, forecast_peak_time="21:15", inputs="day-ahead Tmax/Tmin")
    d.update(kw)
    return P.ForecastRecord(**d)


def _ev(**kw):
    d = dict(event_id="E-001", transformer_id="DT-4417", event_date="2026-06-19", window_start="18:00",
             window_end="23:45", selection_rule="day_ahead_forecast", selected_at="2026-06-18T17:30:00+05:30",
             settlement_method="transformer_event_day", data_source="SIMULATED", forecast=_fc())
    d.update(kw)
    return P.EventRecord(**d)


def test_day_ahead_with_forecast_is_eligible_and_labelled_simulated():
    e = P.classify(_ev())
    assert e.certified_transformer_mv and e.status == P.ELIGIBLE
    assert "SIMULATED" in e.label and "not field validation" in e.label


def test_field_data_label_says_method_validated_in_simulation_only():
    assert "VALIDATED IN SIMULATION ONLY" in P.classify(_ev(data_source="FIELD")).label


@pytest.mark.parametrize("rule", ["intraday_trigger", "realised_peak", "manual", "random"])
def test_other_selection_rules_are_not_certified(rule):
    e = P.classify(_ev(selection_rule=rule))
    assert e.status == P.NOT_CERTIFIABLE and not e.certified_transformer_mv


def test_same_day_commitment_is_not_day_ahead():
    e = P.classify(_ev(selected_at="2026-06-19T09:00:00+05:30"))
    assert e.status == P.NOT_CERTIFIABLE and any("not before the event day" in r for r in e.reasons)


def test_missing_or_inconsistent_forecast_is_not_certified():
    assert P.classify(_ev(forecast=None)).status == P.NOT_CERTIFIABLE
    assert P.classify(_ev(forecast=_fc(target_date="2026-06-20"))).status == P.NOT_CERTIFIABLE
    assert P.classify(_ev(forecast=_fc(issued_at="2026-06-18T18:00:00+05:30"))).status == P.NOT_CERTIFIABLE
    assert P.classify(_ev(forecast=_fc(version=""))).status == P.NOT_CERTIFIABLE


def test_window_outside_validated_window():
    assert P.classify(_ev(window_start="16:00")).status == P.NOT_CERTIFIABLE


def test_same_day_adjusted_never_for_settlement_and_holdout_is_pilot_only():
    assert P.classify(_ev(settlement_method="same_day_adjusted")).status == P.NOT_FOR_SETTLEMENT
    h = P.classify(_ev(settlement_method="household_holdout"))
    assert h.status == P.PILOT_ONLY and "not validated for commercial settlement" in h.label


def test_record_validation():
    assert P.check_record(_ev(selected_at="2026-06-18T17:30:00"))        # no UTC offset
    assert P.check_record(_ev(window_end="17:00"))
    assert P.check_record(_ev(data_source="REAL"))
    assert P.classify(_ev(selection_rule="tomorrow")).status == P.NOT_CERTIFIABLE
    assert P.check_record(_ev()) == []


def test_policy_does_not_touch_the_stage1_calculation():
    import inspect
    src = inspect.getsource(P)
    code = [ln for ln in src.splitlines() if ln.lstrip().startswith(("import ", "from "))]
    assert not any("mv_design" in ln or "mv_heavy" in ln for ln in code)   # no import of any estimator
