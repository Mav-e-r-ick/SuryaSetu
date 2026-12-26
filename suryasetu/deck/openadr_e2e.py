"""C2 · OpenADR 2.0b end to end, local only: VTN -> events -> VENs -> site and charger responses -> telemetry -> M&V.

    py -3 -m suryasetu.deck.openadr_e2e            # ~45 s; needs the A1, A2 and A3 runs

The DISCOM's VTN and three SuryaSetu VENs run in one process on 127.0.0.1 (open-source `openleadr`, Apache-2.0),
signatures off for the local run. Each VEN answers for one resource and replays that resource's own result file:

  VEN-DT4417-HOMES  DT #4417's homes on an A1 event day: delivered = usual minus managed transformer kW, 18:00-24:00
  VEN-DT4417-EV     the transformer's EVs at 15 % share on the A3 peak day: uncoordinated minus OCPP read-back kW
  VEN-SITE-281      the mall SITE-281 on an A2 package day: usual minus its own plan kW, 18:00-22:00

Flow: the VTN queues one LOAD_DISPATCH event per VEN (15-min intervals, the planned reduction); the VEN registers,
offers a TELEMETRY_USAGE report, receives the event, opts in (or out when its plan has nothing to give), and streams
one delivered value per interval. The VTN then attaches the M&V result to each event:
  * homes: the WP5 regression baseline of `transformer_backtest` for that day (fitted on non-event days) minus the
    meter, with the placebo P10-P90 of the same month's non-event days (`backtest/mv.py` pieces, imported);
  * EV and mall: the counterfactual is known in simulation only (label SIMULATED_EXECUTION, not verified).
The XML of each event and report is also written with the existing `openadr.distribute_event` / `update_report`.
"""
from __future__ import annotations

import asyncio
import datetime as dtm
import logging
import socket
import time

import numpy as np
import pandas as pd

from . import common as C

VERSION = "deck-openadr-e2e/1"
IST = dtm.timezone(dtm.timedelta(hours=5, minutes=30))
SAMPLE_S = 1


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def resources() -> list[dict]:
    """The three responses, read from the A1 / A2 / A3 result files."""
    a1, a2, a3 = C.latest("BT-DT4417"), C.latest("NB"), C.latest("EV-DT4417")
    if not (a1 and a2 and a3):
        raise FileNotFoundError("needs the A1, A2 and A3 runs (transformer_backtest, coordinator, ev_coordinator)")
    out = []
    # homes: the event day with the largest usual evening peak
    daily = pd.read_csv(a1 / "daily.csv")
    se = np.load(a1 / "series.npz")
    ev = daily[daily.event]
    i = int(ev.evening_peak_usual_kw.idxmax())
    w = slice(72, 96)
    out.append(dict(ven="VEN-DT4417-HOMES", resource="DT4417", date=str(daily.date[i]), window="18:00-24:00", blocks=(72, 96),
                    planned=np.clip(se["usual"][i][w] - se["metered"][i][w], 0, None), delivered=se["usual"][i][w] - se["metered"][i][w],
                    run_id=a1.name, day_index=i, label="SIMULATED_EXECUTION · REAL meters"))
    # EVs: the A3 OCPP read-back at 15 %
    st3 = C.jload(a3 / "statement.json")
    oc = next(o for o in st3["ocpp"] if o["share_pct"] == 15)
    unc, rb = np.asarray(oc["series"]["unc"]), np.asarray(oc["series"]["readback"])
    out.append(dict(ven="VEN-DT4417-EV", resource="DT4417-EV", date=oc["date"], window="18:00-24:00", blocks=(72, 96),
                    planned=np.clip(unc[w] - rb[w], 0, None), delivered=unc[w] - rb[w], run_id=a3.name,
                    label="SIMULATED_EXECUTION · SYNTHETIC EVs · OCPP read-back"))
    # mall
    days = C.jload(a2 / "days.json")
    d = max(days, key=lambda x: next(s["alone_saving_inr"] for s in x["sites"] if s["site_id"] == "SITE-281"))
    u, p = np.asarray(d["series"]["usual"]["SITE-281"]), np.asarray(d["series"]["alone"]["SITE-281"])
    w2 = slice(72, 88)
    out.append(dict(ven="VEN-SITE-281", resource="SITE-281", date=d["date"], window="18:00-22:00", blocks=(72, 88),
                    planned=np.clip(u[w2] - p[w2], 0, None), delivered=u[w2] - p[w2], run_id=a2.name,
                    label="SIMULATED_EXECUTION · SYNTHETIC site"))
    return out


