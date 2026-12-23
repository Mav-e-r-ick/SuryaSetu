"""Multi-transformer DISCOM intelligence (V2).

Hierarchy: DISCOM -> circle -> division -> subdivision -> feeder -> distribution transformer -> participating
consumers. Two feeders are shown, each computed by an existing engine and never by this module:

  F-1  DT-01 (160 kVA, 150 households modelled from 84 real meters): the 22-step platform demonstration
       (results/platform/demo_summary.json, engine simulate.run_day).
  F-2  three DTs of 250 / 160 / 100 kVA with a shared 11 kV head limit of 331.5 kVA: the Stage 4A/4B feeder engine
       (feeder.Network, feeder_opt.chain_feeder) run by tools/platform_feeder.py
       (results/platform/feeder_fdr2.json).

This module only reads those results, ranks risk, aggregates and reports. Feeder aggregation uses the engine's
coincident head series, never the sum of transformer peaks. Active-power accounting only (no voltage or losses).
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import numpy as np

from .db import DB

ROOT = Path(__file__).resolve().parents[2]
FEEDER_FILE = ROOT / "results" / "platform" / "feeder_fdr2.json"
DT_H = 0.25
LABEL_F1 = ("MODELLED / SIMULATED: 150 households modelled from 84 real CEEW meters (2020); devices, PV and EVs "
            "modelled; execution and delivery simulated (platform demonstration)")


def feeder2() -> dict | None:
    return json.loads(FEEDER_FILE.read_text(encoding="utf-8")) if FEEDER_FILE.exists() else None


def seed_feeder2(db: DB) -> int:
    """Register feeder F-2 and its three DTs (idempotent). Returns the number of DTs registered."""
    f = feeder2()
    if f is None:
        return 0
    db.insert("feeders", dict(id="fd_f2", unit_id="nu_subdiv", name="Feeder F-2 (11 kV, shared head limit)",
                              voltage_kv=f["feeder"]["voltage_kv"], rating_kw=f["feeder"]["head_limit_kw"]),
              replace=True)
    for i, (tid, t) in enumerate(f["transformers"].items()):
        db.insert("transformers", dict(id=f"dt_f2_{i + 1:02d}", feeder_id="fd_f2", name=f"F2-{tid}",
                                       rating_kva=t["rating_kva"], power_factor=t["power_factor"],
                                       operating_threshold_pct=80.0, lat=27.49 + 0.004 * (i + 1),
                                       lon=77.67 + 0.006 * (i + 1),
                                       json=dict(engine_id=tid, branch=t["branch"], households=t["homes"],
                                                 modelled=True, source="Stage 4A/4B feeder engine")), replace=True)
    return len(f["transformers"])


def _risk(peak_pct, n80, hotspot, p90_pct, flex_kwh):
    """Transparent screening score (0-100); weights are a project convention, not a standard."""
    s = (0.4 * min(peak_pct, 130) / 130 + 0.2 * min(n80, 16) / 16 + 0.25 * min(max(hotspot - 70, 0), 50) / 50
         + 0.15 * min(p90_pct, 130) / 130) * 100
    return dict(score=round(s, 1), band="high" if s >= 60 else "medium" if s >= 40 else "low",
                basis="0.40 x peak loading + 0.20 x intervals above 80 % + 0.25 x hot-spot above 70 degC + 0.15 x "
                      "forecast peak loading (P90 where available, else persistence) (project screening convention, not a standard)", flex_kwh=flex_kwh)


def transformers(db: DB, summary: dict, strategy: str = "E_actual") -> list[dict]:
    """Every DT the DISCOM can see, with loading, thermal, flexibility and a risk rank."""
    out = []
    dt = db.get("transformers", "dt_01")
    if dt and summary:
        tv = summary["transformer"]
        rating_kw = dt["rating_kva"] * dt["power_factor"]
        base = tv["profiles"]["unmanaged"]
        man = summary["strategies"].get(strategy) or summary["strategies"]["E_actual"]
        u = np.asarray(summary["series"]["unmanaged"], float)
        out.append(dict(
            id="dt_01", name=dt["name"], feeder_id=dt["feeder_id"], rating_kva=dt["rating_kva"],
            households=summary["scenario"]["households"], pv_homes=summary["scenario"].get("pv_homes"),
            engine="platform demonstration (simulate.run_day)", label=LABEL_F1,
            peak_unmanaged_kw=base["peak_kw"], peak_managed_kw=man["peak_kw"],
            peak_loading_pct=base["peak_kw"] / rating_kw * 100,
            intervals_above_80=base["intervals_above_threshold"],
            intervals_above_80_managed=man["intervals_above_threshold"],
            max_hotspot_c=tv["thermal"]["unmanaged"]["max_hotspot_c"],
            max_hotspot_managed_c=tv["thermal"]["managed"]["max_hotspot_c"],
            forecast_p90_pct=summary["forecast"]["peak_p90_pct"],
            forecast_basis="LightGBM quantile P90 (forecast.DTForecaster)",
            solar_kwh=float(np.sum(summary["forecast"].get("pv_actual_kw", [0])) * DT_H),
            evening_flex_kwh=summary["flexibility"]["evening_kwh"]["approved_plan"],
            delivered_kwh=summary["flexibility"]["evening_kwh"]["delivered"],
            unmanaged_kw=u.tolist(), managed_kw=summary["series"]["managed"]))
    f = feeder2()
    if f:
        st = f["strategies"]
        for i, (tid, t) in enumerate(f["transformers"].items()):
            b, m = st["baseline"]["transformers"][tid], st["independent"]["transformers"][tid]
            fc = np.asarray(t["forecast_kw"], float)
            rating_kw = t["rating_kva"] * t["power_factor"]
            flex = float(np.clip(np.asarray(b["net_kw"]) - np.asarray(m["net_kw"]), 0, None)[72:92].sum() * DT_H)
            out.append(dict(
                id=f"dt_f2_{i + 1:02d}", name=f"F2-{tid}", feeder_id="fd_f2", rating_kva=t["rating_kva"],
                households=t["homes"], pv_homes=t["pv_homes"], devices=t["devices"],
                engine="Stage 4A/4B feeder engine (feeder_opt.chain_feeder)", label=f["label"],
                peak_unmanaged_kw=b["peak_kw"], peak_managed_kw=m["peak_kw"], peak_loading_pct=b["peak_loading_pct"],
                intervals_above_80=b["intervals_above_80"], intervals_above_80_managed=m["intervals_above_80"],
                max_hotspot_c=b["max_hotspot_c"], max_hotspot_managed_c=m["max_hotspot_c"],
                forecast_p90_pct=float(fc.max() / rating_kw * 100),
                forecast_basis="persistence (mean of the previous 7 days), the feeder engine's deployable forecast",
                solar_kwh=float(np.sum(t["solar_kw"]) * DT_H), evening_flex_kwh=flex, delivered_kwh=flex,
                unmanaged_kw=b["net_kw"], managed_kw=m["net_kw"], forecast_kw=t["forecast_kw"]))
    for t in out:
        t["risk"] = _risk(t["peak_loading_pct"], t["intervals_above_80"], t["max_hotspot_c"], t["forecast_p90_pct"],
                          t["evening_flex_kwh"])
    out.sort(key=lambda t: -t["risk"]["score"])
    for k, t in enumerate(out):
        t["risk_rank"] = k + 1
    return out


def tree(db: DB, org_id: str | None, summary: dict) -> dict:
    """Circle -> division -> subdivision -> feeders -> DTs, with each DT's risk band."""
    units = db.query("SELECT * FROM network_units" + (" WHERE discom_id = ?" if org_id else ""),
                     (org_id,) if org_id else ())
    feeders = db.query("SELECT * FROM feeders")
    txs = {t["id"]: t for t in transformers(db, summary)}
    by_parent = {}
    for u in units:
        by_parent.setdefault(u["parent_id"], []).append(u)

    def node(u):
        n = dict(id=u["id"], level=u["level"], name=u["name"], children=[node(c) for c in by_parent.get(u["id"], [])])
        if u["level"] == "subdivision":
            n["feeders"] = [dict(id=f["id"], name=f["name"], voltage_kv=f["voltage_kv"],
                                 transformers=[dict(id=t["id"], name=t["name"], rating_kva=t["rating_kva"],
                                                    risk=t["risk"]["band"], risk_score=t["risk"]["score"])
                                               for t in txs.values() if t["feeder_id"] == f["id"]])
                            for f in feeders if f["unit_id"] == u["id"]]
        return n
    return dict(roots=[node(u) for u in by_parent.get(None, [])])


