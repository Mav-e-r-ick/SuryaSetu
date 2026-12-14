"""Stage 11B: component states, fault tracing, tie switch, backup, interruption records, metrics and restoration.
Scenario tests use the unmanaged method (fast); multi-sector runs are produced by tools/reliability_run.py."""
import copy

import numpy as np
import pytest

from suryasetu import grid_reliability as GR
from suryasetu import realdt as R
from suryasetu import reliability_metrics as RM
from suryasetu.reliability_sim import ReliabilitySim


@pytest.fixture(scope="module")
def sim():
    return ReliabilitySim(R.load_real(verbose=False), log=lambda m: None)


@pytest.fixture(scope="module")
def runs(sim):
    return {s: sim.run(s, "unmanaged") for s in ("R1", "R2a", "R2b", "R3", "R4", "R6a", "R6b")}


def model(sim, rel=None):
    return GR.GridModel(sim.city, sim.adapter.cfg, rel or sim.rel, sim.counts())


# ------------------------------------------------------------------ B. component states
def test_valid_transitions_and_history():
    c = GR.Component("X", "dt", "P")
    for s in ("FAILED", "ISOLATED", "RESTORATION_PENDING", "RESTORED", "AVAILABLE", "UNAVAILABLE", "AVAILABLE"):
        c.set(s, 1, "test")
    assert c.state == "AVAILABLE" and len(c.history) == 7 and c.in_service


@pytest.mark.parametrize("path", [["ISOLATED"], ["FAILED", "RESTORED"], ["FAILED", "AVAILABLE"],
                                  ["UNAVAILABLE", "FAILED"], ["BROKEN"]])
def test_invalid_transitions_rejected(path):
    c = GR.Component("X", "dt", "P")
    with pytest.raises(GR.TransitionError):
        for s in path:
            c.set(s, 0, "test")


def test_failed_component_not_in_service_and_restored_returns(runs):
    hist = runs["R1"]["component_history"]["DT-T1"]
    assert [h["after"] for h in hist] == ["FAILED", "ISOLATED", "RESTORATION_PENDING", "RESTORED", "AVAILABLE"]
    assert hist[0]["time"] == "14:00" and hist[-1]["time"] == "22:00"


# ------------------------------------------------------------------ C. fault tracing
def test_dt_failure_interrupts_only_its_customers(sim):
    t = model(sim).trace("DT-T1")
    assert t["customer_groups"] == ["DEP-1"] and t["customers"] == 1


def test_feeder_failure_traces_its_feeder_only(sim):
    t = model(sim).trace("PF-2")
    assert set(t["customer_groups"]) == {"HOS-1", "DEP-1"}
    assert "RES:DT-01" not in t["customer_groups"] and "IND-1" not in t["customer_groups"]


def test_branch_fault_traces_only_downstream_homes(sim):
    m = model(sim)
    t = m.trace("FDR-01/BR-02")                         # BR-02 feeds DT-02 and lateral BR-03 (DT-03)
    assert set(t["customer_groups"]) == {"RES:DT-02", "RES:DT-03"}
    t3 = m.trace("FDR-01/BR-03")
    assert t3["customer_groups"] == ["RES:DT-03"] and t3["customers"] == sim.counts()["DT-03"]


def test_dedicated_industrial_connection(sim):
    m = model(sim)
    assert m.trace("PF-3")["customer_groups"] == ["IND-1"]
    assert "IND-1" not in m.trace("PF-1")["customer_groups"]


def test_substation_loss_reaches_everyone(sim):
    m = model(sim)
    assert m.trace("SS-1")["customers"] == m.total_customers() == 413


# ------------------------------------------------------------------ D. tie switch
def test_tie_normally_open_and_unavailable_fallback(runs):
    assert runs["R2a"]["transfer"] is None
    p = [x for x in runs["R2a"]["proposals"] if x["kind"] == "tie_transfer"]
    assert p and p[0]["status"] == GR.INFEASIBLE and "not available" in p[0]["reasons"][0]
    assert runs["R2a"]["supply_off"]["DT-H1"] == [["19:00", "23:00"]]


def test_tie_isolates_first_checks_capacity_and_reports_infeasible_part(runs):
    r = runs["R2b"]
    ev = [e["type"] for e in r["events"]]
    assert ev.index("isolation") < ev.index("sectionalise") < ev.index("tie_close")   # isolate before closing
    assert r["transfer"]["picked"] == ["DT-H1"]                 # hospital first, within the 360 kW tie
    bad = next(p for p in r["proposals"] if p["kind"] == "tie_transfer" and p["nodes"] == ["DT-T1"])
    assert bad["status"] == GR.INFEASIBLE and "TIE-12" in bad["reasons"][0]
    assert r["supply_off"]["DT-H1"] == [["19:00", "19:45"]] and r["supply_off"]["DT-T1"] == [["19:00", "23:00"]]


