"""Stage 11C final acceptance-condition patch: EV-shift electrical rule (deterministic fixture), stored cooling on
withdrawal, pre-authorisation input validation, consistent audit trace and action-class reporting."""
import copy

import numpy as np
import pandas as pd
import pytest

from suryasetu import consent as CS
from suryasetu import feasibility as FE
from suryasetu import options as OP
from suryasetu import realdt as R
from suryasetu.config import BLOCKS, DT_H
from suryasetu.simulate import flatten, physics

DATE = "2020-06-20"


@pytest.fixture(scope="module")
def run():
    from suryasetu import choice_sim as CH
    return CH.ChoiceRun(R.load_real(verbose=False), log=lambda *a: None)


# ------------------------------------------------------------------------------------------------ EV-shift rule
def _ctx_low(run):
    """Every rated element lightly loaded (20 % of its limit) all day: no electrical objection anywhere."""
    ctx = copy.deepcopy(run.ctx)
    for n in ctx.nodes.values():
        if n.get("expected_kw") is not None and n.get("limit_kw") is not None:
            n["expected_kw"] = np.full(BLOCKS, 0.2 * float(n["limit_kw"]))
    return ctx


def _delay_household(run):
    led = CS.Ledger("pick", DATE)
    _, rows, _ = run.residential_decisions(led, 0.9)
    r = next(r for r in rows if r["kind"] == "ev" and r["option"].startswith("EV_DELAY") and r["state"] == "ACCEPTED")
    return r


def test_ev_shift_rule_rejects_congested_destination(run):
    r = _delay_household(run)
    t, home, k = r["t"], r["home"], int(r["option"].split("_")[-1])
    dt = run.net0.dt[t]
    src, dst, kw = OP.ev_delay_shift(dt, home, DATE, k)
    assert src.any() and dst.any() and kw > 0                       # a real, valid original session and shift
    good, bad = _ctx_low(run), _ctx_low(run)
    lim = float(bad.nodes[t]["limit_kw"])
    bad.nodes[t]["expected_kw"][dst] = lim - 0.5 * kw                 # destination + kW > limit at the transformer
    prof = run.by_id[r["customer_id"]]
    dev = run.devices[(t, home, "ev")]
    opt = OP.Option("o", prof.customer_id, "ev", r["option"], dict(delay_blocks=k), "")
    rg = FE.assess_residential(opt, prof, dev=dev, dt=dt, date=DATE, consent_state="ACCEPTED", ctx=good)
    rb = FE.assess_residential(opt, prof, dev=dev, dt=dt, date=DATE, consent_state="ACCEPTED", ctx=bad)
    assert rg.status == "FEASIBLE" and rg.executable                  # the feasible alternative is distinguishable
    assert rb.status == "INFEASIBLE" and not rb.executable
    assert rb.binding_constraints == [f"{t} limit"]
    fb = int(np.flatnonzero(dst)[0])
    v = rb.gates["electrical"]["evidence"]["shift_violations"]
    assert v[0]["node"] == t and v[0]["first_block"] == fb and v[0]["time"] == f"{fb // 4:02d}:{fb % 4 * 15:02d}"
    assert any(f"at {t} from block {fb}" in f for f in rb.failed_conditions)
    # through the real decision flow: the delay is not applied; the original charging demand stays
    old = run.ctx
    try:
        run.ctx = bad
        led = CS.Ledger("bad", DATE)
        pol_b, rows_b, _ = run.residential_decisions(led, 0.9)
        run.ctx = good
        led_g = CS.Ledger("good", DATE)
        pol_g, rows_g, _ = run.residential_decisions(led_g, 0.9)
    finally:
        run.ctx = old
    key = (t, home, "ev")
    row_b = next(x for x in rows_b if (x["t"], x["home"], x["kind"]) == key)
    row_g = next(x for x in rows_g if (x["t"], x["home"], x["kind"]) == key)
    assert row_b["state"] == "INFEASIBLE" and key not in pol_b.standing
    assert row_g["state"] == "ACCEPTED" and key in pol_g.standing
    tr = led.trace[f"bad:{r['customer_id']}:ev"]
    assert not tr[3]["in_day_ahead_plan"] and not tr[3]["standing_setting"]
    assert tr[3]["action_class"] == "INFEASIBLE_FLEXIBLE"
    net = run.adapter.network()
    homes, _ = net.dt[t].day(pd.Timestamp(DATE))
    d0 = next(x for x in flatten(homes) if x.kind == "ev" and x.home == home)
    base0, avail0 = d0.baseline_kw.copy(), d0.params["avail"].copy()
    out = pol_b(t, pd.Timestamp(DATE), homes)
    i = next(j for j, x in enumerate(flatten(homes)) if x.kind == "ev" and x.home == home)
    assert not out["enrolled"][i]
    assert np.array_equal(d0.baseline_kw, base0) and np.array_equal(d0.params["avail"], avail0)   # demand intact
    homes2, _ = net.dt[t].day(pd.Timestamp(DATE))
    pol_g(t, pd.Timestamp(DATE), homes2)
    d1 = next(x for x in flatten(homes2) if x.kind == "ev" and x.home == home)
    assert not np.array_equal(d1.params["avail"], avail0)                  # the alternative is applied
    e, _, _ = OP.ev_sessions(net.dt[t], home, DATE)
    assert abs(OP._delayed(e, k)["base"].sum() - e["base"].sum()) < 1e-12  # no charging energy disappears


