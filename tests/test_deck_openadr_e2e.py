"""C2: the saved local OpenADR 2.0b exchange: every VEN answered and sent telemetry; M&V attached."""
import pytest

from suryasetu.deck import common as C


def test_saved_exchange():
    f = C.latest("OADR")
    if f is None:
        pytest.skip("C2 run not computed")
    st = C.jload(f / "statement.json")
    assert st["vtn"].startswith("http://127.0.0.1")
    assert len(st["events"]) == 3
    for e in st["events"]:
        assert e["opt"] == "optIn" and e["telemetry_received"] == e["intervals"]
    homes = next(e for e in st["events"] if e["ven"].endswith("HOMES"))
    assert homes["mv"]["p10_kwh"] <= homes["mv"]["p50_kwh"] <= homes["mv"]["p90_kwh"]
    assert (f / "xml").exists()
