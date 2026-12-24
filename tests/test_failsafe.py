"""WP7: real protocols against local simulators, and the fail-safe under injected faults.

Modbus TCP (pymodbus) to the BMS simulator and OCPP 1.6J (ocpp + websockets) between SuryaSetu's central system and
the charge-point simulator, all on 127.0.0.1 with free ports. Faults: drop connection, delay acknowledgement, malformed
reply, heartbeat loss. Every fault must leave the device on its baseline schedule, be logged, and lead to a re-plan."""
from __future__ import annotations

import importlib.util
import json
import os
import socket
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("SURYASETU_PRODUCT_ROOT", tempfile.mkdtemp(prefix="ss_product_"))
os.environ.setdefault("SURYASETU_BUSINESS_DB", str(Path(tempfile.mkdtemp(prefix="ss_biz_")) / "business.db"))
LOGDIR = tempfile.mkdtemp(prefix="ss_cmdlog_")
os.environ["SURYASETU_COMMAND_LOG_DIR"] = LOGDIR

pytest.importorskip("pymodbus")
pytest.importorskip("ocpp")
pytest.importorskip("websockets")

from suryasetu.integrations import base as B  # noqa: E402
from suryasetu.integrations import bridge as BR  # noqa: E402
from suryasetu.integrations.modbus_bms import REG, ModbusBMSAdapter  # noqa: E402
from suryasetu.integrations.ocpp_cs import CentralSystem, OCPPChargerAdapter  # noqa: E402


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / "sim" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


bms_sim = _load("bms_sim")
ocpp_cp_sim = _load("ocpp_cp_sim")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait(pred, t=6.0, step=0.05):
    t0 = time.monotonic()
    while time.monotonic() - t0 < t:
        if pred():
            return True
        time.sleep(step)
    return False


BASE = {"chiller": [300] * 40 + [800] * 56, "ahu": [50] * 96, "lighting_nonessential": [30] * 96}
EV_BASE = [0.0] * 40 + [60.0] * 40 + [20.0] * 16


def chiller_plan():
    p = list(BASE["chiller"])
    p[36:44] = [900] * 8                     # pre-cool 09:00-11:00
    p[72:80] = [600] * 8                     # lighter 18:00-20:00
    return p


def ev_plan():
    p = list(EV_BASE)
    p[40:48] = [120.0] * 8
    p[68:76] = [0.0] * 8
    return p


def rec(asset_id, kind, plan, usual, window, site="SITE-281", date="2026-03-20"):
    return dict(id=f"rec-{asset_id}", asset_id=asset_id, site_id=site, target_date=date,
                json=dict(asset_type=kind, date=date, plan_kw=plan, usual_kw=usual, start_block=window[0], end_block=window[1]))


@pytest.fixture
def bms():
    port = free_port()
    sim = bms_sim.BMSSimulator(port=port, slot_seconds=0.5, watchdog_s=2, baseline=BASE, delay_s=2.0, drop_s=30).start()
    yield sim, port
    sim.stop()


@pytest.fixture
def ocpp():
    port = free_port()
    log = B.CommandLog(B.new_run_id("t"))
    cs = CentralSystem("127.0.0.1", port, log, hb_interval=1, timeout_s=1.0).start()
    cp = ocpp_cp_sim.ChargePointSim(f"ws://127.0.0.1:{port}", "SITE-281-EV", EV_BASE, max_kw=150, failsafe_s=2.5,
                                    delay_s=3.0, drop_s=30).start()
    assert wait(lambda: cs.connected("SITE-281-EV"))
    yield cs, cp, log
    cp.stop()
    cs.stop()


def _lines(path):
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines()]