# ------------------------------------------------------------------------------------------------ stored cooling
class _AC:
    kind, home = "ac", 0

    def __init__(self, b=0.1, p_max=1.6, loss=0.02):
        self.p_max = p_max
        self.params = dict(svc=True, b=np.full(BLOCKS, b), cap=0.66, borrow=0.22, k_per_kwh=1 / 0.22, loss=loss)
        self.baseline_kw = np.full(BLOCKS, b)


def test_withdrawn_stored_cooling_preserved():
    """0.30 kWh stored cooling at 00:00, household withdrawn: no erasure, no new flexible cooling, no new debt;
    the state decays at the device's own loss rate and the AC draws exactly its own use."""
    d = _AC(b=0.1, loss=0.02)
    assert OP.withdrawn_ac_own_control(d, "decay")
    s = 0.30
    for b in range(8):
        s2, p, um = physics(d, s, float(d.baseline_kw[b]), b, 30.0)
        assert abs(p - 0.1) < 1e-12                                      # own use only: no pre-cooling
        assert abs(s2 - (1 - 0.02) * s) < 1e-12                          # existing decay, nothing erased
        assert abs((s2 - s) - ((p - 0.1) * DT_H - 0.02 * s)) < 1e-12     # state change = energy + physical loss
        assert s2 > 0 and um == 0.0
        s = s2
    # the 'recover' configuration would erase it: this is why the mode is chosen from the start state
    e = _AC(b=0.1, loss=0.02)
    OP.withdrawn_ac_own_control(e, "recover")
    s2, p, _ = physics(e, 0.30, float(e.baseline_kw[0]), 0, 30.0)
    assert s2 == 0.0 and abs((s2 - 0.30) - ((p - 0.1) * DT_H - 0.02 * 0.30)) > 0.2
    with pytest.raises(ValueError):
        OP.withdrawn_ac_own_control(_AC(), "precool")


def test_stored_cooling_mode_selected_from_start_state(run):
    from suryasetu import choice_sim as CH

    class _R:
        def __init__(self, s0):
            self.dev_state = np.zeros((1, BLOCKS + 1))
            self.dev_state[0, 0] = s0

    class _RR:
        def __init__(self, dev, s0):
            self.tx_ids = ["DT-03"]
            self.runs = [([type("H", (), {"devices": [dev]})()], None, _R(s0))]

    dev = _AC()
    dev.home = 7
    key = ("DT-03", 7, "ac")
    pol = CH.HouseholdPolicy(run.adapter.network(), DATE, {key: ("AC_BAND_1.0K", dict(band_k=1.0))},
                             measured_off={key})
    assert run._positive_withdrawn(_RR(dev, 0.30), pol) == [key]
    assert run._positive_withdrawn(_RR(dev, -0.10), pol) == []
    pol2 = CH.HouseholdPolicy(pol.net, DATE, pol.standing, pol.measured_off, withdrawn_mode={key: "decay"})
    assert run._positive_withdrawn(_RR(dev, 0.30), pol2) == []
    assert pol2.signature() != pol.signature()


# ------------------------------------------------------------------------------------------------ pre-auth inputs
def _pa(**kw):
    a = dict(customer_id="DEP-1", assets=["kind:ev"], scope=["COORDINATED_SCHEDULE"], window_hours=(0, 24),
             max_action={"shifted_energy_kwh": 180.0}, max_impact={"departure_shortfall_kwh": 0.0},
             scenarios=["S1_head"], effective_from="2020-06-01", expiry="2020-12-31")
    a.update(kw)
    return CS.PreAuthorisation(**a)


