"""PPT-BCE-01 renewable-price-aware flexibility experiment: unit, integration and mutation tests."""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from suryasetu.experiments import renewable_flexibility as RF
from suryasetu.experiments.renewable_flexibility import appraisal as AP
from suryasetu.experiments.renewable_flexibility import economics as EC
from suryasetu.experiments.renewable_flexibility import emissions as EM
from suryasetu.experiments.renewable_flexibility import flexible_loads as FX
from suryasetu.experiments.renewable_flexibility import inventory as INV
from suryasetu.experiments.renewable_flexibility import load_adapter as LA
from suryasetu.experiments.renewable_flexibility import market_data as MD
from suryasetu.experiments.renewable_flexibility import optimiser as OP
from suryasetu.experiments.renewable_flexibility import price_profiles as PP
from suryasetu.experiments.renewable_flexibility import reconciliation as RC
from suryasetu.experiments.renewable_flexibility import scaling as SCL
from suryasetu.experiments.renewable_flexibility import schemas as SC
from suryasetu.experiments.renewable_flexibility import sensitivity as SE
from suryasetu.experiments.renewable_flexibility import transformer as TR

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "renewable_flexibility_experiment"
HAVE_IEX = MD.IEX_CSV.exists()
needs_iex = pytest.mark.skipif(not HAVE_IEX, reason="IEX copy not present (data/external is not committed)")


class Mkt:
    kind = "MARKET_PRICE"

    def __init__(self, p):
        self.price = np.asarray(p, float)


class Retail:
    kind = "RETAIL_TARIFF"
    name = "retail"

    def __init__(self, r):
        self.rate = np.asarray(r, float)


def evening_price():
    p = np.full(96, 4.0)
    p[36:68] = 2.5
    p[72:92] = 9.0
    return p


def toy_devices():
    """Two ACs, one pump, one EV (Engine 2 parameter conventions)."""
    base_ac = np.zeros(96)
    base_ac[72:92] = 1.2
    avail = np.zeros(96)
    avail[:30] = 1.0
    ev_base = np.zeros(96)
    ev_base[0:8] = 3.3
    pump = np.zeros(96)
    pump[74:80] = 0.75
    devs = [dict(kind="ac", home=h, p_max=1.5, base_kw=base_ac.copy(),
                 params=dict(cap=0.66, borrow=0.22, loss=0.0543, avail=np.ones(96))) for h in (0, 1)]
    devs.append(dict(kind="pump", home=2, p_max=0.75, base_kw=pump, params=dict(cap=1.0, loss=0.001)))
    devs.append(dict(kind="ev", home=3, p_max=3.3, base_kw=ev_base, params=dict(avail=avail, need_due=26.4)))
    return devs


@pytest.fixture(scope="module")
def toy():
    return np.full(96, 20.0), toy_devices()


@pytest.fixture(scope="module")
def markets():
    if not HAVE_IEX:
        pytest.skip("IEX copy not present")
    return MD.load_markets()[0]


@pytest.fixture(scope="module")
def bench():
    try:
        E, _ = LA.build_existing()
    except Exception as e:                       # noqa: BLE001
        pytest.skip(f"Engine 2 data not available: {e}")
    return E, LA.normalise(E)


# ------------------------------------------------------------------ 1-6 data and price signals
@needs_iex
def test_01_markets_parsed_separately(markets):
    assert set(markets) == {"DAM", "GDAM", "RTM"}
    assert all(m.price.shape[1] == 96 for m in markets.values())


@needs_iex
def test_02_gdam_label_is_reference_not_procurement(markets):
    assert "GREEN_MARKET_PRICE_REFERENCE" in markets["GDAM"].label
    assert "NOT TOTAL_DISCOM_PROCUREMENT_COST" in markets["GDAM"].label
    assert "GREEN" not in markets["DAM"].label


@needs_iex
def test_03_timestamp_block_start_and_complete_days(markets):
    assert MD.block_of_time(pd.Series(["00:00:00", "18:00:00", "23:45:00"])).tolist() == [0, 72, 95]
    for m in markets.values():
        assert not m.price.isna().any().any()
        assert m.coverage["duplicate_rows"] == 0