def feeder_view(fid: str, summary: dict, head_capacity_kva: float | None = None) -> dict:
    """Feeder-level aggregation: coincident head series, sum-of-peaks comparison, limit checks, what-if capacity."""
    if fid == "fd_f2":
        f = feeder2()
        if f is None:
            return dict(id=fid, status="NOT_COMPUTED", reason="run tools/platform_feeder.py (needs data/external)")
        lim = f["feeder"]["head_limit_kw"]
        what_if = None
        if head_capacity_kva:
            wl = float(head_capacity_kva) * f["feeder"]["head_power_factor"]
            what_if = dict(head_capacity_kva=float(head_capacity_kva), limit_kw=wl,
                           note="baseline and independent are blind to the head limit, so they can be re-checked "
                                "against any capacity; the coordinated plan was made for the configured limit only",
                           **{m: dict(intervals_above=int((np.asarray(f["strategies"][m]["head_kw"]) > wl + 1e-6).sum()),
                                      exceedance_kw_max=float(max(0.0, max(f["strategies"][m]["head_kw"]) - wl)))
                              for m in ("baseline", "independent")})
        st = {m: dict(head_kw=v["head_kw"], head_peak_kw=v["head_peak_kw"], head_peak_at=v["head_peak_at"],
                      sum_of_dt_peaks_kw=v["sum_of_dt_peaks_kw"],
                      diversity_factor=v["sum_of_dt_peaks_kw"] / max(v["head_peak_kw"], 1e-9),
                      head_intervals_above_limit=v["head_intervals_above_limit"],
                      head_exceedance_kw_max=v["head_exceedance_kw_max"], all_limits_met=v["all_limits_met"],
                      rebound_kwh=sum(t["rebound_kwh"] for t in v["transformers"].values()),
                      ev_short_kwh=sum(t["ev_short_kwh"] for t in v["transformers"].values()),
                      ac_kelvin_blocks=sum(t["ac_kelvin_blocks"] for t in v["transformers"].values()))
              for m, v in f["strategies"].items()}
        verdict = ("All limits met." if st["coordinated"]["all_limits_met"] else
                   f"The head limit ({lim:.1f} kW) is still exceeded in {st['coordinated']['head_intervals_above_limit']}"
                   f" intervals by up to {st['coordinated']['head_exceedance_kw_max']:.1f} kW even with feeder-wide "
                   "coordination: the enrolled flexibility is not enough on this day. This is a reinforcement or "
                   "other engineering question, not one coordination can answer.")
        return dict(id=fid, name="Feeder F-2", engine="Stage 4A/4B feeder engine", label=f["label"], day=f["day"],
                    head_limit_kw=lim, head_capacity_kva=f["feeder"]["head_capacity_kva"], strategies=st,
                    coordination=f["coordination"], verdict=verdict, what_if=what_if,
                    transformers={t: dict(rating_kva=x["rating_kva"], homes=x["homes"], branch=x["branch"])
                                  for t, x in f["transformers"].items()},
                    method="Head series = the engine's coincident sum of DT net loads per 15-minute block; the sum "
                           "of DT peaks is shown only to expose the diversity factor. Active power only.")
    if fid == "fd_f1":
        s = summary
        return dict(id=fid, name="Feeder F-1", engine="platform demonstration", label=LABEL_F1,
                    day=s["scenario"]["demo_day"], head_limit_kw=None,
                    note="F-1 carries DT-01 only in this demonstration; other F-1 load is not modelled, so no head "
                         "limit is evaluated (NOT_COMPUTED).",
                    strategies={k: dict(head_kw=v.get("net_kw"), head_peak_kw=v["peak_kw"])
                                for k, v in s["strategies"].items()})
    raise KeyError(fid)