def mv_homes(a1_folder, i: int) -> dict:
    """Day-level M&V for the homes event: regression baseline minus the meter over 18:00-24:00, placebo band."""
    from .. import mv_design as MD
    from ..backtest import mv as BMV
    daily = pd.read_csv(a1_folder / "daily.csv")
    se = np.load(a1_folder / "series.npz")
    Y = se["metered"]
    st = C.jload(a1_folder / "statement.json")
    dates = pd.to_datetime(daily.date)
    from . import transformer_backtest as TB
    g = TB._setup()
    temp = np.array([g["dt"].day(pd.Timestamp(d))[1].temp for d in daily.date])      # the replay's real weather
    X = MD.day_features(temp.max(axis=1), temp.min(axis=1), (dates.dt.weekday >= 5).to_numpy())
    ev = daily.event.to_numpy(bool)
    train = np.where(~ev)[0]
    beta = BMV._beta(Y, X, train)
    w = slice(72, 96)
    est = float(((X[i] @ beta)[w] - Y[i][w]).sum() * 0.25)
    mo = dates.dt.month.to_numpy()
    same = train[mo[train] == mo[i]]
    if len(same) < 5:
        same = train[np.argsort(np.minimum(np.abs(mo[train] - mo[i]), 12 - np.abs(mo[train] - mo[i])))[:20]]
    err = np.array([float(((X[j] @ BMV._beta(Y, X, train[train != j]))[w] - Y[j][w]).sum() * 0.25) for j in same])
    lo, mid, hi = np.quantile(err, [0.1, 0.5, 0.9])
    true = float((se["usual"][i][w] - Y[i][w]).sum() * 0.25)
    return dict(method="regression baseline (WP5 features) minus meter, 18:00-24:00; placebo-calibrated with the same month's non-event days",
                p10_kwh=est - hi, p50_kwh=est - mid, p90_kwh=est - lo, placebo_days=int(len(same)),
                verified=bool(est - hi > 0), simulated_true_kwh=true, run_id=st["run_id"],
                label="SIMULATED_EXECUTION; M&V method ASSUMED (A-DK-BT-04)")


def _py314_partial_fix() -> None:
    """openleadr 0.5.36 keeps its message factory as a functools.partial class attribute; from Python 3.14 a partial
    binds like a method there, so every VTN reply fails ('multiple values for argument cert'). Wrapping it as a
    staticmethod restores the old behaviour, for this process only. Nothing installed is changed."""
    import functools
    import sys
    from openleadr.service.vtn_service import VTNService
    f = VTNService.__dict__.get("_create_message")
    if sys.version_info >= (3, 14) and isinstance(f, functools.partial):
        VTNService._create_message = staticmethod(f)


async def _exchange(res: list, port: int, log: list) -> dict:
    from openleadr import OpenADRClient, OpenADRServer
    t0 = time.monotonic()

    def note(side, what, **kw):
        log.append(dict(t=round(time.monotonic() - t0, 2), side=side, what=what, **kw))

    received = {r["ven"]: [] for r in res}
    opts = {}
    vtn = OpenADRServer(vtn_id="DISCOM-VTN", http_host="127.0.0.1", http_port=port, verify_message_signatures=False,
                        requested_poll_freq=dtm.timedelta(seconds=1))
    _py314_partial_fix()
    ven_ids = {r["ven"]: f"id-{r['ven'].lower()}" for r in res}

    async def on_reg(info):
        name = info.get("ven_name")
        note("VTN", "registration", ven=name)
        return ven_ids.get(name, "unknown"), f"reg-{name}"

    async def on_register_report(ven_id, resource_id, measurement, unit, scale, min_sampling_interval, max_sampling_interval):
        name = next(k for k, v in ven_ids.items() if v == ven_id)
        note("VTN", "report offered", ven=name, resource=resource_id, measurement=measurement)

        async def on_update(values):
            for _, v in values:
                received[name].append(float(v))
            note("VTN", "telemetry", ven=name, n=len(values))
        return on_update, dtm.timedelta(seconds=SAMPLE_S)

    vtn.add_handler("on_create_party_registration", on_reg)
    vtn.add_handler("on_register_report", on_register_report)
    start = dtm.datetime.now(dtm.timezone.utc) + dtm.timedelta(seconds=3)
    for r in res:
        async def cb(ven_id, event_id, opt_type, _r=r):
            opts[_r["ven"]] = opt_type
            note("VTN", "event response", ven=_r["ven"], event=event_id, opt=opt_type)
        vtn.add_event(ven_id=ven_ids[r["ven"]], signal_name="LOAD_DISPATCH", signal_type="delta",
                      intervals=[dict(dtstart=start + dtm.timedelta(minutes=15 * k), duration=dtm.timedelta(minutes=15),
                                      signal_payload=-round(float(kw), 2)) for k, kw in enumerate(r["planned"])],
                      callback=cb, market_context="http://discom.example/dt-peak-relief", targets=[{"resource_id": r["resource"]}])
        note("VTN", "event queued", ven=r["ven"], resource=r["resource"], window=r["window"], day=r["date"],
             planned_kwh=round(float(r["planned"].sum() * 0.25), 2))
    await vtn.run()
    vens = []
    for r in res:
        ven = OpenADRClient(ven_name=r["ven"], vtn_url=f"http://127.0.0.1:{port}/OpenADR2/Simple/2.0b", disable_signature=True)
        k = {"i": 0}

        async def on_event(event, _r=r):
            sig = event["event_signals"][0]
            give = float(_r["planned"].sum()) > 0.01
            note(_r["ven"], "event received", intervals=len(sig["intervals"]), first_kw=sig["intervals"][0]["signal_payload"],
                 decision="optIn" if give else "optOut")
            return "optIn" if give else "optOut"

        async def collect(_r=r, _k=k):
            v = float(_r["delivered"][min(_k["i"], len(_r["delivered"]) - 1)])
            _k["i"] += 1
            return v

        ven.add_handler("on_event", on_event)
        ven.add_report(callback=collect, resource_id=r["resource"], measurement="power_real",
                       sampling_rate=dtm.timedelta(seconds=SAMPLE_S), unit="W", scale="k")
        await ven.run()
        vens.append(ven)
    n = max(len(r["delivered"]) for r in res)
    t_end = time.monotonic() + n * SAMPLE_S + 25
    while time.monotonic() < t_end and not all(len(received[r["ven"]]) >= len(r["delivered"]) and r["ven"] in opts for r in res):
        await asyncio.sleep(0.5)
    for v in vens:
        await v.stop()
    await vtn.stop()
    return dict(received=received, opts=opts)