def test_04_duplicate_blocks_rejected():
    df = pd.DataFrame(dict(TYPE=["DAM"] * 2, Date=["2024-01-01"] * 2, Time_Block=["00:00:00"] * 2,
                           **{"MCP (Rs./kWh)": [3, 3], "MCV (GW)": [1, 1], "IEX_Demand (GW)": [1, 1],
                              "IEX_Supply (GW)": [1, 1]}))
    with pytest.raises(MD.MarketDataError):
        MD.parse(df, "DAM")


def test_05_unknown_market_rejected():
    with pytest.raises(MD.MarketDataError):
        MD.parse(pd.DataFrame(dict(TYPE=["X"])), "TAM")


def test_06_period_stats_fields():
    s = PP.stats(np.array([1.0, 2.0, 10.0, 3.0]), np.ones(4))
    for k in ("mean", "median", "min", "max", "p10", "p90", "share_very_high", "share_low"):
        assert k in s
    assert s["max"] == 10.0


# ------------------------------------------------------------------ 7-10 windows and spreads
def test_07_evening_window_data_defined():
    prof = np.full(96, 3.0)
    prof[76:96] = 9.0
    mask, start = PP.evening_window(prof)
    assert start == 76 and mask.sum() == 20 and mask[76:96].all()


def test_08_mask_range_wraps_midnight():
    m = PP.mask_range(92, 20)
    assert m[95] and m[0] and m[19] and not m[20] and m.sum() == 24


@needs_iex
def test_09_spread_summary_reports_ppt_frequency(markets):
    solar = {mo: PP.mask_range(40, 64) for mo in range(1, 13)}
    win = PP.windows_for(markets["DAM"].price, solar)
    df = PP.daily_spreads(markets["DAM"], win)
    s = PP.spread_summary(df, "capturable_spread")
    assert 0 <= s["share_ge_ppt_5"] <= 1 and s["n_days"] == len(df)


def test_10_evening_reversal_detected():
    """MUTATION: solar/evening curve reversed -> the value of shifting becomes negative, not silently positive."""
    fixed, devs = np.full(96, 20.0), toy_devices()
    base = OP.baseline(fixed, devs)
    p = evening_price()
    pr = p.copy()
    pr[36:68], pr[72:92] = 9.0, 2.5                       # reversed: evening cheap, solar dear
    r = OP.solve(fixed, devs, 1000, "evening_peak", window=TR.PPT_EVENING)
    assert EC.arbitrage(r["import_kw"], base, Mkt(p))["delta_procurement"] < 0
    assert EC.arbitrage(r["import_kw"], base, Mkt(pr))["delta_procurement"] > 0


# ------------------------------------------------------------------ 11-18 optimiser physics and accounting
def test_11_energy_balance_and_terminal(toy):
    fixed, devs = toy
    base = OP.baseline(fixed, devs)
    r = OP.solve(fixed, devs, 1000, "cost", price=Mkt(evening_price()))
    acc = INV.check(r, base, devs)
    assert acc["block_balance_max_abs_kw"] < 1e-6


def test_12_ev_energy_preserved_and_before_departure(toy):
    fixed, devs = toy
    r = OP.solve(fixed, devs, 1000, "cost", price=Mkt(evening_price()))
    ev = [v for v in r["devices"].values() if v["kind"] == "ev"][0]
    assert abs(ev["p_kw"].sum() - ev["base_kw"].sum()) < 1e-6
    assert ev["p_kw"][30:].max() < 1e-6                     # EV is away by day: cannot absorb solar


def test_13_rating_respected(toy):
    fixed, devs = toy
    base = OP.baseline(fixed, devs)
    r = OP.solve(fixed, devs, float(base.max()), "cost", price=Mkt(evening_price()))
    assert r["import_kw"].max() <= base.max() + 1e-6


def test_14_retail_tariff_cannot_drive_procurement(toy):
    """MUTATION: retail tariff used as wholesale price."""
    fixed, devs = toy
    with pytest.raises(OP.OptimiserError):
        OP.solve(fixed, devs, 1000, "cost", price=Retail(np.full(96, 6.5)))
    with pytest.raises(EC.PriceTypeError):
        EC.procurement(np.ones(96), Retail(np.full(96, 6.5)))


def test_15_bills_need_retail_tariff():
    with pytest.raises(EC.PriceTypeError):
        EC.bill_distribution(np.ones((2, 96)), np.ones((2, 96)), Mkt(np.ones(96)))


