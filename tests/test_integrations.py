"""DLMS/COSEM codec, consent-tagged lake, DER API and the national grid feed."""
import json

import numpy as np
import pandas as pd
import pytest

from suryasetu.dlms import MeterSim, decode_profile, quality, read_profile
from suryasetu.lake import Lake, pseudonym

DAY = pd.Timestamp("2020-06-19")


def test_dlms_profile_round_trip_and_gaps():
    kw = np.linspace(0.2, 2.0, 96)
    pdu = MeterSim("BR24", DAY, kw, drop_blocks=(10, 11)).read()
    assert pdu[:2] == bytes([0xC4, 0x01])                     # GET.response-normal
    df = read_profile(pdu, DAY)
    ok = df.kw.notna()
    assert np.allclose(df.kw[ok], np.round(kw[ok.to_numpy()] * 250) / 250)
    q = quality(df)
    assert q["missing"] == 2 and q["longest_gap_blocks"] == 2 and q["usable_for_mv"]


def test_dlms_pdu_decodes_in_gurux():
    gx = pytest.importorskip("gurux_dlms")
    pdu = MeterSim("BR24", DAY, np.ones(96)).read()
    xml = gx.GXDLMSTranslator().pduToXml(gx.GXByteBuffer(pdu))
    assert "<GetResponseNormal>" in xml and xml.count("<Structure") == 96


def test_lake_enforces_consent(tmp_path):
    lake = Lake(tmp_path)
    df = read_profile(MeterSim("M1", DAY, np.ones(96)).read(), DAY)
    lake.enrol("M1", ["grid_operations", "settlement", "research"])
    lake.enrol("M2", ["grid_operations", "settlement"])
    for m in ("M1", "M2"):
        lake.write("DT4417", "2020-06-19", m, df, quality(df))
    assert lake.query("grid_operations", "DT4417", "2020-06-19").household.nunique() == 2
    assert lake.query("research", "DT4417", "2020-06-19").household.nunique() == 1
    lake.withdraw("M1", "research")
    assert lake.query("research", "DT4417", "2020-06-19").empty
    assert all("M1" not in p.name for p in tmp_path.rglob("*.parquet"))       # stored only under pseudonyms
    assert pseudonym("M1", lake.secret).startswith("hh_")


def test_api_contract():
    from fastapi.testclient import TestClient

    from suryasetu.api import RES, app
    if not (RES / "p_demo.json").exists():
        pytest.skip("run run_prototype.py first")
    c = TestClient(app)
    assert c.get("/v1/der-groups").status_code == 200
    f = c.get("/v1/der-groups/DT4417/forecast").json()
    assert len(f["p50"]) == 96
    d = c.post("/v1/der-groups/DT4417/dispatch", json=dict(start="22:00", end="23:00", kw=5)).json()
    assert d["status"] in ("accepted", "partial") and len(d["offered_kw"]) == 5
    assert c.post("/v1/der-groups/DT4417/dispatch", json=dict(start="23:00", end="22:00", kw=5)).status_code == 422
    key = json.loads((RES / "p_demo.json").read_text(encoding="utf-8"))["lake"]["meena_key"]
    assert c.get(f"/v1/households/{key}/plan?purpose=settlement").status_code == 401           # no token
    assert c.get(f"/v1/households/{key}/plan?purpose=settlement", headers={"x-api-token": "demo-discom"}).status_code == 200
    assert c.get(f"/v1/households/{key}/plan?purpose=research", headers={"x-api-token": "demo-discom"}).status_code == 401
    assert c.get(f"/v1/households/{key}/plan?purpose=research", headers={"x-api-token": "demo-research"}).status_code == 403


def test_firm_offer_energy_limited():
    from suryasetu.ops import firm_offer
    flex = dict(total=[30.0] * 96, ev_kw=[2.0] * 96, store_kwh=dict(ac_comfort_kwh=4.0, pump_store_kwh=4.0))
    short = firm_offer(flex, 88, 88, 50)           # one block: 8 kWh store / 0.25 h = 32 kW, capped at 30
    long = firm_offer(flex, 72, 95, 50)            # 6 h: stores spread to 1.3 kW
    assert short["firm_kw"] == 30.0 and abs(long["firm_kw"] - (2 + 8 / 6)) < 1e-6 and long["status"] == "partial"


def test_economics_waterfall():
    from suryasetu.economics import dt_economics, kit_cost
    e = dt_economics(500_000, kit_cost(40, 30, 20), 120, 95, 40, tod_loss_rs_yr=50_000, credit_rs_yr=10_000)
    assert e["discom_net_rs_yr"] < e["discom_net_before_fee_rs_yr"]
    assert e["payback_months_after_fee"] >= e["payback_months_bottom_up"]


def test_ocpp_profile_shape():
    import numpy as np
    from types import SimpleNamespace
    from suryasetu.ocpp import charging_profiles
    devs = [SimpleNamespace(kind="ev", home=7), SimpleNamespace(kind="pump", home=7)]
    kw = np.zeros((2, 96)); kw[0, 40:52] = 3.3
    pr = charging_profiles(devs, SimpleNamespace(dev_kw=kw), "2020-06-10")
    assert len(pr) == 1
    per = pr[0]["csChargingProfiles"]["chargingSchedule"]["chargingSchedulePeriod"]
    assert per[0] == {"startPeriod": 0, "limit": 0} and per[1] == {"startPeriod": 40 * 900, "limit": 3300}


def test_grid_india_feed():
    from suryasetu import gridfeeds as GF
    if not GF.available():
        pytest.skip("grid data not fetched")
    ci = GF.intensity_for(6, 19)
    assert len(ci) == 96 and 0.3 < ci.min() < ci.max() < 1.0
    assert ci[76:92].mean() > ci[44:60].mean()                # evening dirtier than midday on the real mix
    sd = GF.stress_days()
    assert 0 < sd.event.sum() < len(sd)