def test_upstream_limits_are_checked(sim):
    rel = copy.deepcopy(sim.rel)
    rel["ties"][0]["capacity_kva"] = 5000                        # tie no longer binding: PF-1 / SS-1 must be
    m = GR.GridModel(sim.city, sim.adapter.cfg, rel, sim.counts())
    exp = sim.expected_node_kw(sim.nofault("unmanaged"))
    exp = {k: v.copy() for k, v in exp.items()}
    exp["PF-1"] = np.full(96, m.comp["PF-1"].limit_kw - 50.0)    # PF-1 almost full
    out = m.restoration(dict(rel["scenarios"]["R2b"]), exp)
    assert out["transfer"]["picked"] == []
    assert any("PF-1 limit" in r for p in out["proposals"] for r in p.get("reasons", []))


def test_no_parallel_operation_transfer_only_after_fault_isolated(runs):
    r = runs["R2b"]
    close = next(e for e in r["events"] if e["type"] == "tie_close")
    iso = next(e for e in r["events"] if e["type"] == "isolation")
    assert close["block"] > iso["block"]                          # PF-2 side de-energised before closing


def test_upstream_loss_cannot_use_tie(runs):
    p = [x for x in runs["R4"]["proposals"] if x["kind"] == "tie_transfer"][0]
    assert p["status"] == GR.INFEASIBLE and "upstream" in p["reasons"][0]


# ------------------------------------------------------------------ E. hospital generator
def _dg(**kw):
    d = dict(id="DG", type="diesel_generator", rated_kva=100, power_factor=0.8, start_delay_s=15, fuel_tank_l=1000,
             fuel_curve=dict(intercept_l_per_h_per_kw_rated=0.0333, slope_l_per_h_per_kw=0.2728), serves="critical")
    d.update(kw)
    return d


def test_dg_rating_fuel_and_start_delay():
    off = np.zeros(96, bool)
    off[40:60] = True
    d = GR.dispatch_backup([_dg()], np.full(96, 100.0), off)
    assert d["served_kw"][40:60].max() == pytest.approx(80.0)            # rating 100 kVA x 0.8
    assert d["unserved_kw"][40:60].min() == pytest.approx(20.0)          # insufficient capacity reported
    assert d["logs"][0]["capacity_short_kw"] == pytest.approx(20.0)
    assert d["momentary"][0]["duration_s"] == 15 and d["momentary"][0]["type"] == "momentary"
    d2 = GR.dispatch_backup([_dg(fuel_tank_l=30)], np.full(96, 50.0), off)
    assert d2["logs"][0]["exhausted_at"] is not None and d2["logs"][0]["fuel_left_l"] == pytest.approx(0, abs=1e-6)
    assert d2["served_kw"][59] == 0 and d2["unserved_kw"][59] == 50


def test_dg_long_start_delay_leaves_first_blocks_unserved():
    off = np.zeros(96, bool)
    off[10:20] = True
    d = GR.dispatch_backup([_dg(start_delay_s=1800)], np.full(96, 10.0), off)
    assert (d["served_kw"][10:12] == 0).all() and d["served_kw"][12] > 0
    assert d["momentary"][0]["type"] == "sustained"


def test_dg_prioritises_critical_load_in_scenario(runs):
    r = runs["R2a"]
    crit = r["metrics"]["critical"]["HOS-1"]
    assert crit["availability_window"] == pytest.approx(1.0)
    assert r["sector_service"]["HOS-1"]["service_ok"] is False          # discretionary loads were not on the DG


def test_dg_fuel_exhaustion_reported_in_extended_outage(runs):
    dg = next(b for b in runs["R6a"]["backup"] if b["id"] == "DG-H1")
    assert dg["exhausted_at"] is not None
    assert runs["R6a"]["metrics"]["critical"]["HOS-1"]["unserved_critical_kwh"] > 0


# ------------------------------------------------------------------ F. battery
def test_grid_following_battery_cannot_island():
    b = dict(id="B", type="battery", grid_forming=False, islanding_switch=True, serves="critical")
    off = np.ones(96, bool)
    d = GR.dispatch_backup([b], np.full(96, 10.0), off)
    assert d["served_kw"].sum() == 0 and d["logs"][0]["island_capable"] is False


def test_grid_forming_battery_limits_and_reserve():
    b = dict(id="B", type="battery", grid_forming=True, islanding_switch=True, inverter_kw=40, energy_kwh=100,
             soc_start=0.9, reserve_soc=0.2, eff_discharge=1.0, serves="critical")
    off = np.ones(96, bool)
    d = GR.dispatch_backup([b], np.full(96, 60.0), off)
    assert d["served_kw"].max() <= 40 + 1e-9
    assert d["served_kw"].sum() * 0.25 == pytest.approx(70.0)           # 0.9 -> 0.2 of 100 kWh
    assert d["logs"][0]["reserve_reached_at"] is not None


