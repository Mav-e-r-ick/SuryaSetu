"""D3: relay simulator mirrors the firmware: cloud -> local after 30 min without the cloud -> one-tap override."""
import json

from suryasetu.deck import relay_sim as R


def test_bus_wildcards_and_retained():
    b = R.Bus()
    got = []
    b.publish("suryasetu/dt4417/relay/x/schedule", {"a": 1}, retain=True)
    b.subscribe("suryasetu/+/relay/#", lambda t, m: got.append(t))
    assert got == ["suryasetu/dt4417/relay/x/schedule"]


def test_modes_and_topics():
    s = R.scenario()
    m = s["first_time_in_mode"]
    assert m["cloud"] == "00:00" and m["local"] == "13:30" and m["override"] == "18:00"
    assert "suryasetu/dt4417/relay/meena-pump/state" in s["topics"]


def test_bad_payload_ignored_and_noclock_safe():
    b = R.Bus()
    r = R.RelaySim(b)
    b.publish(r.base + "/schedule", "not json")
    b.publish(r.base + "/schedule", json.dumps({"duty": [1] * 10}))
    assert not r.have_schedule
    r.clock_ok = False
    assert r.step(45000)["mode"] == "noclock" and r.on is False
