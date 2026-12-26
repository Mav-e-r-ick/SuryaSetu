"""Meena with an e-car (suryasetu/deck/household_ev.py): the money arithmetic and the saved run's consistency."""
import numpy as np
import pytest

from suryasetu.deck import household_ev as HEV


def test_day_money_pays_only_for_kwh_moved_out_of_the_window():
    rate = np.full(96, 6.0)
    rate[72:92] = 6.6                                   # 18:00-23:00 dearer, as A-DK-BT-05
    usual, ss = np.zeros(96), np.zeros(96)
    usual[76:80] = 3.3                                  # 19:00-20:00 at 3.3 kW = 3.3 kWh in the peak
    ss[8:12] = 3.3                                      # 02:00-03:00
    m = HEV.day_money(usual, ss, rate)
    assert m["moved_out_of_peak_kwh"] == pytest.approx(3.3)
    assert m["payment_inr"] == pytest.approx(3.3 * 3.0 * 0.8)
    assert m["bill_saving_inr"] == pytest.approx(3.3 * 0.6)
    assert m["credit_inr"] == 0.0
    worse = HEV.day_money(ss, usual, rate)              # a plan that costs her more is credited back to zero
    assert worse["total_inr"] == pytest.approx(0.0)


def test_meena_car_uses_the_a3_car_ranges():
    c = HEV.meena_car(17)
    assert c == HEV.meena_car(17) and c["kind"] == "car" and c["p_kw"] == 3.3
    assert 4.0 <= c["need_kwh"] <= 10.0 and 70 <= c["arrive"] <= 84 and 28 <= c["depart"] <= 36


def test_saved_run_is_consistent():
    st = HEV.latest()
    if st is None:
        pytest.skip("run py -3 -m suryasetu.deck.household_ev first")
    m = st["money"]
    assert m["year_inr"] == pytest.approx(m["ev_year_inr"] + m["ac_pump_year_inr"])
    assert m["ev_year_inr"] == pytest.approx(m["bill_saving_year_inr"] + m["payment_year_inr"] + m["credit_year_inr"])
    assert m["per_day_inr"] == pytest.approx(m["year_inr"] / 365)
    assert m["payment_year_inr"] == pytest.approx(m["moved_out_of_peak_kwh_day"] * 365 * 2.4, rel=1e-6)
    assert 0 < st["delivery"]["delivered_kwh"] <= st["delivery"]["need_kwh"]
    assert "SIMULATED_EXECUTION" in st["labels"]["money"]