def _ck(pa, category="ev", action=None, impact=None):
    return pa.check("DEP-1", "e-bus 01", category, "COORDINATED_SCHEDULE", "S1_head", DATE, (0, 96),
                    action if action is not None else {"shifted_energy_kwh": 10.0},
                    impact if impact is not None else {"departure_shortfall_kwh": 0.0})


@pytest.mark.parametrize("action, ok, why", [
    ({"shifted_energy_kwh": 0.0}, True, None),
    ({"shifted_energy_kwh": -5.0}, False, "negative"),
    ({"shifted_energy_kwh": -1e-9}, False, "negative"),
    ({"shifted_energy_kwh": float("nan")}, False, "NaN"),
    ({"shifted_energy_kwh": float("inf")}, False, "infinite"),
    ({"shifted_energy_kwh": True}, False, "boolean"),
    ({"shifted_energy_kwh": "5"}, True, None),                      # numeric text is read as a number
    ({"shifted_energy_kwh": "five"}, False, "non-numeric"),
    ({"shifted_energy_kwh": 5.0, "band_k": 0.5}, False, "incompatible"),
    ({"band_k": 0.5}, False, "incompatible"),
])
def test_preauthorisation_action_validation(action, ok, why):
    got, reasons = _ck(_pa(), action=action)
    assert got is ok, reasons
    if why:
        assert any(why in x for x in reasons), reasons


@pytest.mark.parametrize("impact, ok", [({"departure_shortfall_kwh": 0.0}, True),
                                        ({"departure_shortfall_kwh": -0.5}, False),
                                        ({"departure_shortfall_kwh": float("nan")}, False),
                                        ({"comfort_deviation_k": 0.0}, False)])
def test_preauthorisation_impact_validation(impact, ok):
    assert _ck(_pa(), impact=impact)[0] is ok


@pytest.mark.parametrize("lim, ok", [({"shifted_energy_kwh": -1.0}, False), ({"shifted_energy_kwh": float("inf")}, False),
                                     ({"shifted_energy_kwh": 0.0}, False), ({"shifted_energy_kwh": 10.0}, True)])
def test_preauthorisation_bound_validation(lim, ok):
    assert _ck(_pa(max_action=lim))[0] is ok           # 10 kWh proposed: a 0 kWh bound refuses, 10 kWh allows


@pytest.mark.parametrize("delay, ok", [(2, True), (2.0, True), (2.5, False), (-1, False)])
def test_preauthorisation_delay_blocks_integral(delay, ok):
    pa = _pa(assets=["kind:res_ev_delay"], max_action={"delay_blocks": 4}, max_impact={"departure_shortfall_kwh": 0.0})
    assert _ck(pa, category="res_ev_delay", action={"delay_blocks": delay})[0] is ok


# ------------------------------------------------------------------------------------------------ audit trace
def test_trace_assesses_one_option_and_classes(run):
    led = CS.Ledger("TR", DATE)
    _, rows, _ = run.residential_decisions(led, 0.6)
    ctrl, reasons, pa, srows = run.sector_decisions(led, dict(run.sc["facility_decisions"]), [])
    n_cont = 0
    for oid, tr in led.trace.items():
        assert tr[1]["option"] == tr[3]["option"], oid
        if tr[3]["option"] == "CONTINUE_NORMAL":
            n_cont += 1
            assert tr[3]["action_class"] == "CONTINUE_NORMAL"
            assert not tr[3].get("in_day_ahead_plan") and not tr[3].get("controllable")
            assert not tr[3].get("standing_setting")
        else:
            assert tr[3]["action_class"] in FE.ACTION_CLASSES and tr[3]["action_class"] != "CONTINUE_NORMAL"
    rej = sum(1 for r in rows if r["option"] == "CONTINUE_NORMAL")
    prot = sum(1 for r in srows if r["option"] == "CONTINUE_NORMAL")
    assert n_cont == rej + prot
    for r in rows:
        if not r["participant"]:
            tr = led.trace[r["offer_id"]]
            assert tr[1]["option"] == "CONTINUE_NORMAL" and "no flexible action is authorised" in tr[1]["note"]
    cls = {tr[3]["action_class"] for tr in led.trace.values()}
    assert {"CONTINUE_NORMAL", "ACCEPTED_FLEXIBLE", "PREAUTHORISED_FLEXIBLE", "UTILITY_FLEXIBLE",
            "NOT_AUTHORISED_FLEXIBLE", "NOT_YET_AUTHORISED_FLEXIBLE"} <= cls