def test_16_arbitrage_identity_exact(toy):
    fixed, devs = toy
    base = OP.baseline(fixed, devs)
    r = OP.solve(fixed, devs, 1000, "cost", price=Mkt(evening_price()))
    a = EC.arbitrage(r["import_kw"], base, Mkt(evening_price()))
    assert abs(a["identity_residual"]) < 1e-9


def test_17_depleted_terminal_inventory_rejected(toy):
    """MUTATION: depleted terminal inventory ignored -> InventoryError."""
    fixed, devs = toy
    base = OP.baseline(fixed, devs)
    r = OP.solve(fixed, devs, 1000, "cost", price=Mkt(evening_price()))
    bad = dict(r, devices={k: dict(v) for k, v in r["devices"].items()})
    k = [i for i, v in bad["devices"].items() if v["kind"] == "pump"][0]
    bad["devices"][k]["end_state"] = -0.8
    with pytest.raises(INV.InventoryError):
        INV.check(bad, base, devs)
    ev = [i for i, v in bad["devices"].items() if v["kind"] == "ev"][0]
    bad2 = dict(r, devices={k_: dict(v) for k_, v in r["devices"].items()})
    bad2["devices"][ev]["p_kw"] = bad2["devices"][ev]["p_kw"] * 0.5
    bad2["import_kw"] = bad2["import_kw"] - r["devices"][ev]["p_kw"] * 0.5
    with pytest.raises(INV.InventoryError):
        INV.check(bad2, base, devs)


def test_18_shifted_energy_not_counted_as_saved(toy):
    """MUTATION: shifted energy counted as saved."""
    fixed, devs = toy
    base = OP.baseline(fixed, devs)
    r = OP.solve(fixed, devs, 1000, "cost", price=Mkt(evening_price()))
    dec = INV.decompose(r["import_kw"], base)
    assert dec["net_change_kwh"] >= -1e-6
    assert not INV.saved_energy_claim(dec)
    case = dict(procurement=EC.arbitrage(r["import_kw"], base, Mkt(evening_price())), energy=dec,
                block_balance_max_abs_kw=0.0, terminal=INV.terminal(r, devs), energy_saved=True)
    if dec["net_change_kwh"] > -0.5:
        assert not all(c["ok"] for c in RC.run(case))


# ------------------------------------------------------------------ 19-22 battery, price-blind, ledgers
def test_19_battery_terminal_soc_and_losses(toy):
    fixed, devs = toy
    base = OP.baseline(fixed, devs)
    b = OP.Battery(100, 50, wear_rs_per_kwh=3.1)
    r = OP.solve(fixed, devs, 1000, "cost", price=Mkt(evening_price()), battery=b)
    t = INV.check(r, base, devs)["terminal"]["battery"]
    assert t["end_state_kwh"] >= t["start_state_kwh"] - 1e-6
    assert t["losses_kwh"] >= -1e-6
    assert t["discharge_kwh"] > 1                          # 9 vs 2.5 INR spread pays for wear and losses


def test_20_price_blind_never_beats_price_aware(toy):
    fixed, devs = toy
    base = OP.baseline(fixed, devs)
    p = Mkt(evening_price())
    c = EC.procurement(OP.solve(fixed, devs, 1000, "cost", price=p)["import_kw"], p)
    h = EC.procurement(OP.solve(fixed, devs, 1000, "day_peak")["import_kw"], p)
    assert c <= h + 1e-6 and c <= EC.procurement(base, p) + 1e-6


def test_21_flat_price_values_shifting_at_zero_or_less(toy):
    fixed, devs = toy
    base = OP.baseline(fixed, devs)
    p = Mkt(np.full(96, 4.25))
    r = OP.solve(fixed, devs, 1000, "evening_peak", window=TR.PPT_EVENING)
    assert EC.arbitrage(r["import_kw"], base, p)["delta_procurement"] >= -1e-6


def test_22_ledger_transfers_cancel():
    arb = dict(delta_procurement=-100.0)
    led = EC.ledgers(arb, bill_total=-30.0, incentive_total=10.0, programme_day=5, bess_day=0, wear_day=2)
    assert abs(led["reconciliation_residual"]) < 1e-12
    assert led["society_day_benefit_operating"] == 98.0


# ------------------------------------------------------------------ 23-27 appraisal, scaling, emissions, deck
def test_23_single_day_not_annualised_without_flag():
    """MUTATION: a single day annualised without the flag."""
    with pytest.raises(AP.AnnualisationError):
        AP.conditional_annual(200.0, 300)
    assert AP.conditional_annual(200.0, 300, "ASSUMPTION_FLAGGED_ILLUSTRATION")["value"] == 60000
    assert AP.annual_gate()["status"] == "NOT_COMPUTED"


