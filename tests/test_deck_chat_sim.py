"""D2: WhatsApp/IVR simulator, Hindi and English, 1 = run now, 2 = keep plan, 3 = pause today."""
import pytest

from suryasetu.deck import chat_sim as CS, common as C

ST = dict(override_effect=dict(kind="pump"))


@pytest.mark.parametrize("ch", ["whatsapp", "ivr"])
@pytest.mark.parametrize("lang", ["hi", "en"])
def test_grammar(ch, lang):
    s = CS.Session(ST, ch, lang)
    assert s.send("1")["action"] == "run_now"
    assert s.send("2")["action"] == "keep_plan"
    assert s.send("3")["action"] == "pause_today" and s.state == "paused"
    assert s.send("1")["action"] is None                     # paused for today
    assert s.send("x")["action"] is None
    assert all("no message was sent" in x["label"] for x in s.log)


def test_demo_reports_ivr_mismatch():
    if C.latest("HH") is None:
        pytest.skip("D1 run not computed")
    d = CS.demo()
    assert d["external_services_contacted"] == 0 and len(d["sessions"]) == 16
    assert d["findings"][0]["item"] == "existing IVR script key order"
