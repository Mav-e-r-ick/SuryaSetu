"""A1: day-ahead commitment, month flags and the saved DT #4417 year (read from outputs/deck)."""
import numpy as np
import pytest

from suryasetu.deck import common as C, transformer_backtest as TB


def test_commit_uses_only_past_days():
    base = np.full((10, 96), 100.0)
    base[5, 80] = 10_000.0                                   # a spike on day 5 can only raise days 6..12
    ev, fc = TB.commit(base, 250.0)
    assert not ev[0] and fc[5] == pytest.approx(100.0 / 250)
    assert ev[6] and ev[9]


def test_month_flags():
    row = dict(event_days=3, mv_p10_inr=-30, mv_p50_inr=-20, mv_p90_inr=-10, true_purchase_cost_reduction_inr=50,
               evening_peak_usual_kw=200, evening_peak_managed_kw=180)
    f = TB.month_flags(row)
    assert any(x.startswith("REVERSED") for x in f) and "TRUTH OUTSIDE RANGE" in f
    row.update(mv_p10_inr=-5, mv_p90_inr=80)
    assert any(x.startswith("NOT VERIFIED") for x in TB.month_flags(row))
    assert TB.month_flags(dict(row, event_days=0))[0].startswith("NO EVENT DAYS")


@pytest.fixture(scope="module")
def st():
    f = C.latest("BT-DT4417")
    if f is None:
        pytest.skip("A1 run not computed")
    return C.jload(f / "statement.json")


def test_outputs_kept_separate_and_honest(st):
    e = st["energy"]
    assert e["evening_removed_kwh"] > 0 and e["daytime_added_kwh"] > 0
    assert "never saved" in e["note"]
    assert "not DISCOM profit" in st["purchase"]["note"]
    d = st["discom_net_inr"]
    assert d["net"] == pytest.approx(d["purchase_reduction"] - d["tod_revenue_given_up"] - d["no_loss_credits"])
    v = st["purchase"]["verified_inr"]
    assert v["p10"] <= v["p50"] <= v["p90"]
    assert isinstance(st["mv"]["placebo"]["passed"], bool)


def test_unverified_months_flagged_and_counted(st):
    m = st["monthly"]
    assert len(m) == 12 and sum(r["event_days"] for r in m) == st["events"]["committed"]
    for r in m:
        if r["event_days"] and r["mv_p10_inr"] <= 0:
            assert r["flags"]
    assert sum(r["true_purchase_cost_reduction_inr"] for r in m) == pytest.approx(st["purchase"]["true_reduction_inr"], rel=1e-6)


def test_report_generated():
    p = C.DOCS / "BACKTEST_TRANSFORMER.md"
    assert p.exists() and "not verified" in p.read_text(encoding="utf-8").lower()
