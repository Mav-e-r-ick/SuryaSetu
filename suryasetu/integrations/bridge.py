"""
The device bridge: what platform/automation.py talks to when it executes an approved command (WP7).

It implements the device interface of the one approval service (`send(asset_id, command)`, `release(asset_id)`, plus
`prepare(recommendation)` to carry the plan context) and routes each asset to its protocol adapter:

    chiller, AHU fans, non-essential lighting  ->  BMS over Modbus TCP     (tools/sim/bms_sim.py)
    EV-charging fleet                          ->  OCPP 1.6J charge point  (tools/sim/ocpp_cp_sim.py)

Mode SIMULATED (the default) uses the in-process twins, so the platform works with no simulator running. The demo
(tools/hackathon_demo.py) sets SURYASETU_DEVICE_MODE=CONTROLLED: the commands then travel over the real protocols to
the local simulators. Execution is SIMULATED_EXECUTION in every mode: no real equipment is connected.

Environment: SURYASETU_DEVICE_MODE, SURYASETU_BMS_ADDR (127.0.0.1:5020), SURYASETU_OCPP_ADDR (127.0.0.1:9000),
SURYASETU_DEVICE_TIMEOUT_S (5), SURYASETU_HEARTBEAT_TIMEOUT_S (10).
"""
from __future__ import annotations

import os
import threading
import time

from .base import CONTROLLED, MODES, READ_ONLY, SIMULATED, AdapterError, CommandLog, Malformed, NoAck, Refused, new_run_id
from .failsafe import Watchdog
from .modbus_bms import ModbusBMSAdapter
from .ocpp_cs import CentralSystem, OCPPChargerAdapter

ROUTE = {"chiller": "bms", "ahu": "bms", "lighting_nonessential": "bms", "ev_fleet": "ocpp", "ev_ac_charger": "ocpp"}


def _addr(s: str, default: str) -> tuple[str, int]:
    h, p = (s or default).rsplit(":", 1)
    return h, int(p)


