"""Stage 4A: feeder data model, validation and active-power accounting (no electrical power flow)."""
import copy
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from suryasetu import feeder as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import feeder_catalogue as FC  # noqa: E402


def ref():
    return copy.deepcopy(FC.reference())


def bad(mutate):
    c = ref()
    mutate(c)
    with pytest.raises(F.FeederConfigError) as e:
        F.FeederConfig.from_dict(c)
    return " ".join(e.value.errors)


# ================================================================== schema and topology validation (no data needed)
def test_catalogue_files_validate_and_match_the_generator():
    files = sorted(F.FEEDER_DIR.glob("*.json"))
    assert {p.stem for p in files} == {c["name"] for c in FC.catalogue()}
    for p in files:
        cfg = F.FeederConfig.load(p)
        assert json.loads(p.read_text(encoding="utf-8")) == cfg.to_dict()
    r = F.FeederConfig.load("three_dt_reference")
    assert [(t.id, t.rating_kva) for t in r.transformers] == [("DT-01", 250.0), ("DT-02", 160.0), ("DT-03", 100.0)]


def test_topology_helpers():
    c = F.FeederConfig.from_dict(ref())
    assert c.path_to_head("DT-03") == ["DT-03", "BR-03", "BR-02", "FDR-01"]
    assert c.transformers_under("BR-02") == ["DT-02", "DT-03"] and c.transformers_under("FDR-01") == ["DT-01", "DT-02", "DT-03"]
    assert c.top_branches() == ["BR-01", "BR-02"]


def test_duplicate_ids_rejected():
    assert "duplicate" in bad(lambda c: c["transformers"][1].update(id="DT-01"))
    assert "duplicate" in bad(lambda c: c["transformers"][2].update(id="BR-01"))


def test_missing_parent_and_missing_branch_rejected():
    assert "does not exist" in bad(lambda c: c["branches"][2].update(parent="BR-99"))
    assert "does not exist" in bad(lambda c: c["transformers"][0].update(branch="BR-99"))


def test_cycles_and_disconnected_branches_rejected():
    def cyc(c):
        c["branches"][1]["parent"] = "BR-03"            # BR-02 <-> BR-03
    msg = bad(cyc)
    assert "cycle" in msg
    assert "own parent" in bad(lambda c: c["branches"][0].update(parent="BR-01"))


def test_dangling_branch_rejected():
    assert "dangling" in bad(lambda c: c["branches"].append(dict(id="BR-09", parent="FDR-01")))


@pytest.mark.parametrize("mut,word", [
    (lambda c: c["transformers"][0].update(rating_kva=0), "rating_kva"),
    (lambda c: c["transformers"][0].update(power_factor=1.5), "power_factor"),
    (lambda c: c["transformers"][0].update(capacity_limit_pu=-1), "capacity_limit_pu"),
    (lambda c: c["feeder"].update(head_capacity_kva=0), "head_capacity_kva"),
    (lambda c: c["feeder"].update(head_power_factor=0), "head_power_factor"),
    (lambda c: c["transformers"][1].update(phase_allocation=dict(method="fractions", fractions=dict(A=0.5, B=0.6))), "sum to 1"),
    (lambda c: c["transformers"][1].update(phase_allocation=dict(method="fractions", fractions=dict(A=0.5, D=0.5))), "phases"),
    (lambda c: c["transformers"][1].update(phase_allocation=dict(method="single", phase="N")), "single-phase"),
    (lambda c: c["transformers"][1].update(phase_allocation=dict(method="random")), "method"),
    (lambda c: c["transformers"][0]["scenario"].update(rating_kva=500), "may not set"),
    (lambda c: c["transformers"][0]["scenario"].update(ev_share=1.5), "ev_share"),
    (lambda c: c["transformers"][0]["scenario"].update(target_loading=0.9), "unknown"),
    (lambda c: c.update(meter_policy="mixed"), "meter_policy"),
    (lambda c: c["transformers"][0].update(id="DT 01"), "invalid id"),
])
def test_invalid_inputs_rejected(mut, word):
    assert word in bad(mut)


def test_unknown_and_missing_fields_rejected():
    with pytest.raises(F.FeederConfigError):
        F.FeederConfig.from_dict(dict(ref(), colour="red"))
    c = ref()
    c["feeder"]["impedance_ohm"] = 0.1
    with pytest.raises(F.FeederConfigError):
        F.FeederConfig.from_dict(c)
    c = ref()
    del c["transformers"]
    with pytest.raises(F.FeederConfigError):
        F.FeederConfig.from_dict(c)
    c = ref()
    c["transformers"] = []
    with pytest.raises(F.FeederConfigError):
        F.FeederConfig.from_dict(c)


