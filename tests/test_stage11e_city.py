"""Stage 11E Phase Q: sector, cross-sector and complete-city optimisation proofs and planted-fault mutations."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pytest

from suryasetu.experiments.stage11e import BLOCKS, DT_H
from suryasetu.experiments.stage11e import accounting as AC
from suryasetu.experiments.stage11e import cityopt as CX
from suryasetu.experiments.stage11e import commercial as CM
from suryasetu.experiments.stage11e import network as NW
from suryasetu.experiments.stage11e import schema as SC

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "stage11e"
PRICE = np.r_[np.full(36, 4.0), np.full(32, 2.5), np.full(4, 4.5), np.full(20, 9.0), np.full(4, 5.0)]
WEAR = 3.10


@pytest.fixture(scope="module")
def inp():
    from suryasetu.experiments.stage11e import inputs as IN
    try:
        return IN.build()
    except Exception as e:                                    # noqa: BLE001
        pytest.skip(f"Engine 2 data not available: {e}")


@pytest.fixture(scope="module")
def lims(inp):
    return NW.limits_kw(inp.net)


@pytest.fixture(scope="module")
def base(inp):
    return CX.CityProblem(inp, []).solve("unmanaged")[0]


@pytest.fixture(scope="module")
def city(inp):
    return CX.CityProblem(inp, CX.PLAYERS, wear_rs_kwh=WEAR).solve("cost", price=PRICE)[0]


def one(inp, players, obj="cost", **k):
    return CX.CityProblem(inp, players, wear_rs_kwh=WEAR, **{x: v for x, v in k.items() if x in ("limits", "network",
                                                                                                 "match_terminal")}) \
        .solve(obj, price=PRICE, **{x: v for x, v in k.items() if x in ("peak_cap", "peak_asset")})[0]


# ------------------------------------------------------------------ 1-3 inventory
def test_01_02_households_reconcile(inp):
    assert sum(r.n_homes for r in inp.res.values()) == 408
    assert [inp.res[t].n_homes for t in ("DT-01", "DT-02", "DT-03")] == [200, 128, 80]
    assert all(v < 1e-9 for v in inp.reconciliation["dt_baseline_vs_engine2_max_abs_kw"].values())


def test_03_facility_inventory_reconciles_to_configuration(inp):
    cfg = json.loads((ROOT / "cities/reference_city.json").read_text(encoding="utf-8"))
    assert sorted(a["id"] for a in cfg["assets"]) == sorted(a.id for a in inp.assets)
    for a in cfg["assets"]:
        if a["sector"] != "resource":
            assert any(x.facility == a["id"] and x.asset_type == "load_entity" for x in inp.net.assets.values())


def test_03b_mutation_omitted_facility_detected(inp):
    net2 = copy.deepcopy(inp.net)
    for k in [x for x in net2.order if net2.assets[x].facility == "WTR-1" and net2.assets[x].asset_type == "load_entity"]:
        net2.order.remove(k)
        del net2.assets[k]
    assert any(not c["ok"] and "WTR-1" in c["check"] for c in net2.validate(408))


def test_03c_mutation_duplicate_household_detected():
    from suryasetu import realdt as R
    from suryasetu.feeder import FeederConfig, Network
    fn = Network(FeederConfig.load("s4b_head_tight"), R.load_real(verbose=False))
    fn.by_tx["DT-02"] = fn.by_tx["DT-02"] + [fn.by_tx["DT-01"][0]]
    assert any("two transformers" in p or "households listed" in p for p in fn.check())


# ------------------------------------------------------------------ 4-10 service constraints
def test_04_industrial_constraints(inp, lims):
    res = one(inp, ["IND-1"])
    AC.verify(res, inp, lims)
    mot = next(c for c in res["comps"] if c["name"].startswith("motors"))
    assert mot["p"].sum() * DT_H == pytest.approx(2400, rel=1e-3)                  # production quota held
    assert (mot["p"][~mot["store"].p_max.astype(bool)] <= 1e-9).all()             # no production outside the shift


def test_05_commercial_comfort(inp):
    res = one(inp, ["COM-1"])
    for k, v in AC.comfort(res).items():
        assert v["max_band_excess_k"] <= 1e-6 and v["min_band_excess_k"] <= 1e-6, k


def test_06_hospital_critical_served(inp, lims, city):
    crit = sum(f.kw_fc for f in inp.asset("HOS-1").fixed if f.category == "clinically critical"
               and f.name.startswith("critical:"))
    assert np.allclose(city["leaf"]["HOS-1-L-CRIT"], crit)
    AC.verify(city, inp, lims)


def test_06b_mutation_shift_hospital_critical_load(inp, lims, city):
    bad = copy.deepcopy(city)
    bad["leaf"]["HOS-1-L-CRIT"] = np.roll(bad["leaf"]["HOS-1-L-CRIT"], 8) * 0.9
    with pytest.raises(AC.VerificationError):
        AC.verify(bad, inp, lims)


def test_07_water_service_and_mutation(inp, lims):
    res = one(inp, ["WTR-1"])
    AC.verify(res, inp, lims)
    bad = copy.deepcopy(res)
    pump = next(c for c in bad["comps"] if c["player"] == "WTR-1")
    pump["p"] = pump["p"] * 0.5                                                    # MUTATION: violate water service
    with pytest.raises(AC.VerificationError):
        AC.verify(bad, inp, lims)


def test_08_ev_departure_and_mutation(inp, lims):
    res = one(inp, ["DEP-1"])
    AC.verify(res, inp, lims)
    bad = copy.deepcopy(res)
    ev = next(c for c in bad["comps"] if c["kind"] == "ev")
    after = np.setdiff1d(np.arange(BLOCKS), ev["store"].order)
    ev["p"][after[0]] = 5.0                                                        # MUTATION: charge after departure
    with pytest.raises(AC.VerificationError):
        AC.verify(bad, inp, lims)


def test_09_pv_accounted(inp, base, city):
    for leaf in ("COM-1-PV", "WTR-1-PV", "DT-01-PV", "DT-02-PV", "DT-03-PV"):
        assert np.allclose(base["leaf"][leaf], city["leaf"][leaf]) and (city["leaf"][leaf] <= 1e-9).all()
    assert -city["leaf"]["COM-1-PV"].sum() * DT_H == pytest.approx(inp.asset("COM-1").pv_kw_fc.sum() * DT_H)


def test_10_bess_terminal_and_soc_mutation(inp, lims):
    res = one(inp, ["BESS-1"])
    AC.verify(res, inp, lims)
    m = AC.metrics(res, res, inp, PRICE, lims, WEAR)
    assert m["bess"]["end_soc_kwh"] >= m["bess"]["start_soc_kwh"] - 1e-4 and m["bess"]["losses_kwh"] >= -1e-6
    bad = copy.deepcopy(res)
    b = next(c for c in bad["comps"] if c["kind"] == "battery")
    b["charge"] = b["charge"] + 50.0                                               # MUTATION: exceed SoC / rating
    with pytest.raises(AC.VerificationError):
        AC.verify(bad, inp, lims)


# ------------------------------------------------------------------ 11-13 scope of each case
def test_11_12_13_case_scope(inp, city):
    r = one(inp, ["COM-1", "BESS-1"])
    assert {c["player"] for c in r["comps"]} == {"COM-1", "BESS-1"}
    assert {c["player"] for c in one(inp, ["IND-1"])["comps"]} == {"IND-1"}
    assert {c["player"] for c in city["comps"]} == set(CX.PLAYERS)


# ------------------------------------------------------------------ 14-19 network, rebound, inventories, energy, cost
def test_14_15_network_limits_enforced(inp, lims, city):
    c = NW.check_limits(inp.net, city["flows"], lims)
    assert all(v["status"] != "OVERLOAD" for v in c.values())


def test_15b_mutation_bypass_constraints_detected(inp, lims):
    """Planted fault: optimise with the network switched off -> the dispatch overloads assets and the check reports
    it (an optimiser cannot silently bypass a transformer, feeder or substation limit)."""
    L = dict(lims)
    L.update({"DT-T1": 250.0, "PF-2": 600.0, "SS-1": 1650.0})
    res = CX.CityProblem(inp, ["DEP-1", "HOS-1", "IND-1"], limits=L, network=False).solve("cost", price=PRICE)[0]
    c = NW.check_limits(inp.net, res["flows"], L)
    assert {"DT-T1", "PF-2", "SS-1"} & {k for k, v in c.items() if v["status"] == "OVERLOAD"}
    ok = CX.CityProblem(inp, ["DEP-1", "HOS-1", "IND-1"], limits=L).solve("cost", price=PRICE)
    c2 = NW.check_limits(inp.net, ok[0]["flows"], L)
    assert sum(v["overload_kwh"] for v in c2.values() if v["status"] == "OVERLOAD") == pytest.approx(
        ok[1]["min_violation_kwh"], abs=1e-2)


def test_16_rebound_measured(inp, lims, base, city):
    m = AC.metrics(city, base, inp, PRICE, lims, WEAR)
    for a in AC.NET_LEVELS:
        assert "rebound_outside_evening_kw" in m["network"][a] and "new_daytime_peak" in m["network"][a]


def test_17_terminal_inventories_and_depletion_mutation(inp, lims, base):
    res = one(inp, ["WTR-1", "COM-1"])
    AC.verify(res, inp, lims)
    m = AC.metrics(res, base, inp, PRICE, lims)
    assert m["city_energy"]["net_change_kwh"] >= -0.5                              # no depletion "saving"
    bad = one(inp, ["WTR-1", "COM-1"], match_terminal=False)                       # MUTATION
    mb = AC.metrics(bad, base, inp, PRICE, lims)
    assert mb["city_energy"]["net_change_kwh"] < -10                               # would look like a saving ...
    with pytest.raises(AC.VerificationError):                                      # ... and is detected
        AC.verify(bad, inp, lims)


def test_18_19_net_energy_and_procurement_reconcile(inp, lims, base, city):
    m = AC.metrics(city, base, inp, PRICE, lims, WEAR)
    assert sum(v["net_change_kwh"] for v in m["sector_energy"].values()) == pytest.approx(
        m["city_energy"]["net_change_kwh"], abs=1e-3)
    assert sum(v["procurement_benefit_rs"] for v in m["sector_energy"].values()) == pytest.approx(
        m["procurement_benefit_rs"], abs=1e-2)


# ------------------------------------------------------------------ 20 transfers, price types
def test_20_transfers_not_societal():
    L = CM.ledgers(100.0, -30.0, 10.0, 5.0)
    assert L["society_operating_day_rs"] == 95.0 and abs(L["reconciliation_residual"]) < 1e-12


def test_20b_mutation_mixing_retail_and_wholesale(inp):
    class Retail:
        kind = "RETAIL_TARIFF"
        price = PRICE
    with pytest.raises(CX.OptError):
        CX.CityProblem(inp, ["BESS-1"]).solve("cost", price=Retail())
    with pytest.raises(CM.PriceTypeError):
        CM.require_retail(np.ones(BLOCKS))


# ------------------------------------------------------------------ 21-24 privacy, determinism, history
def test_21_22_privacy_scan():
    with pytest.raises(SC.PrivacyError):
        SC.scan_public({"x": list(range(408))})
    with pytest.raises(SC.PrivacyError):
        SC.scan_public({"flows": {"DT-01": [1.0] * 96}})
    with pytest.raises(SC.PrivacyError):
        SC.scan_public({"price": [1.0] * 96})
    c = np.linspace(2, 9, 96)
    with pytest.raises(SC.PrivacyError):
        SC.scan_public({"anything": c.tolist()}, [c])


@pytest.mark.skipif(not (OUT / "manifest.json").exists(), reason="Stage 11E results not generated")
def test_21b_saved_outputs_pass_privacy_scan():
    from suryasetu.experiments.renewable_flexibility import market_data as MD
    if not MD.IEX_CSV.exists():
        pytest.skip("IEX copy not present")
    M, _ = MD.load_markets()
    curves = [M[k].day("2025-06-20") for k in ("DAM", "GDAM", "RTM")]
    for p in OUT.rglob("*.json"):
        if "internal" in p.parts or p.name == "manifest.json":
            continue
        SC.scan_public(json.loads(p.read_text(encoding="utf-8")), curves)


def test_23_deterministic(inp):
    a = one(inp, ["DT-03", "DEP-1"])
    b = one(inp, ["DT-03", "DEP-1"])
    assert np.array_equal(a["flows"]["SS-1"], b["flows"]["SS-1"])