# ------------------------------------------------------------------------------------------------ contract
def test_adapter_contract_modes_and_localhost():
    log = B.CommandLog("DEV-T-CONTRACT")
    with pytest.raises(ValueError):
        ModbusBMSAdapter("127.0.0.1", 1, "LIVE", log)
    with pytest.raises(ValueError):
        ModbusBMSAdapter("10.0.0.5", 502, B.CONTROLLED, log)                 # local simulators only
    ro = ModbusBMSAdapter("127.0.0.1", 1, B.READ_ONLY, log)
    with pytest.raises(B.Refused):
        ro.send_schedule("chiller", chiller_plan(), BASE["chiller"], (36, 44), "2026-03-20")
    assert log.tail(1)[0]["direction"] == "refused" and "READ_ONLY" in log.tail(1)[0]["result"]
    for cls in (ModbusBMSAdapter, OCPPChargerAdapter):
        for m in ("read", "write", "health"):
            assert callable(getattr(cls, m))
    assert str(B.log_dir()) == LOGDIR
    os.environ.pop("SURYASETU_COMMAND_LOG_DIR")
    try:
        assert B.log_dir() == ROOT / "results" / "hackathon" / "commands"
    finally:
        os.environ["SURYASETU_COMMAND_LOG_DIR"] = LOGDIR


def test_simulated_bridge_needs_no_simulator():
    br = BR.Bridge(mode=B.SIMULATED)
    r = rec("SITE-281-EQ01", "chiller", chiller_plan(), BASE["chiller"], (36, 80))
    br.prepare(r)
    out = br.send("SITE-281-EQ01", {})
    assert out["ack"] and out["measured_change_kw"] == pytest.approx(600.0)
    assert br.release("SITE-281-EQ01")["released"]
    assert br.status()["mode"] == "SIMULATED" and br.log_tail(5)


# ------------------------------------------------------------------------------------------------ end to end
def test_modbus_bms_end_to_end(bms):
    sim, port = bms
    log = B.CommandLog(B.new_run_id("t"))
    ad = ModbusBMSAdapter("127.0.0.1", port, B.CONTROLLED, log, timeout_s=1.0)
    h = ad.health()
    assert h["ok"] and h["schedule_mask"] == 0
    assert ad.read("baseline:chiller")["value"] == BASE["chiller"]
    r = ad.send_schedule("chiller", chiller_plan(), BASE["chiller"], (36, 80), "2026-03-20")
    assert r["ack"] and r["measured_change_kw"] == pytest.approx(600.0)
    assert sim.mode & 1                                                    # the chiller runs SuryaSetu's schedule
    assert ad.read("schedule:chiller")["value"] == chiller_plan()
    chw = ad.read("schedule:chw")["value"]
    assert chw[36] == 60 and chw[0] == 70                                  # 6.0 degC while pre-cooling, 7.0 otherwise
    for _ in range(3):
        assert ad.heartbeat()
        time.sleep(0.5)
    tr = ad.trend()
    assert len(tr["chiller_kw"]) == 96 and tr["slot"] > 0
    assert ad.release("chiller")["released"] and sim.mode == 0
    ops = [e["op"] for e in _lines(log.path)]
    assert "write_schedule" in ops and "read_trend" in ops and "release" in ops


def test_ocpp_end_to_end(ocpp):
    cs, cp, log = ocpp
    ad = OCPPChargerAdapter(cs, "SITE-281-EV", B.CONTROLLED, log, timeout_s=1.0, heartbeat_timeout_s=3)
    assert ad.health()["ok"] and cs.boot["SITE-281-EV"]["model"] == "FleetCP-sim"
    r = ad.send_schedule("ev_fleet", ev_plan(), EV_BASE, (40, 76), "2026-03-20")
    assert r["ack"] and r["status"] == "Accepted" and r["measured_change_kw"] == pytest.approx(60.0)
    assert np.allclose(cp.composite_kw(), ev_plan())                       # read back with GetCompositeSchedule
    assert len(cp.profiles) == 1 and next(iter(cp.profiles.values()))["stackLevel"] == 1
    assert ad.release("ev_fleet")["released"] and not cp.profiles
    sent = [e for e in _lines(log.path) if e["op"] in ("SetChargingProfile", "GetCompositeSchedule", "BootNotification")]
    assert {e["op"] for e in sent} == {"SetChargingProfile", "GetCompositeSchedule", "BootNotification"}