def test_json_round_trip(tmp_path):
    c = F.FeederConfig.from_dict(ref())
    assert F.FeederConfig.load(c.save(tmp_path / "x.json")).to_dict() == c.to_dict()


def test_scenario_for_takes_rating_from_the_transformer():
    c = F.FeederConfig.from_dict(ref())
    s = c.scenario_for("DT-02")
    assert (s.rating_kva, s.power_factor, s.homes) == (160.0, 0.8, 128) and s.seeds["assignment"] == 5417


# ================================================================== allocation helpers
def test_phase_allocation():
    assert F.allocate_phases(5, dict(method="round_robin"), 0) == ["A", "B", "C", "A", "B"]
    assert F.allocate_phases(4, dict(method="single", phase="B"), 0) == ["B"] * 4
    a = F.allocate_phases(128, dict(method="fractions", fractions=dict(A=0.40, B=0.35, C=0.25)), 7)
    assert (a.count("A"), a.count("B"), a.count("C")) == (51, 45, 32)
    assert a == F.allocate_phases(128, dict(method="fractions", fractions=dict(A=0.40, B=0.35, C=0.25)), 7)


def test_meter_partition_is_disjoint_complete_and_proportional():
    parts = F.partition_meters(84, [200, 128, 80], 4400)
    flat = sum(parts, [])
    assert len(flat) == len(set(flat)) == 84 and all(len(p) >= 1 for p in parts)
    assert [len(p) for p in parts] == [41, 26, 17]
    assert parts == F.partition_meters(84, [200, 128, 80], 4400)
    with pytest.raises(F.FeederConfigError):
        F.partition_meters(2, [1, 1, 1], 0)


# ================================================================== loading and capacity calculations
def test_loading_and_capacity_formulas_and_signs():
    t = F.TransformerSpec(id="T", branch="B", rating_kva=100, power_factor=0.8)
    net = np.array([40.0, -40.0, 0.0, 96.0])                 # import, export (reverse flow), idle, overload
    L = F.transformer_loading(net, t)
    assert np.allclose(L, [0.5, 0.5, 0.0, 1.2])              # magnitude: export loads the transformer too
    assert F.hours_above(L, 1.0) == 0.25
    assert np.allclose(F.phase_loading(np.array([[40.0], [-20.0], [0.0]]), t), [[1.5], [0.75], [0.0]])
    f = F.FeederSpec(id="F", head_capacity_kva=200, head_power_factor=0.8)
    assert np.allclose(F.head_utilisation(np.array([80.0, -160.0, 200.0]), f), [0.5, 1.0, 1.25])


# ================================================================== built network (real meter data; skipped if absent)
@pytest.fixture(scope="module")
def rd():
    from suryasetu import realdt as R
    try:
        return R.load_real(verbose=False)
    except FileNotFoundError:
        pytest.skip("real data not fetched (bash data/fetch_data.sh)")


@pytest.fixture(scope="module")
def net(rd):
    return F.Network(F.FeederConfig.load("three_dt_reference"), rd)


def test_network_structure_is_consistent(net):
    assert net.check() == []
    hh = net.households
    assert len(hh) == sum(len(v) for v in net.by_tx.values()) == 200 + 128 + 80
    ids = list(hh) + list(net.devices)
    assert len(ids) == len(set(ids))
    for d in net.devices.values():
        h = hh[d.household]
        assert d.id in h.devices and (d.transformer, d.phase) == (h.transformer, h.phase)
        assert d.available == (d.controllable and h.enrolled)
    ph = net.by_phase["DT-02"]
    assert (len(ph["A"]), len(ph["B"]), len(ph["C"])) == (51, 45, 32)


def test_check_detects_corruption(net):
    import dataclasses
    h0 = net.by_tx["DT-01"][0]
    saved = net.households[h0]
    net.households[h0] = dataclasses.replace(saved, phase="N")
    try:
        assert any("invalid phase" in p for p in net.check())
    finally:
        net.households[h0] = saved
    did = next(iter(net.devices))
    saved_d = net.devices[did]
    net.devices[did] = dataclasses.replace(saved_d, transformer="DT-03")
    try:
        assert any("disagree" in p for p in net.check())
    finally:
        net.devices[did] = saved_d


