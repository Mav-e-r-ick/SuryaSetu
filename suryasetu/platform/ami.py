"""AMI / HES / MDMS integration (V2): the authorised-data path into SuryaSetu.

Indian AMI path (CEA AMI functional requirements 2016; CEA "Guidelines for Standardization and Interoperability in
AMI Systems ... between Smart Meter, HES and MDM", Jan 2025):

    smart meter --(RF mesh / PLC via DCU, or cellular direct)--> HES --(IEC 61968-9 / CIM-style interface)--> MDMS
               --> DISCOM billing and operational systems --> authorised third-party applications (SuryaSetu)

SuryaSetu does NOT talk to meters or the HES and does not replace the MDMS. It ingests an authorised MDMS export
(REST pull, file / SFTP batch, or event push - whichever the DISCOM or AMISP agrees), with VEE status as delivered.

Modes (shown in the interface):
  A  REAL INTEGRATION   authorised live interface or approved data transfer. NOT configured in this build.
  B  DEMONSTRATION      labelled local files generated from the platform's own aggregate data. Active.

Rules: original rows are preserved in the processing history; missing intervals stay missing (a gap of <= 4 intervals
may be interpolated and is then flagged ESTIMATED); unknown meters are mapping errors, never guessed; synthetic values
are never substituted for missing real data.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import time

import numpy as np
import pandas as pd

from .db import DB, new_id
from .quality import check

MODE = "B"                      # A requires an agreement, credentials and a verified endpoint; none exist here
FIELDS = ("consumer_id", "meter_id", "interval_start", "interval_min", "import_kwh", "export_kwh", "voltage_v",
          "current_a", "demand_kw", "power_factor", "vee_status", "event_code")
REQUIRED = ("meter_id", "interval_start", "interval_min", "import_kwh")
VEE = ("VALID", "ESTIMATED", "EDITED", "MISSING")
CONTRACT = dict(
    direction="read", interface="authorised MDMS export: REST (paged JSON), SFTP/HTTPS batch file, or event push",
    standard="IEC 61968-9 (meter reading) message content; CEA AMI interoperability guidelines (Jan 2025); meters "
             "IS 16444 / IS 15959 at the HES (not reached by SuryaSetu)",
    payload=", ".join(FIELDS), optional=("export_kwh", "voltage_v", "current_a", "demand_kw", "power_factor",
                                         "event_code", "consumer_id"),
    note="Not every meter provides every field; absent optional fields are stored as absent, never inferred.",
    fallback="missing intervals flagged MISSING; site forecasts fall back to the last valid history with low "
             "confidence; no synthetic fill")


def health(db: DB) -> dict:
    c = db.one("SELECT * FROM connectors WHERE id = 'con_mdms'")
    j = (c or {}).get("json") or {}
    return dict(mode=MODE, mode_label="B - DEMONSTRATION (labelled local files; no live MDMS connected)",
                connector=c and dict(id=c["id"], status=c["status"], last_seen=c["last_seen"]),
                last_successful_reading=j.get("last_interval"), latency_h=j.get("latency_h"),
                missing_interval_pct=j.get("missing_pct"), authentication=j.get("auth", "not applicable (mode B file)"),
                mapping_errors=j.get("mapping_errors", []), devices_reporting=j.get("meters_ok"),
                error_log=j.get("errors", [])[-20:], last_batch=j.get("last_batch"), contract=CONTRACT)


def sample_export(db: DB, site_id: str = "sit_meena", days: int = 3) -> str:
    """A labelled DEMONSTRATION MDMS export for one mapped meter, plus an unmapped meter and realistic defects
    (a 30-minute gap, a VEE-estimated interval, a duplicate row). Built from the site's own history (SCALED_REAL /
    SYNTHETIC) - it is not real meter data."""
    from . import service as SV
    m = db.one("SELECT * FROM meters WHERE site_id = ?", (site_id,))
    H = SV.history(db, site_id)
    day0 = SV.target_day(db) - pd.Timedelta(days=days)
    rows = []
    for d in range(days):
        prof = np.nan_to_num(H[-days + d]) if H.shape[0] >= days else np.full(96, 0.4)
        for b in range(96):
            if d == 1 and b in (40, 41):
                continue                                         # gap: two missing intervals
            ts = (day0 + pd.Timedelta(days=d, minutes=15 * b)).strftime("%Y-%m-%dT%H:%M:%S+05:30")
            kw = float(prof[b])
            rows.append(dict(consumer_id=f"CN-{site_id[-5:].upper()}", meter_id=m["meter_no"], interval_start=ts,
                             interval_min=15, import_kwh=round(max(kw, 0) / 4, 4),
                             export_kwh=round(max(-kw, 0) / 4, 4), voltage_v=round(230 + 6 * np.sin(b / 9), 1),
                             current_a="", demand_kw=round(max(kw, 0), 3), power_factor="",
                             vee_status="ESTIMATED" if (d == 2 and b == 60) else "VALID", event_code=""))
    rows.append(dict(rows[10]))                                  # duplicate row
    rows.append(dict(rows[5], meter_id="SM-UNKNOWN-01", consumer_id="CN-UNKNOWN"))
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(rows)
    return "# DEMONSTRATION MDMS export (mode B) - generated, not real meter data\n" + out.getvalue()


def ingest(db: DB, text: str, actor: str, source: str = "mdms_export_demo") -> dict:
    """Validate and store an MDMS interval export. Returns a per-meter report; never raises on data defects."""
    t0 = time.time()
    body = "\n".join(l for l in text.splitlines() if not l.startswith("#"))
    digest = hashlib.sha256(text.encode()).hexdigest()[:16]
    try:
        df = pd.read_csv(io.StringIO(body), dtype=str)
    except Exception as e:
        return _fail(db, actor, f"unreadable export: {e}")
    missing_cols = [c for c in REQUIRED if c not in df.columns]
    if missing_cols:
        return _fail(db, actor, f"missing required columns: {missing_cols}")
    meters = {m["meter_no"]: m for m in db.query("SELECT * FROM meters WHERE meter_no IS NOT NULL")}
    mapping_errors, per_meter, errors = [], [], []
    for mid, g in df.groupby("meter_id"):
        m = meters.get(mid)
        if m is None or not m["site_id"]:
            mapping_errors.append(dict(meter_id=mid, rows=int(len(g)), reason="meter not mapped to any site"))
            continue
        if set(g["interval_min"].dropna().astype(str)) - {"15"}:
            errors.append(f"{mid}: non-15-minute intervals rejected")
            continue
        imp = pd.to_numeric(g["import_kwh"], errors="coerce")
        exp_ = pd.to_numeric(g.get("export_kwh", pd.Series(0, index=g.index)), errors="coerce").fillna(0.0)
        vee = g.get("vee_status", pd.Series("VALID", index=g.index)).fillna("VALID").str.upper()
        bad_vee = sorted(set(vee) - set(VEE))
        net_kwh = imp - exp_
        net_kwh[vee == "MISSING"] = np.nan
        frame = pd.DataFrame(dict(ts=pd.to_datetime(g["interval_start"], errors="coerce", utc=True)
                                  .dt.tz_convert("Asia/Kolkata").dt.tz_localize(None), value=net_kwh.values * 4.0))
        q = check(frame, quantity="consumption_kw", unit="kW", interval_min=15, allow_negative=True,
                  max_kw=2 * float((db.get("sites", m["site_id"]) or {}).get("connection_kw") or 10))
        rep, ser = q["report"], q["series"]
        vee_by_ts = {pd.Timestamp(t).strftime("%Y-%m-%dT%H:%M:%S"): v for t, v in zip(frame["ts"], vee) if not pd.isna(t)}
        rows = []
        for _, r in ser.iterrows():
            key = pd.Timestamp(r["ts"]).strftime("%Y-%m-%dT%H:%M:%S")
            v_ = vee_by_ts.get(key, "ABSENT")
            flag = "ESTIMATED" if (v_ in ("ESTIMATED", "EDITED") and r["quality"] == "GOOD") else r["quality"]
            hist = [f"mdms:{source}:{digest}", f"vee:{v_}", "kWh/interval -> kW", f"quality:{flag}"]
            rows.append(dict(site_id=m["site_id"], asset_id=None, meter_id=m["id"],
                             ts=key, tz="Asia/Kolkata",
                             quantity="consumption_kw", unit="kW",
                             value=None if pd.isna(r["value"]) else float(r["value"]),
                             source=f"MDMS export ({'demo file, mode B' if MODE == 'B' else 'authorised interface'})",
                             quality=flag,
                             data_class="SYNTHETIC" if MODE == "B" else ("MEASURED" if flag == "GOOD"
                                                                         else "ESTIMATED"),
                             processing=hist))
        if rows:
            db.execute("DELETE FROM measurements WHERE meter_id = ? AND quantity = 'consumption_kw' AND ts >= ? "
                       "AND ts <= ?", (m["id"], rows[0]["ts"], rows[-1]["ts"]))
            db.insert_many("measurements", rows)
        flags = {}
        for r_ in rows:
            flags[r_["quality"]] = flags.get(r_["quality"], 0) + 1
        per_meter.append(dict(meter_id=mid, site_id=m["site_id"], rows_in=int(len(g)), stored=len(rows),
                              completeness_pct=rep["completeness_pct"], flags=flags, issues=rep["issues"],
                              vee_counts={k: int(v) for k, v in vee.value_counts().items()}, bad_vee=bad_vee,
                              optional_fields_present=[c for c in CONTRACT["optional"] if c in g.columns and
                                                       g[c].fillna("").astype(str).str.len().gt(0).any()]))
    ts_all = pd.to_datetime(df["interval_start"], errors="coerce", utc=True)
    last = ts_all.max()
    miss = [100 - p["completeness_pct"] for p in per_meter]
    status = "online" if per_meter and not errors else ("degraded" if per_meter else "error")
    j = dict(last_interval=None if pd.isna(last) else last.tz_convert("Asia/Kolkata").isoformat(),
             latency_h=None if pd.isna(last) else round((pd.Timestamp.now(tz="UTC") - last).total_seconds() / 3600, 1),
             missing_pct=round(float(np.mean(miss)), 2) if miss else None, mapping_errors=mapping_errors,
             meters_ok=len(per_meter), errors=errors, auth="not applicable (mode B file)", last_batch=digest)
    db.insert("connectors", dict(id="con_mdms", kind="mdms", site_id=None, transformer_id=None, mode="mock",
                                 status=status, last_seen=time.time(), json=j), replace=True)
    db.audit(actor, "mdms_ingest", digest, status, meters=len(per_meter), mapping_errors=len(mapping_errors))
    return dict(status=status, mode=MODE, batch=digest, meters=per_meter, mapping_errors=mapping_errors,
                errors=errors, runtime_s=round(time.time() - t0, 2),
                note="Mode B demonstration file: rows are stored as SYNTHETIC, never as real measured data.")


def _fail(db, actor, msg):
    db.insert("connectors", dict(id="con_mdms", kind="mdms", site_id=None, transformer_id=None, mode="mock",
                                 status="error", last_seen=time.time(), json=dict(errors=[msg])), replace=True)
    db.audit(actor, "mdms_ingest", None, "error", reason=msg)
    return dict(status="error", errors=[msg], meters=[], mapping_errors=[])