# ------------------------------------------------------------------------------------------------ faults
def test_drop_connection_reverts_to_baseline_and_replans(bms):
    sim, port = bms
    lost = []
    br = BR.Bridge(mode=B.CONTROLLED, bms=("127.0.0.1", port), ocpp=("127.0.0.1", free_port()), timeout_s=0.5,
                   heartbeat_timeout_s=1.0, on_lost=lambda ev: lost.append(ev) or dict(run_id="PLAN-T", note="re-planned"),
                   bms_watchdog_s=2)
    try:
        br.watchdog.stop()
        br.prepare(rec("SITE-281-EQ01", "chiller", chiller_plan(), BASE["chiller"], (36, 80)))
        assert br.send("SITE-281-EQ01", {})["ack"] and sim.mode & 1
        br.watchdog.stop()                                                 # drive the watchdog by hand
        assert br.watchdog.tick() == [] and br.active
        sim.drop(30)
        assert wait(lambda: not br.bms.heartbeat(), 3)
        t0 = time.monotonic()
        br.watchdog.tick(t0)
        ev = br.watchdog.tick(t0 + 1.5)
        assert ev and ev[0]["assets"] == ["SITE-281-EQ01"] and "no heartbeat" in ev[0]["reason"]
        assert not br.active and wait(lambda: lost, 2)
        assert ev[0]["sites"] == ["SITE-281"] and ev[0]["dates"] == ["2026-03-20"]
        assert wait(lambda: sim.mode == 0, 4)                              # the BMS reverted on its own watchdog
        assert sim.hr[REG["FAILSAFE_N"]] >= 1
        again = br.send("SITE-281-EQ01", {})
        assert not again["ack"] and again["error"].startswith("timeout")
        fs = [e for e in _lines(br.log.path) if e["direction"] == "failsafe"]
        assert fs and "re-optimised" in fs[-1]["result"]
    finally:
        br.close()


def test_watchdog_and_status_share_the_link_without_hanging(bms):
    """Regression (WP10 demo): the watchdog thread and an API request used the one Modbus client at the same time
    during a drop and the request never returned. Every transaction now holds the adapter's lock."""
    import threading
    sim, port = bms
    lost = []
    br = BR.Bridge(mode=B.CONTROLLED, bms=("127.0.0.1", port), ocpp=("127.0.0.1", free_port()), timeout_s=0.5,
                   heartbeat_timeout_s=2.0, watchdog_interval_s=0.1, on_lost=lambda ev: lost.append(ev) or None,
                   bms_watchdog_s=2)
    try:
        br.prepare(rec("SITE-281-EQ01", "chiller", chiller_plan(), BASE["chiller"], (36, 80)))
        assert br.send("SITE-281-EQ01", {})["ack"]
        took, stop = [], threading.Event()

        def poll():
            while not stop.is_set():
                t0 = time.monotonic()
                br.status()
                took.append(time.monotonic() - t0)
        th = [threading.Thread(target=poll, daemon=True) for _ in range(3)]
        for x_ in th:
            x_.start()
        time.sleep(1.0)
        sim.drop(30)
        assert wait(lambda: lost, 20), "the watchdog never declared the device lost"
        stop.set()
        for x_ in th:
            x_.join(15)
        assert not any(x_.is_alive() for x_ in th), "a status call hung"
        assert took and max(took) < 12, max(took)
    finally:
        br.close()


