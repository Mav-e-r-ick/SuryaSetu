"""Checks behind the red-team points: rebound cap, plan-vs-plant, kW per event, price risk, evidence page current."""
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from suryasetu import rebound_guard as RG  # noqa: E402

HAS_RUNS = (ROOT / "outputs" / "deck").exists() and any((ROOT / "outputs" / "deck").glob("BT-DT4417-*"))


def test_guard_removes_new_peak_and_keeps_energy():
    u = np.r_[np.full(68, 50.0), np.full(28, 80.0)]
    p = u.copy(); p[70:90] -= 10; p[90] = 95; p[91] = 90                       # evening cut, then a rebound above the day peak
    g = RG.guard(u, p)
    assert g["blocks_over_before"] == 2 and g["blocks_over_after"] == 0
    assert g["kw"].max() <= u.max() + 1e-9
    assert abs(g["kw"].sum() + g["unserved_kwh"] / 0.25 - p.sum()) < 1e-6      # energy kept or reported
    assert np.allclose(g["kw"][:90], p[:90])                                     # nothing runs early


def test_guard_reports_unserved_when_no_headroom():
    u = np.full(96, 10.0); p = u.copy(); p[-1] = 30
    g = RG.guard(u, p)
    assert g["unserved_kwh"] == pytest.approx(5.0) and g["kw"].max() == 10


def test_guard_respects_firm_rating():
    u = np.full(96, 100.0); p = u.copy()
    g = RG.guard(u, p, firm_kva=100, pf=0.9)
    assert g["cap_kw"] == pytest.approx(90.0)


@pytest.mark.skipif(not HAS_RUNS, reason="needs outputs/deck runs")
def test_event_delivery_and_mismatch():
    from suryasetu import review_checks as R
    e = R.event_delivery()
    assert e["alert_days"] == 87 and 15 < e["peak_kw"]["mean"] < 25
    assert e["forecast"]["hit"] + e["forecast"]["missed"] == e["forecast"]["reached_80"]
    p = R.plan_vs_plant()
    cuts = [c["peak_kw"] for c in p["cases"]]
    assert cuts == sorted(cuts, reverse=True) and cuts[-1] > 0                  # less compliance, smaller cut, never reversed
    r = R.reliability_range()
    assert all(x["saved"] > 0 for x in r["rows"])


@pytest.mark.skipif(not HAS_RUNS, reason="needs outputs/deck runs")
def test_battery_breakeven_and_price_risk():
    from suryasetu import review_checks as R
    b = R.battery_breakeven()
    assert b["breakeven_inr_kwh"] < b["capex"]["low"]                            # does not pay at today's assumed prices
    p = R.price_risk()
    assert {r["year"] for r in p["rows"]} >= {2023, 2024, 2025}


@pytest.mark.skipif(not HAS_RUNS or not (ROOT / "surya300_path.txt").exists(), reason="needs runs and the Surya300 package")
def test_checks_page_is_current():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "review_checks_evidence.py"), "--check"], capture_output=True, text=True,
                       env={**__import__("os").environ, "PYTHONUTF8": "1"})
    assert r.returncode == 0, r.stdout + r.stderr
