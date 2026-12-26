"""A2: the saved neighbourhood run keeps limits in every block and reports network and bill effects apart."""
import pytest

from suryasetu.deck import common as C


@pytest.fixture(scope="module")
def st():
    f = C.latest("NB")
    if f is None:
        pytest.skip("A2 run not computed")
    return C.jload(f / "statement.json")


def test_limits_hold_and_alone_vs_coordinated(st):
    assert st["limits_hold_every_block"] is True
    ne = st["network_effect"]
    assert set(ne) >= {"alone", "coordinated"}
    assert ne["days_new_peak_coordinated"] <= ne["days_new_peak_alone"]


def test_bill_effect_reported_apart(st):
    sites = {r["site_id"] for r in st["bill_effect"]}
    assert {"SITE-035", "SITE-300"} <= sites and {f"SITE-{281 + i}" for i in range(10)} <= sites
    for r in st["bill_effect"]:
        assert r["bill_effect_of_coordination_inr"] == pytest.approx(r["coordinated_saving_inr"] - r["alone_saving_inr"], abs=0.01)
