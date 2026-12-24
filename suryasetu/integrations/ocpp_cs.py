"""
OCPP 1.6J central system and EV-charger adapter (WP7), against tools/sim/ocpp_cp_sim.py.

SuryaSetu is the central system: charge points connect to ws://127.0.0.1:<port>/<charge point id> with the ocpp1.6
subprotocol, send BootNotification, Heartbeat and StatusNotification. A day plan for the EV fleet goes out as
SetChargingProfile.req with the TxDefaultProfile built by suryasetu/ocpp.py (stack level 1, absolute, watts) and is read
back with GetCompositeSchedule.req. Releasing a plan is ClearChargingProfile.req for that profile id, which leaves the
site's own default profile (stack level 0) in force: the charger's baseline schedule.

Uses the open-source `ocpp` package (MIT) and `websockets` (BSD); only 127.0.0.1 is served.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import threading
import time
from datetime import datetime, timezone

import numpy as np

from .. import ocpp as OC
from .base import CONTROLLED, READ_ONLY, SIMULATED, DeviceAdapter, Malformed, NoAck, Refused, local_only, window_change

logging.getLogger("ocpp").setLevel(logging.CRITICAL)
logging.getLogger("websockets").setLevel(logging.CRITICAL)
PROFILE_BASE = 2_800_000


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _ocpp_types():
    from ocpp.routing import on
    from ocpp.v16 import ChargePoint, call, call_result
    from ocpp.v16.enums import Action, RegistrationStatus
    return on, ChargePoint, call, call_result, Action, RegistrationStatus


class CentralSystem:
    """A websocket OCPP 1.6J server in its own thread and event loop; synchronous calls for the adapter."""

    def __init__(self, host: str, port: int, log, hb_interval: int = 5, timeout_s: float = 5.0):
        self.host, self.port, self.log = local_only(host), int(port), log
        self.hb_interval, self.timeout_s = int(hb_interval), float(timeout_s)
        self.cps: dict = {}
        self.last_seen: dict = {}
        self.status: dict = {}
        self.boot: dict = {}
        self._loop = None
        self._server = None
        self._ready = threading.Event()
        self._thread = None

    def _handler_class(self):
        on, ChargePoint, call, call_result, Action, RegistrationStatus = _ocpp_types()
        cs = self

        class Handler(ChargePoint):
            @on(Action.boot_notification)
            def on_boot(self, charge_point_vendor, charge_point_model, **kw):
                cs.boot[self.id] = dict(vendor=charge_point_vendor, model=charge_point_model, at=now_iso())
                cs._seen(self.id, "BootNotification", dict(vendor=charge_point_vendor, model=charge_point_model))
                return call_result.BootNotification(current_time=now_iso(), interval=cs.hb_interval,
                                                    status=RegistrationStatus.accepted)

            @on(Action.heartbeat)
            def on_heartbeat(self):
                cs._seen(self.id, "Heartbeat", {}, quiet=True)
                return call_result.Heartbeat(current_time=now_iso())

            @on(Action.status_notification)
            def on_status(self, connector_id, error_code, status, **kw):
                cs.status[self.id] = status
                cs._seen(self.id, "StatusNotification", dict(connector=connector_id, status=status, error=error_code))
                return call_result.StatusNotification()

            @on(Action.meter_values)
            def on_meter(self, connector_id, meter_value, **kw):
                cs._seen(self.id, "MeterValues", dict(connector=connector_id), quiet=True)
                return call_result.MeterValues()

        return Handler

    def _seen(self, cp_id: str, action: str, payload: dict, quiet: bool = False):
        self.last_seen[cp_id] = time.monotonic()
        if not quiet:
            self.log.write(adapter="ocpp", protocol="OCPP 1.6J", mode="-", direction="received", op=action,
                           message=dict(charge_point=cp_id, **payload), result="ok")

    async def _on_connect(self, conn):
        path = getattr(getattr(conn, "request", None), "path", None) or getattr(conn, "path", "/cp")
        cp_id = path.strip("/").split("/")[-1] or "cp"
        h = self._Handler(cp_id, conn, response_timeout=self.timeout_s)
        self.cps[cp_id] = h
        self.last_seen[cp_id] = time.monotonic()
        self.log.write(adapter="ocpp", protocol="OCPP 1.6J", mode="-", direction="event", op="connect",
                       message=dict(charge_point=cp_id), result="websocket open (ocpp1.6)")
        try:
            await h.start()
        except Exception:
            pass
        finally:
            if self.cps.get(cp_id) is h:
                del self.cps[cp_id]
            self.log.write(adapter="ocpp", protocol="OCPP 1.6J", mode="-", direction="event", op="disconnect",
                           message=dict(charge_point=cp_id), result="websocket closed")

    def start(self, wait_s: float = 5.0) -> "CentralSystem":
        if self._thread is not None:
            return self
        from websockets.asyncio.server import serve
        self._Handler = self._handler_class()

        async def main():
            self._server = await serve(self._on_connect, self.host, self.port, subprotocols=["ocpp1.6"])
            self._ready.set()
            try:
                await self._server.serve_forever()
            except asyncio.CancelledError:
                pass
            await self._server.wait_closed()

        def run():
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
            try:
                self._loop.run_until_complete(main())
            except BaseException as e:  # port in use
                self._error = e
                self._ready.set()

        self._thread = threading.Thread(target=run, daemon=True, name=f"ocpp_cs:{self.port}")
        self._thread.start()
        self._ready.wait(wait_s)
        if getattr(self, "_error", None):
            raise OSError(f"OCPP central system could not listen on {self.host}:{self.port}: {self._error}")
        self.log.write(adapter="ocpp", protocol="OCPP 1.6J", mode="-", direction="event", op="listen",
                       message=dict(endpoint=f"ws://{self.host}:{self.port}/<charge point id>"), result="central system up")
        return self

    def stop(self):
        if self._loop and self._server:
            self._loop.call_soon_threadsafe(self._server.close)
        if self._thread:
            self._thread.join(timeout=5)
        self._thread = None

    def connected(self, cp_id: str) -> bool:
        return cp_id in self.cps

    def heartbeat_age(self, cp_id: str) -> float | None:
        t = self.last_seen.get(cp_id)
        return None if t is None else time.monotonic() - t

    def call(self, cp_id: str, payload, timeout_s: float | None = None):
        """Send one OCPP call and wait for the result. NoAck on timeout / no connection, Malformed on a reply that
        fails the OCPP 1.6 schema or is a CALLERROR."""
        from ocpp.exceptions import OCPPError
        h = self.cps.get(cp_id)
        if h is None:
            raise NoAck(f"charge point {cp_id} is not connected")
        t = float(timeout_s or self.timeout_s)
        h._response_timeout = t
        fut = asyncio.run_coroutine_threadsafe(h.call(payload, suppress=False), self._loop)
        try:
            return fut.result(t + 2.0)
        except (asyncio.TimeoutError, concurrent.futures.TimeoutError, TimeoutError) as e:
            fut.cancel()
            raise NoAck(f"{type(payload).__name__}: no response within {t:.1f} s") from e
        except OCPPError as e:
            raise Malformed(f"{type(payload).__name__}: {type(e).__name__}: {str(e)[:160]}") from e
        except Exception as e:
            name = type(e).__name__
            if "ConnectionClosed" in name:
                raise NoAck(f"{type(payload).__name__}: connection closed") from e
            raise Malformed(f"{type(payload).__name__}: {name}: {str(e)[:160]}") from e


EV_KINDS = ("ev_fleet", "ev_ac_charger")       # a fleet hub (mall) or one home charger: the same OCPP 1.6J profile


class OCPPChargerAdapter(DeviceAdapter):
    protocol = "OCPP 1.6J"

    def __init__(self, cs: CentralSystem | None, cp_id: str, mode: str, log, timeout_s: float = 5.0,
                 heartbeat_timeout_s: float = 15.0, name: str = "ocpp"):
        ep = f"ws://{cs.host}:{cs.port}/{cp_id}" if cs else f"ocpp://{cp_id}"
        super().__init__(name, ep, mode, EV_KINDS, log)
        self.cs, self.cp_id, self.timeout_s, self.hb_timeout = cs, cp_id, float(timeout_s), float(heartbeat_timeout_s)
        self.profile_id = PROFILE_BASE + (abs(hash(cp_id)) % 10000)
        self._twin = None

    def _call(self, payload):
        return self.cs.call(self.cp_id, payload, self.timeout_s)

    # ------------------------------------------------------------------ contract
    def read(self, point: str) -> dict:
        if point == "composite":
            return dict(point=point, value=self.composite_kw().tolist())
        if point == "status":
            return dict(point=point, value=(self.cs.status.get(self.cp_id) if self.cs else "SIMULATED"))
        if point == "boot":
            return dict(point=point, value=(self.cs.boot.get(self.cp_id) if self.cs else None))
        raise KeyError(point)

    def write(self, point: str, value) -> dict:
        if point != "charging_profile":
            raise KeyError(point)
        _, _, call, _, _, _ = _ocpp_types()
        self._guard_write("SetChargingProfile", dict(charge_point=self.cp_id))
        r = self._call(call.SetChargingProfile(connector_id=0, cs_charging_profiles=value))
        return dict(point=point, status=getattr(r, "status", None))

    def health(self) -> dict:
        if self.mode == SIMULATED:
            return dict(ok=True, mode=self.mode, note="in-process twin, no protocol")
        age = self.cs.heartbeat_age(self.cp_id) if self.cs else None
        conn = bool(self.cs and self.cs.connected(self.cp_id))
        ok = conn and age is not None and age <= self.hb_timeout
        return dict(ok=ok, connected=conn, heartbeat_age_s=None if age is None else round(age, 1),
                    status=self.cs.status.get(self.cp_id) if self.cs else None,
                    error=None if ok else ("not connected" if not conn else f"no heartbeat for {age:.0f} s"))

    def heartbeat(self) -> bool:
        return bool(self.health().get("ok"))

    # ------------------------------------------------------------------ schedules
    def composite_kw(self) -> np.ndarray:
        if self.mode == SIMULATED:
            return np.asarray(self._twin if self._twin is not None else np.zeros(OC.BLOCKS))
        _, _, call, _, _, _ = _ocpp_types()
        from ocpp.v16.enums import ChargingRateUnitType
        self._event("request", "GetCompositeSchedule", dict(charge_point=self.cp_id, connector=1, duration=86400))
        r = self._call(call.GetCompositeSchedule(connector_id=1, duration=86400, charging_rate_unit=ChargingRateUnitType.watts))
        sched = getattr(r, "charging_schedule", None) or {}
        per = sched.get("charging_schedule_period") or sched.get("chargingSchedulePeriod") or []
        per = [dict(startPeriod=p.get("start_period", p.get("startPeriod")), limit=p["limit"]) for p in per]
        kw = OC.limits_kw(per)
        if getattr(r, "status", None) != "Accepted" or np.isnan(kw).any():
            self._event("response", "GetCompositeSchedule", dict(status=getattr(r, "status", None)), "MALFORMED composite schedule")
            raise Malformed(f"composite schedule from {self.cp_id} is incomplete")
        self._event("response", "GetCompositeSchedule", dict(status=r.status, periods=len(per)), "ok")
        return kw

    def send_schedule(self, kind: str, plan_kw, base_kw, window: tuple, date: str) -> dict:
        if kind not in EV_KINDS:
            raise Refused(f"{kind}: not an EV charger")
        plan = np.clip(np.asarray(plan_kw, float), 0, None)
        prof = OC.profile(plan, date, self.profile_id, stack_level=1)
        msg = dict(charge_point=self.cp_id, profile_id=self.profile_id, purpose=prof["chargingProfilePurpose"],
                   periods=len(prof["chargingSchedule"]["chargingSchedulePeriod"]), window=f"{window[0]}-{window[1]}")
        self._guard_write("SetChargingProfile", msg)
        if self.mode == SIMULATED:
            self._twin = plan
            self._event("request", "SetChargingProfile", msg, "SIMULATED twin: accepted, no protocol")
            return dict(ack=True, measured_change_kw=window_change(plan, base_kw, window), status="Accepted (twin)")
        _, _, call, _, _, _ = _ocpp_types()
        t0 = time.perf_counter()
        self._event("request", "SetChargingProfile", msg)
        try:
            r = self._call(call.SetChargingProfile(connector_id=1, cs_charging_profiles=prof))
        except (NoAck, Malformed) as e:
            self._event("timeout" if isinstance(e, NoAck) else "response", "SetChargingProfile", msg, f"FAILED: {e}")
            raise
        if r.status != "Accepted":
            self._event("response", "SetChargingProfile", dict(status=r.status), "REJECTED by the charge point")
            raise Refused(f"{self.cp_id} answered {r.status}")
        self._event("response", "SetChargingProfile", dict(status=r.status), "Accepted",
                    latency_ms=round((time.perf_counter() - t0) * 1000, 1))
        got = self.composite_kw()
        measured = window_change(got, base_kw, window)
        return dict(ack=True, status=r.status, measured_change_kw=measured,
                    note="GetCompositeSchedule read-back against the charger's own default profile")

    def release(self, kind: str) -> dict:
        msg = dict(charge_point=self.cp_id, profile_id=self.profile_id, to="the site's default profile (stack 0)")
        if self.mode == READ_ONLY:
            return dict(ack=False, released=False, note="READ_ONLY")
        if self.mode == SIMULATED:
            self._twin = None
            self._event("request", "ClearChargingProfile", msg, "SIMULATED twin")
            return dict(ack=True, released=True)
        _, _, call, _, _, _ = _ocpp_types()
        try:
            r = self._call(call.ClearChargingProfile(id=self.profile_id))
            self._event("request", "ClearChargingProfile", msg, f"{r.status}: back on the default profile")
            return dict(ack=r.status in ("Accepted", "Unknown"), released=True)
        except (NoAck, Malformed) as e:
            self._event("failsafe", "ClearChargingProfile", msg, f"not reachable ({e}); the charge point reverts on its own")
            return dict(ack=False, released=False, note="the charge point reverts to its default profile on its own")
