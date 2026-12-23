"""
Unified energy data model (SQLite, standard library only).

Design rules
  * one row per entity, JSON columns only for type-specific parameters (asset params, tariff structures, reports)
  * every time-series value carries timestamp (UTC ISO), time zone, site, asset or meter, quantity, unit, value,
    source, quality flag and data class (MEASURED / ESTIMATED / USER_ENTERED / MODELLED / SIMULATED)
  * personally identifiable information lives in `customer_pii`, separate from analytics tables
  * the database file is local and git-ignored (var/platform.db by default; SURYASETU_PLATFORM_DB overrides)
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = Path(os.environ.get("SURYASETU_PLATFORM_DB", ROOT / "var" / "platform.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS organisations (id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL
  CHECK (kind IN ('platform','discom','sldc','customer_org')), parent_id TEXT, json TEXT);
CREATE TABLE IF NOT EXISTS network_units (id TEXT PRIMARY KEY, discom_id TEXT NOT NULL REFERENCES organisations(id),
  level TEXT NOT NULL CHECK (level IN ('circle','division','subdivision')), name TEXT NOT NULL, parent_id TEXT);
CREATE TABLE IF NOT EXISTS feeders (id TEXT PRIMARY KEY, unit_id TEXT NOT NULL REFERENCES network_units(id),
  name TEXT NOT NULL, voltage_kv REAL, rating_kw REAL);
CREATE TABLE IF NOT EXISTS transformers (id TEXT PRIMARY KEY, feeder_id TEXT NOT NULL REFERENCES feeders(id),
  name TEXT NOT NULL, rating_kva REAL NOT NULL CHECK (rating_kva > 0), power_factor REAL NOT NULL,
  operating_threshold_pct REAL NOT NULL DEFAULT 80, lat REAL, lon REAL, json TEXT);
CREATE TABLE IF NOT EXISTS tariffs (id TEXT PRIMARY KEY, state TEXT NOT NULL, category TEXT NOT NULL,
  name TEXT NOT NULL, json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS customers (id TEXT PRIMARY KEY, org_id TEXT REFERENCES organisations(id),
  discom_id TEXT REFERENCES organisations(id), segment TEXT NOT NULL CHECK (segment IN
  ('residential','commercial','industrial')), display_name TEXT NOT NULL, consumer_category TEXT,
  tariff_id TEXT REFERENCES tariffs(id), created_at REAL NOT NULL, demo INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS customer_pii (customer_id TEXT PRIMARY KEY REFERENCES customers(id),
  legal_name TEXT, phone TEXT, address TEXT, consumer_number TEXT);
CREATE TABLE IF NOT EXISTS sites (id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id),
  name TEXT NOT NULL, subtype TEXT, state TEXT, discom_area TEXT, lat REAL, lon REAL,
  transformer_id TEXT REFERENCES transformers(id), connection_kw REAL, contract_demand_kva REAL,
  smart_meter INTEGER NOT NULL DEFAULT 0, solar_status TEXT NOT NULL DEFAULT 'none'
  CHECK (solar_status IN ('none','existing','planned')), json TEXT);
CREATE TABLE IF NOT EXISTS meters (id TEXT PRIMARY KEY, site_id TEXT REFERENCES sites(id),
  transformer_id TEXT REFERENCES transformers(id), meter_no TEXT, kind TEXT NOT NULL CHECK (kind IN
  ('consumer','dt','feeder','submeter')), interval_min INTEGER NOT NULL DEFAULT 15, import_export INTEGER NOT NULL
  DEFAULT 0, protocol TEXT, connector_id TEXT);
CREATE TABLE IF NOT EXISTS assets (id TEXT PRIMARY KEY, site_id TEXT NOT NULL REFERENCES sites(id),
  kind TEXT NOT NULL, name TEXT NOT NULL, params TEXT NOT NULL, critical INTEGER NOT NULL DEFAULT 0,
  controllable INTEGER NOT NULL DEFAULT 0, controller TEXT, data_class TEXT NOT NULL DEFAULT 'USER_ENTERED',
  status TEXT NOT NULL DEFAULT 'active');
CREATE TABLE IF NOT EXISTS measurements (site_id TEXT, asset_id TEXT, meter_id TEXT, ts TEXT NOT NULL,
  tz TEXT NOT NULL, quantity TEXT NOT NULL, unit TEXT NOT NULL, value REAL, source TEXT NOT NULL,
  quality TEXT NOT NULL, data_class TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_meas ON measurements(site_id, quantity, ts);
CREATE TABLE IF NOT EXISTS weather (location TEXT NOT NULL, ts TEXT NOT NULL, ghi REAL, temp_c REAL,
  source TEXT NOT NULL, data_class TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forecasts (id TEXT PRIMARY KEY, scope TEXT NOT NULL, scope_id TEXT NOT NULL,
  kind TEXT NOT NULL, target_date TEXT NOT NULL, created_at REAL NOT NULL, model TEXT NOT NULL, json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS recommendations (id TEXT PRIMARY KEY, site_id TEXT NOT NULL REFERENCES sites(id),
  asset_id TEXT, target_date TEXT NOT NULL, created_at REAL NOT NULL, status TEXT NOT NULL CHECK (status IN
  ('proposed','approved','rejected','expired','scheduled','executed','failed','overridden','infeasible')),
  json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS approvals (id TEXT PRIMARY KEY, recommendation_id TEXT NOT NULL, user_id TEXT NOT NULL,
  decision TEXT NOT NULL CHECK (decision IN ('approve','reject')), mode TEXT NOT NULL, at REAL NOT NULL, note TEXT);
CREATE TABLE IF NOT EXISTS automation_rules (id TEXT PRIMARY KEY, site_id TEXT NOT NULL, asset_id TEXT NOT NULL,
  mode TEXT NOT NULL, json TEXT NOT NULL, valid_from REAL NOT NULL, valid_to REAL, status TEXT NOT NULL CHECK
  (status IN ('active','expired','revoked','suspended')), created_by TEXT NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS control_commands (id TEXT PRIMARY KEY, site_id TEXT NOT NULL, asset_id TEXT NOT NULL,
  recommendation_id TEXT, rule_id TEXT, created_at REAL NOT NULL, json TEXT NOT NULL, status TEXT NOT NULL,
  execution_mode TEXT NOT NULL CHECK (execution_mode IN ('simulation','hil','live')), attempts INTEGER NOT NULL
  DEFAULT 0, result TEXT);
CREATE TABLE IF NOT EXISTS flex_events (id TEXT PRIMARY KEY, transformer_id TEXT NOT NULL, requested_by TEXT NOT NULL,
  target_date TEXT NOT NULL, start_block INTEGER NOT NULL, end_block INTEGER NOT NULL, target_kw REAL NOT NULL,
  status TEXT NOT NULL, json TEXT, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS mv_records (id TEXT PRIMARY KEY, scope TEXT NOT NULL, scope_id TEXT NOT NULL,
  target_date TEXT NOT NULL, method TEXT NOT NULL, verified INTEGER NOT NULL, json TEXT NOT NULL, created_at REAL);
CREATE TABLE IF NOT EXISTS transactions (id TEXT PRIMARY KEY, customer_id TEXT NOT NULL, target_date TEXT NOT NULL,
  kind TEXT NOT NULL, amount_rs REAL NOT NULL, basis TEXT NOT NULL, verified INTEGER NOT NULL, created_at REAL);
CREATE TABLE IF NOT EXISTS consents (id TEXT PRIMARY KEY, customer_id TEXT NOT NULL, purpose TEXT NOT NULL,
  granted INTEGER NOT NULL, at REAL NOT NULL, expires REAL, actor TEXT);
CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, role TEXT NOT NULL,
  org_id TEXT, customer_id TEXT, pw_hash TEXT NOT NULL, salt TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
  demo INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS connectors (id TEXT PRIMARY KEY, kind TEXT NOT NULL, site_id TEXT, transformer_id TEXT,
  mode TEXT NOT NULL CHECK (mode IN ('mock','live')), status TEXT NOT NULL, last_seen REAL, json TEXT);
CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, actor TEXT NOT NULL,
  role TEXT, action TEXT NOT NULL, object TEXT, outcome TEXT NOT NULL, detail TEXT);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS api_keys (id TEXT PRIMARY KEY, name TEXT NOT NULL, org_id TEXT, scope TEXT NOT NULL,
  key_hash TEXT NOT NULL UNIQUE, created_by TEXT NOT NULL, created_at REAL NOT NULL, revoked_at REAL, last_used REAL);
"""
MIGRATIONS = (("measurements", "processing", "TEXT"),)      # V2: processing history (JSON list)

