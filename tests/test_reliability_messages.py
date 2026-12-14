import numpy as np

from suryasetu.messages import household_thread
from suryasetu.reliability import failure_minutes, overload_interruptions


def test_no_interruption_below_rating():
    net = np.full(96, 0.95 * 250 * 0.8)
    assert overload_interruptions(net, 250)["minutes"] == 0


def test_sustained_overload_gives_load_relief():
    net = np.full(96, 100.0)
    net[76:79] = 1.05 * 250 * 0.8          # 45 minutes above rating
    r = overload_interruptions(net, 250)
    assert r["interruptions"] == 1 and r["minutes"] == 60


def test_severe_overload_trips_for_two_hours():
    net = np.full(96, 100.0)
    net[78] = 1.25 * 250 * 0.8
    r = overload_interruptions(net, 250)
    assert r["minutes"] == 120 and r["events"][0]["kind"] == "trip"


def test_failure_minutes_scale_with_ageing():
    assert failure_minutes(100, 100) == 0.10 * 24 * 60
    assert failure_minutes(50, 100) == 0.05 * 24 * 60


def test_household_thread_is_bilingual():
    kw = np.zeros(96)
    kw[48:52] = 0.75
    out = household_thread("Meena", [dict(kind="pump", p_max=0.75, suryasetu_kw=kw)], 5.0, ["tank full by 7 AM"])
    assert all(m["hi"] and m["en"] for m in out["thread"])
    assert "12:00" in out["thread"][0]["en"]
    assert set(out["reply_grammar"]) == {"1", "2", "3"}