def test_24_full_national_simultaneity_rejected():
    """MUTATION: 100 % national simultaneity."""
    old = dict(SCL.FACTORS)
    try:
        for k in ("participation", "availability", "coincidence", "technical_success", "acceptance", "heterogeneity"):
            SCL.FACTORS[k] = (1.0, 1.0, 1.0)
        with pytest.raises(SCL.SimultaneityError):
            SCL.national(45, 110.25, 5.0)
    finally:
        SCL.FACTORS.clear()
        SCL.FACTORS.update(old)
    n = SCL.national(45, 110.25, 5.0, case="high")
    assert n["deliverable_coincident_gw"] < n["theoretical_gw"]


def test_25_legacy_emission_factor_rejected():
    """MUTATION: 0.92 used as the emission factor."""
    with pytest.raises(EM.EmissionFactorError):
        EM.grid_tco2(1000, 0.92)
    with pytest.raises(EM.EmissionFactorError):
        EM.grid_tco2(1000, 0.82)
    assert EM.grid_tco2(1000) == pytest.approx(0.710)
    assert EM.marginal()["status"] == "NOT_COMPUTED"


def test_26_deck_arithmetic_reconstructed():
    d = FX.ppt_arithmetic()
    assert d["flexible_kw"] == pytest.approx(45)
    assert d["shifted_kwh_day"] == pytest.approx(110.25)
    assert d["shifted_kwh_year"] == pytest.approx(33075)
    assert d["gross_rs_year"] == pytest.approx(165375)
    assert d["net_rs_year"] == pytest.approx(153375)
    assert d["payback_months"] == pytest.approx(9.389, abs=1e-3)
    assert d["peak_reduction"] == pytest.approx(0.25)
    assert d["national"]["flex_gw"] == pytest.approx(4.5)
    assert d["national"]["shifted_twh"] == pytest.approx(3.3075)
    assert d["national"]["value_crore"] == pytest.approx(1653.75)
    assert d["national"]["co2_mt_legacy"] == pytest.approx(3.043, abs=1e-3)


def test_27_breakeven_and_tornado():
    assert AP.breakeven_spread(120000, 12000, 110.25, 300, 9.3888) == pytest.approx(5.0, abs=1e-3)
    t = SE.tornado(dict(day_value=500, days=300, capex=120000, software=12000),
                   dict(day_value=(300, 700, "x", "a"), capex=(150000, 90000, "y", "b")))
    assert t["tornado"][0]["rank"] == 1 and t["optimistic"] < t["base"] < t["pessimistic"]
    assert SE.breakeven_participation([(0.3, 50), (1.0, 150)], 100) == pytest.approx(0.65)


# ------------------------------------------------------------------ 28-30 privacy, schema, benchmark
def test_28_public_scan_rejects_curves_and_per_home():
    with pytest.raises(SC.PrivacyError):
        SC.scan_public({"price": {"curve": list(np.arange(96.0))}})
    with pytest.raises(SC.PrivacyError):
        SC.scan_public({"x": list(np.arange(150.0))})
    c = np.linspace(1, 9, 96)
    with pytest.raises(SC.PrivacyError):
        SC.scan_public({"load": c.tolist()}, [c])
    assert SC.scan_public({"stats": {"mean": 4.2}})


def test_29_envelope_requires_all_fields():
    with pytest.raises(SC.SchemaError):
        SC.envelope(data_provenance="x")
    full = {k: "x" for k in SC.REQUIRED}
    assert SC.envelope(**full)["status"] == RF.STATUS


def test_30_benchmarks_kept_separate(bench):
    E, N = bench
    assert E.name == "EXISTING_ENGINE_RESULT" and N.name == "NORMALISED_150_HOME_BENCHMARK"
    assert E.n_homes == 150 and E.rating_kw == pytest.approx(200.0)
    assert N.baseline_import()[72:92].max() == pytest.approx(180.0, abs=1e-3)
    assert E.baseline_import()[72:92].max() < 180.0
    assert N.devices is E.devices                          # flexible devices unchanged by normalisation
    assert N.meta["evidence"] == "NORMALISED_150_HOME_BENCHMARK"


