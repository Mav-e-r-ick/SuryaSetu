"""Stage 14: historical transformer data audit, reconstruction, calibration / validation separation, privacy."""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("pyarrow")
D = pytest.importorskip("suryasetu.experiments.stage14.data")
if not D.CEEW.exists():
    pytest.skip("CEEW data not available", allow_module_level=True)

from suryasetu.experiments.stage14 import audit as AU  # noqa: E402
from suryasetu.experiments.stage14 import experiments as EX  # noqa: E402
from suryasetu.experiments.stage14 import reconstruct as RC  # noqa: E402

REAL_ID = re.compile(r"\b(BR|MH)\d{2}\b")


@pytest.fixture(scope="module")
def it():
    return D.interval_table()


@pytest.fixture(scope="module")
def M(it):
    return RC.matrices(it)


@pytest.fixture(scope="module")
def ev():
    p = ROOT / "results/stage14/transformer_evidence.json"
    if not p.exists():
        pytest.skip("run python -m suryasetu.experiments.stage14.report first")
    return json.loads(p.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- mapping and data model
def test_meter_mapping_is_pseudonymous_and_complete(it):
    ps = D.pseudonyms()
    assert len(ps) == 84 and len(set(ps.values())) == 84
    assert sum(v.startswith("MTH") for v in ps.values()) == 38 and sum(v.startswith("BLY") for v in ps.values()) == 46
    assert set(it.meter.unique()) == set(ps.values())
    assert not it.meter.str.match(REAL_ID).any()


def test_no_transformer_reading_or_mapping_is_fabricated(it):
    assert (it.transformer_id == "REP-84").all()
    assert it.transformer_kw.isna().all() and it.power_factor.isna().all()
    s = AU.transformer_search()
    assert s["ceew_has_transformer_or_feeder_field"] is False and s["hits"]["data_columns"] == []


def test_timestamp_alignment_and_complete_grid(it):
    idx = pd.date_range("2020-01-01", "2021-01-01", freq="15min", inclusive="left")
    assert len(it) == len(idx) * 84
    per = it.groupby("meter").timestamp.agg(["min", "max", "size"])
    assert (per["size"] == len(idx)).all() and (per["min"] == idx[0]).all() and (per["max"] == idx[-1]).all()
    assert it.timestamp.dt.minute.isin([0, 15, 30, 45]).all()
    w = D.weather("Mathura")
    row = it[(it.city == "Mathura")].iloc[12345]
    assert row.temp_c == pytest.approx(w.temp_air.loc[row.timestamp])


def test_unit_conversion_power_equals_energy_times_four(it):
    ok = it.household_kwh.notna()
    assert np.allclose(it.household_kw[ok], it.household_kwh[ok] * 4, atol=1e-6)


def test_data_quality_checks(it):
    q = D.quality()
    assert q["duplicate_meter_timestamp_rows"] == 0 and q["off_grid_timestamps"] == 0
    assert q["negative_energy_rows"] == 0 and q["implausible_power_rows"] == 0
    assert q["outage_rows_energy_all_zero"] is True
    assert set(it.quality.unique()) <= {"OK", "NO_ROW", "OUTAGE_ZERO", "DEAD_DAY", "IMPLAUSIBLE"}
    assert (it.quality == "NO_ROW").sum() == q["expected_rows"] - q["rows"]
    raw = D.raw()
    assert len(raw) == 4538401                                   # source rows untouched


# ---------------------------------------------------------------- aggregation and reconstruction
def test_aggregation_matches_interval_table(it, M):
    agg = RC.aggregate(M)
    s = it.groupby("timestamp").household_kw.sum(min_count=1).fillna(0).to_numpy().reshape(-1, 96)
    assert np.allclose(agg["p_kw"], s, atol=1e-4)
    assert "not transformer loading" in agg["label"]


def test_replay_reconciles_and_difference_is_only_imputation(M):
    from suryasetu import realdt as R
    rd = R.load_real(verbose=False)
    agg = RC.aggregate(M)
    assert np.abs(rd.total.sum(2) - agg["p_kw"]).max() < 1e-3           # no imputation -> identical to recorded
    mb, _ = RC.modelled_baseline()
    live_all = rd.live.all(1)
    if live_all.any():
        assert np.abs(mb[live_all] - agg["p_kw"][live_all]).max() < 1e-3


def test_engine2_representative_transformer_equals_modelled_baseline():
    from suryasetu import realdt as R
    rd = R.load_real(verbose=False)
    inp, _ = EX.inputs(rd, "2020-06-19", enrolment=0.0)
    assert inp.reconciliation["dt_vs_engine2_max_abs_kw"] < 1e-6
    mb, _ = RC.modelled_baseline()
    base, _, _ = EX.solve(inp, np.ones(96))
    di = (pd.Timestamp("2020-06-19") - pd.Timestamp("2020-01-01")).days
    assert np.abs(np.asarray(base["flows"][EX.DT]) - mb[di]).max() < 1e-3
    assert inp.res[EX.DT].n_homes == 84


# ---------------------------------------------------------------- calibration / validation separation and metrics
def test_split_is_disjoint_and_validation_unseen(M):
    sp = RC.split_days(M)
    a, b, c = (set(sp[k]) for k in ("calibration", "stress", "validation"))
    assert not (a & b) and not (a & c) and not (b & c)
    assert all(M["days"][d].month >= 7 for d in c) and all(M["days"][d].month <= 6 for d in a | b)


def test_fit_does_not_use_validation_data(M):
    P = RC.panel(M)
    sp = RC.split_days(M)
    beta = RC.fit(M, P, sp["calibration"])
    P2 = dict(P, y=P["y"].copy())
    P2["y"][sp["validation"]] *= 3.0                                  # corrupt the validation period only
    assert np.allclose(beta, RC.fit(M, P2, sp["calibration"]))


def test_metrics_are_computed_independently():
    rng = np.random.default_rng(1)
    y = rng.uniform(10, 20, (3, 96))
    yh = y + rng.normal(0, 1, y.shape)
    v = np.ones_like(y, bool)
    m = RC.metrics(y, yh, v, 80.0)
    e = yh - y
    assert m["mae_kw"] == pytest.approx(np.abs(e).mean()) and m["rmse_kw"] == pytest.approx(np.sqrt((e ** 2).mean()))
    assert m["nmae_pct"] == pytest.approx(100 * np.abs(e).mean() / y.mean())
    assert m["daily_energy_error_kwh"]["bias"] == pytest.approx(((yh.sum(1) - y.sum(1)) * 0.25).mean())
    assert m["max_demand_error_kw"]["bias"] == pytest.approx((yh.max(1) - y.max(1)).mean())


# ---------------------------------------------------------------- experiments
def test_experiments_reconcile_and_label(ev):
    for day, dd in ev["experiments"]["days"].items():
        sc = dd["scenarios"]
        assert sc["C"]["status"] == "NOT MODELLED" and sc["J"]["status"] == "NOT MODELLED"
        a = sc["A"]
        assert a["scenario"]["energy_kwh"] == pytest.approx(a["baseline"]["energy_kwh"])
        h = sc["H"]["scenario"]
        assert h["energy_kwh"] == pytest.approx(a["baseline"]["energy_kwh"]) and h["shifted_kwh"] == 0
        for c in "BDEFG":
            s = sc[c]
            assert s["label"] == "COUNTERFACTUAL SIMULATION"
            assert s["scenario"]["additional_energy_kwh"] == pytest.approx(
                s["scenario"]["energy_kwh"] - s["baseline"]["energy_kwh"], abs=1e-6)
            assert s["scenario"]["additional_energy_kwh"] <= 1.0 + 1e-3 + 0.05          # 1 kWh energy allowance
            assert s["plan_status"] == "FEASIBLE" and s["scenario"]["overload_kwh"] <= 1e-3
        assert sc["I"]["scenario"]["overload_kwh"] > 0                                  # late operation breaks it


def test_classification_is_not_overstated(ev):
    c = ev["audit"]["classification"]
    assert c["digital_twin_class"] == 3 and c["ceew_data_category"] == "C" and c["dt4417_category"] == "D"
    assert "has not been completed" in c["statement"]
    assert ev["validation"]["transformer_calibration"].startswith("NOT AVAILABLE")


# ---------------------------------------------------------------- privacy
def test_outputs_carry_no_household_identifiers_or_series(ev):
    txt = (ROOT / "results/stage14/transformer_evidence.json").read_text(encoding="utf-8")
    assert not REAL_ID.search(txt)

    def walk(o, path=""):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, f"{path}.{k}")
        elif isinstance(o, list) and len(o) >= 96 and all(isinstance(x, (int, float)) for x in o):
            raise AssertionError(f"interval series in public output at {path}")
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")
    walk(ev)
    doc = ROOT / "docs/STAGE14_TRANSFORMER_EVIDENCE.md"
    if doc.exists():
        assert not REAL_ID.search(doc.read_text(encoding="utf-8"))
    assert "results/stage14_cache/" in (ROOT / ".gitignore").read_text(encoding="utf-8")