def compare(db: DB, summary: dict, ids: list[str]) -> dict:
    txs = {t["id"]: t for t in transformers(db, summary)}
    sel = [txs[i] for i in ids if i in txs]
    return dict(transformers=[{k: t[k] for k in ("id", "name", "rating_kva", "households", "peak_unmanaged_kw",
                                                 "peak_managed_kw", "peak_loading_pct", "intervals_above_80",
                                                 "intervals_above_80_managed", "max_hotspot_c",
                                                 "max_hotspot_managed_c", "evening_flex_kwh", "risk", "label",
                                                 "unmanaged_kw", "managed_kw")} for t in sel],
                note="Profiles come from different engine runs (F-1: platform demonstration; F-2: feeder engine) on "
                     "the same calendar day; ratings differ, so compare loading %, not kW.")


def report(db: DB, summary: dict, scope: str, actor: str) -> dict:
    """Auditable DISCOM performance report (Markdown) with inputs, provenance and a content hash."""
    txs = transformers(db, summary)
    f2 = feeder_view("fd_f2", summary)
    L = [f"# SuryaSetu DISCOM performance report ({scope})", "",
         f"Generated {time.strftime('%Y-%m-%d %H:%M')} by `{actor}` - DEMO ENVIRONMENT. Every figure is MODELLED or "
         "SIMULATED; none is a measured field result.", "",
         "## Transformers ranked by screening risk", "",
         "| Rank | DT | Feeder | Rating kVA | Peak (unmanaged) kW | Loading % | Intervals > 80 % | Hot-spot degC | "
         "Managed peak kW | Evening flexibility kWh | Risk |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for t in txs:
        L.append(f"| {t['risk_rank']} | {t['name']} | {t['feeder_id']} | {t['rating_kva']:.0f} | "
                 f"{t['peak_unmanaged_kw']:.1f} | {t['peak_loading_pct']:.0f} | {t['intervals_above_80']} -> "
                 f"{t['intervals_above_80_managed']} | {t['max_hotspot_c']:.1f} -> {t['max_hotspot_managed_c']:.1f} | "
                 f"{t['peak_managed_kw']:.1f} | {t['evening_flex_kwh']:.1f} | {t['risk']['band']} "
                 f"({t['risk']['score']}) |")
    L += ["", f"Risk basis: {txs[0]['risk']['basis'] if txs else '-'}.", ""]
    if f2.get("strategies"):
        L += ["## Feeder F-2 (shared head limit)", "", f"Head limit {f2['head_limit_kw']:.1f} kW "
              f"({f2['head_capacity_kva']:.1f} kVA).", "",
              "| Strategy | Head peak kW | Sum of DT peaks kW | Diversity factor | Intervals over head limit | "
              "Max exceedance kW | Rebound kWh |", "|---|---|---|---|---|---|---|"]
        for m, v in f2["strategies"].items():
            L.append(f"| {m} | {v['head_peak_kw']:.1f} | {v['sum_of_dt_peaks_kw']:.1f} | {v['diversity_factor']:.3f} | "
                     f"{v['head_intervals_above_limit']} | {v['head_exceedance_kw_max']:.1f} | {v['rebound_kwh']:.1f} |")
        L += ["", f"**Verdict.** {f2['verdict']}", ""]
    if summary:
        d = summary["discom"]
        L += ["## DT-01 programme (estimates vs verified)", "",
              f"- Planned evening reduction {summary['flexibility']['evening_kwh']['approved_plan']:.1f} kWh; delivered "
              f"{summary['flexibility']['evening_kwh']['delivered']:.1f} kWh (SIMULATED).",
              f"- Procurement change Rs {d['procurement_change_rs_day']:.0f}/day ({d['procurement_basis']}).",
              "- Programme NPV (5 y): " + ", ".join(f"{k} Rs {v['npv_rs']:,.0f}" for k, v in d["cases"].items()) + ".",
              f"- Capacity deferral: {d['cases']['base']['capacity']}.", ""]
    L += ["## Provenance", "", "- F-1 / DT-01: `results/platform/demo_summary.json` (engine `simulate.run_day`).",
          "- F-2: `results/platform/feeder_fdr2.json` (engines `feeder.Network`, `feeder_opt.chain_feeder`).",
          "- Thermal: IEC 60076-7 (`thermal.day_cycle`). Active-power accounting only (no voltage, losses).", ""]
    body = "\n".join(L)
    digest = hashlib.sha256(body.encode()).hexdigest()
    body += f"\nContent hash (SHA-256): `{digest}`\n"
    db.audit(actor, "report_generated", scope, "ok", sha256=digest)
    return dict(markdown=body, sha256=digest, scope=scope)