def test_delayed_ack_is_a_timeout_and_nothing_switches(bms):
    sim, port = bms
    br = BR.Bridge(mode=B.CONTROLLED, bms=("127.0.0.1", port), ocpp=("127.0.0.1", free_port()), timeout_s=0.5)
    try:
        sim.fault = "delay"
        br.prepare(rec("SITE-281-EQ02", "ahu", [50] * 72 + [30] * 24, BASE["ahu"], (72, 96)))
        t0 = time.monotonic()
        r = br.send("SITE-281-EQ02", {})
        assert not r["ack"] and r["error"].startswith("timeout") and time.monotonic() - t0 < 3
        sim.fault = None
        time.sleep(2.2)
        assert sim.mode == 0 and "SITE-281-EQ02" not in br.active
        assert any(e["direction"] == "timeout" and "baseline" in e["result"] for e in br.log_tail(20))
    finally:
        br.close()


def test_malformed_replies_are_rejected(bms, ocpp):
    sim, port = bms
    cs, cp, log = ocpp
    ad = ModbusBMSAdapter("127.0.0.1", port, B.CONTROLLED, log, timeout_s=1.0)
    sim.fault = "malformed"
    t0 = time.monotonic()
    with pytest.raises(B.Malformed):
        ad.send_schedule("chiller", chiller_plan(), BASE["chiller"], (36, 80), "2026-03-20")
    assert time.monotonic() - t0 < 1.0                                     # detected on the frame, not by timeout
    sim.fault = None
    assert sim.mode == 0
    ev = OCPPChargerAdapter(cs, "SITE-281-EV", B.CONTROLLED, log, timeout_s=1.0, heartbeat_timeout_s=3)
    cp.fault = "malformed"
    with pytest.raises(B.Malformed):
        ev.send_schedule("ev_fleet", ev_plan(), EV_BASE, (40, 76), "2026-03-20")
    cp.fault = None
    assert all(p["stackLevel"] >= 1 for p in cp.profiles.values())
    ad.close()


def test_ocpp_heartbeat_loss_and_delay(ocpp):
    cs, cp, log = ocpp
    lost = []
    br = BR.Bridge(mode=B.SIMULATED, heartbeat_timeout_s=2.0, on_lost=lambda ev: lost.append(ev) or None)
    br.watchdog.stop()
    ad = OCPPChargerAdapter(cs, "SITE-281-EV", B.CONTROLLED, log, timeout_s=1.0, heartbeat_timeout_s=2.0, name="ocpp:SITE-281-EV")
    cp.fault = "delay"
    with pytest.raises(B.NoAck):
        ad.send_schedule("ev_fleet", ev_plan(), EV_BASE, (40, 76), "2026-03-20")
    cp.fault = None
    time.sleep(cp.delay_s + 0.3)                     # the charger answers late; SuryaSetu has already given up on it
    assert ad.release("ev_fleet")["released"]        # what the approval service does after a missing acknowledgement
    assert not cp.profiles
    assert wait(lambda: ad.health()["ok"], 6)
    assert ad.send_schedule("ev_fleet", ev_plan(), EV_BASE, (40, 76), "2026-03-20")["ack"]
    br.active["SITE-281-EQ04"] = (ad, "ev_fleet", dict(site_id="SITE-281", date="2026-03-20"))
    cp.fault = "silent"
    assert wait(lambda: not ad.health()["ok"], 5)
    t0 = time.monotonic()
    br.watchdog.tick(t0)
    ev = br.watchdog.tick(t0 + 2.5)
    assert ev and ev[0]["assets"] == ["SITE-281-EQ04"]
    assert wait(lambda: not cp.profiles, 5)                                # back on the charger's default profile
    assert cp.failsafe_reverts >= 1 or any("ClearChargingProfile" in m for _, m in cp.events)
    # connection drop: the charge point reverts on its own, with nobody to tell it
    cp.fault = None
    assert wait(lambda: ad.health()["ok"], 8)
    assert ad.send_schedule("ev_fleet", ev_plan(), EV_BASE, (40, 76), "2026-03-20")["ack"] and cp.profiles
    n = cp.failsafe_reverts
    cp.drop(1.0)
    assert wait(lambda: cp.failsafe_reverts > n and not cp.profiles, 5)


# ------------------------------------------------------------------------------------------------ through the approval service
try:
    from suryasetu.s300 import provider as PR
    PR.get()
    _PKG = None