def run(progress=print) -> dict:
    from .. import openadr as OA
    logging.getLogger("openleadr").setLevel(logging.CRITICAL)
    res = resources()
    inputs = dict(version=VERSION, resources=[(r["ven"], r["run_id"], r["date"]) for r in res])
    rid = C.run_id("OADR", inputs)
    folder = C.RESULTS / rid
    log = []
    port = _free_port()
    t = time.time()
    out = asyncio.run(_exchange(res, port, log))
    a1 = C.latest("BT-DT4417")
    events = []
    for r in res:
        got = np.asarray(out["received"][r["ven"]][: len(r["delivered"])], float)
        if r["ven"] == "VEN-DT4417-HOMES":
            mv = mv_homes(a1, r["day_index"])
        else:
            mv = dict(method="counterfactual known in simulation (usual / uncoordinated schedule)", label="SIMULATED_EXECUTION, not verified",
                      simulated_true_kwh=float(r["delivered"].sum() * 0.25), verified=False)
        start = dtm.datetime.fromisoformat(r["date"]).replace(tzinfo=IST) + dtm.timedelta(minutes=15 * r["blocks"][0])
        xml_e = OA.distribute_event(r["ven"], r["resource"], start, [round(float(x), 2) for x in r["planned"]])
        xml_r = OA.update_report(r["ven"], r["resource"], start, [round(float(x), 2) for x in got])
        (folder / "xml").mkdir(parents=True, exist_ok=True)
        (folder / "xml" / f"{r['ven']}_event.xml").write_text(xml_e, encoding="utf-8")
        (folder / "xml" / f"{r['ven']}_report.xml").write_text(xml_r, encoding="utf-8")
        events.append(dict(ven=r["ven"], resource=r["resource"], day=r["date"], window=r["window"], source_run=r["run_id"], label=r["label"],
                           opt=out["opts"].get(r["ven"]), intervals=len(r["planned"]), telemetry_received=int(len(got)),
                           planned_kwh=float(r["planned"].sum() * 0.25), reported_kwh=float(got.sum() * 0.25),
                           reported_min_kw=float(got.min()) if len(got) else None, mv=mv))
    st = dict(run_id=rid, version=VERSION, generated=time.strftime("%Y-%m-%d %H:%M"), inputs=inputs,
              banner="OpenADR 2.0b · local VTN and VENs (openleadr) · SIMULATED_EXECUTION",
              vtn=f"http://127.0.0.1:{port}/OpenADR2/Simple/2.0b", signatures="off (local run); a deployment uses TLS client certificates",
              events=events, messages=len(log), log=log, seconds=round(time.time() - t, 1), command="py -3 -m suryasetu.deck.openadr_e2e")
    C.jdump(folder / "statement.json", st)
    progress(f"[deck C2] {rid}: {len(log)} messages, " + ", ".join(f"{e['ven']} {e['opt']} {e['telemetry_received']}/{e['intervals']}" for e in events))
    return st


if __name__ == "__main__":
    run()
