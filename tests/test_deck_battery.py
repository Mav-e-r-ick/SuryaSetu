"""A4: battery dispatch keeps the bank at its usual peak; the money is side by side with no battery."""
import numpy as np
import pytest

from suryasetu.deck import battery as BS, common as C


def test_dispatch_caps_the_bank():
    plan = np.full(96, 80.0)
    plan[64:72] = 120.0
    b = BS.dispatch(plan, 100.0)
    assert (plan + b)[64:72].max() <= 100.0 + 1e-6
    assert b[b > 0].sum() > 0 and BS.energy_needed(b) > 0


def test_saved_run_has_three_capex_cases():
    f = C.latest("BS")
    if f is None:
        pytest.skip("A4 run not computed")
    st = C.jload(f / "statement.json")
    assert set(st["money"]) == {"low", "central", "high"}
    s = st["side_by_side"]
    assert s["saving_with_battery_inr"] >= s["saving_no_battery_inr"] and s["limits_hold"] is True
