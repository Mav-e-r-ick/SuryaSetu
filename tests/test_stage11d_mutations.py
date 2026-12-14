"""Stage 11D deliberate-fault (mutation) checks for the economic accounting. Each planted fault must be detected."""
import numpy as np
import pytest

from suryasetu.econ import appraisal as AP
from suryasetu.econ import emissions as EM
from suryasetu.econ import flows as FL
from suryasetu.econ import ledgers as LG
from suryasetu.econ import reconcile as RC
from suryasetu.econ import schema as SCH
from suryasetu.econ import tariffs as T
from suryasetu.econ.params import ParamError, ParamSet, TypeMismatch


@pytest.fixture(scope="module")
def P():
    return ParamSet.load()


def _book():
    b = FL.FlowBook("S", "C")
    b.transfer("bill", "CUSTOMER_HOUSEHOLDS", "DISCOM", "retail_bill", FL.amt(30.0),
               dict(key="k", unit="INR", source="x"), [], "MODELLED", "SCENARIO_DAY")
    return b


def test_m1_remove_one_side_of_a_transfer(monkeypatch):
    b = _book()
    assert RC.transfer_conservation(b.flows)["ok"]
    real = FL.party_ledger

    def one_sided(flows, party, temporal=None, case="base"):          # the payee side is dropped
        out = real(flows, party, temporal, case)
        return {k: v for k, v in out.items() if v > 0}
    monkeypatch.setattr(FL, "party_ledger", one_sided)
    assert not RC.transfer_conservation(b.flows)["ok"]


def test_m2_incentive_added_to_societal_benefit():
    b = _book()
    b.transfer("inc", "DISCOM", "CUSTOMER_HOUSEHOLDS", "incentive", FL.amt(10.0), dict(key="i", unit="hh", source="x"),
               [], "HYPOTHETICAL", "SCENARIO_DAY")
    soc = {c: dict(FL.society_ledger(b.flows, None, c), incentive=-10.0) for c in ("low", "base", "high")}
    assert not RC.society_excludes_transfers(b.flows, soc)["ok"]


def test_m3_retail_tariff_used_for_procurement(P):
    with pytest.raises(TypeMismatch):
        LG.procurement_cost(T.household_cases(P)["ASSUMED_base"], np.ones(96))


def test_m4_scenario_day_times_365():
    with pytest.raises(AP.AnnualisationError):
        AP.annualise_scenario_day(123.0, 365)


def test_m5_legacy_emission_factor(P):
    with pytest.raises(ParamError):
        P.replaced("P_EF_GRID", low=0.512, base=0.92, high=0.961)
    g = EM.GridEmissions(P)
    with pytest.raises(EM.EmissionFactorError):
        g.tco2(1000, ef=0.92)


def test_m6_per_home_record_written():
    with pytest.raises(SCH.PrivacyError):
        SCH.scan_public(dict(customer_ledger=dict(home_bills=[1.0, 2.0])))
    with pytest.raises(SCH.PrivacyError):
        SCH.scan_public(dict(x=[0.5] * 408))


def test_m7_iex_curve_in_public_output():
    iex = T.p_iex("2020-06-20")
    with pytest.raises(SCH.PrivacyError):
        SCH.scan_public(dict(metadata=dict(price=list(np.round(iex.price, 8)))), [iex.price])
