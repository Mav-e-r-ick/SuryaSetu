"""SuryaSetu hackathon real-proof demo, in one command.

    py -3 tools/hackathon_demo.py [--site SITE-281] [--date 2026-03-20] [--port 8097] [--no-browser] [--check]

What it does, in order (each step is skipped when its output is already there):
  1. checks the Surya300 package (read-only) and the official tariff order (sha256 in data/tariffs/orders/SOURCES.csv);
  2. fetches the public NASA POWER weather for Mumbai if it is missing (tools/fetch_nasa_power.py; the only download);
  3. runs the 12-month backtest if no run exists for the site (tools/backtest_year.py, about 10 minutes);
  4. starts the Modbus TCP building-controller simulator and the OCPP 1.6J charge-point simulator on 127.0.0.1, both
     loaded with the site's usual schedule for --date;
  5. starts the SuryaSetu server with SURYASETU_DEVICE_MODE=CONTROLLED, so Business dispatch drives the simulators;
  6. opens the Business workspace at Bill check.
Ctrl+C stops everything. `--check` runs steps 1-5, calls the API once end to end (bill check, plan, approve, dispatch
over both protocols, savings), prints the result and exits: the smoke test behind docs/hackathon/DEMO_SCRIPT.md.

Nothing is pushed or deployed, no real equipment is touched, and only localhost ports are opened.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
NASA = ROOT / "data" / "external" / "nasa_power"
CELLS = (("Mumbai", "19.076", "72.878"), ("Mumbai-coastal", "19.0", "72.5"))
SPAN = ("2024-01-01", "2026-03-31")


def say(msg: str):
    print(f"[demo] {msg}", flush=True)


def env_base() -> dict:
    e = dict(os.environ, PYTHONUTF8="1")
    if not e.get("SURYASETU_DATA_ROOT"):
        f = ROOT / "surya300_path.txt"
        if f.exists():
            e["SURYASETU_DATA_ROOT"] = f.read_text(encoding="utf-8").strip().strip('"')
    return e


def free(port: int) -> bool:
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def wait_port(port: int, timeout: float) -> bool:
    t = time.time() + timeout
    while time.time() < t:
        with socket.socket() as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.3)
    return False


# ------------------------------------------------------------------------------------------------ 1. checks
def check_package(env: dict) -> bool:
    root = env.get("SURYASETU_DATA_ROOT")
    if not root or not (Path(root) / "manifest.json").exists():
        say("Surya300 package not found. Put its folder path in surya300_path.txt (or run run_surya300.bat once).")
        return False
    say(f"Surya300 package: {root} (read-only)")
    return True


def check_tariff_order() -> bool:
    import csv
    import hashlib
    d = ROOT / "data" / "tariffs" / "orders"
    ok = True
    for row in csv.DictReader(open(d / "SOURCES.csv", encoding="utf-8")):
        f = d / row["file"]
        if not f.exists():
            say(f"tariff order {row['file']} not downloaded: run  py -3 tools/fetch_tariff_orders.py  (official PDF; the "
                "tariff JSON already cites it, so the demo still runs)")
            continue
        h = hashlib.sha256(f.read_bytes()).hexdigest()
        if h != row["sha256"]:
            say(f"tariff order {row['file']}: checksum mismatch")
            ok = False
        else:
            say(f"tariff order {row['file']}: sha256 OK")
    return ok


# ------------------------------------------------------------------------------------------------ 2. public data
def ensure_weather(env: dict) -> bool:
    for city, lat, lon in CELLS:
        f = NASA / f"{city}_{SPAN[0]}_{SPAN[1]}.parquet"
        if f.exists():
            continue
        say(f"fetching NASA POWER hourly weather for {city} (public API, no restrictions on use) ...")
        r = subprocess.run([PY, str(ROOT / "tools" / "fetch_nasa_power.py"), "--city", city, "--lat", lat, "--lon", lon,
                            "--start", SPAN[0], "--end", SPAN[1]], cwd=ROOT, env=env)
        if r.returncode != 0 or not f.exists():
            say("weather download failed; check the internet connection and run again")
            return False
    say("NASA POWER weather (Mumbai, two grid cells): present")
    return True


# ------------------------------------------------------------------------------------------------ 3. backtest
def ensure_backtest(env: dict, site: str) -> bool:
    sys.path.insert(0, str(ROOT))
    os.environ.update({k: v for k, v in env.items() if k.startswith("SURYASETU")})
    from suryasetu.s300 import business_ops as BO
    p, st = BO.backtest_run(site)
    if p is not None:
        v = st["headline"]["verified_saving_inr"]
        say(f"backtest {st['run_id']} present: verified saving P10-P50-P90 "
            f"Rs {v['p10'] / 1e5:.2f} / {v['p50'] / 1e5:.2f} / {v['p90'] / 1e5:.2f} lakh, "
            f"placebo {'passed' if st['placebo']['passed'] else 'FAILED'}")
        return True
    say(f"no backtest for {site} yet: running the 12-month backtest (about 10 minutes, once) ...")
    r = subprocess.run([PY, str(ROOT / "tools" / "backtest_year.py"), "--site", site], cwd=ROOT, env=env)
    return r.returncode == 0


# ------------------------------------------------------------------------------------------------ 4-5. processes
class Procs:
    def __init__(self):
        self.p = []

    def start(self, name: str, args: list, env: dict, log: Path):
        log.parent.mkdir(parents=True, exist_ok=True)
        fh = open(log, "w", encoding="utf-8")
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        pr = subprocess.Popen([PY, *args], cwd=ROOT, env=env, stdout=fh, stderr=subprocess.STDOUT, creationflags=flags)
        self.p.append((name, pr, fh))
        say(f"{name} started (pid {pr.pid}, log {log.relative_to(ROOT)})")
        return pr

    def alive(self) -> list:
        return [(n, pr.poll()) for n, pr, _ in self.p if pr.poll() is not None]

    def stop(self):
        for name, pr, fh in reversed(self.p):
            if pr.poll() is None:
                pr.terminate()
                try:
                    pr.wait(8)
                except subprocess.TimeoutExpired:
                    pr.kill()
            fh.close()
            say(f"{name} stopped")


def start_all(a, env: dict, procs: Procs) -> dict:
    for port, what in ((a.port, "server"), (a.bms_port, "BMS simulator"), (a.ocpp_port, "OCPP central system")):
        if not free(port):
            raise SystemExit(f"port {port} ({what}) is already in use; stop the other program or pass another port")
    logs = ROOT / "var" / "hackathon_demo" / "logs"
    procs.start("Modbus TCP BMS simulator", ["tools/sim/bms_sim.py", "--port", str(a.bms_port), "--site", a.site,
                                             "--date", a.date, "--slot-seconds", str(a.slot_seconds),
                                             "--drop-seconds", "25"],                  # long enough for both watchdogs
                env, logs / "bms_sim.log")
    if not wait_port(a.bms_port, 60):
        raise SystemExit("the BMS simulator did not start; see var/hackathon_demo/logs/bms_sim.log")
    senv = dict(env, SURYASETU_DEVICE_MODE="CONTROLLED", SURYASETU_BMS_ADDR=f"127.0.0.1:{a.bms_port}",
                SURYASETU_OCPP_ADDR=f"127.0.0.1:{a.ocpp_port}")
    procs.start("SuryaSetu server", ["-m", "suryasetu.v3", "--port", str(a.port)], senv, logs / "server.log")
    if not wait_port(a.port, 120):
        raise SystemExit("the SuryaSetu server did not start; see var/hackathon_demo/logs/server.log")
    # the OCPP central system lives in the server and starts with the first device call
    urllib.request.urlopen(f"http://127.0.0.1:{a.port}/api/product/business/devices?site_id={a.site}&account=ACC-BIZ-DEMO",
                           timeout=60).read()
    if not wait_port(a.ocpp_port, 30):
        raise SystemExit("the OCPP central system did not open its port; see var/hackathon_demo/logs/server.log")
    procs.start("OCPP 1.6J charge-point simulator", ["tools/sim/ocpp_cp_sim.py", "--url", f"ws://127.0.0.1:{a.ocpp_port}",
                                                     "--site", a.site, "--date", a.date], env, logs / "ocpp_cp_sim.log")
    return senv


# ------------------------------------------------------------------------------------------------ --check
def _call(base: str, path: str, tok: str | None = None, method: str = "GET", body=None, params: str = ""):
    req = urllib.request.Request(f"{base}{path}{params}", method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {tok}"} if tok else {})})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def smoke(a) -> bool:
    base = f"http://127.0.0.1:{a.port}/api/product/business"
    q = f"?site_id={a.site}&date={a.date}"
    tok = _call(base, "/login", method="POST", body={"username": f"mall{a.site[-3:]}"})["token"]
    bill = _call(base, "/bill-check", tok, params=q)
    ref = bill["reference"]
    say(f"bill check: reference bill Rs {ref['total_inr']:,.2f} "
        f"({'matches the hand computation' if ref.get('matches_hand_computation') else 'MISMATCH'})")
    tm = _call(base, "/tomorrow", tok, params=q)
    stt = tm.get("status") or {}
    chk = stt.get("checks", [])
    say(f"tomorrow's plan: {len(tm.get('actions', []))} actions, {stt.get('status')}, "
        f"{sum(c['passed'] for c in chk)}/{len(chk)} checks passed (incl. the P90 demand guard)")
    recs = _call(base, "/approvals", tok, params=q)["recommendations"]
    pick = [r for r in recs if r["status"] == "proposed" and r.get("asset_type") in ("chiller", "ev_fleet")]
    for r in pick:
        _call(base, f"/approvals/{r['id']}/decision", tok, "POST", {"decision": "approve", "note": "demo check"}, q)
    out = _call(base, "/dispatch", tok, "POST", None, q)
    res = out.get("commands", [])
    for x in res:
        say(f"dispatch {x.get('asset_id')}: {x.get('status')}")
    dev = _call(base, "/devices", tok, params=q + "&limit=200")
    protos = sorted({ad["protocol"] for ad in dev["devices"]["adapters"] if ad["health"].get("ok")})
    say(f"devices: mode {dev['devices']['mode']}, online {protos}, {len(dev['log'])} protocol log lines")
    sv = _call(base, "/savings", tok, params=f"?site_id={a.site}")
    say(f"savings: run {sv['run_id']}, placebo {'passed' if sv['placebo']['passed'] else 'failed'}")
    ok = bool(pick) and len(res) >= len(pick) and all(x.get("status") == "executed" for x in res) \
        and dev["devices"]["mode"] == "CONTROLLED" and {"Modbus TCP", "OCPP 1.6J"} <= set(protos)
    if ok:
        # fail-safe, live: the building controller drops off the network while it holds the chiller schedule
        r = subprocess.run([PY, str(ROOT / "tools" / "sim" / "inject_fault.py"), "drop", "--port", str(a.bms_port)],
                           cwd=ROOT, capture_output=True, text=True)
        say(r.stdout.strip() or r.stderr.strip())
        ev, t = [], time.time() + 40
        while not ev and time.time() < t:
            time.sleep(1)
            ev = _call(base, "/devices", tok, params=q)["devices"].get("failsafe_events", [])
        if ev:
            say(f"fail-safe after {time.time() - t + 40:.0f} s: {ev[-1]['adapter']} lost ({ev[-1]['reason']}); "
                f"{', '.join(ev[-1]['assets'])} back on the baseline schedule; plan re-optimised without them")
            replanned, t2 = False, time.time() + 60                       # the re-plan runs off the watchdog thread
            while not replanned and time.time() < t2:
                au = _call(base, "/audit", tok, params=q).get("entries", [])
                replanned = any(e.get("action") == "failsafe_replan" for e in au)
                if not replanned:
                    time.sleep(1)
            say(f"audit: failsafe_replan {'recorded' if replanned else 'MISSING'}")
            ok = ok and replanned
        else:
            say("no fail-safe event within 40 s")
            ok = False
    say("CHECK PASSED" if ok else "CHECK FAILED")
    return ok


# ------------------------------------------------------------------------------------------------ main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", default="SITE-281")
    ap.add_argument("--date", default="2026-03-20", help="the day the simulators and 'Tomorrow's plan' show")
    ap.add_argument("--port", type=int, default=8097)
    ap.add_argument("--bms-port", type=int, default=5020)
    ap.add_argument("--ocpp-port", type=int, default=9000)
    ap.add_argument("--slot-seconds", type=float, default=2.0, help="wall seconds per simulated 15-minute slot")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--keep-state", action="store_true",
                    help="reuse var/product/business.db (default: a fresh database per launch, so every walkthrough "
                         "starts with today's recommendations still proposed)")
    ap.add_argument("--check", action="store_true", help="start everything, run one end-to-end API pass, then exit")
    a = ap.parse_args(argv)
    env = env_base()
    if not a.keep_state:
        db = ROOT / "var" / "hackathon_demo" / f"business-{time.strftime('%Y%m%d-%H%M%S')}.db"
        db.parent.mkdir(parents=True, exist_ok=True)
        env["SURYASETU_BUSINESS_DB"] = str(db)
    if not check_package(env):
        return 1
    check_tariff_order()
    if not ensure_weather(env) or not ensure_backtest(env, a.site):
        return 1
    procs = Procs()
    try:
        start_all(a, env, procs)
        url = f"http://127.0.0.1:{a.port}/#biz/billcheck"
        if a.check:
            time.sleep(3)
            return 0 if smoke(a) else 2
        say(f"ready: {url}")
        say(f"'Viewing as' on each real-proof screen switches between the demo account, mall{a.site[-3:]} (the "
            "operator: approves and dispatches) and admin (reads, controls nothing). Ctrl+C stops everything.")
        if not a.no_browser:
            webbrowser.open(url)
        while True:
            time.sleep(2)
            dead = procs.alive()
            if dead:
                say(f"stopped unexpectedly: {dead}; see var/hackathon_demo/logs/")
                return 3
    except KeyboardInterrupt:
        return 0
    except urllib.error.URLError as e:
        say(f"API call failed: {e}")
        return 2
    finally:
        procs.stop()


if __name__ == "__main__":
    sys.exit(main())
