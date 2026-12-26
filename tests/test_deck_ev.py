"""A3: SYNTHETIC EV sessions and the coordinator (pure functions), plus the saved year."""
import numpy as np
import pytest

from suryasetu.deck import common as C, ev_coordinator as EC, ev_sessions as EV


def test_fleet_is_nested_and_sized():
    a, b = EV.fleet(251, 0.05), EV.fleet(251, 0.15)
    assert len(a) == round(0.05 * 251) and len(b) == round(0.15 * 251)
    assert set(a) <= set(b)


def test_sessions_one_charge_point_per_vehicle():
    s = EV.day_sessions(EV.fleet(251, 0.30), 200)
    ids = [x["cp_id"] for x in s]
    assert len(ids) == len(set(ids))
    assert all(x["actual_depart"] <= x["depart"] for x in s)


def test_water_fill_respects_need_and_power():
    lv = np.linspace(100, 50, 96)
    blocks = np.arange(70, 96)
    x = EC.water_fill(lv, blocks, 10.0, 3.3)
    assert x.sum() * 0.25 == pytest.approx(10.0) and x.max() <= 3.3 + 1e-9
    assert x[:70].sum() == 0


def test_saved_year_reports_misses():
    f = C.latest("EV-DT4417")
    if f is None:
        pytest.skip("A3 run not computed")
    st = C.jload(f / "statement.json")
    assert [s["share_pct"] for s in st["shares"]] == [0, 5, 15, 30]
    for s in st["shares"]:
        assert s["year_peak_coord_kw"] <= s["year_peak_unc_kw"] + 0.5
        assert s["missed_sessions_coord"] >= 0 and "missed_kwh_coord" in s
    assert all(o["accepted"] == o["charge_points"] for o in st["ocpp"])
