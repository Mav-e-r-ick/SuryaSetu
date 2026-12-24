"""
Fail-safe supervision (WP7).

Two layers, so that losing either side leaves the equipment on its own baseline schedule:

  device side   the BMS reverts every asset when SuryaSetu's supervisor heartbeat stops for WATCHDOG_S seconds; the
                charge point clears SuryaSetu's profile when the connection drops or a Heartbeat goes unanswered.
  SuryaSetu     this watchdog writes the supervisor heartbeat every `interval_s` and checks each adapter that carries an
                active schedule. An adapter with no heartbeat or acknowledgement for `timeout_s` is declared lost: its
                schedules are released (best effort; the device reverts on its own anyway), the event is logged and
                `on_lost` re-optimises the day with those assets on their usual schedule.

`tick()` does one round and is what the tests drive; `start()` runs it in a background thread.
"""
from __future__ import annotations

import threading
import time


class Watchdog:
    def __init__(self, bridge, timeout_s: float = 10.0, interval_s: float = 1.0, on_lost=None):
        self.bridge, self.timeout_s, self.interval_s, self.on_lost = bridge, float(timeout_s), float(interval_s), on_lost
        self.last_ok: dict = {}
        self.lost: list = []
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def tick(self, now: float | None = None) -> list:
        """One supervision round. Returns the fail-safe events raised in this round."""
        now = time.monotonic() if now is None else now
        raised = []
        with self._lock:
            by_adapter: dict = {}
            for aid, (ad, kind, ctx) in list(self.bridge.active.items()):
                by_adapter.setdefault(ad.name, (ad, []))[1].append((aid, kind, ctx))
            for name, (ad, assets) in by_adapter.items():
                ok = ad.heartbeat()
                if ok:
                    self.last_ok[name] = now
                    continue
                since = self.last_ok.setdefault(name, now)
                if now - since < self.timeout_s:
                    continue
                reason = f"no heartbeat or acknowledgement from {ad.name} ({ad.protocol}) for {now - since:.0f} s"
                for aid, kind, ctx in assets:
                    self.bridge.active.pop(aid, None)
                    try:
                        ad.release(kind)
                    except Exception:
                        pass
                ev = dict(adapter=ad.name, protocol=ad.protocol, assets=[a for a, _, _ in assets],
                          sites=sorted({c.get("site_id") for _, _, c in assets if c.get("site_id")}),
                          dates=sorted({c.get("date") for _, _, c in assets if c.get("date")}), reason=reason,
                          action="device reverts to its baseline schedule; the plan is re-optimised without it")
                self.bridge.log.write(adapter=ad.name, protocol=ad.protocol, mode=ad.mode, direction="failsafe",
                                      op="watchdog", message=dict(assets=ev["assets"]), result=reason + " - " + ev["action"])
                self.lost.append(dict(ev, at=time.time()))
                self.last_ok.pop(name, None)
                raised.append(ev)
        for ev in raised:
            if self.on_lost:
                threading.Thread(target=self._call, args=(ev,), daemon=True).start()
        return raised

    def _call(self, ev):
        try:
            res = self.on_lost(ev)
            if res:
                ev["replan"] = res
                self.bridge.log.write(adapter="planner", protocol="-", mode="-", direction="event", op="re-optimise",
                                      message=dict(assets=ev["assets"]), result=str(res.get("note", res))[:200],
                                      replan_run_id=res.get("run_id"))
        except Exception as e:  # the re-plan must never take the watchdog down
            self.bridge.log.write(adapter="planner", protocol="-", mode="-", direction="event", op="re-optimise",
                                  message=dict(assets=ev["assets"]), result=f"re-plan failed: {type(e).__name__}: {e}")

    def start(self) -> "Watchdog":
        if self._thread and self._thread.is_alive():
            return self

        def run():
            while not self._stop.is_set():
                try:
                    self.tick()
                except Exception:
                    pass
                self._stop.wait(self.interval_s)
        self._stop.clear()
        self._thread = threading.Thread(target=run, daemon=True, name="suryasetu-watchdog")
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
