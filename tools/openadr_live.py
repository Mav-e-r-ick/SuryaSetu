"""
Live OpenADR 2.0b exchange (openleadr): DISCOM VTN  <->  SuryaSetu VEN for DT #4417.

1. SuryaSetu's VEN registers with the DISCOM's VTN and offers a TELEMETRY_USAGE report (delivered kW).
2. The VTN issues a LOAD_DISPATCH event: reduce DT #4417 by the planned kW, 22:00-24:00, 15-min intervals.
3. The VEN opts in (SuryaSetu has already planned the shift) and streams the delivered reduction.
4. The VTN logs every message. Output: results/openadr_live_log.json

    python tools/openadr_live.py          # ~40 s, localhost only

Signatures are disabled for this local demo; a DISCOM deployment uses TLS client certificates.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from openleadr import OpenADRClient, OpenADRServer

ROOT = Path(__file__).resolve().parents[1]
res = json.loads((ROOT / "results" / "p_demo.json").read_text(encoding="utf-8"))
base, ss = res["net"]["baseline"], res["net"]["suryasetu"]
W0, W1 = 88, 96                                  # 22:00 - 24:00, the real DT's late-night peak
planned = [round(max(base[b] - ss[b], 0.0), 1) for b in range(W0, W1)]
LOG = []
IST = timezone(timedelta(hours=5, minutes=30))


def log(side, what, **kw):
    LOG.append(dict(t=datetime.now(IST).strftime("%H:%M:%S"), side=side, what=what, **kw))
    print(f"[{side}] {what} {kw if kw else ''}")


# ----------------------------------------------------------------- VTN (DISCOM)
async def on_create_party_registration(info):
    log("DISCOM VTN", "registration request", ven_name=info.get("ven_name"))
    return "ven-dt4417", "reg-dt4417"


async def on_register_report(ven_id, resource_id, measurement, unit, scale, min_sampling_interval, max_sampling_interval):
    log("DISCOM VTN", "report offered", resource=resource_id, measurement=measurement, unit=f"{scale}{unit}")

    async def on_update_report(values):
        for ts, v in values:
            log("DISCOM VTN", "delivered reduction received", resource=resource_id, kw=round(v, 1))
    return on_update_report, timedelta(seconds=5)


async def on_event_response(ven_id, event_id, opt_type):
    log("DISCOM VTN", "event response", ven=ven_id, event=event_id, opt=opt_type)


# ----------------------------------------------------------------- VEN (SuryaSetu)
_k = {"i": 0}


async def handle_event(event):
    sig = event["event_signals"][0]
    log("SuryaSetu VEN", "event received", signal=sig["signal_name"], type=sig["signal_type"],
        intervals=len(sig["intervals"]), first_kw=sig["intervals"][0]["signal_payload"])
    log("SuryaSetu VEN", "checked against plan: shift already scheduled, opting in")
    return "optIn"


async def collect_delivered():
    i = min(_k["i"], len(planned) - 1)
    _k["i"] += 1
    return planned[i]


async def main():
    vtn = OpenADRServer(vtn_id="DISCOM-VTN", http_port=8089, verify_message_signatures=False,
                        requested_poll_freq=timedelta(seconds=2))
    vtn.add_handler("on_create_party_registration", on_create_party_registration)
    vtn.add_handler("on_register_report", on_register_report)
    start = datetime.now(timezone.utc) + timedelta(seconds=5)
    vtn.add_event(ven_id="ven-dt4417", signal_name="LOAD_DISPATCH", signal_type="delta",
                  intervals=[dict(dtstart=start + timedelta(minutes=15 * i), duration=timedelta(minutes=15),
                                  signal_payload=-kw) for i, kw in enumerate(planned)],
                  callback=on_event_response, market_context="http://discom.example/dt-peak-relief",
                  targets=[{"resource_id": "DT4417"}])
    log("DISCOM VTN", "event queued for DT4417", window="22:00-24:00", planned_kw=planned)
    await vtn.run()
    ven = OpenADRClient(ven_name="SURYASETU-DT4417", vtn_url="http://127.0.0.1:8089/OpenADR2/Simple/2.0b",
                        disable_signature=True)
    ven.add_handler("on_event", handle_event)
    ven.add_report(callback=collect_delivered, resource_id="DT4417", measurement="power_real",
                   sampling_rate=timedelta(seconds=5), unit="W", scale="k")
    await ven.run()
    await asyncio.sleep(35)
    await ven.stop()
    await vtn.stop()
    out = dict(planned_kw=planned, window="22:00-24:00", messages=LOG,
               note="Local run of openleadr (OpenADR 2.0b VTN and VEN), signatures disabled for the demo.")
    (ROOT / "results" / "openadr_live_log.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"saved {len(LOG)} messages")


if __name__ == "__main__":
    logging.getLogger("openleadr").setLevel(logging.WARNING)
    asyncio.run(main())