def test_lossless_active_power_aggregation(net, rd):
    fd = net.day(rd.dates[170])
    for t, H in fd.household.items():
        assert np.allclose(fd.phase[t].sum(0), H.sum(0), atol=1e-9, rtol=0)
        assert np.allclose(fd.transformer[t], fd.phase[t].sum(0), atol=1e-12, rtol=0)
        assert fd.engine_check_max_abs_kw[t] < 1e-9                       # equals simulate.run_day net load
        c = fd.components[t]
        assert np.allclose(c["base"] + c["pv"] + c["ev"] + c["ac"] + c["pump"], fd.transformer[t], atol=1e-9, rtol=0)
    assert np.allclose(fd.branch["BR-02"], fd.transformer["DT-02"] + fd.transformer["DT-03"], atol=1e-12, rtol=0)
    assert np.allclose(fd.branch["BR-03"], fd.transformer["DT-03"], atol=1e-12, rtol=0)
    assert np.allclose(fd.head, fd.branch["BR-01"] + fd.branch["BR-02"], atol=1e-12, rtol=0)
    assert fd.balance_residual_kw() < 1e-9


def test_sign_convention_import_positive_export_negative(rd):
    n = F.Network(F.FeederConfig.load("uc_pv_mix"), rd)
    fd = n.day(rd.dates[150])                                            # late May, sunny
    c = fd.components["DT-01"]
    assert (c["pv"] <= 0).all() and c["pv"].min() < -50 and (c["base"] >= 0).all()
    assert fd.transformer["DT-01"].min() < 0 < fd.transformer["DT-01"].max()   # 40 % PV: midday reverse flow
    pv_homes = [n.households[h].index for h in n.by_tx["DT-01"] if n.households[h].pv_kwp > 0]
    assert fd.household["DT-01"][pv_homes].min() < 0


def test_single_transformer_benchmark_reproduces_the_original(rd):
    from suryasetu.scenario import Scenario, baseline_year
    n = F.Network(F.FeederConfig.load("single_dt_benchmark"), rd)
    dt0, cfg0 = Scenario().build(rd)
    dt1 = n.dt["DT-4417"]
    assert dt1.picks == dt0.picks and dt1.pv == dt0.pv and sorted(dt1.ev) == sorted(dt0.ev)
    days = list(rd.dates[[10, 170, 300]])
    _, Y = baseline_year(dt0, cfg0, days)
    for i, d in enumerate(days):
        fd = n.day(d)
        assert np.allclose(fd.transformer["DT-4417"], Y[i], atol=1e-9, rtol=0)
        assert np.allclose(fd.head, Y[i], atol=1e-9, rtol=0)


def test_deterministic_rebuild(rd, net):
    n2 = F.Network(F.FeederConfig.load("three_dt_reference"), rd)
    assert n2.households == net.households and n2.devices == net.devices and n2.meters == net.meters
    a, b = net.day(rd.dates[200]), n2.day(rd.dates[200])
    assert np.array_equal(a.head, b.head) and all(np.array_equal(a.phase[t], b.phase[t]) for t in a.phase)


def test_different_loading_across_transformers(rd):
    n = F.Network(F.FeederConfig.load("uc_heavy_light"), rd)
    days = rd.dates[[160, 170, 180, 200]]
    peak = {t.id: max(F.transformer_loading(n.day(d).transformer[t.id], t).max() for d in days)
            for t in n.cfg.transformers}
    assert peak["DT-01"] > peak["DT-02"] and peak["DT-01"] > peak["DT-03"]


def test_participation_differences(rd):
    n = F.Network(F.FeederConfig.load("uc_participation_mix"), rd)
    inv = n.inventory()
    for tid, share in (("DT-01", 1.0), ("DT-02", 0.5), ("DT-03", 0.25)):
        homes, _ = n.dt[tid].day(rd.dates[0])
        eligible = sum(bool(h.devices) for h in homes)
        assert inv[tid]["enrolled_households"] == round(share * eligible)
    assert all(n.households[d.household].enrolled for d in n.devices.values() if d.available)


def test_head_capacity_constraint_changes_utilisation_not_load(rd, net):
    n = F.Network(F.FeederConfig.load("uc_head_constraint"), rd)
    a, b = net.day(rd.dates[170]), n.day(rd.dates[170])
    assert np.array_equal(a.head, b.head)
    ua, ub = F.head_utilisation(a.head, net.cfg.feeder), F.head_utilisation(b.head, n.cfg.feeder)
    assert np.allclose(ub, ua * 510.0 / 382.5)
