"""
OCPP 1.6J charge-point simulator for the WP7 demo and tests (open-source `ocpp` package, MIT).

One charge point standing for a mall's EV-charging fleet. It connects to the SuryaSetu central system on 127.0.0.1,
sends BootNotification, StatusNotification and a Heartbeat every interval, and accepts SetChargingProfile,
GetCompositeSchedule and ClearChargingProfile. Its own default schedule (the fleet's usual charging) is a local
TxDefaultProfile at stack level 0; SuryaSetu's profile sits at stack level 1.

Device-side fail-safe: when the connection drops, or a Heartbeat gets no answer for --failsafe-seconds, the charge
point clears SuryaSetu's profile and goes back to its default schedule.

Fault injection (--fault, or .fault at run time):
    drop       close the websocket and stay away --drop-seconds
    delay      answer SetChargingProfile after --delay-seconds (longer than the central system waits)
    malformed  answer every call with a payload that breaks the OCPP 1.6 schema
    silent     stop sending heartbeats (the central system's watchdog notices)

    python tools/sim/ocpp_cp_sim.py --url ws://127.0.0.1:9000 --id SITE-281-EV --site SITE-281 --date 2026-03-20
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from suryasetu import ocpp as OC  # noqa: E402

logging.getLogger("ocpp").setLevel(logging.CRITICAL)
logging.getLogger("websockets").setLevel(logging.CRITICAL)
N = OC.BLOCKS


class ChargePointSim:
    def __init__(self, url: str = "ws://127.0.0.1:9000", cp_id: str = "SITE-281-EV", baseline_kw=None,
                 max_kw: float | None = None, failsafe_s: float = 15.0, delay_s: float = 8.0, drop_s: float = 8.0,
                 fault: str | None = None, verbose: bool = False):
        host = url.split("//", 1)[-1].split(":", 1)[0].split("/", 1)[0]
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError(f"{host}: the simulator only connects to a local central system")
        self.url, self.cp_id = url.rstrip("/"), cp_id
        self.baseline = np.clip(np.asarray(baseline_kw if baseline_kw is not None else [0] * 40 + [60] * 40 + [20] * 16, float), 0, None)
        self.max_kw = float(max_kw or max(float(self.baseline.max()) * 2.0, 50.0))
        self.failsafe_s, self.delay_s, self.drop_s, self.verbose = float(failsafe_s), float(delay_s), float(drop_s), verbose
        self.fault = fault
        self.profiles: dict = {}                      # id -> csChargingProfiles (SuryaSetu's, stack level >= 1)
        self.events: list = []
        self.connected = False
        self.failsafe_reverts = 0
        self._stop = threading.Event()
        self._thread = None
        self._loop = None
        self._cp = None
        self.hb_interval = 5

    # ------------------------------------------------------------------ schedule
    def composite_kw(self) -> np.ndarray:
        if self.profiles:
            top = max(self.profiles.values(), key=lambda p: p["stackLevel"])
            per = [dict(startPeriod=p.get("startPeriod", p.get("start_period")), limit=p["limit"])
                   for p in top["chargingSchedule"]["chargingSchedulePeriod"]]
            return np.minimum(OC.limits_kw(per), self.max_kw)
        return np.minimum(self.baseline, self.max_kw)

    def _revert(self, why: str):
        if self.profiles:
            self.profiles.clear()
            self.failsafe_reverts += 1
            self._note(f"FAILSAFE: {why} -> SuryaSetu profile cleared, back on the default schedule")

    def _note(self, msg: str):
        self.events.append((time.time(), msg))
        if self.verbose:
            print(f"[ocpp_cp_sim {time.strftime('%H:%M:%S')}] {msg}", flush=True)

    # ------------------------------------------------------------------ protocol
    def _cp_class(self):
        from ocpp.routing import on
        from ocpp.v16 import ChargePoint, call_result
        from ocpp.v16.enums import Action, ChargingProfileStatus, ClearChargingProfileStatus, GetCompositeScheduleStatus
        sim = self

        class CP(ChargePoint):
            @on(Action.set_charging_profile)
            async def on_set(self, connector_id, cs_charging_profiles, **kw):
                if sim.fault == "delay":
                    await asyncio.sleep(sim.delay_s)
                p = cs_charging_profiles
                prof = dict(chargingProfileId=p["charging_profile_id"], stackLevel=p["stack_level"],
                            chargingProfilePurpose=p["charging_profile_purpose"],
                            chargingSchedule=dict(chargingSchedulePeriod=[dict(startPeriod=x["start_period"], limit=x["limit"])
                                                                          for x in p["charging_schedule"]["charging_schedule_period"]]))
                if prof["stackLevel"] < 1 or p["charging_schedule"]["charging_rate_unit"] != "W":
                    return call_result.SetChargingProfile(status=ChargingProfileStatus.rejected)
                sim.profiles[prof["chargingProfileId"]] = prof
                sim._note(f"SetChargingProfile {prof['chargingProfileId']} accepted ({len(prof['chargingSchedule']['chargingSchedulePeriod'])} periods)")
                return call_result.SetChargingProfile(status=ChargingProfileStatus.accepted)

            @on(Action.get_composite_schedule)
            def on_composite(self, connector_id, duration, charging_rate_unit=None, **kw):
                per = OC.periods(sim.composite_kw())
                return call_result.GetCompositeSchedule(
                    status=GetCompositeScheduleStatus.accepted, connector_id=connector_id, schedule_start=OC_day_start(),
                    charging_schedule=dict(duration=int(duration), charging_rate_unit="W",
                                           charging_schedule_period=[dict(start_period=x["startPeriod"], limit=float(x["limit"])) for x in per]))

            @on(Action.clear_charging_profile)
            def on_clear(self, id=None, **kw):
                st = ClearChargingProfileStatus.accepted if sim.profiles.pop(id, None) is not None else ClearChargingProfileStatus.unknown
                sim._note(f"ClearChargingProfile {id}: {st.value}")
                return call_result.ClearChargingProfile(status=st)

            async def _send(self, message):
                if sim.fault == "malformed" and message.startswith("[3,"):
                    m = json.loads(message)
                    m[2] = {"status": 7}
                    message = json.dumps(m)
                await super()._send(message)

        return CP

    async def _session(self):
        from websockets.asyncio.client import connect
        from ocpp.v16 import call
        CP = self._cp_class()
        async with connect(f"{self.url}/{self.cp_id}", subprotocols=["ocpp1.6"], open_timeout=3) as ws:
            cp = self._cp = CP(self.cp_id, ws, response_timeout=self.failsafe_s)
            self.connected = True
            self._note(f"connected to {self.url}/{self.cp_id}")
            runner = asyncio.create_task(cp.start())
            try:
                r = await cp.call(call.BootNotification(charge_point_vendor="SuryaSetu-sim", charge_point_model="FleetCP-sim"))
                self.hb_interval = max(1, int(getattr(r, "interval", 5) or 5))
                await cp.call(call.StatusNotification(connector_id=1, error_code="NoError", status="Available"))
                last_ok = time.monotonic()
                while not self._stop.is_set():
                    if self.fault == "drop":
                        self._note(f"dropping the connection for {self.drop_s:.0f} s")
                        await ws.close()
                        break
                    if self.fault != "silent":
                        try:
                            await asyncio.wait_for(cp.call(call.Heartbeat()), timeout=self.hb_interval + 1)
                            last_ok = time.monotonic()
                        except Exception:
                            pass
                    if self.profiles and time.monotonic() - last_ok > self.failsafe_s:
                        self._revert(f"no heartbeat answer for {self.failsafe_s:.0f} s")
                    for _ in range(int(self.hb_interval * 10)):
                        if self._stop.is_set() or self.fault == "drop" or runner.done():
                            break
                        await asyncio.sleep(0.1)
                    if runner.done():
                        break
            finally:
                runner.cancel()
                self.connected = False

    async def _main(self):
        while not self._stop.is_set():
            try:
                await self._session()
            except Exception as e:
                if self.verbose:
                    self._note(f"connection: {type(e).__name__}")
            self.connected = False
            self._revert("connection to the central system lost")
            if self.fault == "drop":
                await asyncio.sleep(self.drop_s)
                self.fault = None
            else:
                await asyncio.sleep(1.0)

    def start(self, wait_s: float = 5.0) -> "ChargePointSim":
        def run():
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
            self._loop.run_until_complete(self._main())
        self._thread = threading.Thread(target=run, daemon=True, name=f"ocpp_cp_sim:{self.cp_id}")
        self._thread.start()
        t0 = time.monotonic()
        while not self.connected and time.monotonic() - t0 < wait_s:
            time.sleep(0.05)
        return self

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=8)

    def drop(self, seconds: float | None = None):
        if seconds is not None:
            self.drop_s = float(seconds)
        self.fault = "drop"


def OC_day_start() -> str:
    return time.strftime("%Y-%m-%dT00:00:00+05:30")


def baseline_for(site: str, date: str):
    from suryasetu.s300 import business_plan as BP
    plan = BP.plan_day(site, date)
    for a in plan["assets"]:
        if a["type"] == "ev_fleet":
            return a["usual_kw"], float(max(a.get("max_kw") or 0, max(a["usual_kw"]), max(a["plan_kw"])))
    return None, None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="ws://127.0.0.1:9000")
    ap.add_argument("--id", default=None, help="charge point id (default <site>-EV)")
    ap.add_argument("--site", default=None)
    ap.add_argument("--date", default="2026-03-20")
    ap.add_argument("--failsafe-seconds", type=float, default=15.0)
    ap.add_argument("--fault", choices=["drop", "delay", "malformed", "silent"], default=None)
    ap.add_argument("--delay-seconds", type=float, default=8.0)
    ap.add_argument("--drop-seconds", type=float, default=8.0)
    a = ap.parse_args()
    base, mx = baseline_for(a.site, a.date) if a.site else (None, None)
    sim = ChargePointSim(a.url, a.id or f"{a.site or 'SITE-281'}-EV", base, mx, a.failsafe_seconds, a.delay_seconds,
                         a.drop_seconds, a.fault, verbose=True).start()
    print(f"OCPP 1.6J charge-point simulator {sim.cp_id} -> {a.url} (SIMULATED equipment) - Ctrl+C to stop", flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        sim.stop()


if __name__ == "__main__":
    main()