def test_shared_battery_reported_not_island_capable_and_hypothetical_battery_only_in_r6b(runs):
    assert any(b["id"] == "BESS-1" and b.get("island_capable") is False for b in runs["R4"]["backup"])
    assert not any(b["id"] == "BESS-H1" for b in runs["R6a"]["backup"])
    bh = next(b for b in runs["R6b"]["backup"] if b["id"] == "BESS-H1")
    assert bh["served_kwh"] > 0
    assert runs["R6b"]["metrics"]["critical"]["HOS-1"]["unserved_critical_kwh"] < \
        runs["R6a"]["metrics"]["critical"]["HOS-1"]["unserved_critical_kwh"]


# ------------------------------------------------------------------ G. records and metrics
class _G:
    def __init__(self, id, node, count, sector="residential", criticality="normal"):
        self.id, self.node, self.count, self.sector, self.criticality = id, node, count, sector, criticality


def test_metrics_on_controlled_case():
    sup = {"A": np.ones(96, bool), "B": np.ones(96, bool)}
    sup["A"][8:12] = False                                   # 60 min
    sup["B"][8:10] = False                                   # 30 min
    sup["B"][20:22] = False                                  # 30 min, second interruption
    groups = [_G("a", "A", 10), _G("b", "B", 5), _G("c", "C", 85)]
    sup["C"] = np.ones(96, bool)
    gross = {"a": np.full(96, 4.0), "b": np.full(96, 2.0), "c": np.full(96, 1.0)}
    recs = RM.interruption_records("E", "X", groups, sup, gross)
    assert [(r["customer_group"], r["start"], r["end"], r["duration_min"]) for r in recs] == \
        [("a", "02:00", "03:00", 60.0), ("b", "02:00", "02:30", 30.0), ("b", "05:00", "05:30", 30.0)]
    m = RM.metrics(recs, 100)
    assert m["customer_interruptions"] == 20 and m["distinct_customers_interrupted"] == 15
    assert m["saidi_min_per_customer"] == pytest.approx((10 * 60 + 5 * 30 + 5 * 30) / 100)
    assert m["saifi_per_customer"] == pytest.approx(0.20)
    assert m["caidi_min"] == pytest.approx(9.0 / 0.2)
    assert m["customer_hours_interrupted"] == pytest.approx(15.0)
    assert m["ens_kwh"] == pytest.approx(4 * 1.0 + 2 * 0.5 * 2)
    assert m["eens_kwh"] is None
    a = RM.audit(recs, 100)
    assert a["saidi"] == pytest.approx(m["saidi_min_per_customer"]) and a["ens"] == pytest.approx(m["ens_kwh"])


def test_momentary_events_kept_separate():
    recs = [dict(type="momentary", customers=5, duration_min=3, unserved_kwh=0.0, customer_group="x", sector="s")]
    m = RM.metrics(recs, 10, momentary=[dict(duration_s=15)])
    assert m["saidi_min_per_customer"] == 0 and m["saifi_per_customer"] == 0 and m["momentary_events"] == 2


def test_scenario_metrics_audited_and_sensible(runs):
    for s, r in runs.items():
        assert r["audit_match"], s
        assert r["metrics"]["eens_kwh"] is None
    assert runs["R4"]["metrics"]["saifi_per_customer"] == pytest.approx(1.0)
    assert runs["R4"]["metrics"]["saidi_min_per_customer"] == pytest.approx(120.0)
    assert runs["R3"]["metrics"]["distinct_customers_interrupted"] == 80
    assert runs["R1"]["metrics"]["distinct_customers_interrupted"] == 1
    assert runs["R2b"]["metrics"]["saidi_min_per_customer"] < runs["R2a"]["metrics"]["saidi_min_per_customer"]


def test_congestion_and_interruption_records_are_separate(runs):
    r = runs["R3"]
    assert all("overload_kwh" in c and "customers" not in c for c in r["congestion"])
    assert all("customers" in x and "overload_kwh" not in x for x in r["records"])


# ------------------------------------------------------------------ H. restoration
def test_restoration_by_repair_and_horizon(runs):
    r = runs["R1"]
    assert r["records"][0]["restoration_method"] == "repair of DT-T1" and r["records"][0]["end"] == "22:00"
    assert runs["R6a"]["records"][0]["end"] == "24:00"


def test_restoration_infeasible_when_failed_component_is_the_section(runs):
    p = [x for x in runs["R6a"]["proposals"] if x["kind"] == "tie_transfer"][0]
    assert p["status"] == GR.INFEASIBLE and "cannot be back-fed" in p["reasons"][0]


def test_residential_outage_reaches_engine2(runs):
    rs = runs["R3"]["residential_service"]
    assert rs["engine2_rerun"] and rs["outage"]["DT-03"]["blocks"] == 12
    assert rs["ac_warm_k_hours"] > rs["ac_warm_k_hours_nofault"]
    assert runs["R1"]["residential_service"]["engine2_rerun"] is False


def test_reproducible(sim, runs):
    again = sim.run("R2b", "unmanaged")
    for k in ("records", "metrics", "events", "proposals", "supply_off"):
        assert again[k] == runs["R2b"][k]
