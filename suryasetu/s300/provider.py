"""
Data providers for SuryaSetu.

  Surya300Provider  read-only access to the Surya300 data foundation (hypothetical Surya Nagar 300 network):
                    DuckDB for queries, Parquet for the annual volume set. Nothing is written to the package.
  LegacyProvider    describes the earlier demonstration network (Final full-site city, V3.2 SS-A network);
                    its data stays where it is and is served by the existing V3 routes.

Configuration
  SURYASETU_DATA_ROOT  folder that contains manifest.json, config.json and S300-28-balanced/ (absolute, or relative
                       to the current directory or to the repository). If unset, a few conventional locations are
                       tried (see candidates()) and a one-line file surya300_path.txt in the repository root.
  SURYASETU_PROVIDER   "surya300" (default) or "legacy": the network the product opens on.
  SURYASETU_S300_RUN   S300-28-balanced (default, primary) or S300-7-balanced (development).

If the package is missing or incomplete, every Surya300 call raises DataUnavailable with the reason. The application
shows that reason; it never substitutes values from the legacy network.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
VAR = REPO / "var" / "s300"
PRIMARY_RUN = "S300-28-balanced"
DEV_RUN = "S300-7-balanced"
ANNUAL = "S300-365-balanced"
REQUIRED = ["manifest.json", "config.json", "README.md", "DATA.md", "METHODS.md"]
RUN_REQUIRED = ["suryasetu.duckdb", "validation.json", "checks.json"]


class DataUnavailable(RuntimeError):
    """The Surya300 package is missing, incomplete or unreadable."""


def provider_default() -> str:
    v = (os.environ.get("SURYASETU_PROVIDER") or "surya300").strip().lower()
    return v if v in ("surya300", "legacy") else "surya300"


def candidates() -> list[Path]:
    out = []
    env = os.environ.get("SURYASETU_DATA_ROOT")
    if env:
        p = Path(env).expanduser()
        out += [p] if p.is_absolute() else [Path.cwd() / p, REPO / p]
        return out
    f = REPO / "surya300_path.txt"
    if f.exists():
        t = f.read_text(encoding="utf-8-sig").strip().strip('"')
        if t:
            p = Path(t).expanduser()
            out.append(p if p.is_absolute() else REPO / p)
    out += [REPO / "data" / "surya300", REPO / "data" / "Surya300", REPO.parent / "Surya300",
            REPO.parent / "02_DATA_FOUNDATION" / "Surya300", REPO.parent.parent / "02_DATA_FOUNDATION" / "Surya300"]
    return out


def resolve_root() -> Path:
    tried = candidates()
    for p in tried:
        if (p / "manifest.json").exists() and (p / PRIMARY_RUN).is_dir():
            return p.resolve()
    how = ("SURYASETU_DATA_ROOT=" + os.environ["SURYASETU_DATA_ROOT"]) if os.environ.get("SURYASETU_DATA_ROOT") else \
        "SURYASETU_DATA_ROOT is not set"
    raise DataUnavailable(f"Surya300 data package not found ({how}). Looked in: " +
                          "; ".join(str(p) for p in tried) + ". Set SURYASETU_DATA_ROOT to the Surya300 folder "
                          "(the one containing manifest.json and S300-28-balanced).")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Surya300Provider:
    """Read-only Surya300 access. One DuckDB connection; each thread queries through its own cursor."""

    def __init__(self, root: Path | None = None, run: str | None = None):
        self.root = Path(root).resolve() if root else resolve_root()
        self.run_id = run or os.environ.get("SURYASETU_S300_RUN") or PRIMARY_RUN
        self.dir = self.root / self.run_id
        missing = [n for n in REQUIRED if not (self.root / n).exists()] + \
                  [f"{self.run_id}/{n}" for n in RUN_REQUIRED if not (self.dir / n).exists()]
        if missing:
            raise DataUnavailable(f"Surya300 package at {self.root} is incomplete: missing " + ", ".join(missing) +
                                  (". If only database_parts/ is present, reassemble suryasetu.duckdb as described in "
                                   "database_parts/REASSEMBLE.md." if any("duckdb" in m for m in missing) else ""))
        try:
            import duckdb
        except ImportError as e:
            raise DataUnavailable("The duckdb package is not installed (pip install -r requirements.txt).") from e
        try:
            self._con = duckdb.connect(str(self.dir / "suryasetu.duckdb"), read_only=True)
            found = self._con.execute("select distinct run_id from site_master").fetchall()
        except Exception as e:  # noqa: BLE001 - surface the reason to the user
            raise DataUnavailable(f"Cannot open {self.dir / 'suryasetu.duckdb'} read-only: {e}") from e
        if [r[0] for r in found] != [self.run_id]:
            raise DataUnavailable(f"Database run_id {found} does not match folder {self.run_id}")
        self.config = json.loads((self.root / "config.json").read_text(encoding="utf-8-sig"))
        self.manifest = json.loads((self.root / "manifest.json").read_text(encoding="utf-8-sig"))
        self.validation = json.loads((self.dir / "validation.json").read_text(encoding="utf-8-sig"))
        self.checks = json.loads((self.dir / "checks.json").read_text(encoding="utf-8-sig"))
        self._local = threading.local()
        self._lock = threading.Lock()
        self._cache: dict = {}
        self._verify = dict(state="not started")

    # ------------------------------------------------------------------ connection
    def cur(self):
        c = getattr(self._local, "cur", None)
        if c is None:
            c = self._local.cur = self._con.cursor()
        return c

    def df(self, sql: str, params=None) -> pd.DataFrame:
        return self.cur().execute(sql, params or []).df()

    def rows(self, sql: str, params=None):
        return self.cur().execute(sql, params or []).fetchall()

    def cached(self, key, fn):
        with self._lock:
            if key in self._cache:
                return self._cache[key]
        v = fn()
        with self._lock:
            self._cache[key] = v
        return v

    # ------------------------------------------------------------------ status and integrity
    def start_verification(self):
        """SHA-256 of the run's files against manifest.json, once, in a background thread; cached by size+mtime."""
        with self._lock:
            if self._verify["state"] != "not started":
                return
            self._verify = dict(state="running", started=time.time())
        threading.Thread(target=self._verify_files, daemon=True).start()

    def _verify_files(self):
        entries = [m for m in self.manifest if m["file"].startswith(self.run_id + "/")]
        VAR.mkdir(parents=True, exist_ok=True)
        cache_file = VAR / "verify_cache.json"
        try:
            cache = json.loads(cache_file.read_text(encoding="utf-8")) if cache_file.exists() else {}
        except ValueError:
            cache = {}
        bad, missing, ok = [], [], 0
        for m in entries:
            p = self.root / m["file"]
            if not p.exists():
                missing.append(m["file"]); continue
            st = p.stat()
            key = f"{p}|{st.st_size}|{int(st.st_mtime)}"
            h = cache.get(key) or _sha256(p)
            cache[key] = h
            if h == m["sha256"] and st.st_size == m["bytes"]:
                ok += 1
            else:
                bad.append(m["file"])
        try:
            cache_file.write_text(json.dumps(cache), encoding="utf-8")
        except OSError:
            pass
        with self._lock:
            self._verify = dict(state="verified" if not bad and not missing else "mismatch", files=len(entries), ok=ok,
                                mismatched=bad, missing=missing, seconds=round(time.time() - self._verify["started"], 2))

    def status(self) -> dict:
        self.start_verification()
        n = self.rows("select count(*) from meter_intervals")[0][0]
        days = self.rows("select min(ts), max(ts) from meter_intervals")[0]
        return dict(available=True, provider="surya300", root=str(self.root), run_id=self.run_id,
                    package_version=self.config.get("version"), seed=self.config.get("seed"),
                    period=dict(start=str(days[0])[:10], end=str(days[1])[:10], timezone="IST (UTC+05:30)",
                                interval="15 min, interval start"),
                    meter_rows=n, validation=self.validation, checks=self.checks, integrity=dict(self._verify),
                    manifest_files=len(self.manifest), annual_available=(self.root / ANNUAL).is_dir(),
                    dev_available=(self.root / DEV_RUN / "suryasetu.duckdb").exists(),
                    read_only=True, provenance="HYPOTHETICAL / SYNTHETIC / MODELLED / ASSUMED / SIMULATED. "
                    "No measured, anonymised-source or verified-delivery rows.")

    # ------------------------------------------------------------------ masters (cached)
    def sites(self) -> pd.DataFrame:
        def f():
            s = self.df("""select s.*, p.substation_id, p.receiving_id, p.division_id, p.circle_id, p.discom_id,
                p.region, p.city, p.meter_role, v.pv_id, v.dc_kwp, v.ac_kw, v.export_limit_kw, v.modules, v.status pv_status
                from site_master s join supply_points p using(site_id, run_id) left join pv_installations v using(site_id, run_id)
                order by site_id""")
            s["dc_kwp"] = s["dc_kwp"].fillna(0.0); s["ac_kw"] = s["ac_kw"].fillna(0.0)
            s["export_limit_kw"] = s["export_limit_kw"].fillna(0.0)
            return s
        return self.cached("sites", f)

    def network(self) -> pd.DataFrame:
        return self.cached("network", lambda: self.df("select * from network order by node_id"))

    def equipment(self, site_id: str | None = None) -> pd.DataFrame:
        e = self.cached("equipment", lambda: self.df("select * from operating_envelope order by site_id, asset_id"))
        return e if site_id is None else e[e.site_id == site_id]

    def table(self, name: str, order: str | None = None) -> pd.DataFrame:
        safe = {"stress", "line_review", "maintenance", "work_orders", "thermal_comparison", "model_trials", "performance",
                "hourly_shape", "temporal_statistics", "plant_transformers", "plant_costs", "asset_register", "bills",
                "economics", "fallback_review", "virtual_battery", "pv_design", "cash_flow"}
        if name not in safe:
            raise KeyError(name)
        return self.cached(("t", name), lambda: self.df(f"select * from {name}" + (f" order by {order}" if order else "")))

    def dates(self) -> list[str]:
        return self.cached("dates", lambda: [str(r[0]) for r in self.rows(
            "select distinct cast(ts as date) d from weather order by d")])

    def check_date(self, date: str) -> str:
        if date not in self.dates():
            raise ValueError(f"{date} is outside the Surya300 period {self.dates()[0]} to {self.dates()[-1]}")
        return date

    # ------------------------------------------------------------------ interval reads (filtered, selected columns)
    def site_day(self, site_id: str, date: str) -> pd.DataFrame:
        self.check_date(date)
        d = self.df("""select ts, interval_end, issue, load_kw, coordinated_kw, pv_kw, baseline_grid_kw, grid_kw, import_kwh,
              export_kwh, charge_kw, discharge_kw, soc_kwh, curtailed_kw, price_inr, d10, d50, d90, pv10, pv50, pv90,
              theoretical_kw, technical_kw, approved_kw, selected_kw, scheduled_kw, delivered_kw, rebound_kw, verified_kw,
              uncommitted_kw, planned_rebound_kw, demand_reserve_kw, solar_reserve_kw, grid_spare_kw
            from customer_plan where run_id=? and site_id=? and ts >= cast(? as timestamp) and ts < cast(? as timestamp) + interval 1 day
            order by ts""", [self.run_id, site_id, date, date])
        if len(d) != 96:
            raise ValueError(f"no complete simulated day for {site_id} on {date}")
        return d

    def node_day_stored(self, node_id: str, date: str) -> pd.DataFrame:
        self.check_date(date)
        d = self.df("""select n.*, f.demand_kw forecast_gross_kw, f.solar_kw forecast_pv_kw, t.temp_c, t.coordinated_proxy_c,
              t.baseline_proxy_c from node_intervals n join forecast_totals f using(run_id, node_id, ts)
              left join thermal_screen t using(run_id, node_id, ts)
            where n.run_id=? and n.node_id=? and n.ts >= cast(? as timestamp) and n.ts < cast(? as timestamp) + interval 1 day
            order by n.ts""", [self.run_id, node_id, date, date])
        if len(d) != 96:
            raise ValueError(f"no complete simulated day for {node_id} on {date}")
        return d

    def weather_day(self, date: str) -> pd.DataFrame:
        self.check_date(date)
        return self.df("""select * from weather where ts >= cast(? as timestamp) and ts < cast(? as timestamp) + interval 1 day
                          order by ts""", [date, date])

    def weather(self) -> pd.DataFrame:
        return self.cached("weather", lambda: self.df("select * from weather order by ts"))

    def plant_day(self, date: str) -> dict:
        self.check_date(date)
        lo = [date, date]
        pb = self.df("""select * from plant_schedule where ts >= cast(? as timestamp) and ts < cast(? as timestamp) + interval 1 day
                        order by ts""", lo)
        pc = self.df("""select ts, circuit, kw, kva from plant_circuits where ts >= cast(? as timestamp)
                        and ts < cast(? as timestamp) + interval 1 day order by ts, circuit""", lo)
        es = self.df("""select ts, asset_id, baseline_kw, planned_kw, simulated_kw from equipment_schedule where site_id='SITE-300'
                        and ts >= cast(? as timestamp) and ts < cast(? as timestamp) + interval 1 day order by ts""", lo)
        cost = self.df("select * from plant_costs where production_day = cast(? as date)", [date])
        return dict(balance=pb, circuits=pc, packing_job=es, costs=cost)

    def arrays(self) -> dict:
        """Inputs for the scenario engine: 8 interval arrays (T x 300, float64, ~52 MB) loaded on first use only."""
        def f():
            n = len(self.sites())
            def a(t, col):
                return self.cur().execute(f"select {col} from {t} order by ts, site_id").fetchnumpy()[col].reshape(-1, n)
            out = dict(load=a("meter_intervals", "load_kw"), pv=a("meter_intervals", "pv_kw"),
                       b=a("flexibility", "theoretical_kw"), q=a("day_ahead", "d50"), fc=a("day_ahead", "pv50"))
            out["ts"] = self.weather().ts.to_numpy()
            return out
        return self.cached("arrays", f)

    def stored(self, table: str, col: str) -> np.ndarray:
        """A stored interval column as T x 300 (used to prove the engine reproduces the persisted run)."""
        n = len(self.sites())
        return self.cur().execute(f"select {col} from {table} order by ts, site_id").fetchnumpy()[col].reshape(-1, n)

    # ------------------------------------------------------------------ stored batch comparisons (offline, by scripts/batch.py)
    def stored_batch(self, which: str = "all") -> dict:
        d = self.root / ("batch-" + which)
        if which not in ("all", "SITE-300") or not d.is_dir():
            raise DataUnavailable(f"stored batch folder batch-{which} not found")
        return dict(comparison=pd.read_csv(d / "comparison.csv"), nodes=pd.read_csv(d / "nodes.csv"),
                    financial=pd.read_csv(d / "financial.csv"))

    def annual_site(self, site_id: str) -> pd.DataFrame:
        """One site's 15-minute meter series from the one-year volume set (ts, load_kw, pv_kw; SYNTHETIC, read-only).
        The set resets weather residuals, storage and forecast history every fortnight: use it as a pool of synthetic
        days, never as one continuous year."""
        def f():
            d = self.root / ANNUAL
            if not list(d.glob("part_*.parquet")):
                raise DataUnavailable("annual volume set S300-365-balanced not present")
            import duckdb
            con = duckdb.connect()
            try:
                return con.execute(f"select ts, load_kw, pv_kw from read_parquet('{(d / 'part_*.parquet').as_posix()}') "
                                   "where site_id = ? order by ts", [site_id]).df()
            finally:
                con.close()
        return self.cached(("annual_site", site_id), f)

    def annual_scan(self) -> dict:
        """Optional performance check on the one-year volume set (27 Parquet parts); never the operational dataset."""
        d = self.root / ANNUAL
        parts = sorted(d.glob("part_*.parquet"))
        if not parts:
            raise DataUnavailable("annual volume set S300-365-balanced not present")
        import duckdb
        t0 = time.time()
        con = duckdb.connect()
        total = con.execute(f"select count(*) from read_parquet('{(d / 'part_*.parquet').as_posix()}')").fetchone()[0]
        t1 = time.time()
        one = con.execute(f"select count(*), count(distinct site_id), min(ts), max(ts) from read_parquet('{parts[0].as_posix()}')").fetchone()
        t2 = time.time()
        con.close()
        val = json.loads((d / "validation.json").read_text(encoding="utf-8")) if (d / "validation.json").exists() else {}
        return dict(parts=len(parts), rows=int(total), count_seconds=round(t1 - t0, 3), first_part=dict(
            rows=int(one[0]), sites=int(one[1]), start=str(one[2]), end=str(one[3]), seconds=round(t2 - t1, 3)),
            validation=val, note="Volume stress test only: residuals, storage and forecast history reset at each "
                                 "batch boundary. Not a continuous annual forecasting validation.")


