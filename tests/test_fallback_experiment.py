"""EXPERIMENTAL fallback objectives (objective study after the Stage 4B review). Production ("l1") must be unchanged."""
import numpy as np
import pytest

from suryasetu import feeder_opt as FO
from suryasetu.config import DT_H
from test_feeder_opt import _inputs, _lim, _tx


@pytest.fixture(scope="module")
def three():
    return [_tx(11, 25.0), _tx(22, 20.0), _tx(33, 16.0)]


def _exc(plans, L):
    h = sum(p["net"] for p in plans)
    e = np.clip(np.abs(h) - L, 0, None)
    return e.max(), e.sum() * DT_H


def test_production_default_is_l1_and_unchanged(three):
    L = 0.7 * sum(p["net"] for p in FO.feeder_plan(_inputs(three), 0, [])[0]).max()
    a, ia = FO.feeder_plan(_inputs(three), 0, [_lim("head", (0, 1, 2), L)])
    b, ib = FO.feeder_plan(_inputs(three), 0, [_lim("head", (0, 1, 2), L)], fallback="l1")
    assert ia["fallback"] == "l1" and ia["status"] == "relaxed"
    for p, q in zip(a, b):
        assert np.array_equal(p["p"], q["p"]) and p["objective"] == q["objective"]
    assert ia["min_violation_kwh"] == ib["min_violation_kwh"]
    with pytest.raises(ValueError):
        FO.feeder_plan(_inputs(three), 0, [], fallback="linf")


@pytest.mark.parametrize("frac", [0.6, 0.8])
def test_minimax_lowers_worst_violation_and_lex_recovers_energy(three, frac):
    L = frac * sum(p["net"] for p in FO.feeder_plan(_inputs(three), 0, [])[0]).max()
    out = {fb: FO.feeder_plan(_inputs(three), 0, [_lim("head", (0, 1, 2), L)], fallback=fb) for fb in FO.FALLBACKS}
    m = {fb: _exc(out[fb][0], L) for fb in out}
    assert all(out[fb][1]["status"] == "relaxed" for fb in out)
    assert m["minimax"][0] <= m["l1"][0] + 1e-6                     # worst exceedance no larger than L1's
    assert m["lex"][0] <= m["minimax"][0] * (1 + 1e-3) + 1e-4        # lex keeps the minimax worst case
    assert m["lex"][1] <= m["minimax"][1] + 1e-6                     # and no more total energy than pure minimax
    assert m["lex"][1] >= m["l1"][1] - 1e-6                          # L1 is the energy minimum
    z = out["lex"][1]["max_normalised_violation_planned"]
    assert z == pytest.approx(m["lex"][0] / L, rel=1e-3, abs=1e-4)


def test_experimental_fallbacks_hold_household_service(three):
    for fb in ("minimax", "lex"):
        plans, info = FO.feeder_plan(_inputs(three), 0, [_lim("head", (0, 1, 2), 1.0)], fallback=fb)
        assert info["status"] == "relaxed"
        assert info["service_slack_plan"] <= info["service_slack_ref"] + info["service_tol"] + 1e-9


def test_minimax_counts_transformer_breach_on_its_own_rating(three):
    """With one transformer too small for its own load, the normalised optimum z* covers that transformer's
    unavoidable breach as a fraction of ITS limit, and the head is never met by a larger local breach."""
    small = [_tx(11, 3.0), _tx(22, 20.0), _tx(33, 16.0)]
    inp = _inputs(small)
    L = 0.98 * sum(p["net"] for p in FO.feeder_plan(inp, 0, [])[0]).max()
    for fb in ("minimax", "lex"):
        plans, info = FO.feeder_plan(_inputs(small), 0, [_lim("head", (0, 1, 2), L)], fallback=fb)
        cfg = small[0]["cfg"]
        lim = cfg.opt.loading_hard_cap * cfg.dt.rating_kva
        local = max(0.0, (plans[0]["net"] / cfg.dt.power_factor - lim).max()) / lim
        z = info["max_normalised_violation_planned"]
        assert local <= z * (1 + 1e-3) + 1e-4
        head_norm = max(0.0, (np.abs(sum(p["net"] for p in plans)) - L).max()) / L
        assert head_norm <= z * (1 + 1e-3) + 1e-4
