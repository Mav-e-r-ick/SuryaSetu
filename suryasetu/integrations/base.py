"""
One device-adapter contract for every protocol (WP7).

    read(point)          -> dict   a value or a trend from the device
    write(point, value)  -> dict   a setpoint, a schedule or a profile
    health()             -> dict   reachable, heartbeat age, mode

Modes (per adapter, logged on every command):
    SIMULATED   no protocol: an in-process twin answers (unit tests, no simulator running)
    READ_ONLY   the protocol is spoken, reads go through, every write is refused and logged
    CONTROLLED  reads and writes go through the protocol to the endpoint

Every endpoint in this build is a local simulator on 127.0.0.1 (tools/sim/): no real equipment is ever addressed, so
every execution is labelled SIMULATED_EXECUTION even in CONTROLLED mode. Each request, response and fail-safe event is
appended to results/hackathon/commands/<run_id>.jsonl (directory overridable with SURYASETU_COMMAND_LOG_DIR).
"""
from __future__ import annotations

import collections
import hashlib
import json
import os
import threading
import time
from pathlib import Path

SIMULATED, READ_ONLY, CONTROLLED = "SIMULATED", "READ_ONLY", "CONTROLLED"
MODES = (SIMULATED, READ_ONLY, CONTROLLED)
ROOT = Path(__file__).resolve().parents[2]
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


class AdapterError(Exception):
    """A command that did not complete; the device keeps (or reverts to) its baseline schedule."""


class NoAck(AdapterError):
    """No acknowledgement or no heartbeat within the timeout (connection dropped, reply delayed)."""


class Malformed(AdapterError):
    """A reply that does not parse, fails the protocol schema or does not read back what was written."""


class Refused(AdapterError):
    """The adapter is READ_ONLY (or the device rejected the command)."""


def log_dir() -> Path:
    return Path(os.environ.get("SURYASETU_COMMAND_LOG_DIR") or ROOT / "results" / "hackathon" / "commands")


def new_run_id(tag: str = "") -> str:
    t = time.strftime("%Y%m%dT%H%M%S")
    h = hashlib.sha1(f"{t}{time.perf_counter_ns()}{os.getpid()}{tag}".encode()).hexdigest()[:6].upper()
    return f"DEV-{t}-{h}"


def local_only(host: str) -> str:
    """This build talks to local simulators only."""
    if host not in LOCAL_HOSTS:
        raise ValueError(f"{host}: only local simulators (127.0.0.1) are addressed in this build")
    return host


class CommandLog:
    """Append-only JSONL log of every protocol message and fail-safe event, plus an in-memory tail for the UI."""

    def __init__(self, run_id: str, path: str | Path | None = None, keep: int = 1000):
        self.run_id = run_id
        self.path = Path(path) if path else log_dir() / f"{run_id}.jsonl"
        self.ring: collections.deque = collections.deque(maxlen=keep)
        self._lock = threading.Lock()
        self.n = 0

    def write(self, **e) -> dict:
        now = time.time()
        e = dict(ts=time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now)) + f".{int(now * 1000) % 1000:03d}",
                 run_id=self.run_id, **e)
        line = json.dumps(e, default=str, ensure_ascii=False)
        with self._lock:
            self.ring.append(e)
            self.n += 1
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        return e

    def tail(self, n: int = 50) -> list:
        with self._lock:
            return list(self.ring)[-n:][::-1]


class DeviceAdapter:
    """Base class: name, protocol, endpoint, mode, the asset kinds it carries and the shared command log."""
    protocol = "?"

    def __init__(self, name: str, endpoint: str, mode: str, kinds: tuple, log: CommandLog):
        if mode not in MODES:
            raise ValueError(f"mode {mode!r}: one of {MODES}")
        self.name, self.endpoint, self.mode, self.kinds, self.log = name, endpoint, mode, tuple(kinds), log

    # -- the contract
    def read(self, point: str) -> dict:
        raise NotImplementedError

    def write(self, point: str, value) -> dict:
        raise NotImplementedError

    def health(self) -> dict:
        raise NotImplementedError

    # -- schedule helpers every adapter implements on top of read / write
    def send_schedule(self, kind: str, plan_kw, base_kw, window: tuple, date: str) -> dict:
        raise NotImplementedError

    def release(self, kind: str) -> dict:
        raise NotImplementedError

    def heartbeat(self) -> bool:
        return bool(self.health().get("ok"))

    # -- shared
    def _event(self, direction: str, op: str, message, result: str = "", **kw) -> dict:
        return self.log.write(adapter=self.name, protocol=self.protocol, mode=self.mode, direction=direction, op=op,
                              message=message, result=result, **kw)

    def _guard_write(self, op: str, message) -> None:
        if self.mode == READ_ONLY:
            self._event("refused", op, message, "READ_ONLY: write refused, nothing sent")
            raise Refused(f"{self.name} is READ_ONLY: {op} refused")

    def info(self) -> dict:
        try:
            h = self.health()
        except Exception as e:  # pragma: no cover - health never raises in the adapters below
            h = dict(ok=False, error=str(e))
        return dict(name=self.name, protocol=self.protocol, endpoint=self.endpoint, mode=self.mode,
                    assets=list(self.kinds), health=h)


def window_change(plan_kw, base_kw, window: tuple) -> float:
    """Largest |plan - base| inside [start, end) slots: the change the device is expected to make."""
    a, b = window
    ch = [abs(float(p) - float(q)) for p, q in zip(list(plan_kw)[a:b], list(base_kw)[a:b])]
    return round(max(ch), 2) if ch else 0.0
