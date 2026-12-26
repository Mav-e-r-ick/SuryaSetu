"""A5: the screening voltage rise grows along the trunk and with export."""
import numpy as np
import pytest

from suryasetu.deck import backfeed as BF, common as C


def test_rise_grows_to_far_end_and_with_export():
    exp = np.full((10, 96), 2.0)
    r = BF.rise_pct(exp, np.full(10, 0.03), 100.0)
    assert (np.diff(r[:, 0]) > 0).all()
    assert BF.rise_pct(exp * 2, np.full(10, 0.03), 100.0)[-1, 0] > r[-1, 0]


def test_saved_screen_is_screening_only():
    f = C.latest("BF")
    if f is None:
        pytest.skip("A5 run not computed")
    st = C.jload(f / "statement.json")
    assert "SCREENING" in st["label"].upper()
    assert all(fl["severity"] in ("check", "warn", "info", "high") for fl in st["flags"])
