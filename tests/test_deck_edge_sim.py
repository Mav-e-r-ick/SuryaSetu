"""C4: the existing edge gateway goes offline 30 min after the cloud is cut; no-cloud beside cloud is saved."""
import pytest

from suryasetu.deck import common as C, edge_sim as E


def test_fault_timeline():
    t = E.fault_timeline(cut_after_min=10, horizon_min=60)
    off = [r["minute"] for r in t if r["offline"]]
    assert off and off[0] in (40, 41) and not any(r["offline"] for r in t if r["minute"] < 40)   # 30 min after the last heartbeat (minute 10)


def test_saved_side_by_side():
    f = C.latest("EDGE")
    if f is None:
        pytest.skip("C4 run not computed")
    s = C.jload(f / "statement.json")["side_by_side"]
    for k in ("evening_peak_mean_kw", "hours_above_80", "loss_of_life_h", "purchase_cost_inr"):
        assert set(s[k]) == {"usual", "cloud", "no_cloud"}
    assert "unmet_ev_kwh_no_cloud" in s
