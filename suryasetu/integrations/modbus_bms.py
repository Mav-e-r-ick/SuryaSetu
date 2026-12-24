"""
Building-controller adapter over Modbus TCP (WP7), against tools/sim/bms_sim.py.

The register map below is the contract shared with the simulator (holding registers, device id 1). The BMS keeps its
own baseline schedule; SuryaSetu writes a 96-slot schedule per asset, commits it with a sequence number and reads the
acknowledgement, the schedule back and the trends. A supervisor heartbeat register lets the BMS revert to its baseline
on its own when SuryaSetu goes silent (device-side fail-safe).

    0  CHW_SP        chilled-water supply setpoint in force, 0.1 degC
    1  CHW_SUPPLY    chilled-water supply temperature, 0.1 degC   (trend)
    2  CHILLER_KW    chiller plant kW                              (trend)
    3  ZONE          mall zone temperature, 0.1 degC
    4  HEARTBEAT     device heartbeat counter (+1 per second)
    5  ACK_SEQ       sequence number of the last schedule accepted
    6  MODE          bit mask of assets on the SuryaSetu schedule (0 = all on the BMS baseline)
    7  SLOT          simulated clock, 15-minute slot 0..95
    8  SUP_HB        supervisor heartbeat (SuryaSetu writes a new value every second)
    9  WATCHDOG_S    seconds without a supervisor heartbeat before the BMS reverts to baseline
   10  WRITE_SEQ     commit: SuryaSetu writes the sequence number after the schedule blocks
   11  FAILSAFE_N    number of watchdog reverts
   12  NACK_SEQ      sequence number of the last schedule rejected
   13  AHU_KW, 14 LIGHT_KW   current kW of the AHU fans and the non-essential lighting
   15  CAPACITY_KW   chiller plant electrical capacity
   16  COMMIT_MASK   which asset schedules the next WRITE_SEQ commits
   17  FAULT         fault injection: 0 none, 1 drop connection, 2 delay replies, 3 malformed replies, 4 reject
  100/200/300/400  96-slot schedules: chiller kW, CHW setpoint (0.1 degC), AHU kW, lighting kW
  500/600/700      96-slot BMS baseline: chiller, AHU, lighting kW (read only)
  800/900          96-slot trends as run today: chiller kW, CHW supply (0.1 degC)

Values are unsigned 16-bit integers: kW are whole kW, temperatures tenths of a degree.
"""
from __future__ import annotations

import logging
import threading
import time

import numpy as np

from .base import CONTROLLED, READ_ONLY, SIMULATED, DeviceAdapter, Malformed, NoAck, Refused, local_only, window_change

N = 96
REG = dict(CHW_SP=0, CHW_SUPPLY=1, CHILLER_KW=2, ZONE=3, HEARTBEAT=4, ACK_SEQ=5, MODE=6, SLOT=7, SUP_HB=8, WATCHDOG_S=9,
           WRITE_SEQ=10, FAILSAFE_N=11, NACK_SEQ=12, AHU_KW=13, LIGHT_KW=14, CAPACITY_KW=15, COMMIT_MASK=16, FAULT=17)
SCHED = dict(chiller=100, chw=200, ahu=300, lighting_nonessential=400)
BASE = dict(chiller=500, ahu=600, lighting_nonessential=700)
TREND = dict(chiller_kw=800, chw_supply=900)
BIT = dict(chiller=1, ahu=2, lighting_nonessential=4)
FAULTS = {0: None, 1: "drop", 2: "delay", 3: "malformed", 4: "reject"}
CHW_BASE_C, CHW_PRECOOL_C, CHW_MIN_C, CHW_MAX_C = 7.0, 6.0, 5.0, 10.0
SIZE = 1000
logging.getLogger("pymodbus").setLevel(logging.CRITICAL)        # every message is in the command log instead


def chw_schedule(plan_kw, base_kw) -> list:
    """CHW supply setpoint per slot: 6.0 degC while the plan runs the chiller above its baseline (pre-cooling), 7.0
    otherwise; tenths of a degree (A-DEV-02)."""
    return [int(round((CHW_PRECOOL_C if p > q + 0.5 else CHW_BASE_C) * 10)) for p, q in zip(plan_kw, base_kw)]


