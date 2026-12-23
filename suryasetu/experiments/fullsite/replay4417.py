"""
Experience A: the original DT #4417 transformer replay (read-only adapter).

Source: results/p_demo.json, written by run_prototype.py (stage "demo") and committed in the audited baseline
c47fc52 (27 Nov 2026). This module does NOT re-run or re-optimise anything. It reshapes the recorded run for the
product website and computes a few deterministic checks on the recorded values.

What it is:
- 251 modelled homes on one 250 kVA distribution transformer (power factor 0.8 assumed), built from 84 real CEEW smart
  meters (Mathura and Bareilly, UP), with 167 repeats.
- Load reference day 19 Jun 2020; NASA POWER weather of that day; IEX day-ahead prices of 19 Jun 2025.
- The transformer load is the SUM OF THE HOUSEHOLD METERS plus modelled EV/PV. It is not a measured transformer
  meter. Hot-spot and top-oil temperatures are MODELLED with IEC 60076-7 from that load and the real ambient.
- Four recorded strategies: baseline (meters as recorded), SuryaSetu re-planned every 15 min, local rules (offline),
  and local rules plus a shared battery.
- Meena is a persona attached to one real meter (BR24, Bareilly).

It must never be mixed with the full-site planning network (engine.py). The two contexts share no population, date,
transformer or price day.

Privacy: Meena's series and bill are derived from ONE real CEEW meter. The CEEW dataset is CC0 (verified 14 Dec 2026); as a privacy courtesy,
so public_safe=True withholds them. IEX prices are returned only as hourly means, never as the raw 15-min curve.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "results" / "p_demo.json"
SOURCE_COMMIT = "c47fc52"
DT_H = 0.25
# Window definitions used by the ORIGINAL prototype (suryasetu/mv.py): they differ from the full-site windows.
WINDOWS = dict(evening=(68, 96, "17:00-24:00 (original prototype evening window, suryasetu.mv.EVENING)"),
               peak=(72, 92, "18:00-23:00 (original prototype peak tariff window)"),
               solar=(36, 68, "09:00-17:00 (solar hours)"))
SCEN = dict(baseline="Baseline (meters as recorded)", suryasetu="SuryaSetu, re-planned every 15 min",
            offline="Local rules only (no cloud)", battery="SuryaSetu local rules + shared battery")
MV_KEY = dict(suryasetu="mv", offline="mv_offline", battery="mv_battery")
LABELS = dict(REAL_MEASURED="REAL — MEASURED", REAL_OFFICIAL_STATISTICS="REAL — OFFICIAL STATISTICS",
              MODELLED_FROM_REAL_INPUTS="MODELLED FROM REAL INPUTS", SYNTHETIC_ASSUMED="SYNTHETIC / ASSUMED",
              ASSUMED_SCENARIO="ASSUMED SCENARIO", NOT_MODELLED="NOT MODELLED")


@lru_cache(maxsize=1)
def _raw():
    return json.loads(SRC.read_text(encoding="utf-8"))


def _hourly(v):
    v = list(v)
    return [round(sum(v[i - i % 4:i - i % 4 + 4]) / 4, 3) for i in range(len(v))]


def _r(v, n=3):
    return [round(float(x), n) for x in v]


def meena_checks(m):
    """Deterministic checks of the recorded plan against Meena's stated rules (computed from the recorded values)."""
    out = []
    for dv in m["devices"]:
        real, ss, st = (np.asarray(dv[k], float) for k in ("real_kw", "suryasetu_kw", "store_kwh"))
        if dv["kind"] == "ac":
            out.append(dict(rule="SuryaSetu never switches your AC on",
                            passed=bool((ss[real <= 1e-6] <= 1e-6).all()),
                            evidence=f"{int((real <= 1e-6).sum())} blocks with the AC off in the recording; planned AC "
                                     f"power in those blocks max {float(ss[real <= 1e-6].max(initial=0)):.3f} kW"))
            out.append(dict(rule="AC never more than 1 °C warmer than you set it",
                            passed=bool(st.min() >= -dv["borrow"] - 1e-6),
                            evidence=f"cooling borrowed max {-float(st.min()):.3f} kWh vs the 1 K band of "
                                     f"{dv['borrow']:.3f} kWh (comfort store model)"))
            out.append(dict(rule="AC power never above its rating", passed=bool(ss.max() <= dv["p_max"] + 1e-6),
                            evidence=f"max planned {float(ss.max()):.2f} kW vs rating {dv['p_max']:.2f} kW"))
        elif dv["kind"] == "pump":
            out.append(dict(rule="Pump / geyser runs earlier, never later",
                            passed=bool(st.min() >= -1e-6 and st.max() <= dv["cap"] + 1e-6),
                            evidence=f"run-ahead store stays within 0–{dv['cap']:.2f} kWh (min {float(st.min()):.3f}); "
                                     "a negative store would mean pumping later than recorded"))
    return out


