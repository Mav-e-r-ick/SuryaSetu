"""
Building-controller (BMS) simulator: a pymodbus Modbus TCP server on 127.0.0.1 for the WP7 demo and tests.

It exposes the chiller plant (setpoint, chilled-water temperature, kW), the AHU fans and the non-essential lighting with
the register map in suryasetu/integrations/modbus_bms.py. The BMS runs its own baseline schedule; SuryaSetu may write a
96-slot schedule per asset and commit it. Device-side fail-safe: when SuryaSetu's supervisor heartbeat stops for
WATCHDOG_S seconds, every asset goes back to the baseline schedule on its own.

A simulated clock advances one 15-minute slot every --slot-seconds (default 2 s: a day in 3 min 12 s).

Fault injection (--fault, or write register 17 at run time):
    drop       the server goes away for --drop-seconds (connections closed, connects refused)
    delay      every reply waits --delay-seconds (longer than the client's timeout)
    malformed  replies are corrupted on the wire (an invalid function code)
    reject     schedules are refused (NACK)

    python tools/sim/bms_sim.py --port 5020 --site SITE-281 --date 2026-03-20
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from suryasetu.integrations import modbus_bms as MB  # noqa: E402

logging.getLogger("pymodbus").setLevel(logging.CRITICAL)
N, REG = MB.N, MB.REG


def _flat(kw):
    return [int(round(kw))] * N


class BMSSimulator:
    def __init__(self, host: str = "127.0.0.1", port: int = 5020, slot_seconds: float = 2.0, watchdog_s: int = 10,
                 baseline: dict | None = None, capacity_kw: int | None = None, start_slot: int = 0,
                 delay_s: float = 5.0, drop_s: float = 8.0, fault: str | None = None, verbose: bool = False):
        self.host, self.port = MB.local_only(host), int(port)
        self.slot_seconds, self.delay_s, self.drop_s, self.verbose = float(slot_seconds), float(delay_s), float(drop_s), verbose
        base = baseline or {}
        self.base = {k: [max(0, int(round(float(x)))) for x in base.get(k, _flat(d))]
                     for k, d in (("chiller", 600), ("ahu", 60), ("lighting_nonessential", 40))}
        self.hr = [0] * (MB.SIZE + 8)
        for k, a in MB.BASE.items():
            self.hr[a:a + N] = self.base[k]
            self.hr[MB.SCHED[k]:MB.SCHED[k] + N] = self.base[k]
        self.hr[MB.SCHED["chw"]:MB.SCHED["chw"] + N] = [int(MB.CHW_BASE_C * 10)] * N
        cap = capacity_kw or int(max(self.base["chiller"]) * 1.6 + 50)
        self.hr[REG["CAPACITY_KW"]] = cap
        self.hr[REG["WATCHDOG_S"]] = int(watchdog_s)
        self.hr[REG["SLOT"]] = int(start_slot) % N
        self.hr[REG["CHW_SP"]] = self.hr[REG["CHW_SUPPLY"]] = int(MB.CHW_BASE_C * 10)
        self.hr[REG["ZONE"]] = 245
        self.kw = dict(chiller=float(self.base["chiller"][start_slot % N]), ahu=float(self.base["ahu"][start_slot % N]),
                       lighting_nonessential=float(self.base["lighting_nonessential"][start_slot % N]))
        self.fault = fault
        self.events: list = []
        self._loop = None
        self._server = None
        self._thread = None
        self._stop = threading.Event()
        self._last_sup_hb = (None, time.monotonic())
        self._last_seq = 0
        self._t_slot = time.monotonic()
        self._t_hb = time.monotonic()
        self._down_until = 0.0

    # ------------------------------------------------------------------ protocol side
    async def _action(self, function_code, start_address, address, count, current_registers, set_values):
        if self.fault == "delay":
            await asyncio.sleep(self.delay_s)
        off = address - start_address
        if set_values is None:
            for i in range(count):
                current_registers[off + i] = int(self.hr[address + i]) & 0xFFFF
        else:
            for i, v in enumerate(set_values):
                self.hr[address + i] = int(v)
            if address <= REG["FAULT"] < address + len(set_values):
                self.fault = MB.FAULTS.get(self.hr[REG["FAULT"]])
                self._note(f"fault injection set to {self.fault}")
        return None

    def _trace(self, sending: bool, data: bytes) -> bytes:
        if sending and self.fault == "malformed" and len(data) > 8:
            return data[:7] + b"\x99" + data[8:]
        return data

    def _note(self, msg: str):
        self.events.append((time.time(), msg))
        if self.verbose:
            print(f"[bms_sim {time.strftime('%H:%M:%S')}] {msg}", flush=True)

    # ------------------------------------------------------------------ plant side (every 0.2 s)
    def _commit(self):
        seq, mask = self.hr[REG["WRITE_SEQ"]], self.hr[REG["COMMIT_MASK"]]
        if seq == self._last_seq or seq == 0:
            return
        self._last_seq = seq
        ok = self.fault != "reject"
        cap = self.hr[REG["CAPACITY_KW"]]
        for k, bit in MB.BIT.items():
            if mask & bit:
                v = self.hr[MB.SCHED[k]:MB.SCHED[k] + N]
                ok &= all(0 <= x <= (cap if k == "chiller" else 5000) for x in v)
                if k == "chiller":
                    ok &= all(MB.CHW_MIN_C * 10 <= x <= MB.CHW_MAX_C * 10 for x in self.hr[MB.SCHED["chw"]:MB.SCHED["chw"] + N])
        if ok:
            self.hr[REG["MODE"]] |= mask
            self.hr[REG["ACK_SEQ"]] = seq
            self._last_sup_hb = (self.hr[REG["SUP_HB"]], time.monotonic())
            self._note(f"schedule {seq} accepted for mask {mask}")
        else:
            self.hr[REG["NACK_SEQ"]] = seq
            self._note(f"schedule {seq} rejected")

    def _tick(self):
        now = time.monotonic()
        if now - self._t_hb >= 1.0:
            self.hr[REG["HEARTBEAT"]] = (self.hr[REG["HEARTBEAT"]] + 1) % 60000
            self._t_hb = now
        self._commit()
        hb = self.hr[REG["SUP_HB"]]
        if hb != self._last_sup_hb[0]:
            self._last_sup_hb = (hb, now)
        wd = self.hr[REG["WATCHDOG_S"]]
        if self.hr[REG["MODE"]] and wd and now - self._last_sup_hb[1] > wd:
            self.hr[REG["MODE"]] = 0
            self.hr[REG["FAILSAFE_N"]] += 1
            self._note(f"WATCHDOG: no supervisor heartbeat for {wd} s -> every asset back on the BMS baseline schedule")
        slot = self.hr[REG["SLOT"]]
        if now - self._t_slot >= self.slot_seconds:
            self._t_slot = now
            self.hr[MB.TREND["chiller_kw"] + slot] = int(round(self.kw["chiller"]))
            self.hr[MB.TREND["chw_supply"] + slot] = self.hr[REG["CHW_SUPPLY"]]
            slot = (slot + 1) % N
            self.hr[REG["SLOT"]] = slot
        mode = self.hr[REG["MODE"]]
        for k, bit in MB.BIT.items():
            target = self.hr[(MB.SCHED[k] if mode & bit else MB.BASE[k]) + slot]
            self.kw[k] += (target - self.kw[k]) * 0.5
        sp = self.hr[MB.SCHED["chw"] + slot] if mode & MB.BIT["chiller"] else int(MB.CHW_BASE_C * 10)
        self.hr[REG["CHW_SP"]] = sp
        self.hr[REG["CHW_SUPPLY"]] = int(round(self.hr[REG["CHW_SUPPLY"]] + (sp - self.hr[REG["CHW_SUPPLY"]]) * 0.3))
        extra = self.kw["chiller"] - self.hr[MB.BASE["chiller"] + slot]
        self.hr[REG["ZONE"]] = int(round(max(200, min(300, self.hr[REG["ZONE"]] - 0.002 * extra + (245 - self.hr[REG["ZONE"]]) * 0.02))))
        self.hr[REG["CHILLER_KW"]] = int(round(self.kw["chiller"]))
        self.hr[REG["AHU_KW"]] = int(round(self.kw["ahu"]))
        self.hr[REG["LIGHT_KW"]] = int(round(self.kw["lighting_nonessential"]))

    # ------------------------------------------------------------------ lifecycle
    async def _main(self):
        from pymodbus.server import ModbusTcpServer
        from pymodbus.simulator import DataType, SimData, SimDevice
        dev = SimDevice(1, simdata=[SimData(0, count=MB.SIZE, values=0, datatype=DataType.REGISTERS)], action=self._action)
        while not self._stop.is_set():
            if self.fault == "drop" and time.monotonic() >= self._down_until:
                self._down_until = time.monotonic() + self.drop_s
            if time.monotonic() < self._down_until:
                if self._server is not None:
                    await self._server.shutdown()
                    self._server = None
                    self._note(f"connection dropped for {self.drop_s:.0f} s")
                self._tick()
                await asyncio.sleep(0.2)
                if time.monotonic() >= self._down_until:
                    self.fault = None if self.fault == "drop" else self.fault
                    self.hr[REG["FAULT"]] = 0
                continue
            if self._server is None:
                self._server = ModbusTcpServer(dev, address=(self.host, self.port), trace_packet=self._trace)
                await self._server.listen()
                self._note(f"listening on modbus://{self.host}:{self.port}")
            self._tick()
            await asyncio.sleep(0.2)
        if self._server is not None:
            await self._server.shutdown()

    def start(self, wait_s: float = 5.0) -> "BMSSimulator":
        def run():
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
            self._loop.run_until_complete(self._main())
        self._thread = threading.Thread(target=run, daemon=True, name=f"bms_sim:{self.port}")
        self._thread.start()
        t0 = time.monotonic()
        while self._server is None and time.monotonic() - t0 < wait_s and self.fault != "drop":
            time.sleep(0.05)
        return self

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def drop(self, seconds: float | None = None):
        """Fault: take the server away for `seconds` (connections closed)."""
        if seconds is not None:
            self.drop_s = float(seconds)
        self.fault = "drop"

    @property
    def mode(self) -> int:
        return self.hr[REG["MODE"]]


def baseline_for(site: str, date: str) -> dict:
    """The usual schedule of each BMS asset of a Surya300 mall (from the planner's usual operation)."""
    from suryasetu.s300 import business_plan as BP
    plan = BP.plan_day(site, date)
    return {a["type"]: a["usual_kw"] for a in plan["assets"] if a["type"] in MB.BASE}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=5020)
    ap.add_argument("--site", default=None, help="Surya300 mall whose usual schedule the BMS runs (e.g. SITE-281)")
    ap.add_argument("--date", default="2026-03-20")
    ap.add_argument("--slot-seconds", type=float, default=2.0)
    ap.add_argument("--start-slot", type=int, default=0)
    ap.add_argument("--watchdog", type=int, default=10)
    ap.add_argument("--fault", choices=["drop", "delay", "malformed", "reject"], default=None)
    ap.add_argument("--delay-seconds", type=float, default=5.0)
    ap.add_argument("--drop-seconds", type=float, default=8.0)
    a = ap.parse_args()
    base = baseline_for(a.site, a.date) if a.site else None
    sim = BMSSimulator(a.host, a.port, a.slot_seconds, a.watchdog, base, start_slot=a.start_slot, delay_s=a.delay_seconds,
                       drop_s=a.drop_seconds, fault=a.fault, verbose=True).start()
    print(f"BMS simulator (SIMULATED equipment) on modbus://{a.host}:{a.port} - Ctrl+C to stop", flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        sim.stop()


if __name__ == "__main__":
    main()