# ------------------------------------------------------------------ integration on the real benchmark
@needs_iex
def test_31_cases_a_to_h_accounting(bench, markets):
    from suryasetu.econ import tariffs as TF
    from suryasetu.econ.params import ParamSet
    _, N = bench
    tar = {k: v for k, v in TF.household_cases(ParamSet.load()).items() if k in ("ASSUMED_base", "TPDDL_DOM_base")}
    p = Mkt(markets["DAM"].day("2025-06-20"))
    T = TR.run_cases(N, p, tar, battery=OP.Battery(100, 50, wear_rs_per_kwh=3.1))
    assert set(T) == set("ABCDEFGH")
    for k in "BCDGH":
        assert all(c["ok"] for c in RC.run(T[k])), k
    assert T["C"]["procurement"]["scenario_cost"] <= T["D"]["procurement"]["scenario_cost"] + 1e-6
    assert T["E"]["physical"]["max_evening_kwh_removable"] < 110.25        # deck block not physically available
    assert not T["E"]["physical"]["feasible_25pct"]
    assert T["D"]["energy"]["net_change_kwh"] > 0                          # shifting with losses


@needs_iex
def test_32_gdam_cannot_silently_replace_dam(markets):
    """MUTATION: G-DAM used for DAM without a label."""
    with pytest.raises(MD.MarketDataError):
        MD.require_market(markets["GDAM"], "DAM")
    assert MD.require_market(markets["DAM"], "DAM") is markets["DAM"]


def test_33_inaccessible_data_not_reported_downloaded():
    """MUTATION: inaccessible data reported as downloaded."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("rf_data_audit", ROOT / "tools" / "rf_data_audit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    if not HAVE_IEX:
        pytest.skip("IEX copy not present")
    rep = m.audit()
    st = {r["source_id"]: r["access_status"] for r in rep["sources"]}
    assert st["RF-2020-PRICES"] == "NOT_ACCESSED" and st["RF-GRID-2023-25"] == "NOT_ACCESSED"
    assert st["RF-CERC-MMC-2023-24"] == "READ_ONLINE_ONLY"
    for r in rep["sources"]:
        if r["access_status"] == "ACCESSED_AND_VERIFIED":
            assert (ROOT / r["local_path"]).exists() and len(r["checksum"]) == 64


def test_34_participation_subset_deterministic():
    devs = toy_devices()
    a, ha = FX.enrolled_subset(devs, 0.5)
    b, hb = FX.enrolled_subset(devs, 0.5)
    assert a == b and ha == hb and len(ha) == 2


def test_35_non_enrolled_devices_fixed(toy):
    fixed, devs = toy
    r = OP.solve(fixed, devs, 1000, "cost", price=Mkt(evening_price()), enrolled={0})
    base = OP.baseline(fixed, devs)
    INV.check(r, base, devs)
    for i, v in r["devices"].items():
        if i != 0:
            assert np.allclose(v["p_kw"], v["base_kw"], atol=1e-6)


# ------------------------------------------------------------------ saved outputs (when generated)
outputs = pytest.mark.skipif(not (OUT / "manifest.json").exists(), reason="experiment outputs not generated")


@outputs
def test_36_outputs_have_envelope_and_pass_scan():
    man = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    assert man["accounting_all_ok"] is True
    for f in ("transformer_results.json", "business_case_reconciliation.json", "price_profiles.json"):
        d = json.loads((OUT / f).read_text(encoding="utf-8"))
        assert all(k in d for k in SC.REQUIRED), f
        assert SC.scan_public(d)


@outputs
def test_37_reconciliation_statuses_valid():
    d = json.loads((OUT / "business_case_reconciliation.json").read_text(encoding="utf-8"))
    assert {r["status"] for r in d["table"]} <= {"VERIFIED", "PARTIAL", "NOT VERIFIED", "CONDITIONAL"}
    claims = {r["claim"] for r in d["table"]}
    assert any("110.25" in c for c in claims) and any("9.4" in c for c in claims)


@outputs
def test_38_status_never_claims_validated_deployment():
    for p in OUT.rglob("*.json"):
        if "internal" in p.parts:
            continue
        t = p.read_text(encoding="utf-8")
        assert "VALIDATED COMMERCIAL DEPLOYMENT\"" not in t.replace("NOT A VALIDATED COMMERCIAL DEPLOYMENT", "")