def lineman_evidence(w):
    s = w["source"].lower()
    if "simulated" in s:
        return "SYNTHETIC_ASSUMED", "Derived from a SIMULATED event in the prototype run"
    if "household app" in s:
        return "SYNTHETIC_ASSUMED", "Derived from a simulated one-tap override in the prototype run"
    if "forecast" in s:
        return "MODELLED_FROM_REAL_INPUTS", "Rule on the DT forecast and the recorded plan; location text is a prototype placeholder"
    return "MODELLED_FROM_REAL_INPUTS", w["source"]


def load(public_safe: bool = False) -> dict:
    d = _raw()
    me = d["meta"]
    pv = me["provenance"]
    lim = me["rating_kva"] * me["pf"]
    scen = {}
    for k in SCEN:
        mv = d[MV_KEY.get(k, "mv")]
        side = mv["baseline"] if k == "baseline" else mv["suryasetu"]
        net = np.asarray(d["net"][k], float)
        row = {x: side[x] for x in ("evening_peak_kw", "evening_peak_time", "evening_peak_loading_pct", "peak_kw",
                                     "peak_time", "peak_loading_pct", "energy_kwh", "evening_kwh", "solar_hours_kwh",
                                     "purchase_cost_rs", "hotspot_max_c", "loss_of_life_h", "blocks_above_80pct",
                                     "blocks_above_90pct")}
        row.update(net_kw=_r(net), hotspot_c=_r(side["hotspot"], 2), top_oil_c=_r(side["top_oil"], 2),
                   blocks_ge_100=int((net / lim >= 1).sum()),
                   overload_kwh=float(np.clip(net - lim, 0, None).sum() * DT_H),
                   peak_window_peak_kw=float(net[72:92].max()), daytime_peak_kw=float(net[36:68].max()),
                   unmet=side["unmet"])
        if k != "baseline":
            row.update({x: mv[x] for x in ("evening_kwh_shifted", "solar_hours_kwh_added", "extra_energy_kwh",
                                            "peak_reduction_kw", "daily_peak_reduction_kw",
                                            "discom_purchase_saving_rs_day", "household_tod_saving_rs_day_total",
                                            "households_worse_off", "households_better_off",
                                            "households_worse_off_material", "no_loss_credit_rs_day",
                                            "households_with_devices", "loss_of_life_reduction_pct")})
        scen[k] = row
    fc = d["forecast"]
    out = dict(
        dataset="dt4417",
        title="Original transformer replay — DT #4417",
        kind="RECORDED PROTOTYPE RUN (replay; not re-optimised in this website)",
        source=dict(file="results/p_demo.json", producer="run_prototype.py (stage demo)", commit=SOURCE_COMMIT,
                    generated=me["generated"],
                    caveat="Generated before the Stage 4D dead-meter-day correction (L1, 30 Nov 2026): history windows "
                           "used by its forecast may include a small forward-fill leak (≈2 % of meter-days)."),
        meta=dict(dt=me["dt"], rating_kva=me["rating_kva"], pf=me["pf"], limit_kw=lim, homes=me["homes"],
                  real_meters=pv["real_meters"], repeats=pv["repeats"], devices=me["devices"],
                  rooftop_pv_homes=me["rooftop_homes"], ev_homes=pv["ev_homes"], date=me["date"],
                  date_iso=me["date_iso"], weather=me["weather"], price_source=me["price_source"],
                  price_date="2025-06-19", replan_minutes=me["replan_minutes"],
                  feeder="Feeder F-3 (prototype configuration label; not a surveyed utility asset)",
                  windows={k: v[2] for k, v in WINDOWS.items()}),
        provenance=[
            dict(item="Household load (251 homes)", cls="MODELLED_FROM_REAL_INPUTS",
                 detail=f"{pv['real_meters']} real CEEW smart meters (Mathura, Bareilly, 2020), {pv['repeats']} repeats; "
                        f"dead meter-days {pv['dead_meter_days_pct']:.1f} % filled", unit="kW", resolution="15 min",
                 date=me["date_iso"]),
            dict(item="Each underlying meter reading", cls="REAL_MEASURED", detail="CEEW smart-meter 15-min energy",
                 unit="kWh", resolution="15 min", date=me["date_iso"]),
            dict(item="Weather (ambient temperature)", cls="REAL_MEASURED", detail="NASA POWER, same day",
                 unit="°C", resolution="hourly → 15 min", date=me["date_iso"]),
            dict(item="Market price", cls="REAL_MEASURED", detail="IEX DAM 19 Jun 2025 (shown as hourly means only)",
                 unit="₹/kWh", resolution="15 min (internal)", date="2025-06-19"),
            dict(item="Transformer loading", cls="MODELLED_FROM_REAL_INPUTS",
                 detail="sum of household meters + modelled EV/PV; no measured DT meter", unit="kW",
                 resolution="15 min", date=me["date_iso"]),
            dict(item="Hot-spot / top-oil temperature", cls="MODELLED_FROM_REAL_INPUTS",
                 detail="IEC 60076-7 difference equations on the modelled loading and real ambient", unit="°C",
                 resolution="15 min", date=me["date_iso"]),
            dict(item="EV charging, rooftop PV", cls="SYNTHETIC_ASSUMED",
                 detail=f"{pv['ev_homes']} stochastic EVs (hidden from the planner), {me['rooftop_homes']} PV homes "
                        "from real irradiance", unit="kW", resolution="15 min", date=me["date_iso"]),
            dict(item="Day-ahead forecast", cls="MODELLED_FROM_REAL_INPUTS",
                 detail=f"P10/P50/P90 trained on {fc['trained_on']}", unit="kW", resolution="15 min",
                 date=me["date_iso"]),
            dict(item="Device rules, tariffs, battery", cls="SYNTHETIC_ASSUMED",
                 detail="suryasetu/config.py, realdt.py [ASSUME] tags", unit="—", resolution="—", date="—"),
            dict(item="Grid carbon intensity", cls="REAL_OFFICIAL_STATISTICS",
                 detail=d["grid"]["source"], unit="gCO2/kWh", resolution="15 min", date="2026 same calendar date")],
        series=dict(time=d["time"], temp_c=_r(d["temp"], 2), price_rs_kwh_hourly=_hourly(d["price"]),
                    battery_kw=_r(d["battery_kw"]),
                    forecast=dict(p10=_r(fc["total"]["p10"]), p50=_r(fc["total"]["p50"]), p90=_r(fc["total"]["p90"])),
                    by_kind={k: {c: _r(v) for c, v in d["by_kind"][k].items()} for k in d["by_kind"]},
                    flexibility_kw=_r(d["flexibility"]["total"])),
        forecast=dict(risk_time=fc["risk_time"], risk_pct=fc["risk_pct"], risk_p10=fc["risk_p10"],
                      risk_p90=fc["risk_p90"], wape_pct=fc["wape_pct"], coverage_p10_p90_pct=fc["p10_p90_coverage_pct"],
                      trained_days=fc["trained_days"], trained_on=fc["trained_on"]),
        scenarios=scen, scenario_names=SCEN,
        flexibility=dict(note=d["flexibility"]["note"], store_kwh=d["flexibility"]["store_kwh"]),
        overrides=d["overrides"],
        reliability_growth=[dict(growth_pct=g["growth_pct"], **{k: dict(peak_kw=g[k]["peak_kw"],
                                 loading_pct=g[k]["loading_pct"], interruptions=g[k]["interruptions"])
                                 for k in ("baseline", "suryasetu", "offline")}) for g in d["reliability"]["growth"]],
        fleet=[dict(f, evidence="SYNTHETIC_ASSUMED" if f["synthetic"] else "MODELLED_FROM_REAL_INPUTS") for f in d["fleet"]],
        lineman=[dict(w, evidence=lineman_evidence(w)[0], evidence_note=lineman_evidence(w)[1],
                      label="Demonstration work order (recorded prototype output) — not issued to any utility")
                 for w in d["lineman"]],
        not_displayed="Historical prototype payback months, annualised savings and the 100,000-transformer scale-up "
                      "are not shown: they rest on a single day and were superseded by the Stage 11D economics.",
        limitations=[
            "Recorded run: the website replays it; it cannot re-optimise DT #4417 with new constraints.",
            "Transformer load is the sum of household meters; no measured transformer meter (not proven yet).",
            "251 homes are built from 84 real meters; 167 are repeats, so homes are not independent.",
            "Load 2020 and prices 2025 are joined by calendar date (non-contemporaneous).",
            "EVs and rooftop PV are modelled; device rules, tariffs and the battery are assumed.",
            "Hot-spot temperature is modelled (IEC 60076-7), not measured.",
            "Of the 40 transformers in the fleet view, 39 are SYNTHETIC.",
            "No live control, field pilot or utility deployment.",
            "Generated before the Stage 4D dead-meter-day correction (30 Nov 2026)."],
    )
    m = d["meena"]
    meena = dict(name=m["name"], meter=m["meter"], city=m["city"], rules=m["rules"],
                 persona_note="Persona attached to ONE real CEEW meter (BR24); the household's identity is not known.",
                 checks=meena_checks(m), overrides_in_run=d["overrides"])
    if public_safe:
        meena.update(withheld=True, withheld_reason="Single-household series and bill withheld in public-safe mode "
                     "(derived from one real CEEW meter; withheld as a privacy courtesy).")
    else:
        dev = {dv["kind"]: dict(p_max=dv["p_max"], recorded_kw=_r(dv["real_kw"]), planned_kw=_r(dv["suryasetu_kw"]),
                                store_kwh=_r(dv["store_kwh"]), cap_kwh=dv["cap"], borrow_kwh=dv["borrow"])
               for dv in m["devices"]}
        meena.update(withheld=False, recorded_kw=_r(m["meter_kw"]), planned_kw=_r(m["suryasetu_kw"]),
                     other_kw=_r(m["other_kw"]), devices=dev, bill_baseline_rs=m["bill_baseline"],
                     bill_planned_rs=m["bill_suryasetu"], bill_change_rs=m["bill_suryasetu"] - m["bill_baseline"],
                     no_loss_credit="The original programme rule refunds any household whose ToD bill rises "
                                    "(no-loss credit), so her net bill change after credit is ₹0.",
                     tariff="ASSUMED household ToD tariff of the original prototype",
                     local_only_note="Local view only: derived from one real CEEW meter; withheld in public-safe mode.")
    out["meena"] = meena
    return out


def summary() -> dict:
    d = _raw()["meta"]
    return dict(id="dt4417", title="Original transformer replay — DT #4417", homes=d["homes"],
                real_meters=d["provenance"]["real_meters"], reference_date=d["date_iso"], price_date="2025-06-19",
                rating_kva=d["rating_kva"], kind="RECORDED PROTOTYPE RUN", interactive=False,
                capabilities=["overview", "transformer (with modelled thermal + forecast)", "customer (Meena)",
                              "DISCOM fleet view (39/40 synthetic)", "field orders (recorded)"])