class LegacyProvider:
    """The earlier demonstration network (served by the existing V3 routes; listed here for the provider switch)."""
    provider = "legacy"

    def status(self) -> dict:
        ext = REPO / "data" / "external"
        return dict(available=True, provider="legacy", networks=[
            dict(id="fullsite", title="Full-site planning network (Final, synthetic city on 84 CEEW meters)"),
            dict(id="v32", title="V3.2 demonstration network SS-A (DT-01..03, mall HT, cement HT)")],
            public_data_downloaded=(ext / "MYTH-09_IEMS_CC").exists(),
            note="Legacy data is read by the existing routes and is never mixed into Surya300 results.")


_PROVIDER: Surya300Provider | None = None
_ERROR: str | None = None
_PLOCK = threading.Lock()


def get() -> Surya300Provider:
    """The process-wide Surya300 provider, or DataUnavailable with the reason (retried on every call until it works)."""
    global _PROVIDER, _ERROR
    with _PLOCK:
        if _PROVIDER is None:
            try:
                _PROVIDER = Surya300Provider()
                _ERROR = None
            except DataUnavailable as e:
                _ERROR = str(e)
                raise
        return _PROVIDER


def reset():
    global _PROVIDER
    with _PLOCK:
        _PROVIDER = None


def status() -> dict:
    try:
        s = get().status()
    except DataUnavailable as e:
        s = dict(available=False, provider="surya300", error=str(e))
    s["default_provider"] = provider_default()
    s["legacy"] = LegacyProvider().status()
    return s