ENTITIES = ("organisations", "network_units", "feeders", "transformers", "tariffs", "customers", "customer_pii",
            "sites", "meters", "assets", "measurements", "weather", "forecasts", "recommendations", "approvals",
            "automation_rules", "control_commands", "flex_events", "mv_records", "transactions", "consents", "users",
            "api_keys",
            "sessions", "connectors", "audit_log", "settings")
JSON_COLS = {"json", "params", "result", "detail", "processing"}


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class DB:
    """Thin, thread-safe wrapper. JSON columns are encoded and decoded transparently."""

    def __init__(self, path: str | Path | None = None):
        self.path = str(path or DEFAULT_DB)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.lock = threading.RLock()
        with self.lock:
            self.conn.executescript(SCHEMA)
            for table, col, typ in MIGRATIONS:               # additive, idempotent: never drops or rewrites data
                have = {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})")}
                if col not in have:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
            self.conn.commit()

    # ------------------------------------------------------------------ generic access
    def insert(self, table: str, row: dict, replace: bool = False) -> dict:
        if table not in ENTITIES:
            raise ValueError(f"unknown table {table}")
        r = {k: (json.dumps(v) if k in JSON_COLS and not isinstance(v, str) and v is not None else v)
             for k, v in row.items()}
        cols = ", ".join(r)
        q = f"INSERT {'OR REPLACE ' if replace else ''}INTO {table} ({cols}) VALUES ({', '.join('?' * len(r))})"
        with self.lock:
            self.conn.execute(q, list(r.values()))
            self.conn.commit()
        return row

    def insert_many(self, table: str, rows: list[dict]):
        if not rows:
            return
        if table not in ENTITIES:
            raise ValueError(table)
        cols = list(rows[0])
        q = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
        with self.lock:
            self.conn.executemany(q, [[(json.dumps(r[c]) if c in JSON_COLS and not isinstance(r[c], str)
                                        and r[c] is not None else r[c]) for c in cols] for r in rows])
            self.conn.commit()

    def update(self, table: str, key: str, value, **fields):
        if table not in ENTITIES:
            raise ValueError(table)
        f = {k: (json.dumps(v) if k in JSON_COLS and not isinstance(v, str) and v is not None else v)
             for k, v in fields.items()}
        with self.lock:
            self.conn.execute(f"UPDATE {table} SET {', '.join(k + ' = ?' for k in f)} WHERE {key} = ?",
                              [*f.values(), value])
            self.conn.commit()

    def query(self, sql: str, args=()) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(sql, args).fetchall()
        return [self._decode(dict(r)) for r in rows]

    def one(self, sql: str, args=()):
        r = self.query(sql, args)
        return r[0] if r else None

    def get(self, table: str, id_: str, key: str = "id"):
        if table not in ENTITIES:
            raise ValueError(table)
        return self.one(f"SELECT * FROM {table} WHERE {key} = ?", (id_,))

    def execute(self, sql: str, args=()):
        with self.lock:
            self.conn.execute(sql, args)
            self.conn.commit()

    @staticmethod
    def _decode(r: dict) -> dict:
        for k in JSON_COLS & set(r):
            if isinstance(r[k], str) and r[k][:1] in "{[":
                try:
                    r[k] = json.loads(r[k])
                except json.JSONDecodeError:
                    pass
        return r

    # ------------------------------------------------------------------ audit
    def audit(self, actor: str, action: str, obj: str | None, outcome: str, role: str | None = None, **detail):
        self.insert("audit_log", dict(at=time.time(), actor=actor, role=role, action=action, object=obj,
                                      outcome=outcome, detail=detail or None))

    def setting(self, key: str, default=None):
        r = self.one("SELECT value FROM settings WHERE key = ?", (key,))
        return r["value"] if r else default

    def set_setting(self, key: str, value: str):
        self.insert("settings", dict(key=key, value=value), replace=True)

    def counts(self) -> dict:
        return {t: self.one(f"SELECT COUNT(*) AS n FROM {t}")["n"] for t in ENTITIES}