class ModbusBMSAdapter(DeviceAdapter):
    protocol = "Modbus TCP"

    def __init__(self, host: str, port: int, mode: str, log, timeout_s: float = 3.0, ack_timeout_s: float | None = None,
                 device_id: int = 1, name: str = "bms"):
        super().__init__(name, f"modbus://{host}:{port}", mode, ("chiller", "ahu", "lighting_nonessential"), log)
        self.host, self.port, self.timeout_s, self.device_id = local_only(host), int(port), float(timeout_s), int(device_id)
        self.ack_timeout_s = float(ack_timeout_s if ack_timeout_s is not None else timeout_s)
        self._client = None
        # one Modbus TCP connection, used by the API thread and the watchdog thread: pymodbus' sync client is not
        # thread-safe (two transactions interleaved on one socket can wait on each other's reply), so every
        # transaction holds this lock
        self._io = threading.RLock()
        self._bad, self._req_fc = None, 3
        self._seq = int(time.time()) % 30000
        self._hb = 0
        self._twin = dict(mode=0, ack=0, sched={}, base={k: [0] * N for k in BASE})

    # ------------------------------------------------------------------ transport
    def _c(self):
        from pymodbus.client import ModbusTcpClient
        if self._client is None:
            self._client = ModbusTcpClient(self.host, port=self.port, timeout=self.timeout_s, retries=0, trace_packet=self._frame)
        if not self._client.connected and not self._client.connect():
            self.close()
            raise NoAck(f"{self.endpoint}: connection refused or dropped")
        return self._client

    _FC = {3, 6, 16, 0x83, 0x86, 0x90}

    def _frame(self, sending: bool, data: bytes) -> bytes:
        """Frame check on every reply: a function code that is neither the request's nor its exception is a malformed
        reply. It is turned into a Modbus exception frame here, so the call fails at once instead of waiting."""
        if not sending and len(data) >= 8 and data[7] not in self._FC:
            self._bad = data[:16].hex(" ")
            return data[:4] + b"\x00\x03" + data[6:7] + bytes([0x80 | self._req_fc, 0x04])
        return data

    def close(self):
        with self._io:
            if self._client is not None:
                try:
                    self._client.close()
                except Exception:
                    pass
            self._client = None

    def _rd(self, addr: int, count: int = 1) -> list:
        if self.mode == SIMULATED:
            return self._twin_read(addr, count)
        with self._io:
            return self._rd_locked(addr, count)

    def _rd_locked(self, addr: int, count: int) -> list:
        from pymodbus.exceptions import ConnectionException, ModbusIOException
        t0 = time.perf_counter()
        self._bad, self._req_fc = None, 3
        try:
            r = self._c().read_holding_registers(addr, count=count, device_id=self.device_id)
        except (NoAck, Malformed):
            raise
        except (ConnectionException, ConnectionError, OSError) as e:
            self.close()
            raise NoAck(f"read {addr}: {e}") from e
        except ModbusIOException as e:
            self.close()
            raise self._classify(t0, f"read {addr}", e) from e
        except Exception as e:
            self.close()
            raise Malformed(f"read {addr}: {type(e).__name__}: {e}") from e
        if self._bad or r is None or r.isError() or not hasattr(r, "registers") or len(r.registers) != count:
            self.close()
            raise Malformed(f"read {addr}: malformed reply" + (f" [{self._bad}]" if self._bad else f" {r!r}"))
        self._lat = (time.perf_counter() - t0) * 1000
        return list(r.registers)

    def _classify(self, t0: float, what: str, e: Exception) -> Exception:
        """pymodbus reports a reply it cannot decode and a missing reply alike; a reply that came back well before the
        timeout was a malformed reply, one that never came is a missing acknowledgement."""
        dt = time.perf_counter() - t0
        if self._bad or dt < 0.8 * self.timeout_s:
            return Malformed(f"{what}: undecodable reply after {dt * 1000:.0f} ms ({e})")
        return NoAck(f"{what}: no reply within {self.timeout_s:.1f} s")

    def _wr(self, addr: int, values: list) -> None:
        if self.mode == SIMULATED:
            return self._twin_write(addr, values)
        with self._io:
            return self._wr_locked(addr, values)

    def _wr_locked(self, addr: int, values: list) -> None:
        from pymodbus.exceptions import ConnectionException, ModbusIOException
        t0 = time.perf_counter()
        self._bad, self._req_fc = None, 16
        try:
            r = self._c().write_registers(addr, [int(v) & 0xFFFF for v in values], device_id=self.device_id)
        except (NoAck, Malformed):
            raise
        except (ConnectionException, ConnectionError, OSError) as e:
            self.close()
            raise NoAck(f"write {addr}: {e}") from e
        except ModbusIOException as e:
            self.close()
            raise self._classify(t0, f"write {addr}", e) from e
        except Exception as e:
            self.close()
            raise Malformed(f"write {addr}: {type(e).__name__}: {e}") from e
        if self._bad or r is None or r.isError():
            self.close()
            raise Malformed(f"write {addr}: malformed reply" + (f" [{self._bad}]" if self._bad else f" {r!r}"))

    # ------------------------------------------------------------------ in-process twin (SIMULATED mode)
    def _twin_read(self, addr, count):
        t = self._twin
        if addr == REG["ACK_SEQ"]:
            return [t["ack"]]
        if addr == REG["NACK_SEQ"]:
            return [0]
        if addr == REG["MODE"]:
            return [t["mode"]]
        for k, a in SCHED.items():
            if addr == a:
                return list(t["sched"].get(k, [0] * N))[:count]
        for k, a in BASE.items():
            if addr == a:
                return list(t["base"][k])[:count]
        return [0] * count

    def _twin_write(self, addr, values):
        t = self._twin
        for k, a in SCHED.items():
            if addr == a:
                t["sched"][k] = list(values)
        if addr == REG["WRITE_SEQ"]:
            t["ack"] = values[0]
            t["mode"] |= t.pop("mask", 0)
        if addr == REG["COMMIT_MASK"]:
            t["mask"] = values[0]
        if addr == REG["MODE"]:
            t["mode"] = values[0]

    # ------------------------------------------------------------------ contract
    def read(self, point: str) -> dict:
        if point in REG:
            v = self._rd(REG[point])[0]
        elif point in TREND:
            v = self._rd(TREND[point], N)
        elif point.startswith("schedule:"):
            v = self._rd(SCHED[point.split(":", 1)[1]], N)
        elif point.startswith("baseline:"):
            v = self._rd(BASE[point.split(":", 1)[1]], N)
        else:
            raise KeyError(point)
        self._event("response", "read", dict(point=point), "ok", value=v if isinstance(v, int) else f"{len(v)} values")
        return dict(point=point, value=v)

    def write(self, point: str, value) -> dict:
        msg = dict(point=point, values=value if isinstance(value, int) else f"{len(value)} values")
        self._guard_write("write", msg)
        if point in REG:
            self._wr(REG[point], [int(value)])
        elif point.startswith("schedule:"):
            self._wr(SCHED[point.split(":", 1)[1]], list(value))
        else:
            raise KeyError(point)
        return dict(point=point, ok=True)

    def health(self) -> dict:
        if self.mode == SIMULATED:
            return dict(ok=True, mode=self.mode, note="in-process twin, no protocol")
        try:
            hb, mode, slot = self._rd(REG["HEARTBEAT"])[0], self._rd(REG["MODE"])[0], self._rd(REG["SLOT"])[0]
            fs = self._rd(REG["FAILSAFE_N"])[0]
            return dict(ok=True, heartbeat=hb, schedule_mask=mode, slot=slot, failsafe_reverts=fs,
                        latency_ms=round(getattr(self, "_lat", 0.0), 1))
        except (NoAck, Malformed) as e:
            return dict(ok=False, error=str(e)[:160])

    # ------------------------------------------------------------------ schedules
    def send_schedule(self, kind: str, plan_kw, base_kw, window: tuple, date: str) -> dict:
        if kind not in SCHED:
            raise Refused(f"{kind}: not carried by the BMS")
        plan = [max(0, int(round(float(x)))) for x in plan_kw]
        blocks = {kind: plan}
        if kind == "chiller":
            blocks["chw"] = chw_schedule(plan, base_kw)
        self._seq = self._seq % 60000 + 1
        seq = self._seq
        msg = dict(asset=kind, date=date, window=f"{window[0]}-{window[1]}", seq=seq,
                   kw_max=max(plan[window[0]:window[1]] or [0]), blocks=sorted(blocks))
        self._guard_write("write_schedule", msg)
        self._event("request", "write_schedule", msg)
        t0 = time.perf_counter()
        for k, v in blocks.items():
            self._wr(SCHED[k], v)
        self._wr(REG["COMMIT_MASK"], [BIT[kind]])
        self._wr(REG["WRITE_SEQ"], [seq])
        # acknowledgement: the BMS copies the sequence number to ACK_SEQ (or NACK_SEQ) on its next scan
        deadline = time.perf_counter() + self.ack_timeout_s
        while True:
            ack, nack = self._rd(REG["ACK_SEQ"])[0], self._rd(REG["NACK_SEQ"])[0]
            if ack == seq:
                break
            if nack == seq:
                self._event("response", "write_schedule", dict(seq=seq), "REJECTED by the BMS (values out of range)")
                raise Refused(f"BMS rejected schedule {seq}")
            if time.perf_counter() > deadline:
                self._event("timeout", "write_schedule", dict(seq=seq), f"no acknowledgement within {self.ack_timeout_s:.1f} s")
                raise NoAck(f"no acknowledgement of schedule {seq} within {self.ack_timeout_s:.1f} s")
            time.sleep(0.05)
        back = self._rd(SCHED[kind], N)
        if back != plan:
            bad = sum(a != b for a, b in zip(back, plan))
            self._event("response", "read_back", dict(seq=seq), f"MALFORMED: {bad} of {N} slots differ from what was written")
            raise Malformed(f"read-back of schedule {seq}: {bad} slots differ")
        mask = self._rd(REG["MODE"])[0]
        base_dev = self._rd(BASE[kind], N) if self.mode != SIMULATED else [int(round(float(x))) for x in base_kw]
        measured = window_change(back, base_dev, window)
        self._event("response", "write_schedule", dict(seq=seq, ack=True, schedule_mask=mask), "ACK; read-back matches",
                    latency_ms=round((time.perf_counter() - t0) * 1000, 1), measured_change_kw=measured)
        return dict(ack=True, seq=seq, schedule_mask=mask, measured_change_kw=measured,
                    note="read-back of the schedule held by the BMS against its own baseline")

    def release(self, kind: str) -> dict:
        msg = dict(asset=kind, to="BMS baseline schedule")
        if self.mode == READ_ONLY:
            return dict(ack=False, released=False, note="READ_ONLY")
        try:
            mask = self._rd(REG["MODE"])[0]
            self._wr(REG["MODE"], [mask & ~BIT.get(kind, 0)])
            self._event("request", "release", msg, "ok: asset back on the BMS baseline")
            return dict(ack=True, released=True)
        except (NoAck, Malformed) as e:
            self._event("failsafe", "release", msg, f"not reachable ({e}); the BMS watchdog reverts it on its own")
            return dict(ack=False, released=False, note="the BMS watchdog reverts to baseline")

    def heartbeat(self) -> bool:
        if self.mode == SIMULATED:
            return True
        try:
            self._hb = (self._hb + 1) % 60000
            if self.mode == CONTROLLED:
                self._wr(REG["SUP_HB"], [self._hb])
            self._rd(REG["HEARTBEAT"])
            return True
        except (NoAck, Malformed):
            return False

    def set_watchdog(self, seconds: int) -> None:
        if self.mode == CONTROLLED:
            self._wr(REG["WATCHDOG_S"], [int(seconds)])
            self._event("request", "write", dict(point="WATCHDOG_S", value=int(seconds)), "ok")

    def trend(self) -> dict:
        kw, chw = self._rd(TREND["chiller_kw"], N), self._rd(TREND["chw_supply"], N)
        self._event("response", "read_trend", dict(points=["chiller_kw", "chw_supply"]), "ok")
        return dict(chiller_kw=kw, chw_supply_c=[x / 10 for x in chw], slot=self._rd(REG["SLOT"])[0])


def as_list(x) -> list:
    return [float(v) for v in np.asarray(x, float)]
