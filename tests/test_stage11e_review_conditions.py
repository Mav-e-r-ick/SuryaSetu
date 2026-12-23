"""Stage 11E review-condition corrections (S11E-D10): commercial perspectives, restoration documentation,
coordination labelling, margins, national costs, test-scope wording and immutability of the reviewed outputs."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from suryasetu.experiments.stage11e import commercial as CM

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "results" / "stage11e"
CORR = ROOT / "results" / "stage11e_corrected"
DOCS = ROOT / "docs"
need = pytest.mark.skipif(not (CORR / "manifest.json").exists(), reason="corrected outputs not generated")


def doc(n):
    return (DOCS / n).read_text(encoding="utf-8")


# 1-4 commercial perspectives (pure function: no data needed)
def test_01_society_upper_bound_formula():
    p = CM.perspectives(8522.5, 707.5, -3104.8, 1660.6, 4500.7)
    assert p["society_resource_upper_bound_rs_day_eq"] == pytest.approx(8522.5 - 1660.6 - 4500.7)
    assert p["operating_benefit_net_of_wear_rs"] == pytest.approx(7815.0)


def test_02_no_double_counting_of_wear_and_annualised_bess():
    a = CM.perspectives(8522.5, 707.5, 0.0, 1660.6, 4500.7)
    b = CM.perspectives(8522.5, 0.0, 0.0, 1660.6, 4500.7)
    # wear changes only the operating view, never the annualised (society / DISCOM) totals
    assert a["society_resource_upper_bound_rs_day_eq"] == b["society_resource_upper_bound_rs_day_eq"]
    assert a["discom_position_upper_bound_rs_day_eq"] == b["discom_position_upper_bound_rs_day_eq"]
    assert a["operating_benefit_net_of_wear_rs"] == b["operating_benefit_net_of_wear_rs"] - 707.5


def test_03_discom_bridge():
    p = CM.perspectives(8522.5, 707.5, -3104.8, 1660.6, 4500.7)
    assert p["discom_after_bill_changes_rs"] == pytest.approx(5417.7)
    assert p["discom_position_upper_bound_rs_day_eq"] == pytest.approx(-743.6)


def test_04_facility_programme_not_computed():
    p = CM.perspectives(1.0, 0.0, 0.0, 0.0, 0.0)
    assert p["facility_programme_cost"] == "NOT_COMPUTED" and "UPPER BOUNDS" in p["label"]


@need
def test_04b_corrected_outputs_match_review_figures():
    c = json.loads((CORR / "commercial_reconciliation.json").read_text(encoding="utf-8"))["perspectives"]["S6-P-DAM"]
    assert c["society_resource_upper_bound_rs_day_eq"] == pytest.approx(2361.1, abs=0.2)
    assert c["discom_position_upper_bound_rs_day_eq"] == pytest.approx(-743.6, abs=0.2)
    assert c["operating_benefit_net_of_wear_rs"] == pytest.approx(7815.0, abs=0.1)
    assert c["original_double_counted_wear_rs"] == pytest.approx(707.5, abs=0.1)
    assert "NOT_COMPUTED" in (DOCS / "STAGE11E_COMMERCIAL_RESULTS.md").read_text(encoding="utf-8")


# 5-6 restoration
@need
def test_05_restoration_warning_present():
    s = "not automatically restoration-feasible"
    for n in ("STAGE11E_FULL_CITY_OPTIMISATION.md", "STAGE11E_LIMITATIONS.md", "STAGE11E_IMPLEMENTATION_STATUS.md"):
        assert s in doc(n), n


@need
def test_06_tie_and_healthy_feeder_documented():
    r = json.loads((CORR / "restoration_reserve.json").read_text(encoding="utf-8"))["cases"]
    assert r["S6"]["tie_excess_blocks"] == ["10:00", "10:15", "11:15", "12:45", "13:00", "13:15"]
    assert r["S6"]["pf1_excess_blocks"] == ["12:30", "12:45", "13:00", "13:15"]
    assert r["S6"]["pf1_max_excess_kw"] == pytest.approx(159.7, abs=0.1)
    assert all(x == pytest.approx(250.0) for x in r["S6"]["bess1_charge_kw_in_pf1_excess_blocks"])
    assert len(r["S8"]["tie_excess_blocks"]) == 8 and r["S8"]["pf1_excess_kwh"] == 0
    assert r["S0"]["feasible"] and not r["S6"]["feasible"]
    d = doc("STAGE11E_FULL_CITY_OPTIMISATION.md")
    assert "TIE-12" in d and "PF-1" in d and "12:30" in d


# 7 coordination
@need
def test_07_coordination_convention_dependent():
    d = doc("STAGE11E_CROSS_SECTOR_RESULTS.md")
    assert "convention-dependent" in d and "network-blind" in d
    c = json.loads((CORR / "coordination_conventions.json").read_text(encoding="utf-8"))
    assert c["network_aware_reported"]["coordination_value_rs"] == pytest.approx(443.37, abs=0.01)
    assert c["network_blind_alternative"]["coordination_value_rs"] == pytest.approx(-430, abs=1)
    assert c["network_blind_alternative"]["combined_overload_kwh"] == pytest.approx(1299.8, abs=0.5)
    assert "respects the limits only with the others unmanaged" not in d


# 8 margins
@need
def test_08_both_zero_margin_assets():
    m = json.loads((CORR / "loading_margin.json").read_text(encoding="utf-8"))["zero_margin_assets"]
    assert m["FDR-01"]["blocks_at_or_above_99_9_pct"] == 24 and m["IND-1-HT"]["blocks_at_or_above_99_9_pct"] == 38
    d = doc("STAGE11E_FULL_CITY_OPTIMISATION.md")
    assert "FDR-01" in d and "IND-1-HT" in d and "zero modelled operating margin" in d


# 9 national costs
@need
def test_09_national_costs_present():
    n = json.loads((CORR / "national_costs.json").read_text(encoding="utf-8"))["cases"]
    for v in n.values():
        assert v["investment_crore"] == pytest.approx(1200) and v["software_crore_per_year"] == pytest.approx(120)
        assert "operating_days" in v and "factors" in v
    assert "Investment ₹ crore" in doc("STAGE11E_COMMERCIAL_RESULTS.md")


# 10 test scope wording
def test_10_historical_test_scope_described():
    s = doc("STAGE11E_IMPLEMENTATION_STATUS.md")
    assert "not a commit-level proof" in s
    assert "Network limits are not asserted by `verify`" in s


# immutability and guard
@need
def test_11_reviewed_outputs_unchanged():
    man = json.loads((CORR / "manifest.json").read_text(encoding="utf-8"))
    for f, h in man["reviewed_output_hashes"].items():
        assert hashlib.sha256((SRC / f).read_bytes()).hexdigest() == h, f
    from suryasetu import provenance as PV          # git history if present, else the recorded blob hashes
    ok, bad = PV.unchanged_since("b0ef67c", ["results/stage11e"])
    assert ok, bad


def test_12_runner_refuses_to_overwrite_reviewed_results():
    r = subprocess.run([sys.executable, "tools/s11e_run.py"], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode != 0 and "refusing to overwrite" in (r.stdout + r.stderr)


def test_13_resolution_register_covers_all_findings():
    d = doc("STAGE11E_INDEPENDENT_REVIEW_RESOLUTION.md")
    for i in range(1, 19):
        assert f"| F{i:02d} |" in d
    assert "B — ACCEPT WITH CONDITIONS" in d and "not formally accepted" in d