class Bridge:
    def __init__(self, mode: str = SIMULATED, bms: tuple = ("127.0.0.1", 5020), ocpp: tuple = ("127.0.0.1", 9000),
                 timeout_s: float = 5.0, heartbeat_timeout_s: float = 10.0, run_id: str | None = None,
                 log_path=None, on_lost=None, watchdog_interval_s: float = 1.0, bms_watchdog_s: int | None = None):
        if mode not in MODES:
            raise ValueError(mode)
        self.mode, self.run_id = mode, run_id or new_run_id(mode)
        self.log = CommandLog(self.run_id, log_path)
        self.timeout_s, self.hb_timeout_s = float(timeout_s), float(heartbeat_timeout_s)
        self.bms = ModbusBMSAdapter(bms[0], bms[1], mode, self.log, timeout_s=timeout_s)
        self.cs = None
        if mode != SIMULATED:
            self.cs = CentralSystem(ocpp[0], ocpp[1], self.log, hb_interval=max(1, int(heartbeat_timeout_s // 3)),
                                    timeout_s=timeout_s).start()
        self.ocpp_addr = ocpp
        self._chargers: dict = {}
        self.pending: dict = {}
        self.active: dict = {}             # asset_id -> (adapter, kind, context)
        self.watchdog = Watchdog(self, timeout_s=heartbeat_timeout_s, interval_s=watchdog_interval_s, on_lost=on_lost)
        self._bms_watchdog_s = int(bms_watchdog_s or max(2, round(heartbeat_timeout_s)))
        self._wd_set = False
        self._lock = threading.Lock()
        self.log.write(adapter="bridge", protocol="-", mode=mode, direction="event", op="start",
                       message=dict(bms=self.bms.endpoint, ocpp=f"ws://{ocpp[0]}:{ocpp[1]}" if self.cs else "twin"),
                       result="SIMULATED_EXECUTION: local simulators only, no real equipment")

    @property
    def label(self) -> str:
        if self.mode == SIMULATED:
            return "in-process device twins (no protocol)"
        return f"Modbus TCP + OCPP 1.6J to local simulators ({self.mode})"

    @property
    def on_lost(self):
        return self.watchdog.on_lost

    @on_lost.setter
    def on_lost(self, fn):
        self.watchdog.on_lost = fn

    def charger(self, site_id: str) -> OCPPChargerAdapter:
        cp = f"{site_id}-EV"
        if cp not in self._chargers:
            self._chargers[cp] = OCPPChargerAdapter(self.cs, cp, self.mode, self.log, timeout_s=self.timeout_s,
                                                    heartbeat_timeout_s=self.hb_timeout_s, name=f"ocpp:{cp}")
        return self._chargers[cp]

    def adapter_for(self, kind: str, site_id: str):
        r = ROUTE.get(kind)
        if r == "bms":
            return self.bms
        if r == "ocpp":
            return self.charger(site_id)
        return None

    # ------------------------------------------------------------------ device interface of platform/automation.py
    def prepare(self, rec: dict) -> None:
        j = rec["json"]
        self.pending[rec["asset_id"]] = dict(site_id=rec["site_id"], date=j.get("date") or rec.get("target_date"),
                                             kind=j.get("asset_type"), plan_kw=j.get("plan_kw"), usual_kw=j.get("usual_kw"),
                                             window=(int(j["start_block"]), int(j["end_block"])), rec_id=rec["id"])

    def send(self, asset_id: str, command: dict) -> dict:
        ctx = self.pending.get(asset_id)
        if not ctx or ctx.get("plan_kw") is None or ctx.get("usual_kw") is None:
            return dict(ack=False, error="no plan context for this asset (prepare() not called)")
        ad = self.adapter_for(ctx["kind"], ctx["site_id"])
        if ad is None:
            self.log.write(adapter="bridge", protocol="-", mode=self.mode, direction="refused", op="route",
                           message=dict(asset=asset_id, kind=ctx["kind"]), result="no protocol adapter for this asset")
            return dict(ack=False, error=f"{ctx['kind']}: no protocol adapter")
        try:
            if ad is self.bms and self.mode == CONTROLLED and not self._wd_set:
                self.bms.set_watchdog(self._bms_watchdog_s)
                self._wd_set = True
            r = ad.send_schedule(ctx["kind"], ctx["plan_kw"], ctx["usual_kw"], ctx["window"], ctx["date"])
        except AdapterError as e:
            kind = {NoAck: "timeout", Malformed: "malformed reply", Refused: "refused"}.get(type(e), "error")
            self.log.write(adapter=ad.name, protocol=ad.protocol, mode=self.mode, direction="timeout" if kind == "timeout" else "error",
                           op="send", message=dict(asset=asset_id, kind=ctx["kind"]),
                           result=f"{kind}: {e} - the device stays on its baseline schedule")
            return dict(ack=False, error=f"{kind}: {e}", protocol=ad.protocol)
        with self._lock:
            self.active[asset_id] = (ad, ctx["kind"], ctx)
        self.watchdog.last_ok[ad.name] = time.monotonic()
        if self.mode != SIMULATED:
            self.watchdog.start()
        return dict(ack=True, measured_change_kw=float(r["measured_change_kw"]), protocol=ad.protocol,
                    endpoint=ad.endpoint, mode=self.mode, detail={k: v for k, v in r.items() if k != "ack"})

    def release(self, asset_id: str) -> dict:
        ctx = self.pending.get(asset_id) or {}
        with self._lock:
            ad, kind, _ = self.active.pop(asset_id, (None, ctx.get("kind"), None))
        ad = ad or (self.adapter_for(kind, ctx.get("site_id", "")) if kind else None)
        if ad is None:
            return dict(ack=True, released=True, note="nothing active")
        return ad.release(kind)

    # ------------------------------------------------------------------ UI
    def adapters(self) -> list:
        return [self.bms] + list(self._chargers.values())

    def status(self) -> dict:
        return dict(mode=self.mode, run_id=self.run_id, label=self.label, log_file=str(self.log.path),
                    adapters=[a.info() for a in self.adapters()],
                    active=[dict(asset_id=k, adapter=v[0].name, kind=v[1]) for k, v in self.active.items()],
                    failsafe_events=self.watchdog.lost[-10:],
                    note=("SIMULATED_EXECUTION: every endpoint is a local simulator on 127.0.0.1; no real equipment. "
                          f"Watchdog: {self.hb_timeout_s:.0f} s without a heartbeat or acknowledgement releases the device "
                          "to its baseline schedule and re-optimises the plan."))

    def log_tail(self, n: int = 50) -> list:
        return self.log.tail(n)

    def close(self):
        self.watchdog.stop()
        self.bms.close()
        if self.cs:
            self.cs.stop()


_DEFAULT: Bridge | None = None
_DLOCK = threading.Lock()


def default() -> Bridge:
    """The process-wide bridge, configured from the environment (SIMULATED unless told otherwise)."""
    global _DEFAULT
    with _DLOCK:
        if _DEFAULT is None:
            mode = os.environ.get("SURYASETU_DEVICE_MODE", SIMULATED).upper()
            _DEFAULT = Bridge(mode=mode if mode in MODES else SIMULATED,
                              bms=_addr(os.environ.get("SURYASETU_BMS_ADDR", ""), "127.0.0.1:5020"),
                              ocpp=_addr(os.environ.get("SURYASETU_OCPP_ADDR", ""), "127.0.0.1:9000"),
                              timeout_s=float(os.environ.get("SURYASETU_DEVICE_TIMEOUT_S", 5)),
                              heartbeat_timeout_s=float(os.environ.get("SURYASETU_HEARTBEAT_TIMEOUT_S", 10)))
        return _DEFAULT


def reset() -> None:
    global _DEFAULT
    with _DLOCK:
        if _DEFAULT is not None:
            _DEFAULT.close()
        _DEFAULT = None