except Exception as e:  # pragma: no cover
    _PKG = str(e)


@pytest.mark.skipif(_PKG is not None, reason=f"Surya300 package not available: {_PKG}")
def test_business_dispatch_over_protocols_with_failsafe_replan():
    from fastapi.testclient import TestClient
    from suryasetu.s300 import business_plan as BP
    from suryasetu.v3.server import app
    sid, date = "SITE-281", "2026-03-24"                                   # a day no other test decides on
    plan = BP.plan_day(sid, date)
    usual = {a["type"]: a["usual_kw"] for a in plan["assets"]}
    bport, oport = free_port(), free_port()
    sim = bms_sim.BMSSimulator(port=bport, slot_seconds=1.0, watchdog_s=5, baseline=usual, delay_s=2.0).start()
    br = BR.Bridge(mode=B.CONTROLLED, bms=("127.0.0.1", bport), ocpp=("127.0.0.1", oport), timeout_s=0.5,
                   heartbeat_timeout_s=5.0)
    ev_a = next(a for a in plan["assets"] if a["type"] == "ev_fleet")
    cp = ocpp_cp_sim.ChargePointSim(f"ws://127.0.0.1:{oport}", f"{sid}-EV", ev_a["usual_kw"],
                                    max_kw=max(max(ev_a["plan_kw"]), max(ev_a["usual_kw"])) + 1).start()
    old = BR._DEFAULT
    BR._DEFAULT = br
    try:
        assert wait(lambda: br.cs.connected(f"{sid}-EV"))
        C = TestClient(app)
        tok = C.post("/api/product/business/login", json={"username": "mall281"}).json()["token"]
        h = {"Authorization": f"Bearer {tok}"}
        p = dict(site_id=sid, date=date)
        recs = C.get("/api/product/business/approvals", params=p, headers=h).json()["recommendations"]
        by = {r["asset_type"]: r for r in recs if r["status"] == "proposed"}
        for k in ("chiller", "ev_fleet"):
            assert C.post(f"/api/product/business/approvals/{by[k]['id']}/decision", params=p, headers=h,
                          json={"decision": "approve"}).status_code == 200
        d = C.post("/api/product/business/dispatch", params=p, headers=h).json()
        st = {c["asset_id"]: c for c in d["commands"]}
        assert {c["status"] for c in st.values()} == {"executed"}, st
        assert "Modbus TCP" in d["provenance"]["execution"] and d["run_id"] == br.run_id
        assert sim.mode & 1 and cp.profiles
        # delayed acknowledgement on the next command: retried, released, re-planned without it
        sim.fault = "delay"
        k = "ahu" if "ahu" in by else "lighting_nonessential"
        assert C.post(f"/api/product/business/approvals/{by[k]['id']}/decision", params=p, headers=h,
                      json={"decision": "approve"}).status_code == 200
        d2 = C.post("/api/product/business/dispatch", params=p, headers=h).json()
        sim.fault = None
        bad = [c for c in d2["commands"] if c["asset_id"] == by[k]["asset_id"]][0]
        assert bad["status"] == "blocked_execute" and "no acknowledgement" in str(bad["steps"])
        assert d2["replan"] and by[k]["asset_id"] in d2["replan"]["held_on_usual"]
        dev = C.get("/api/product/business/devices", params=p, headers=h).json()
        assert dev["devices"]["mode"] == "CONTROLLED" and dev["log"]
        assert {a["protocol"] for a in dev["devices"]["adapters"]} == {"Modbus TCP", "OCPP 1.6J"}
        log = _lines(br.log.path)
        assert {e["protocol"] for e in log} >= {"Modbus TCP", "OCPP 1.6J"}
        assert Path(br.log.path).parent == Path(LOGDIR) and br.log.path.name == f"{br.run_id}.jsonl"
    finally:
        BR._DEFAULT = old
        cp.stop()
        br.close()
        sim.stop()
