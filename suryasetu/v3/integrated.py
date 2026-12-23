"""
SuryaSetu V3.2: one integrated run — from household flexibility to system-level grid value.

The original proposition: every distribution transformer becomes a neighbourhood virtual battery through coordinated
flexible consumption. A run:

    site inputs (Tomorrow: reference home, mall, cement)  ──▶ site plans (pvlib + site MILP)
    residential neighbourhood on FDR-01 (408 modelled homes + the reference home on DT-01)
        ──▶ transformer-level coordination (Final city LP, hard DT / feeder limits; neighbourhood.py)
    ──▶ DT-01/02/03, MALL-TX, CEM-TX ──▶ FDR-01/02/03 ──▶ SS-A ──▶ division ──▶ DISCOM ──▶ SLDC (information)
    ──▶ virtual battery per transformer, thermal (IEC 60076-7), M&V (simulated), stakeholder ledger, checks

One run ID (hash of inputs and weather) identifies every number. Hierarchy (registry `HIERARCHY`, stable ids, one
parent each) maps to the V2 platform schema levels (organisations sldc/discom, network_units circle/division,
feeders, transformers, sites, meters, assets) — no new tables.

Labels: the network is a MODELLED demonstration network with illustrative positions near Mathura (connectors are
schematic, not routes); households are MODELLED (base-load profiles assigned from 84 real CEEW 2020 meters, no physical
connection implied); delivery is SIMULATED EXECUTION; measured and independently verified flexibility are None
("not available"), never 0 and never "verified". Economic inputs are ASSUMED and editable; negative results stand.
If the public data needed by the coordinator is not downloaded, the residential neighbourhood falls back to the V3.1
scaled DT-01 (labelled RESIDENTIAL FALLBACK) and everything else still runs.
"""
from __future__ import annotations

import copy
import hashlib
import json
import threading
import time
from pathlib import Path

import numpy as np

from ..platform import economics as ECO
from . import tomorrow as T

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "var" / "runs"
DEMO = ROOT / "results" / "platform" / "demo_summary.json"
BLOCKS, DT_H = 96, 0.25
EVENING = (72, 92)                              # 18:00-23:00, the evening peak window used throughout SuryaSetu
SOLAR = (36, 68)                                # 09:00-17:00, solar-rich hours
SITE_IDS = ("home", "mall", "cement")
CASES = ("conservative", "base", "optimistic")
LABEL = "MODELLED demonstration network - illustrative positions, not a DISCOM asset register"
PEAK_TARGET_PCT = 25.0                          # pitch-deck design target, a hypothesis to test, not a result

# ---------------------------------------------------------------------------------------------- hierarchy (MODELLED)
H = lambda id_, type_, name, parent, **kw: dict(id=id_, type=type_, name=name, parent=parent, **kw)
HIERARCHY = [
    H("SLDC-UP", "sldc", "State Load Despatch Centre (system operator role)", None, schema="organisations(kind=sldc)",
      note="receives authorised aggregate information only; no integration, no dispatch, no market role for SuryaSetu"),
    H("DISCOM-DEMO", "discom", "Demonstration DISCOM (modelled)", "SLDC-UP", schema="organisations(kind=discom)",
      note="relationship to the SLDC is the state scheduling relationship, not ownership"),
    H("CIR-01", "circle", "Demonstration circle", "DISCOM-DEMO", schema="network_units(level=circle)"),
    H("DIV-01", "division", "Demonstration division (Mathura area, illustrative)", "CIR-01", schema="network_units(level=division)"),
    H("SS-A", "primary_substation", "Primary substation SS-A, 33/11 kV", "DIV-01", voltage_kv="33/11", rating_kva=16000.0,
      pf=0.95, firm_kva=8000.0, lat=27.4902, lon=77.6731, basis="ASSUMED: 2 × 8 MVA; firm (N-1) = one transformer",
      schema="network_units / transformers (substation)"),
    H("FDR-01", "feeder", "11 kV feeder FDR-01 — residential neighbourhood", "SS-A", voltage_kv="11", lat=27.4990, lon=77.6645,
      basis="Final full-site Engine 2 feeder head: 331.5 kVA, pf 0.8, planning limit 265.2 kW", schema="feeders"),
    H("FDR-02", "feeder", "11 kV feeder FDR-02 — commercial (mall HT supply)", "SS-A", voltage_kv="11", ampacity_a=200.0,
      pf=0.95, lat=27.4925, lon=77.6830, basis="ASSUMED: 200 A conductor at 11 kV, pf 0.95", schema="feeders"),
    H("FDR-03", "feeder", "11 kV express feeder FDR-03 — industrial (cement HT supply)", "SS-A", voltage_kv="11",
      ampacity_a=300.0, pf=0.95, lat=27.4805, lon=77.6880, basis="ASSUMED: 300 A conductor at 11 kV, pf 0.95; one consumer",
      schema="feeders"),
    H("DT-01", "distribution_transformer", "DT-01 · 250 kVA · 200 homes + reference home", "FDR-01", voltage_kv="11/0.433",
      ownership="DISCOM", lat=27.5085, lon=77.6540, schema="transformers"),
    H("DT-02", "distribution_transformer", "DT-02 · 160 kVA · 128 homes", "FDR-01", voltage_kv="11/0.433", ownership="DISCOM",
      lat=27.5075, lon=77.6745, schema="transformers"),
    H("DT-03", "distribution_transformer", "DT-03 · 100 kVA · 80 homes", "FDR-01", voltage_kv="11/0.433", ownership="DISCOM",
      lat=27.4985, lon=77.6520, schema="transformers"),
    H("HT-MALL", "ht_connection", "HT consumer connection — shopping mall (11 kV metering point)", "FDR-02", voltage_kv="11",
      ownership="DISCOM up to the metering point", lat=27.4950, lon=77.6900, schema="sites / meters"),
    H("MALL-TX", "consumer_transformer", "Mall transformers 2 × 2,000 kVA (consumer-owned)", "HT-MALL", voltage_kv="11/0.433",
      ownership="consumer", rating_kva=4000.0, pf=0.95, threshold_pct=90.0, lat=27.4962, lon=77.6928,
      basis="ASSUMED: 2 × 2,000 kVA, pf 0.95, 90 % operating threshold", schema="transformers (consumer)"),
    H("HT-CEM", "ht_connection", "HT consumer connection — cement grinding unit (11 kV, express feeder)", "FDR-03",
      voltage_kv="11", ownership="DISCOM up to the metering point", lat=27.4700, lon=77.7030, schema="sites / meters"),
    H("CEM-TX", "consumer_transformer", "Cement consumer substation 2 × 2,500 kVA (consumer-owned)", "HT-CEM",
      voltage_kv="11/0.433", ownership="consumer", rating_kva=5000.0, pf=0.95, threshold_pct=90.0, lat=27.4688, lon=77.7055,
      basis="ASSUMED: 2 × 2,500 kVA, pf 0.95, 90 % operating threshold", schema="transformers (consumer)"),
    H("CONN-DT01-LT", "consumer_connection", "200 LT domestic connections", "DT-01", lat=27.5110, lon=77.6515),
    H("CONN-HREF", "consumer_connection", "LT domestic connection of the reference home", "DT-01", lat=27.5100, lon=77.6585),
    H("CONN-DT02-LT", "consumer_connection", "128 LT domestic connections", "DT-02", lat=27.5100, lon=77.6770),
    H("CONN-DT03-LT", "consumer_connection", "80 LT domestic connections", "DT-03", lat=27.4960, lon=77.6490),
    H("SITE-HREF", "site", "Reference home (3 kWp PV, EV, AC) — Tomorrow's plan", "CONN-HREF", site="home", lat=27.5100, lon=77.6585,
      schema="sites"),
    H("SITE-CL-DT01", "site_cluster", "Household cluster on DT-01 (200 modelled homes)", "CONN-DT01-LT", lat=27.5110, lon=77.6515),
    H("SITE-CL-DT02", "site_cluster", "Household cluster on DT-02 (128 modelled homes)", "CONN-DT02-LT", lat=27.5100, lon=77.6770),
    H("SITE-CL-DT03", "site_cluster", "Household cluster on DT-03 (80 modelled homes)", "CONN-DT03-LT", lat=27.4960, lon=77.6490),
    H("SITE-MALL", "site", "Shopping mall, 40,000 m² (500 kWp PV)", "MALL-TX", site="mall", lat=27.4978, lon=77.6955, schema="sites"),
    H("SITE-CEM", "site", "Cement grinding unit (1.5 MWp PV)", "CEM-TX", site="cement", lat=27.4688, lon=77.7055, schema="sites"),
    H("MTR-HREF", "meter", "Smart meter (modelled; no data)", "SITE-HREF", schema="meters"),
    H("MTR-MALL", "meter", "HT ToD meter (modelled; no data)", "HT-MALL", schema="meters"),
    H("MTR-CEM", "meter", "HT ToD meter (modelled; no data)", "HT-CEM", schema="meters"),
    H("DTM-01", "meter", "DT meter (modelled; no data)", "DT-01", schema="meters"),
    H("DTM-02", "meter", "DT meter (modelled; no data)", "DT-02", schema="meters"),
    H("DTM-03", "meter", "DT meter (modelled; no data)", "DT-03", schema="meters"),
    H("PV-HREF", "solar", "Rooftop PV 3 kWp", "SITE-HREF", kwp=3.0, schema="assets"),
    H("PV-DT01", "solar", "Rooftop PV, 30 homes", "SITE-CL-DT01", schema="assets"),
    H("PV-DT02", "solar", "Rooftop PV, 19 homes", "SITE-CL-DT02", schema="assets"),
    H("PV-DT03", "solar", "Rooftop PV, 12 homes", "SITE-CL-DT03", schema="assets"),
    H("PV-MALL", "solar", "Rooftop PV 500 kWp", "SITE-MALL", kwp=500.0, schema="assets"),
    H("PV-CEM", "solar", "Rooftop and ground PV 1.5 MWp", "SITE-CEM", kwp=1500.0, schema="assets"),
]
HBY = {e["id"]: e for e in HIERARCHY}
RES_DTS = ("DT-01", "DT-02", "DT-03")
DT_OF_SITE = dict(home="DT-01", mall="MALL-TX", cement="CEM-TX")
FEEDER_OF = {"DT-01": "FDR-01", "DT-02": "FDR-01", "DT-03": "FDR-01", "MALL-TX": "FDR-02", "CEM-TX": "FDR-03"}
CATEGORY = {"DT-01": "residential", "DT-02": "residential", "DT-03": "residential", "MALL-TX": "commercial",
            "CEM-TX": "industrial"}
NETWORK_DEFAULTS = dict(participation_pct=40.0, devices=dict(ac=True, pump=True, ev=True), decisions=[],
                        objective="peak_cost")
DEMO_PARTICIPANTS, HOUSEHOLDS_FALLBACK, PV_HOMES_FALLBACK = 68, 150, 22

# ---------------------------------------------------------------------------------------------- economic inputs
# (label, unit, {conservative, base, optimistic}, basis). All ASSUMED and editable. "Conservative" is a cautious
# world (lower delivery, fewer qualifying days, higher costs), not the worst case for every party at once.
_A = "ASSUMED, editable"
_T = "ASSUMED test value - SuryaSetu has no published price"
PARAMS = {
    "delivery_factor": ("Delivered share of scheduled flexibility", "share", (0.6, 0.8, 0.95),
                        "ASSUMED; the DT-01 platform run delivered 60 % of approved evening kW (SIMULATED)"),
    "days_residential": ("Qualifying days per year, residential", "days", (120, 150, 180), _A),
    "days_commercial": ("Qualifying days per year, commercial", "days", (220, 250, 280), _A),
    "days_industrial": ("Qualifying days per year, industrial", "days", (250, 280, 300), _A),
    "demand_realisation": ("Share of daily demand-charge reduction that lowers the monthly maximum demand", "share",
                           (0.5, 0.8, 1.0), _A + "; a monthly MD falls only if every day of the month achieves it"),
    "discount_rate": ("Discount rate", "share", (0.12, 0.10, 0.09), _A),
    "tariff_scale": ("Retail tariff level", "× modelled tariff", (1.0, 1.0, 1.0),
                     "scales the modelled tariffs' energy and demand components (bill savings and lost revenue)"),
    "solar_scale": ("Solar generation", "× forecast", (1.0, 1.0, 1.0),
                    "applied to all sites' PV forecast in the network run (changes the plans)"),
    "incentive_rs_per_kwh": ("DR reward to households (paid by DISCOM)", "₹/kWh", (1.0, 2.0, 3.0),
                             "ASSUMED; platform registry low/base/high"),
    "ci_incentive_rs_per_kwh": ("DR incentive to C&I sites (paid by DISCOM)", "₹/kWh", (1.0, 2.0, 3.0), _A),
    "price_diff_scale": ("Energy-price differential", "× IEX DAM hourly shape", (0.8, 1.0, 1.2),
                         "scales the deviation of the IEX DAM hourly price from its daily mean (procurement value)"),
    "hh_equipment_rs": ("Household controller and smart plugs", "₹", (8000, 6000, 4000), _A + " (case library)"),
    "hh_subscription_rs_month": ("Household subscription", "₹/month", (99, 49, 0), _T),
    "hh_maintenance_rs_year": ("Household maintenance", "₹/year", (400, 300, 200), _A),
    "hh_operating_rs_year": ("Household operating cost (connectivity, standby)", "₹/year", (200, 100, 0), _A),
    "hh_life_years": ("Household equipment life", "years", (7, 7, 7), _A),
    "mall_controls_rs": ("Mall controls and integration", "₹", (1500000, 1200000, 900000), _A + " (case library)"),
    "mall_platform_rs_month": ("Mall platform fee", "₹/month", (40000, 25000, 15000), _T),
    "mall_maintenance_rs_year": ("Mall maintenance", "₹/year", (150000, 120000, 90000), _A),
    "mall_comfort_rs_year": ("Mall comfort and tenant cost of pre-cooling / set-point moves", "₹/year",
                             (200000, 100000, 50000), _A),
    "mall_export_rs_per_kwh": ("Mall export rate", "₹/kWh", (0.0, 0.0, 0.0),
                               "export not permitted at the modelled site (export limit 0 kW)"),
    "mall_life_years": ("Mall project life", "years", (10, 10, 10), _A),
    "cem_controls_rs": ("Cement controls and integration", "₹", (2500000, 2000000, 1500000), _A + " (case library)"),
    "cem_platform_rs_month": ("Cement platform fee", "₹/month", (60000, 40000, 25000), _T),
    "cem_maintenance_rs_year": ("Cement maintenance", "₹/year", (250000, 200000, 150000), _A),
    "cem_reschedule_rs_per_day": ("Cement rescheduling (shift premium, supervision)", "₹/day", (6000, 3000, 1500), _A),
    "cem_wear_rs_per_start": ("Mill wear per extra start", "₹/start", (15000, 8000, 4000), _A),
    "cem_start_kwh": ("Extra energy per mill start", "kWh/start", (800, 500, 300), _A),
    "cem_inventory_rs_per_day": ("Silo inventory and dispatch coordination", "₹/day", (3000, 1500, 500), _A),
    "cem_life_years": ("Cement project life", "years", (10, 10, 10), _A),
    "agg_cloud_res_rs_month": ("Aggregator cloud and data cost per home", "₹/month", (60, 40, 25), _A),
    "agg_cloud_ci_rs_month": ("Aggregator cloud and data cost per C&I site", "₹/month", (8000, 5000, 3000), _A),
    "agg_cac_res_rs": ("Acquisition cost per home (CAC)", "₹", (2500, 1500, 800), _A),
    "agg_cac_ci_rs": ("Acquisition cost per C&I site (CAC)", "₹", (300000, 200000, 100000), _A),
    "agg_integration_ci_rs": ("Aggregator-borne integration per C&I site", "₹", (400000, 250000, 150000), _A),
    "agg_support_res_rs_year": ("Support per home", "₹/year", (300, 200, 120), _A),
    "agg_support_ci_rs_year": ("Support per C&I site", "₹/year", (200000, 120000, 80000), _A),
    "agg_fixed_rs_year": ("Aggregator fixed operations (team, compliance)", "₹/year", (12000000, 8000000, 6000000), _A),
    "agg_signup_incentive_rs": ("Aggregator sign-up incentive per home", "₹", (500, 300, 200), _A),
    "agg_flex_fee_rs_dt_month": ("Flexibility service fee paid by DISCOM per DT", "₹/DT-month", (500, 1000, 2000),
                                 _T + "; platform registry low/base/high"),
    "agg_perf_fee_rs_per_kwh": ("Performance-linked fee paid by DISCOM", "₹/delivered kWh", (0.25, 0.5, 0.75), _T),
    "discom_integration_rs_per_dt": ("DISCOM integration per DT", "₹", (80000, 40000, 20000),
                                     _A + "; platform registry"),
    "discom_hw_subsidy_rs_per_home": ("DISCOM hardware subsidy per home", "₹", (0, 0, 0),
                                      "0 by default: the household pays its own equipment (avoids double counting)"),
    "discom_admin_rs_year": ("DISCOM programme administration", "₹/year", (300000, 200000, 100000), _A),
    "discom_mv_rs_per_dt_year": ("DISCOM M&V per DT", "₹/year", (10000, 5000, 2000), _A + "; platform registry"),
    "discom_years": ("DISCOM programme horizon", "years", (5, 5, 5), _A),
    "loss_factor_pct": ("Technical loss factor on avoided peak energy", "%", (None, None, None),
                        "NOT COMPUTED unless supplied (needs a feeder loss study)"),
    "deferral_cost_rs": ("Network augmentation that could be deferred", "₹", (None, None, None),
                         "NOT COMPUTED unless supplied (needs a planned augmentation, its cost and date)"),
    "deferral_years": ("Years of deferral", "years", (None, None, None), "with deferral_cost_rs"),
    "capacity_rs_per_kw_year": ("Avoided peak capacity cost", "₹/kW-year", (None, None, None),
                                "NOT COMPUTED unless supplied (no capacity price assumed)"),
    "deviation_rate_rs_per_kwh": ("Deviation settlement rate for SLDC/system value", "₹/kWh", (None, None, None),
                                  "NOT COMPUTED unless supplied"),
    "sldc_processing_rs_year": ("SLDC cost to process aggregate flexibility forecasts", "₹/year",
                                (200000, 100000, 50000), _A),
}
NONE_OK = {k for k, v in PARAMS.items() if v[2][1] is None}


class RunError(ValueError):
    pass


def case_params(case: str, overrides: dict | None = None) -> dict:
    if case not in CASES:
        raise RunError(f"unknown case {case!r}")
    i = CASES.index(case)
    p = {k: v[2][i] for k, v in PARAMS.items()}
    for k, v in (overrides or {}).items():
        if k not in PARAMS:
            raise RunError(f"unknown economic input {k!r}")
        if v is None or v == "":
            if k in NONE_OK:
                p[k] = None
                continue
            raise RunError(f"{k} needs a value")
        try:
            x = float(v)
        except (TypeError, ValueError):
            raise RunError(f"{k} must be a number")
        if not np.isfinite(x) or x < 0:
            raise RunError(f"{k} must be zero or positive")
        if PARAMS[k][1] == "share" and k != "discount_rate" and x > 1:
            raise RunError(f"{k} is a share between 0 and 1")
        if k == "discount_rate" and x >= 1:
            raise RunError("discount_rate is a fraction, e.g. 0.10")
        if PARAMS[k][1] in ("days",) and x > 365:
            raise RunError(f"{k} cannot exceed 365")
        p[k] = x
    return p


# ---------------------------------------------------------------------------------------------- inputs and caching
_PLAN_CACHE: dict = {}
_LOCK = threading.Lock()


def _demo():
    if not hasattr(_demo, "d"):
        _demo.d = json.loads(DEMO.read_text(encoding="utf-8"))
    return _demo.d


def _plan(site: str, scn: dict) -> dict:
    key = (site, json.dumps(scn, sort_keys=True, default=str),
           "" if scn.get("weather") == "reference" else time.strftime("%Y-%m-%d %H"))   # forecasts refresh hourly
    if key in _PLAN_CACHE:
        return _PLAN_CACHE[key]
    r = T.plan(site, scn)
    with _LOCK:
        if len(_PLAN_CACHE) > 48:
            _PLAN_CACHE.pop(next(iter(_PLAN_CACHE)))
        _PLAN_CACHE[key] = r
    return r


def normalise(inp: dict | None) -> dict:
    inp = copy.deepcopy(inp or {})
    unknown = set(inp) - {"sites", "network", "econ", "label"}
    if unknown:
        raise RunError("unknown run field(s): " + ", ".join(sorted(unknown)))
    sites = inp.get("sites") or {}
    if not isinstance(sites, dict) or set(sites) - set(SITE_IDS):
        raise RunError("sites must be an object with keys home, mall, cement")
    out_sites = {}
    for s in SITE_IDS:
        sc = dict(sites.get(s) or {})
        sc.setdefault("weather", "reference")
        out_sites[s] = sc
    net = dict(copy.deepcopy(NETWORK_DEFAULTS), **(inp.get("network") or {}))
    if set(net) - set(NETWORK_DEFAULTS):
        raise RunError("network accepts participation_pct, devices, decisions, objective")
    try:
        net["participation_pct"] = float(net["participation_pct"])
    except (TypeError, ValueError):
        raise RunError("participation_pct must be a number")
    if not 0 <= net["participation_pct"] <= 100:
        raise RunError("participation_pct must be between 0 and 100")
    dv = net["devices"]
    if not isinstance(dv, dict) or set(dv) - {"ac", "pump", "ev"}:
        raise RunError("devices: {ac, pump, ev} booleans")
    net["devices"] = {k: bool(dv.get(k, True)) for k in ("ac", "pump", "ev")}
    if net["objective"] not in ("peak_cost", "cost"):
        raise RunError("objective must be peak_cost (transformer and feeder peak first) or cost")
    dec = net["decisions"] or []
    if dec:
        from ..experiments.fullsite import engine as E
        try:
            dec = E._validate_decisions(dec)
        except E.ConfigError as e:
            raise RunError(str(e))
        if any(d["decision"] == "other_window" for d in dec):
            raise RunError("decisions: accept, decline or no_response (a customer window needs the Stage 13 planner)")
    net["decisions"] = dec
    econ = dict(inp.get("econ") or {})
    case = econ.get("case", "base")
    if case not in CASES:
        raise RunError("econ.case must be conservative, base or optimistic")
    ov = econ.get("overrides") or {}
    if not isinstance(ov, dict) or set(ov) - set(CASES):
        raise RunError("econ.overrides must be an object keyed by case")
    for c, o in ov.items():
        case_params(c, o)                               # validates
    return dict(sites=out_sites, network=net, econ=dict(case=case, overrides=ov), label=str(inp.get("label", ""))[:80])


# ---------------------------------------------------------------------------------------------- helpers

def _a(x):
    return np.asarray(x, float)


def _kwh(x, w=None):
    x = _a(x)
    return float((x if w is None else x[w[0]:w[1]]).sum() * DT_H)


def _hh(b):
    b = int(b) % 96
    return f"{b // 4:02d}:{(b % 4) * 15:02d}"


def _windows(mask):
    out, i = [], 0
    m = list(bool(v) for v in mask)
    while i < len(m):
        if m[i]:
            j = i
            while j < len(m) and m[j]:
                j += 1
            out.append(dict(from_block=i, to_block=j, label=f"{_hh(i)}–{_hh(j) if j < 96 else '24:00'}"))
            i = j
        else:
            i += 1
    return out


def _r(x, n=3):
    return np.round(_a(x), n).tolist()


def _starts(kw, thr):
    on = _a(kw) > thr
    return int(np.sum(on[1:] & ~on[:-1]) + (1 if on[0] else 0))


def _funnel_kwh(plan, stage):
    for f in plan.get("funnel") or []:
        if f["stage"] == stage:
            return float(f["kwh"] or 0.0)
    return 0.0


def _ratio(num, den, lo=0.0, hi=2.0, floor=0.05):
    num, den = _a(num), _a(den)
    return np.where(den > floor, np.clip(num / np.maximum(den, 1e-9), lo, hi), 1.0)


# ---------------------------------------------------------------------------------------------- the run
def compute(inp: dict | None = None) -> dict:
    from . import neighbourhood as N
    t0 = time.time()
    x = normalise(inp)
    sscale = case_params(x["econ"]["case"], x["econ"]["overrides"].get(x["econ"]["case"]))["solar_scale"]
    scn = {s: (dict(x["sites"][s], solar_scale=round(float(x["sites"][s].get("solar_scale", 1.0)) * sscale, 4))
               if sscale != 1.0 else x["sites"][s]) for s in SITE_IDS}
    plans = {s: _plan(s, scn[s]) for s in SITE_IDS}
    for s, p in plans.items():
        if p.get("status") != "OK":
            raise RunError(f"{s}: plan failed: {'; '.join(p.get('reasons') or []) or p.get('status')}")
    ref_home = _plan("home", dict(weather="reference"))
    home = plans["home"]
    weather = {s: dict(source=p["weather"]["source"], date=p["weather"]["date"]) for s, p in plans.items()}
    case = x["econ"]["case"]
    P = {c: case_params(c, x["econ"]["overrides"].get(c)) for c in CASES}
    df = P[case]["delivery_factor"]
    pv_ratio = {q: _ratio(home["solar"][q], ref_home["solar"]["q50"]) for q in ("q10", "q50", "q90")}
    nb, mode = None, "coordinated"
    try:
        nb = N.coordinate(x["network"]["participation_pct"], x["network"]["devices"], x["network"]["decisions"],
                          pv_ratio["q50"], home["grid"]["unmanaged"], home["grid"]["expected"], x["network"]["objective"])
    except N.NeighbourhoodUnavailable:
        mode = "fallback_scaled"
    except ValueError as e:                                 # engine ConfigError (e.g. a decision for a missing device)
        raise RunError(str(e))
    run_id = "R-" + hashlib.sha256(json.dumps(dict(x={k: v for k, v in x.items() if k != "label"}, w=weather, m=mode, v="3.2"),
                                              sort_keys=True, default=str).encode()).hexdigest()[:12]
    temp = _a(home["weather"]["temp_c"])
    comp = _residential(nb, home, ref_home, pv_ratio, x) if nb else _residential_fallback(home, ref_home, x)
    for s in ("mall", "cement"):
        comp[DT_OF_SITE[s]] = _ci_component(plans[s], s)
    for c in comp.values():
        c["realised"] = c["unmanaged"] + df * (c["planned"] - c["unmanaged"])
        c["reduction_kw"] = np.clip(c["unmanaged"] - c["planned"], 0, None)
        c["increase_kw"] = np.clip(c["planned"] - c["unmanaged"], 0, None)
    price = _a(nb["price_hourly"]) if nb else _a(_demo()["series"]["price_hourly_rs_kwh"])
    price_basis = nb["price_basis"] if nb else "IEX DAM 2025 hourly means (platform demonstration day)"
    network = _network(comp, temp)
    vb = {k: _virtual_battery(k, c, network, df) for k, c in comp.items()}
    vb["FDR-01"] = _virtual_battery_feeder(comp, network, df)
    flex = _flexibility(comp, plans, df)
    sldc = _sldc(comp, network, flex, price, df)
    discom = _discom(comp, network, plans, nb, price, price_basis, vb, flex, df, x)
    mv = _mv(comp, network, flex, df)
    econ = {c: _economics(c, P[c], comp, plans, nb, price, network, flex, x) for c in CASES}
    checks = _checks(plans, flex, econ, network, comp, vb)
    run = dict(
        run_id=run_id, version="3.2", created=time.strftime("%Y-%m-%d %H:%M:%S"), runtime_s=None, inputs=x, status="OK",
        label=x["label"], residential_mode=mode,
        provenance=dict(
            mode="SIMULATION - no live utility, meter or SLDC connection",
            network=LABEL, connectors="Lines between assets are schematic connections, not cable or line routes.",
            residential=("MODELLED households (base-load profiles assigned from 84 real CEEW 2020 meters; no physical "
                         "connection of those meters to these transformers is implied) with modelled AC, pump and EV; "
                         "coordinated at transformer level by the Final full-site LP (hard DT and feeder limits)")
            if nb else ("RESIDENTIAL FALLBACK: network data not downloaded, so DT-01 is the V3.1 scaled DT-01 platform "
                        "demonstration (150 homes); run run_v3.bat to download the data for the coordinated neighbourhood"),
            sites="Mall and cement: MODELLED (equipment library + site MILP); reference home: MODELLED",
            weather={s: plans[s]["weather"]["label"] for s in SITE_IDS},
            solar="cluster rooftop PV follows the reference home's forecast ratio to the reference day (per 15 min)",
            prices=price_basis, delivery=f"SIMULATED EXECUTION: {df:.0%} of scheduled flexibility delivered ({case} case)",
            verification="No measured data: measured and independently verified flexibility are not available",
            economics="ASSUMED, editable inputs; conservative / base / optimistic; negative results reported as is"),
        neighbourhood=_nb_public(nb, x) if nb else None,
        hierarchy=_hierarchy(comp, network, vb, plans),
        sites={s: plans[s] for s in SITE_IDS},
        network=network, virtual_battery=vb, flexibility=flex, sldc=sldc, discom=discom, mv=mv,
        economics=dict(active_case=case, cases=econ, params=_param_table(P), rules=ECONOMIC_RULES),
        checks=checks)
    run["runtime_s"] = round(time.time() - t0, 2)
    return run


# ---------------------------------------------------------------------------------------------- components
def _residential(nb, home, ref_home, pv_ratio, x):
    out = {}
    hb = _a(home["demand"]["q90"]) / np.maximum(_a(home["demand"]["q50"]), 1e-6)
    for t, d in nb["dts"].items():
        band = 1 + (hb - 1) / np.sqrt(max(d["homes"], 1))     # diversity: independent household errors (ASSUMED)
        pv50 = _a(d["pv"])
        pv10 = pv50 * _ratio(pv_ratio["q10"], pv_ratio["q50"], 0, 1)
        pv90 = pv50 * _ratio(pv_ratio["q90"], pv_ratio["q50"], 1, 2)
        gross_c = _a(d["coordinated"]) + pv50
        if d["reference_home"]:
            pv50 = pv50 + _a(home["solar"]["q50"])
            pv10 = pv10 + _a(home["solar"]["q10"])
            pv90 = pv90 + _a(home["solar"]["q90"])
        out[t] = dict(kind="residential", sites=["home", f"SITE-CL-{t.replace('-', '')}"] if d["reference_home"] else
                      [f"SITE-CL-{t.replace('-', '')}"], homes=d["homes"], cluster_homes=d["cluster_homes"],
                      pv_homes=d["pv_homes"] + (1 if d["reference_home"] else 0),
                      unmanaged=_a(d["unmanaged"]), planned=_a(d["coordinated"]),
                      stress=_a(d["coordinated"]) + gross_c * (band - 1) + (_a(d["pv"]) - _a(d["pv"]) *
                                                                            _ratio(pv_ratio["q10"], pv_ratio["q50"], 0, 1)),
                      pv=dict(q10=pv10, q50=pv50, q90=pv90),
                      cat=dict(gross=_a(d["gross"]) + (_a(home["demand"]["q50"]) if d["reference_home"] else 0),
                               essential=_a(d["essential"]) + (_a(home["demand"]["essential"]) if d["reference_home"] else 0),
                               flexible=_a(d["flexible"]) + (_a(home["demand"]["flexible"]) if d["reference_home"] else 0),
                               technical=_a(d["technical"]) + (_ref_flex(home) if d["reference_home"] else 0),
                               approved=_a(d["approved"]) + (_ref_flex(home) if d["reference_home"] else 0),
                               scheduled=_a(d["scheduled"]) + (_ref_red(home) if d["reference_home"] else 0),
                               absorbed=_a(d["absorbed"]) + (_ref_inc(home) if d["reference_home"] else 0)),
                      by_kind={k: _a(v) for k, v in d["scheduled_by_kind"].items()},
                      participation=dict(eligible_homes=d["eligible_homes"], enrolled_homes=d["enrolled_homes"],
                                         enrolled_devices=d["enrolled_devices"], devices_by_kind=d["devices_by_kind"],
                                         reference_home=d["reference_home"]),
                      comfort_warm_k_hours=d["comfort_warm_k_hours"],
                      rating=dict(kva=nb["ratings"][t]["kva"], pf=nb["ratings"][t]["pf"], threshold_pct=80.0,
                                  basis=f"Final full-site network: {nb['ratings'][t]['kva']:.0f} kVA, pf "
                                        f"{nb['ratings'][t]['pf']}, 80 % DISCOM operating threshold"))
        if d["reference_home"]:
            out[t]["by_kind"]["reference_home"] = _ref_red(home)
    return out


def _ref_flex(home):
    return sum((_a(d["habitual_kw"]) for d in home["plan_devices"] if d["kind"] != "battery"), np.zeros(96))


def _ref_red(home):
    return sum((np.clip(_a(d["habitual_kw"]) - _a(d["plan_kw"]), 0, None) for d in home["plan_devices"]
                if d["kind"] != "battery"), np.zeros(96))


def _ref_inc(home):
    return sum((np.clip(_a(d["plan_kw"]) - _a(d["habitual_kw"]), 0, None) for d in home["plan_devices"]
                if d["kind"] != "battery"), np.zeros(96))


def _residential_fallback(home, ref_home, x):
    """V3.1 method, labelled: DT-01 of the platform demonstration scaled by participation and the home's response."""
    S = _demo()["series"]
    ref_sched = _funnel_kwh(ref_home, "Scheduled")
    f_home = float(np.clip(_funnel_kwh(home, "Scheduled") / ref_sched, 0, 3)) if ref_sched > 1e-6 else 0.0
    n_part = HOUSEHOLDS_FALLBACK * x["network"]["participation_pct"] / 100
    pv_ref, pv_s = _a(ref_home["solar"]["q50"]), _a(home["solar"]["q50"])
    u0, m0 = _a(S["unmanaged"]), _a(S["managed"])
    gross0 = u0 + PV_HOMES_FALLBACK * pv_ref
    ds = float(home["scenario"].get("demand_scale", 1.0))
    u = gross0 * ds - PV_HOMES_FALLBACK * pv_s
    delta = (m0 - u0) * (n_part / DEMO_PARTICIPANTS) * f_home
    pv = PV_HOMES_FALLBACK * pv_s
    return {"DT-01": dict(kind="residential", sites=["home", "SITE-CL-DT01"], homes=HOUSEHOLDS_FALLBACK,
                          cluster_homes=HOUSEHOLDS_FALLBACK, pv_homes=PV_HOMES_FALLBACK, unmanaged=u, planned=u + delta,
                          stress=u + delta + gross0 * 0.06, pv=dict(q10=pv * 0.7, q50=pv, q90=pv * 1.1),
                          cat=dict(gross=gross0 * ds, essential=gross0 * ds - np.clip(-delta, 0, None) * 0,
                                   flexible=np.zeros(96), technical=np.zeros(96), approved=np.zeros(96),
                                   scheduled=np.clip(-delta, 0, None), absorbed=np.clip(delta, 0, None)),
                          by_kind=dict(scaled=np.clip(-delta, 0, None)),
                          participation=dict(eligible_homes=HOUSEHOLDS_FALLBACK, enrolled_homes=round(n_part),
                                             enrolled_devices=None, devices_by_kind=None, reference_home=False,
                                             fallback=True), comfort_warm_k_hours=None,
                          rating=dict(kva=160.0, pf=0.8, threshold_pct=80.0,
                                      basis="RESIDENTIAL FALLBACK: platform DT-01 rating 160 kVA, pf 0.8"))}


def _ci_component(p, site):
    g = p["grid"]
    devs = [d for d in p["plan_devices"] if d["kind"] != "battery"]
    hab = sum((_a(d["habitual_kw"]) for d in devs), np.zeros(96))
    plan = sum((_a(d["plan_kw"]) for d in devs), np.zeros(96))
    unav = set(p["scenario"].get("unavailable") or [])
    appr = sum((_a(d["habitual_kw"]) for d in devs if d["name"] not in unav), np.zeros(96))
    e = HBY[DT_OF_SITE[site]]
    by_kind = {}
    for d in devs:
        k = {"thermal": "hvac", "ev": "ev_charging", "store": "process", "run": "process"}.get(d["kind"], d["kind"])
        by_kind[k] = by_kind.get(k, np.zeros(96)) + np.clip(_a(d["habitual_kw"]) - _a(d["plan_kw"]), 0, None)
    return dict(kind=CATEGORY[DT_OF_SITE[site]], sites=[site], homes=None, pv_homes=None,
                unmanaged=_a(g["unmanaged"]), planned=_a(g["expected"]), stress=_a(g["conservative"]),
                pv={q: _a(p["solar"][q]) for q in ("q10", "q50", "q90")},
                cat=dict(gross=_a(p["demand"]["q50"]), essential=_a(p["demand"]["essential"]),
                         flexible=_a(p["demand"]["flexible"]), technical=hab, approved=appr,
                         scheduled=np.clip(hab - plan, 0, None), absorbed=np.clip(plan - hab, 0, None)),
                by_kind=by_kind, participation=dict(devices=len(devs), approved_devices=len([d for d in devs if d["name"] not in unav])),
                rating=dict(kva=e["rating_kva"], pf=e["pf"], threshold_pct=e["threshold_pct"], basis=e["basis"]))


# ---------------------------------------------------------------------------------------------- network + thermal
def _thermal(kw, rating_kva, pf, temp):
    from ..config import TransformerCfg
    from .. import thermal as TH
    c = TransformerCfg(rating_kva=rating_kva, power_factor=pf)
    K = np.abs(_a(kw)) / pf / rating_kva
    r = TH.day_cycle(K, temp, c)
    return dict(max_hotspot_c=float(r["hotspot_max"].max()), loss_of_life_h=float(r["loss_of_life_h"]),
                hotspot_c=_r(r["hotspot_max"], 1))


def _stats(v, threshold_kw, limit_kw):
    v = _a(v)
    over = v > threshold_kw + 1e-9
    return dict(peak_kw=float(v.max()), peak_at=_hh(int(np.argmax(v))), min_kw=float(v.min()), energy_kwh=_kwh(v),
                utilisation_pct=100 * float(v.max()) / limit_kw, blocks_above_threshold=int(over.sum()),
                max_over_threshold_kw=float(max(0.0, (v - threshold_kw).max())),
                blocks_above_limit=int((v > limit_kw + 1e-9).sum()), overload_kwh=float(np.clip(v - limit_kw, 0, None).sum() * DT_H),
                evening_peak_kw=float(v[EVENING[0]:EVENING[1]].max()), reverse_flow_blocks=int((v < -1e-6).sum()))


KEYS = ("unmanaged", "planned", "realised", "stress")


def _network(comp, temp):
    from ..platform import network as PN
    assets, dts = [], {}
    for t, c in comp.items():
        e = HBY.get(t, dict(name=t, parent=FEEDER_OF[t], lat=27.5035, lon=77.6600))
        rt = c["rating"]
        lim = rt["kva"] * rt["pf"]
        thr = lim * rt["threshold_pct"] / 100
        ser = {k: c[k] for k in KEYS}
        dts[t] = ser
        th = {k: _thermal(ser[k], rt["kva"], rt["pf"], temp) for k in ("unmanaged", "planned")}
        st = {k: _stats(v, thr, lim) for k, v in ser.items()}
        risk = PN._risk(st["unmanaged"]["utilisation_pct"], st["unmanaged"]["blocks_above_threshold"],
                        th["unmanaged"]["max_hotspot_c"], 100 * float(c["stress"].max()) / lim,
                        _kwh(c["reduction_kw"], EVENING))
        name = e["name"] if t != "DT-01" or c["homes"] != HOUSEHOLDS_FALLBACK else "DT-01 (RESIDENTIAL FALLBACK, scaled)"
        assets.append(dict(id=t, kind="transformer", dt_kind=c["kind"], name=name, parent=FEEDER_OF[t],
                           limit_kw=lim, threshold_kw=thr, rating_kva=rt["kva"], pf=rt["pf"], threshold_pct=rt["threshold_pct"],
                           basis=rt["basis"], ownership=e.get("ownership", "DISCOM"), lat=e["lat"], lon=e["lon"],
                           sites=c["sites"], homes=c.get("homes"), series={k: _r(v) for k, v in ser.items()}, stats=st,
                           thermal=dict(unmanaged={k: v for k, v in th["unmanaged"].items() if k != "hotspot_c"},
                                        planned={k: v for k, v in th["planned"].items() if k != "hotspot_c"},
                                        hotspot_unmanaged_c=th["unmanaged"]["hotspot_c"], hotspot_planned_c=th["planned"]["hotspot_c"],
                                        method="IEC 60076-7 difference equations, ONAN parameters (suryasetu/thermal.py); "
                                               "ambient = reference-home weather; MODELLED"),
                           risk=risk))
    feeders = {}
    for fid in ("FDR-01", "FDR-02", "FDR-03"):
        e = HBY[fid]
        members = [t for t in comp if FEEDER_OF[t] == fid]
        ser = {k: sum((_a(dts[m][k]) for m in members), np.zeros(96)) for k in KEYS}
        feeders[fid] = ser
        lim = 265.2 if fid == "FDR-01" else float(np.sqrt(3) * 11.0 * e["ampacity_a"] * e["pf"])
        st = {k: _stats(v, lim, lim) for k, v in ser.items()}
        dr = sum((comp[m]["reduction_kw"] for m in members), np.zeros(96))
        assets.append(dict(id=fid, kind="feeder", name=e["name"], parent="SS-A", limit_kw=lim, threshold_kw=lim,
                           basis=e["basis"], children=members, lat=e["lat"], lon=e["lon"], series={k: _r(v) for k, v in ser.items()},
                           stats=st, demand_response=dict(evening_scheduled_kwh=_kwh(dr, EVENING), max_reduction_kw=float(dr.max())),
                           losses="NOT COMPUTED: active-power sum of the modelled connections, no load-flow or losses",
                           coverage="only the modelled connections; a real feeder would carry others"))
    s = HBY["SS-A"]
    ser = {k: sum((_a(feeders[f][k]) for f in feeders), np.zeros(96)) for k in KEYS}
    lim = s["rating_kva"] * s["pf"]
    assets.append(dict(id="SS-A", kind="substation", name=s["name"], parent="DIV-01", limit_kw=lim,
                       threshold_kw=s["firm_kva"] * s["pf"], rating_kva=s["rating_kva"], firm_kw=s["firm_kva"] * s["pf"],
                       basis=s["basis"], children=list(feeders), lat=s["lat"], lon=s["lon"],
                       transformers=len(comp), series={k: _r(v) for k, v in ser.items()},
                       stats={k: _stats(v, s["firm_kva"] * s["pf"], lim) for k, v in ser.items()},
                       threshold_note="threshold = firm (N-1) capacity"))
    return dict(label=LABEL, connector_note="Lines between assets are schematic connections, not cable or line routes.",
                assets=assets, series_keys=dict(unmanaged="Without SuryaSetu (unmanaged)", planned="Coordinated plan (P50 forecast)",
                                                realised="Simulated realisation (delivery factor applied)",
                                                stress="Plan on a stress day (high demand, low solar)"))


# ---------------------------------------------------------------------------------------------- virtual battery
VB_NOTE = ("A neighbourhood virtual battery is coordinated flexible demand, not stored electricity. 'Deferred energy' is "
           "the running balance of flexible-device energy moved later (+) or brought forward (−) relative to the "
           "unmanaged schedule; every deferred kWh is a recovery obligation that must be consumed later (EV charge, "
           "tank refill, cooling), which is why recovery adds load (rebound) after the window. It is not a state of "
           "charge and cannot be discharged on demand.")


def _vb_core(unm, plan, cat, lim, thr, df, pv):
    unm, plan = _a(unm), _a(plan)
    red, inc = np.clip(unm - plan, 0, None), np.clip(plan - unm, 0, None)
    dev_red, dev_inc = _a(cat["scheduled"]), _a(cat["absorbed"])
    deferred = np.cumsum((dev_red - dev_inc) * DT_H)
    peak_b, peak_c = float(unm.max()), float(plan.max())
    ev_b, ev_c = float(unm[EVENING[0]:EVENING[1]].max()), float(plan[EVENING[0]:EVENING[1]].max())
    i_max = int(np.argmax(deferred))
    rec = (np.arange(96) > i_max) & (dev_inc > 1e-6)
    reb_mask = (plan > unm + 1e-6) & ((np.arange(96) < SOLAR[0]) | (np.arange(96) >= SOLAR[1]))
    reb_peak = float(plan[reb_mask].max()) if reb_mask.any() else None
    pvm = _a(pv)
    return dict(
        series=dict(unmanaged=_r(unm), coordinated=_r(plan), essential=_r(cat["essential"]), flexible=_r(cat["flexible"]),
                    technical=_r(cat["technical"]), approved=_r(cat["approved"]), scheduled=_r(dev_red),
                    delivered_simulated=_r(df * dev_red), absorbed=_r(dev_inc), remaining=_r(np.clip(_a(cat["approved"]) - dev_red, 0, None)),
                    deferred_kwh=_r(deferred), headroom_kw=_r(lim - plan), loading_pct=_r(100 * plan / lim),
                    measured=None),
        baseline_peak_kw=peak_b, coordinated_peak_kw=peak_c, peak_reduction_kw=peak_b - peak_c,
        peak_reduction_pct=100 * (peak_b - peak_c) / peak_b if peak_b > 0 else None,
        evening_peak_baseline_kw=ev_b, evening_peak_coordinated_kw=ev_c,
        evening_peak_reduction_pct=100 * (ev_b - ev_c) / ev_b if ev_b > 0 else None,
        design_target_pct=PEAK_TARGET_PCT,
        energy_shifted_kwh=float(dev_red.sum() * DT_H), solar_hour_increase_kwh=float(inc[SOLAR[0]:SOLAR[1]].sum() * DT_H),
        evening_reduction_kwh=float((unm - plan)[EVENING[0]:EVENING[1]].sum() * DT_H),
        rebound_kwh=float(inc[reb_mask].sum() * DT_H), rebound_peak_kw=reb_peak,
        rebound_risk="high" if reb_peak is not None and reb_peak > thr else "watch" if reb_peak is not None and reb_peak > 0.9 * thr else "low",
        available_power_kw_max=float(_a(cat["approved"]).max()),
        approved_energy_kwh_evening=_kwh(cat["approved"], EVENING), scheduled_kwh=float(dev_red.sum() * DT_H),
        delivered_simulated_kwh=float(df * dev_red.sum() * DT_H), measured_kwh=None, verified_kwh=None,
        max_deferred_kwh=float(max(0.0, deferred.max())), max_deferred_at=_hh(i_max), end_of_day_balance_kwh=float(deferred[-1]),
        end_of_day_meaning=("consumption avoided and not recovered (comfort band / efficiency)" if deferred[-1] > 0.05 else
                            "extra energy consumed (pre-cooling, standing losses)" if deferred[-1] < -0.05 else "fully recovered"),
        recovery_window=[w["label"] for w in _windows(rec)],
        recovery_obligation_kwh=float(max(0.0, max(0.0, deferred.max()) - max(0.0, deferred[-1]))),
        min_headroom_kw=float((lim - plan).min()), min_headroom_at=_hh(int(np.argmin(lim - plan))),
        solar_kwh=_kwh(pvm), note=VB_NOTE)


def _virtual_battery(t, c, network, df):
    a = next(x for x in network["assets"] if x["id"] == t)
    out = _vb_core(c["unmanaged"], c["planned"], c["cat"], a["limit_kw"], a["threshold_kw"], df, c["pv"]["q50"])
    out.update(asset=t, kind=c["kind"], limit_kw=a["limit_kw"], threshold_kw=a["threshold_kw"], participation=c["participation"],
               thermal=a["thermal"], constraints=_constraints(t, c, a))
    return out


def _virtual_battery_feeder(comp, network, df):
    members = [t for t in comp if FEEDER_OF[t] == "FDR-01"]
    a = next(x for x in network["assets"] if x["id"] == "FDR-01")
    cat = {k: sum((_a(comp[m]["cat"][k]) for m in members), np.zeros(96)) for k in comp[members[0]]["cat"]}
    out = _vb_core(a["series"]["unmanaged"], a["series"]["planned"], cat, a["limit_kw"], a["threshold_kw"], df,
                   sum((_a(comp[m]["pv"]["q50"]) for m in members), np.zeros(96)))
    out.update(asset="FDR-01", kind="neighbourhood", limit_kw=a["limit_kw"], threshold_kw=a["threshold_kw"],
               members=members, constraints=[dict(kind="feeder limit", detail=f"FDR-01 {a['limit_kw']:.1f} kW (hard)",
                                                  binding=a["stats"]["planned"]["blocks_above_limit"] > 0)])
    return out


def _constraints(t, c, a):
    st = a["stats"]["planned"]
    out = [dict(kind="transformer limit", detail=f"{a['limit_kw']:.0f} kW ({a['rating_kva']:.0f} kVA × pf {a['pf']}) — hard",
                binding=st["blocks_above_limit"] > 0),
           dict(kind="operating threshold", detail=f"{a['threshold_kw']:.0f} kW ({a['threshold_pct']:.0f} %)",
                binding=st["blocks_above_threshold"] > 0)]
    if c["kind"] == "residential":
        out += [dict(kind="AC comfort", detail="indoor temperature within the 1 K borrow band", binding=None),
                dict(kind="water tank", detail="tank level within limits; end level ≥ unmanaged", binding=None),
                dict(kind="EV departure", detail="energy delivered before departure", binding=None),
                dict(kind="customer decision", detail="declined / unanswered devices keep their normal schedule", binding=None)]
    elif c["kind"] == "commercial":
        out += [dict(kind="comfort band", detail="chiller / AHU set points within the case limits", binding=None),
                dict(kind="contract demand", detail="site import ≤ contract demand", binding=None)]
    else:
        out += [dict(kind="production", detail="daily grinding target and dispatch deadline met", binding=None),
                dict(kind="silo", detail="silo inventory within limits", binding=None)]
    return out


# ---------------------------------------------------------------------------------------------- flexibility
STAGES = [("theoretical", "Theoretical", "flexible-equipment energy in the evening window (all eligible equipment)"),
          ("technical", "Technically available", "controllable interface and movable within its own limits"),
          ("approved", "Customer approved", "enrolled / approved by the customer"),
          ("scheduled", "Scheduled", "evening energy moved by the coordinated plan (P50 forecast)"),
          ("delivered_simulated", "Delivered (simulated)", "SIMULATED EXECUTION: delivery factor × scheduled"),
          ("measured", "Measured", "not available: no meter data in this demonstration"),
          ("verified", "Independently verified", "not available: needs metered data and an approved M&V baseline")]


def _flexibility(comp, plans, df):
    w = EVENING
    rows = {}
    for t, c in comp.items():
        k = c["cat"]
        if c["kind"] == "residential":
            rows[t] = dict(theoretical=_kwh(k["flexible"], w), technical=_kwh(k["technical"], w), approved=_kwh(k["approved"], w),
                           scheduled=_kwh(k["scheduled"], w))
        else:
            fn = {f["stage"]: f for f in plans[c["sites"][0]]["funnel"]}
            rows[t] = dict(theoretical=float(fn["Theoretical"]["kwh"]), technical=float(fn["Technically available"]["kwh"]),
                           approved=float(fn["Customer approved"]["kwh"]), scheduled=_kwh(k["scheduled"], w))
        rows[t].update(delivered_simulated=rows[t]["scheduled"] * df, measured=None, verified=None)
    funnel = []
    for key, l, note in STAGES:
        vals = {t: rows[t][key] for t in rows}
        tot = None if any(v is None for v in vals.values()) else float(sum(vals.values()))
        funnel.append(dict(key=key, stage=l, kwh=tot, by_asset=vals, note=note))
    cats = {}
    for t, c in comp.items():
        for k, v in c["by_kind"].items():
            lab = {"ac": "Residential AC", "pump": "Residential water pumps", "ev": "Residential EV charging",
                   "reference_home": "Reference home devices", "scaled": "Residential (scaled fallback)",
                   "hvac": "Commercial HVAC", "ev_charging": "Commercial EV charging",
                   "process": "Industrial process (mill, conveyors, air)" if c["kind"] == "industrial" else "Commercial process"}[k]
            cats[lab] = cats.get(lab, np.zeros(96)) + df * _a(v)
    total = sum((c["reduction_kw"] for c in comp.values()), np.zeros(96))
    by_feeder = {}
    for t in comp:
        f = by_feeder.setdefault(FEEDER_OF[t], dict(evening_scheduled_kwh=0.0, evening_delivered_simulated_kwh=0.0))
        f["evening_scheduled_kwh"] += rows[t]["scheduled"]
        f["evening_delivered_simulated_kwh"] += rows[t]["delivered_simulated"]
    return dict(window="18:00–23:00", funnel=funnel, by_asset=rows,
                by_category={k: dict(series_kw=_r(v), evening_kwh=_kwh(v, w)) for k, v in cats.items()},
                series={t: dict(scheduled_kw=_r(c["reduction_kw"]), delivered_simulated_kw=_r(df * c["reduction_kw"]),
                                absorbed_kw=_r(c["increase_kw"])) for t, c in comp.items()},
                total_scheduled_kw=_r(total), total_delivered_simulated_kw=_r(df * total), by_feeder=by_feeder,
                delivery_factor=df,
                note="kWh in the evening window 18:00–23:00. Delivered is SIMULATED. Measured and verified values are "
                     "not available (shown as —, never as 0).")


# ---------------------------------------------------------------------------------------------- SLDC aggregate
def _sldc(comp, network, flex, price, df):
    sub = next(a for a in network["assets"] if a["kind"] == "substation")
    fc, real, unm, stress = (_a(sub["series"][k]) for k in ("planned", "realised", "unmanaged", "stress"))
    err = real - fc
    sub_neg = fc < 0
    solar = {q: sum((_a(c["pv"][q]) for c in comp.values()), np.zeros(96)) for q in ("q10", "q50", "q90")}
    gross = sum((_a(c["cat"]["gross"]) for c in comp.values()), np.zeros(96))
    share = np.where(gross > 1e-6, solar["q50"] / np.maximum(gross, 1e-6), 0.0)
    day = slice(24, 72)
    low = np.zeros(96, bool)
    low[day] = price[day] <= np.percentile(price[day], 25)
    hi = price >= np.percentile(price, 75)
    red = _a(flex["total_delivered_simulated_kw"])
    dr = _windows(hi & (red > 1.0))
    for wnd in dr:
        sl = slice(wnd["from_block"], wnd["to_block"])
        wnd.update(mean_price_rs_kwh=float(price[sl].mean()), delivered_simulated_kwh=float(red[sl].sum() * DT_H))
    rich = _windows(share >= 0.10)
    congestion = []
    for a in network["assets"]:
        for k in KEYS:
            st = a["stats"][k]
            if st["blocks_above_threshold"]:
                congestion.append(dict(asset=a["id"], kind=a["kind"], series=k, blocks=st["blocks_above_threshold"],
                                       max_over_kw=st["max_over_threshold_kw"], threshold_kw=a["threshold_kw"],
                                       above_limit_blocks=st["blocks_above_limit"]))
    limiting = [dict(asset=c["asset"], detail=f"{c['blocks']} blocks above threshold in the plan")
                for c in congestion if c["series"] == "planned"]

    def ramps(v):
        d1, d4 = np.diff(v), v[4:] - v[:-4]
        return dict(max_up_15min_kw=float(d1.max()), max_down_15min_kw=float(d1.min()), max_up_1h_kw=float(d4.max()),
                    max_up_1h_at=_hh(int(np.argmax(d4)) + 4), evening_ramp_16_20_kw=float(v[80] - v[64]))
    by_feeder_series = {f: _r(sum((df * comp[t]["reduction_kw"] for t in comp if FEEDER_OF[t] == f), np.zeros(96)))
                        for f in ("FDR-01", "FDR-02", "FDR-03")}
    ev_unm, ev_fc = float(unm[EVENING[0]:EVENING[1]].max()), float(fc[EVENING[0]:EVENING[1]].max())
    return dict(
        area=f"Demonstration division DIV-01 / substation SS-A (modelled): residential neighbourhood "
             f"({sum((c.get('homes') or 0) for c in comp.values())} homes), one shopping mall, one cement grinding unit",
        recipient="SLDC-UP (role)", sender="DISCOM-DEMO (modelled)", authorised="aggregate only: no customer or device data",
        status="INFORMATIONAL AGGREGATE - not a certified, contracted or dispatchable resource. SuryaSetu has no "
               "authority over generation dispatch or individual equipment for the SLDC and makes no market bids. Using "
               "it would need programme qualification, contracts, telemetry and SLDC authorisation. No Grid-India or "
               "SLDC integration exists.",
        demand=dict(forecast_kw=_r(fc), simulated_kw=_r(real), unmanaged_kw=_r(unm), stress_kw=_r(stress), actual_kw=None,
                    actual_note="no measured area demand: the realisation is SIMULATED",
                    peak_forecast_kw=float(fc.max()), peak_forecast_at=_hh(int(np.argmax(fc))), peak_unmanaged_kw=float(unm.max()),
                    peak_simulated_kw=float(real.max()), peak_stress_kw=float(stress.max()), energy_mwh=_kwh(fc) / 1000,
                    ramps=dict(forecast=ramps(fc), unmanaged=ramps(unm)),
                    forecast_error=dict(kw=_r(err), mae_kw=float(np.abs(err).mean()), max_abs_kw=float(np.abs(err).max()),
                                        energy_kwh=float(np.abs(err).sum() * DT_H),
                                        basis=f"simulated realisation minus plan: the shortfall when only {df:.0%} of "
                                              "scheduled flexibility is delivered")),
        renewables=dict(solar_kw={q: _r(v) for q, v in solar.items()}, solar_mwh={q: _kwh(v) / 1000 for q, v in solar.items()},
                        variability=dict(q90_minus_q10_peak_kw=float((solar["q90"] - solar["q10"]).max()),
                                         max_15min_change_kw=float(np.abs(np.diff(solar["q50"])).max())),
                        solar_share=_r(share), solar_share_max=float(share.max()), renewable_rich=[w["label"] for w in rich],
                        wind=None, wind_note="no wind assets in the modelled area; state wind is not modelled",
                        local_surplus=_windows(sub_neg),
                        local_surplus_note="blocks where the area exports" if sub_neg.any() else
                        "none: the area never exports (C&I export not permitted; rooftop PV absorbed locally)",
                        market_surplus_windows=_windows(low),
                        market_surplus_note="daytime hours in the lowest price quartile of the IEX DAM day (hourly means): "
                                            "a proxy for system solar surplus",
                        shifting_opportunity_kwh=float(sum(c["increase_kw"][SOLAR[0]:SOLAR[1]].sum() for c in comp.values()) * DT_H)),
        flexibility=dict(funnel=flex["funnel"], scheduled_kw=flex["total_scheduled_kw"],
                         delivered_simulated_kw=flex["total_delivered_simulated_kw"],
                         by_discom={"DISCOM-DEMO": flex["funnel"][4]["kwh"]},
                         by_feeder=flex["by_feeder"], by_feeder_series=by_feeder_series,
                         by_area={"Residential neighbourhood (FDR-01)": flex["by_feeder"]["FDR-01"],
                                  "Commercial (FDR-02)": flex["by_feeder"]["FDR-02"],
                                  "Industrial (FDR-03)": flex["by_feeder"]["FDR-03"]},
                         by_category=flex["by_category"], by_asset=flex["by_asset"]),
        system=dict(evening_peak_unmanaged_kw=ev_unm, evening_peak_forecast_kw=ev_fc,
                    evening_peak_management_kw=ev_unm - ev_fc,
                    evening_peak_management_pct=100 * (ev_unm - ev_fc) / ev_unm if ev_unm > 0 else None,
                    solar_hour_absorption_kwh=float(sum(c["increase_kw"][SOLAR[0]:SOLAR[1]].sum() for c in comp.values()) * DT_H),
                    limiting_constraints=limiting),
        balancing=dict(reduction_available_kw=flex["total_delivered_simulated_kw"],
                       absorption_kw=_r(sum((_a(v["absorbed_kw"]) for v in flex["series"].values()), np.zeros(96))),
                       note="indicative: load reduction the plan delivers (simulated) and load it moves into other hours. "
                            "Not offered, not certified, not dispatchable."),
        dr_opportunities=dict(windows=dr, basis="IEX DAM hours in the top price quartile with delivered (simulated) "
                                                "reduction above 1 kW"),
        congestion=congestion, price_rs_kwh=_r(price))


# ---------------------------------------------------------------------------------------------- DISCOM
def _discom(comp, network, plans, nb, price, price_basis, vb, flex, df, x):
    sub = next(a for a in network["assets"] if a["kind"] == "substation")
    tx = sorted([a for a in network["assets"] if a["kind"] == "transformer"], key=lambda a: -a["risk"]["score"])
    insufficient = [dict(asset=a["id"], kind=a["kind"], overload_kwh=a["stats"]["planned"]["overload_kwh"],
                         blocks=a["stats"]["planned"]["blocks_above_limit"],
                         note="flexibility is insufficient here: the coordinated plan still exceeds the limit — "
                              "reinforcement or more participation may be required")
                    for a in network["assets"] if a["stats"]["planned"]["blocks_above_limit"] > 0]
    part = []
    for t, c in comp.items():
        p = c["participation"]
        if c["kind"] == "residential":
            part.append(dict(category="Residential households", asset=t, eligible=p["eligible_homes"],
                             enrolled=p["enrolled_homes"], unit="homes", devices=p.get("devices_by_kind"),
                             reference_home=p.get("reference_home")))
        else:
            part.append(dict(category="Commercial (HT)" if c["kind"] == "commercial" else "Industrial (HT)", asset=t,
                             eligible=p["devices"], enrolled=p["approved_devices"], unit="flexible devices"))
    plan_rows = []
    for t, c in comp.items():
        red = c["reduction_kw"]
        plan_rows.append(dict(asset=t, reduce_windows=[w["label"] for w in _windows(red > 0.5)][:6],
                              absorb_windows=[w["label"] for w in _windows(c["increase_kw"] > 0.5)][:6],
                              evening_kwh=_kwh(red, EVENING)))
    homes = None
    if nb:
        homes = {t: [dict(h, devices=[{k: v for k, v in d.items()} for d in h["devices"]])
                     for h in nb["homes"][t] if h["enrolled"]][:40] for t in nb["homes"]}

    def proc(c):
        return float(((c["planned"] - c["unmanaged"]) * price).sum() * DT_H)
    return dict(
        overview=dict(substation=sub["id"], feeders=3, transformers=len(comp), households=sum((c.get("homes") or 0) for c in comp.values()),
                      peak_unmanaged_kw=sub["stats"]["unmanaged"]["peak_kw"], peak_planned_kw=sub["stats"]["planned"]["peak_kw"],
                      peak_realised_kw=sub["stats"]["realised"]["peak_kw"]),
        risk_ranking=[dict(asset=a["id"], kind=a["dt_kind"], score=a["risk"]["score"], band=a["risk"]["band"],
                           peak_unmanaged_pct=a["stats"]["unmanaged"]["utilisation_pct"],
                           peak_planned_pct=a["stats"]["planned"]["utilisation_pct"],
                           hotspot_unmanaged_c=a["thermal"]["unmanaged"]["max_hotspot_c"],
                           hotspot_planned_c=a["thermal"]["planned"]["max_hotspot_c"],
                           blocks_above_threshold=[a["stats"]["unmanaged"]["blocks_above_threshold"],
                                                   a["stats"]["planned"]["blocks_above_threshold"]]) for a in tx],
        risk_basis=tx[0]["risk"]["basis"] if tx else None,
        insufficient=insufficient, participation=part, operating_plan=plan_rows,
        flexibility_by_transformer={t: dict(approved_kwh=vb[t]["approved_energy_kwh_evening"], scheduled_kwh=vb[t]["scheduled_kwh"],
                                            delivered_simulated_kwh=vb[t]["delivered_simulated_kwh"],
                                            peak_reduction_kw=vb[t]["peak_reduction_kw"]) for t in comp},
        connected_customers=homes,
        connected_customers_note="enrolled households: modelled devices only (AC, pump, EV); whole-house load and PV "
                                 "stay internal (base profiles come from real meters)",
        procurement_change_rs={t: proc(c) for t, c in comp.items()}, procurement_basis=price_basis + " × change in import",
        bill_saving_rs=_bill_savings(comp, plans, nb),
        peak=dict(substation_unmanaged_kw=sub["stats"]["unmanaged"]["peak_kw"], substation_planned_kw=sub["stats"]["planned"]["peak_kw"],
                  substation_realised_kw=sub["stats"]["realised"]["peak_kw"]),
        note="bill savings are the customers' modelled saving on the modelled tariffs, i.e. retail revenue the DISCOM does "
             "not collect; they are counted once, as lost revenue, in the DISCOM economics")


def _bill_savings(comp, plans, nb):
    """Per day, at full delivery: households (device-only bill change on the residential ToD tariff), reference home,
    mall, cement."""
    hh = []
    if nb:
        for t in nb["homes"]:
            hh += [-h["bill_change_rs"] for h in nb["homes"][t] if h["enrolled"]]
    return dict(cluster_homes=hh and dict(n=len(hh), total=float(sum(hh)), mean=float(np.mean(hh)),
                                          median=float(np.median(hh)), min=float(min(hh)), max=float(max(hh)),
                                          share_better_off=float(np.mean([v > 0.01 for v in hh])),
                                          share_worse_off=float(np.mean([v < -0.01 for v in hh]))) or None,
                reference_home=plans["home"]["financial"]["expected_saving_rs"],
                mall=plans["mall"]["financial"]["expected_saving_rs"], cement=plans["cement"]["financial"]["expected_saving_rs"])


# ---------------------------------------------------------------------------------------------- M&V (simulated)
def _mv(comp, network, flex, df):
    rows = []
    for t, c in comp.items():
        rows.append(dict(asset=t, baseline="model counterfactual: same day, same inputs, without SuryaSetu (SIMULATED)",
                         baseline_evening_kwh=_kwh(c["unmanaged"], EVENING),
                         simulated_metered_evening_kwh=_kwh(c["realised"], EVENING),
                         delivered_simulated_kwh=_kwh(c["unmanaged"] - c["realised"], EVENING),
                         measured_kwh=None, verified_kwh=None, status="NOT VERIFIED (simulated run)"))
    return dict(rows=rows, method="Simulated M&V: the DT or HT meter reading is the simulated realisation; the baseline "
                                  "is the modelled counterfactual. In a field programme the baseline would be a deployable "
                                  "method (e.g. X-of-Y days or a matched control group) on metered data, and only then can "
                                  "kWh be verified.",
                deployable_baselines=["X-of-Y day average (e.g. high 5 of 10)", "matched control group of non-participants",
                                      "day-ahead P50 forecast trained on pre-programme history"],
                labels=dict(delivered="SIMULATED EXECUTION", measured="not available", verified="not available"))


# ---------------------------------------------------------------------------------------------- economics
ECONOMIC_RULES = [
    "Customer bill savings appear once as a customer benefit and once, with the opposite sign, as DISCOM lost retail "
    "revenue: a transfer, not new value.",
    "DISCOM energy value is the change in procurement cost of the actual load profile (IEX hourly price × change in "
    "import), not shifted kWh priced at a price spread.",
    "Incentives, subscriptions, platform and service fees are transfers: each is counted once as a cost and once as "
    "revenue of the receiving party.",
    "The sum of all stakeholders' annual nets equals the real resource value (avoided procurement and any monetised "
    "system value) minus real costs (equipment upkeep, operations, comfort, wear): checked on every run.",
    "Technical losses, network deferral and peak capacity value are NOT COMPUTED unless their inputs are supplied.",
    "No SLDC revenue is assumed; SLDC/system value is monetised only with a deviation or capacity rate supplied.",
    "All delivery is SIMULATED; payments that would be made on verified kWh are estimated on simulated delivery.",
    "Demand-charge savings are annualised as monthly maximum-demand reductions scaled by the demand realisation share; "
    "energy savings by qualifying days."]


def _fin(capex, annual, years, rate):
    fl = [-float(capex)] + [float(annual)] * int(years)
    return dict(npv_rs=ECO.npv(rate, fl), irr=ECO.irr(fl) if capex > 0 else None,
                payback_years=(capex / annual) if annual > 0 and capex > 0 else (0.0 if capex <= 0 < annual else None),
                cash_flows=fl)


def _economics(case, p, comp, plans, nb, price, network, flex, x):
    df, ts, rate = p["delivery_factor"], p["tariff_scale"], p["discount_rate"]
    dres, dcom, dind = p["days_residential"], p["days_commercial"], p["days_industrial"]
    pmean = float(price.mean())
    price_c = pmean + p["price_diff_scale"] * (price - pmean)
    days_of = {t: dres if c["kind"] == "residential" else dcom if c["kind"] == "commercial" else dind for t, c in comp.items()}
    yrs = int(p["discom_years"])
    hh_costs_y = p["hh_subscription_rs_month"] * 12 + p["hh_maintenance_rs_year"] + p["hh_operating_rs_year"]

    # ---- households
    hp = plans["home"]
    bp = hp["bill_parts"]
    ref_saving_day = hp["financial"]["expected_saving_rs"] * ts * df
    ref_delivered = _funnel_kwh(hp, "Scheduled") * df

    def household(day_saving, delivered_kwh, label, basis, n=1):
        bill = day_saving * dres
        reward = max(0.0, delivered_kwh) * p["incentive_rs_per_kwh"] * dres
        gross = bill + reward
        net = gross - hh_costs_y
        f = _fin(p["hh_equipment_rs"], net, p["hh_life_years"], rate)
        be_fee = (gross - p["hh_maintenance_rs_year"] - p["hh_operating_rs_year"]) / 12
        be_rate = ((hh_costs_y - bill) / (max(delivered_kwh, 1e-9) * dres)) if delivered_kwh > 1e-6 else None
        return dict(label=label, basis=basis, homes=n,
                    benefits=dict(bill_reduction_rs=bill, participation_incentive_rs=reward),
                    costs=dict(equipment_rs=p["hh_equipment_rs"], subscription_rs_year=p["hh_subscription_rs_month"] * 12,
                               maintenance_rs_year=p["hh_maintenance_rs_year"], operating_rs_year=p["hh_operating_rs_year"]),
                    gross_benefit_rs_year=gross, total_cost_rs_year=hh_costs_y, annual_net_rs=net,
                    delivered_simulated_kwh_day=delivered_kwh, **f,
                    break_even=dict(max_subscription_rs_month=be_fee, incentive_rate_needed_rs_kwh=be_rate,
                                    note="subscription at which the annual net is zero; incentive rate that would cover "
                                         "all costs at this delivery"))
    hh_ref = household(ref_saving_day, ref_delivered, "Reference home (3 kWp PV, EV, AC)",
                       "Tomorrow's plan for the reference home on DT-01; ToD benefit and self-consumption are inside the "
                       "bill reduction")
    hh_ref["of_which"] = dict(tod_and_shift_rs=((bp["energy_A_rs"] or 0) - (bp["energy_E_rs"] or 0)) * ts * df * dres,
                              self_consumed_solar_kwh_day=hp["grid"]["self_consumption_kwh"] - (bp.get("self_A_kwh") or 0))
    cl = []
    if nb:
        for t in nb["homes"]:
            for h in nb["homes"][t]:
                if h["enrolled"]:
                    cl.append((t, -h["bill_change_rs"] * ts * df, max(0.0, h["evening_kwh_moved"]) * df))
    n_cl = len(cl)
    if n_cl:
        nets = [household(s, d, "", "")["annual_net_rs"] for _, s, d in cl]
        avg_s, avg_d = float(np.mean([s for _, s, _ in cl])), float(np.mean([d for _, _, d in cl]))
        hh_cl = household(avg_s, avg_d, f"Average enrolled neighbourhood household ({n_cl} homes)",
                          "neighbourhood coordination: device-only bill change on the residential ToD tariff; most homes "
                          "move little energy; a peak-first objective can raise some bills", n=n_cl)
        hh_cl.update(distribution=dict(min=float(min(nets)), median=float(np.median(nets)), max=float(max(nets)),
                                       share_positive=float(np.mean([v > 0 for v in nets]))),
                     portfolio_annual_net_rs=float(sum(nets)))
    else:
        hh_cl = dict(label="Neighbourhood households", annual_net_rs=0.0, homes=0, portfolio_annual_net_rs=0.0,
                     note="no enrolled neighbourhood households in this run" if nb else "RESIDENTIAL FALLBACK: per-home "
                     "economics need the coordinated neighbourhood", benefits={}, costs={}, gross_benefit_rs_year=0.0,
                     total_cost_rs_year=0.0, npv_rs=0.0, irr=None, payback_years=None, cash_flows=[], break_even={})
    n_homes_part = n_cl + 1                                       # + the reference home

    # ---- C&I
    def ci(site, days, capex, platform_m, maint, extra_costs, life):
        pl = plans[site]
        b = pl["bill_parts"]
        energy = ((b["energy_A_rs"] or 0) - (b["energy_E_rs"] or 0)) * ts * df * days
        demand = ((b["demand_A_rs"] or 0) - (b["demand_E_rs"] or 0)) * 30 * 12 * ts * df * p["demand_realisation"]
        delivered = flex["by_asset"][DT_OF_SITE[site]]["scheduled"] * df
        incentive = delivered * p["ci_incentive_rs_per_kwh"] * days
        export = ((b.get("export_E_kwh") or 0) - (b.get("export_A_kwh") or 0)) * p["mall_export_rs_per_kwh"] * days \
            if site == "mall" else 0.0
        gross = energy + demand + incentive + export
        op = platform_m * 12 + maint + sum(extra_costs.values())
        net = gross - op
        f = _fin(capex, net, life, rate)
        return dict(benefits=dict(energy_rs=energy, demand_charge_rs=demand, dr_incentive_rs=incentive, export_rs=export,
                                  solar_self_consumption_kwh_day=pl["grid"]["self_consumption_kwh"]),
                    costs=dict(capex_rs=capex, platform_fee_rs_year=platform_m * 12, maintenance_rs_year=maint, **extra_costs),
                    gross_benefit_rs_year=gross, operating_cost_rs_year=op, annual_net_rs=net,
                    delivered_simulated_kwh_day=delivered, qualifying_days=days, **f)
    mall = ci("mall", dcom, p["mall_controls_rs"], p["mall_platform_rs_month"], p["mall_maintenance_rs_year"],
              dict(comfort_rs_year=p["mall_comfort_rs_year"]), p["mall_life_years"])
    mall["label"] = "Shopping mall (500 kWp)"
    mall["break_even"] = dict(max_platform_fee_rs_month=(mall["gross_benefit_rs_year"] - mall["operating_cost_rs_year"]
                                                         + mall["costs"]["platform_fee_rs_year"]) / 12)
    cp = plans["cement"]
    mill = next((d for d in cp["plan_devices"] if "mill" in d["name"].lower()), None)
    sp, sh = (_starts(mill["plan_kw"], 1.0), _starts(mill["habitual_kw"], 1.0)) if mill else (0, 0)
    extra = max(0, sp - sh)
    tariff_avg = (cp["financial"]["baseline_rs"] / max(1e-6, _kwh(cp["grid"]["unmanaged"]))) * ts
    start_kwh_y = extra * p["cem_start_kwh"] * dind
    cem = ci("cement", dind, p["cem_controls_rs"], p["cem_platform_rs_month"], p["cem_maintenance_rs_year"],
             dict(rescheduling_rs_year=p["cem_reschedule_rs_per_day"] * dind,
                  wear_rs_year=extra * p["cem_wear_rs_per_start"] * dind,
                  start_stop_energy_rs_year=start_kwh_y * tariff_avg,
                  inventory_dispatch_rs_year=p["cem_inventory_rs_per_day"] * dind), p["cem_life_years"])
    prod = cp.get("production") or {}
    other = cem["operating_cost_rs_year"] - cem["costs"]["wear_rs_year"]
    cem.update(label="Cement grinding unit (1.5 MWp)", mill_starts=dict(plan=sp, habitual=sh, extra=extra),
               production=dict(compliant=prod.get("compliant"), ground_t=prod.get("ground_t"), target_t=prod.get("target_t"),
                               dispatched_t=prod.get("dispatched_t")),
               break_even=dict(max_wear_rs_per_start=((cem["gross_benefit_rs_year"] - other) / (extra * dind)) if extra else None,
                               max_platform_fee_rs_month=(cem["gross_benefit_rs_year"] - cem["operating_cost_rs_year"]
                                                          + cem["costs"]["platform_fee_rs_year"]) / 12,
                               note="wear cost per extra mill start, or platform fee, at which the annual net is zero"),
               note="shifting is not free: rescheduling, wear, start/stop energy and inventory are charged; the plan meets "
                    "the production and dispatch commitments (site MILP)")

    # ---- DISCOM
    res_dts = [t for t, c in comp.items() if c["kind"] == "residential"]
    proc = {t: float(((c["planned"] - c["unmanaged"]) * price_c).sum() * DT_H) * df for t, c in comp.items()}
    avoided = {t: -proc[t] * days_of[t] for t in proc}
    start_proc = start_kwh_y * pmean
    cl_saving_y = sum(s for _, s, _ in cl) * dres
    lost = dict(households=cl_saving_y + ref_saving_day * dres,
                mall=mall["benefits"]["energy_rs"] + mall["benefits"]["demand_charge_rs"] + mall["benefits"]["export_rs"],
                cement=cem["benefits"]["energy_rs"] + cem["benefits"]["demand_charge_rs"] - cem["costs"]["start_stop_energy_rs_year"])
    res_deliv_day = sum(d for _, _, d in cl) + ref_delivered
    incent = dict(households=sum(max(0.0, d) for _, _, d in cl) * p["incentive_rs_per_kwh"] * dres + hh_ref["benefits"]["participation_incentive_rs"],
                  mall=mall["benefits"]["dr_incentive_rs"], cement=cem["benefits"]["dr_incentive_rs"])
    n_dt = len(res_dts)
    fees = p["agg_flex_fee_rs_dt_month"] * 12 * n_dt + p["agg_perf_fee_rs_per_kwh"] * res_deliv_day * dres
    admin, mv_cost = p["discom_admin_rs_year"], p["discom_mv_rs_per_dt_year"] * len(comp)
    sub = next(a for a in network["assets"] if a["kind"] == "substation")
    peak_red_kw = df * (sub["stats"]["unmanaged"]["peak_kw"] - sub["stats"]["planned"]["peak_kw"])
    extras = {}
    if p["loss_factor_pct"] is not None:
        extras["losses_rs"] = sum(avoided.values()) * p["loss_factor_pct"] / 100.0
    if p["capacity_rs_per_kw_year"] is not None:
        extras["peak_capacity_rs"] = peak_red_kw * p["capacity_rs_per_kw_year"]
    capex = p["discom_integration_rs_per_dt"] * len(comp) + p["discom_hw_subsidy_rs_per_home"] * n_homes_part
    deferral = None
    if p["deferral_cost_rs"] is not None and p["deferral_years"] is not None:
        deferral = p["deferral_cost_rs"] * (1 - 1 / (1 + rate) ** p["deferral_years"])
    gross = sum(avoided.values()) - start_proc + sum(extras.values())
    annual_cost = sum(lost.values()) + sum(incent.values()) + fees + admin + mv_cost
    net = gross - annual_cost
    flows = [-capex + (deferral or 0.0)] + [net] * yrs
    delivered_y = res_deliv_day * dres + mall["delivered_simulated_kwh_day"] * dcom + cem["delivered_simulated_kwh_day"] * dind
    prog = sum(incent.values()) + fees + admin + mv_cost + capex / max(1, yrs)
    # break-even participation: residential parts scale with enrolled households (approximately linear)
    res_net = sum(avoided[t] for t in res_dts) - lost["households"] - incent["households"] - \
        p["agg_perf_fee_rs_per_kwh"] * res_deliv_day * dres
    per_home = res_net / n_homes_part if n_homes_part else None
    fixed_part = net - (per_home * n_homes_part if per_home is not None else 0.0)
    if per_home is None:
        be = dict(status="NOT_COMPUTED", reason="no participating households")
    elif per_home > 0:
        n_star = max(0.0, -fixed_part / per_home)
        eligible = 234 if nb else HOUSEHOLDS_FALLBACK
        be = dict(status="OK" if n_star <= eligible else "NOT_REACHABLE", households=n_star, eligible=eligible,
                  pct_of_eligible=100 * n_star / eligible,
                  note="participating households for a zero annual net (other parts held fixed; linear approximation)"
                  + ("" if n_star <= eligible else f": more than the {eligible} eligible homes, so participation alone "
                                                   "cannot close the gap"))
    else:
        be = dict(status="NO_BREAK_EVEN", per_home_rs_year=per_home,
                  note="each additional participating household lowers the DISCOM's annual net: lost retail revenue, "
                       "incentives and fees exceed its procurement saving")
    discom = dict(label="DISCOM programme (demonstration division)",
                  benefits=dict(avoided_energy_procurement_rs=sum(avoided.values()) - start_proc, by_asset=avoided,
                                losses_rs=extras.get("losses_rs", "NOT COMPUTED: no loss factor supplied"),
                                peak_capacity_rs=extras.get("peak_capacity_rs", "NOT COMPUTED: no capacity price supplied"),
                                deferral_pv_rs=deferral if deferral is not None else "NOT COMPUTED: no augmentation supplied"),
                  costs=dict(lost_retail_revenue_rs=sum(lost.values()), lost_by_party=lost, incentives_rs=sum(incent.values()),
                             incentives_by_party=incent, platform_and_performance_fees_rs=fees, administration_rs=admin,
                             operation_mv_rs=mv_cost, integration_capex_rs=capex),
                  gross_benefit_rs_year=gross, annual_cost_rs_year=annual_cost, annual_net_rs=net,
                  npv_rs=ECO.npv(rate, flows), irr=ECO.irr(flows), payback_years=ECO.payback(flows), cash_flows=flows,
                  delivered_simulated_kwh_year=delivered_y, substation_peak_reduction_kw=peak_red_kw,
                  cost_per_delivered_kwh_rs=prog / delivered_y if delivered_y > 0 else None,
                  cost_per_kw_rs_year=prog / peak_red_kw if peak_red_kw > 0 else None,
                  cost_basis="per delivered (SIMULATED) kWh or kW: no verified kWh exist", break_even_participation=be,
                  break_even=dict(
                      retained_share_of_bill_savings=(-net / sum(lost.values())) if sum(lost.values()) > 0 and net < 0 else None,
                      retained_share_reachable=(net >= 0) or (sum(lost.values()) > 0 and -net / sum(lost.values()) <= 1),
                      required_value_rs_per_delivered_kwh=annual_cost / delivered_y if delivered_y > 0 else None,
                      note="share of customers' bill savings the tariff design would have to return to the DISCOM, or "
                           "the value per delivered kWh, for a zero annual net"))

    # ---- aggregator
    n_ci = 2
    rev = dict(household_subscriptions_rs=p["hh_subscription_rs_month"] * 12 * n_homes_part,
               enterprise_fees_rs=(p["mall_platform_rs_month"] + p["cem_platform_rs_month"]) * 12,
               flexibility_service_fees_rs=p["agg_flex_fee_rs_dt_month"] * 12 * n_dt,
               performance_fees_rs=p["agg_perf_fee_rs_per_kwh"] * res_deliv_day * dres)
    revenue = sum(rev.values())
    var = dict(cloud_rs=p["agg_cloud_res_rs_month"] * 12 * n_homes_part + p["agg_cloud_ci_rs_month"] * 12 * n_ci,
               support_rs=p["agg_support_res_rs_year"] * n_homes_part + p["agg_support_ci_rs_year"] * n_ci)
    gm = revenue - sum(var.values())
    fixed = p["agg_fixed_rs_year"]
    contribution = gm - fixed
    upfront = dict(cac_rs=p["agg_cac_res_rs"] * n_homes_part + p["agg_cac_ci_rs"] * n_ci,
                   integration_rs=p["agg_integration_ci_rs"] * n_ci, signup_incentives_rs=p["agg_signup_incentive_rs"] * n_homes_part)
    per_home_margin = (p["hh_subscription_rs_month"] * 12 - p["agg_cloud_res_rs_month"] * 12 - p["agg_support_res_rs_year"]
                       + (p["agg_perf_fee_rs_per_kwh"] * res_deliv_day * dres / n_homes_part if n_homes_part else 0.0))
    per_ci_margin = ((p["mall_platform_rs_month"] + p["cem_platform_rs_month"]) * 12 / n_ci - p["agg_cloud_ci_rs_month"] * 12
                     - p["agg_support_ci_rs_year"])
    agg = dict(label="SuryaSetu (aggregator / platform)", portfolio=dict(households=n_homes_part, ci_sites=n_ci, dts=n_dt),
               revenue=rev, revenue_rs_year=revenue, variable_costs=var, gross_margin_rs_year=gm,
               gross_margin_pct=100 * gm / revenue if revenue > 0 else None, fixed_operations_rs_year=fixed,
               contribution_rs_year=contribution, annual_net_rs=contribution, upfront=upfront, upfront_rs=sum(upfront.values()),
               margin_per_home_rs_year=per_home_margin, margin_per_ci_site_rs_year=per_ci_margin,
               cac_payback_years=dict(home=(p["agg_cac_res_rs"] + p["agg_signup_incentive_rs"]) / per_home_margin if per_home_margin > 0 else None,
                                      ci=(p["agg_cac_ci_rs"] + p["agg_integration_ci_rs"]) / per_ci_margin if per_ci_margin > 0 else None),
               **_fin(sum(upfront.values()), contribution, yrs, rate),
               break_even=dict(ci_sites=fixed / per_ci_margin if per_ci_margin > 0 else None,
                               homes=fixed / per_home_margin if per_home_margin > 0 else None,
                               note="sites of one segment alone needed to cover fixed operations"),
               note="EBITDA-style contribution of this portfolio only; fees are ASSUMED test values (no published prices); "
                    "DISCOM fees appear as DISCOM costs with the same value")

    # ---- SLDC / system
    dev_kwh = float(np.abs(sum((c["realised"] - c["planned"] for c in comp.values()), np.zeros(96))).sum() * DT_H)
    sl = dict(label="SLDC / system (no SLDC revenue assumed)",
              indicators=dict(peak_reduction_kw=peak_red_kw,
                              evening_delivered_simulated_kwh_day=sum(v["delivered_simulated"] for v in flex["by_asset"].values()),
                              local_solar_mwh_day=sum(_kwh(c["pv"]["q50"]) for c in comp.values()) / 1000,
                              forecast_deviation_kwh_day=dev_kwh),
              benefits=dict(avoided_balancing_rs="NOT COMPUTED: no deviation settlement rate supplied"
                            if p["deviation_rate_rs_per_kwh"] is None else "NOT COMPUTED: no counterfactual schedule error without SuryaSetu",
                            peak_value_rs="NOT COMPUTED: no capacity price supplied" if p["capacity_rs_per_kw_year"] is None
                            else "counted in the DISCOM peak capacity line (not twice)",
                            re_integration="indicator only (local solar MWh and its share of demand)"),
              costs=dict(processing_rs_year=p["sldc_processing_rs_year"]))
    if p["deviation_rate_rs_per_kwh"] is not None:
        sl["costs"]["deviation_exposure_rs_year"] = dev_kwh * p["deviation_rate_rs_per_kwh"] * dres
    money_c = sum(v for v in sl["costs"].values() if isinstance(v, (int, float)))
    sl.update(monetised_benefit_rs_year=0.0, monetised_cost_rs_year=money_c, annual_net_rs=-money_c,
              **_fin(0.0, -money_c, yrs, rate),
              break_even=dict(capacity_rs_per_kw_year_needed=money_c / peak_red_kw if peak_red_kw > 0 else None,
                              note="value per kW of peak reduction that would cover the SLDC's processing cost"),
              note="SLDC/system value is mostly not monetised without supplied rates; the net is shown as computed")

    # ---- value-flow reconciliation (double counting check)
    real_value = gross + 0.0
    real_costs = dict(households=(p["hh_maintenance_rs_year"] + p["hh_operating_rs_year"]) * n_homes_part,
                      mall=p["mall_maintenance_rs_year"] + p["mall_comfort_rs_year"],
                      cement=p["cem_maintenance_rs_year"] + cem["costs"]["rescheduling_rs_year"] + cem["costs"]["wear_rs_year"]
                      + cem["costs"]["inventory_dispatch_rs_year"],
                      aggregator=sum(var.values()) + fixed, discom=admin + mv_cost, sldc=money_c)
    portfolio = dict(households=(hh_cl.get("portfolio_annual_net_rs", 0.0) or 0.0) + hh_ref["annual_net_rs"],
                     mall=mall["annual_net_rs"], cement=cem["annual_net_rs"], aggregator=contribution,
                     discom=net, sldc=sl["annual_net_rs"])
    ledger = dict(
        stakeholder_annual_net_rs=portfolio, sum_of_nets_rs=float(sum(portfolio.values())),
        real_resource_value_rs=real_value, real_operating_costs_rs=real_costs,
        resource_value_minus_costs_rs=float(real_value - sum(real_costs.values())),
        transfers_rs=dict(bill_savings=sum(lost.values()), incentives=sum(incent.values()),
                          subscriptions=rev["household_subscriptions_rs"], enterprise_fees=rev["enterprise_fees_rs"],
                          discom_service_fees=fees, cement_start_energy_charge=cem["costs"]["start_stop_energy_rs_year"]),
        distinction=dict(customer_savings_rs=sum(lost.values()), discom_avoided_cost_rs=real_value,
                         aggregator_revenue_rs=revenue, system_value_rs="not monetised (indicators only)"),
        note="annual operating basis (one-time costs are in each party's NPV): every transfer appears once as a payment "
             "and once as a receipt, so the sum of nets must equal resource value minus real costs")
    ledger["balanced"] = abs(ledger["sum_of_nets_rs"] - ledger["resource_value_minus_costs_rs"]) < 1.0
    return dict(case=case, household_reference=hh_ref, household_neighbourhood=hh_cl, mall=mall, cement=cem,
                aggregator=agg, discom=discom, sldc=sl, ledger=ledger)


def _param_table(P):
    return [dict(key=k, label=v[0], unit=v[1], basis=v[3], values={c: P[c][k] for c in CASES},
                 defaults=dict(zip(CASES, v[2]))) for k, v in PARAMS.items()]


# ---------------------------------------------------------------------------------------------- hierarchy + public
def _hierarchy(comp, network, vb, plans):
    A = {a["id"]: a for a in network["assets"]}
    out = []
    for e in HIERARCHY:
        if "DT-02" not in comp and any(k in e["id"] for k in ("DT-02", "DT-03", "DT02", "DT03")):
            continue                                              # residential fallback: one DT only
        row = {k: v for k, v in e.items()}
        a = A.get(e["id"])
        if a:
            row.update(peak_unmanaged_kw=a["stats"]["unmanaged"]["peak_kw"], peak_planned_kw=a["stats"]["planned"]["peak_kw"],
                       limit_kw=a["limit_kw"])
        out.append(row)
    run_entities = ["forecast (per site: solar q10/q50/q90, demand bands)", "flexibility opportunity (per asset, per interval)",
                    "customer approval (participation, decisions)", "operating plan (per site, per DT)",
                    "simulation run (run_id)", "M&V result (per asset, simulated)", "financial ledger (per stakeholder, per case)"]
    return dict(entities=out, run_entities=run_entities,
                levels=["SLDC", "DISCOM", "circle", "division", "primary substation", "feeder",
                        "distribution transformer / HT connection", "consumer connection", "site", "meter / asset"],
                note="stable ids, one parent each; levels map to the V2 platform schema (organisations, network_units, "
                     "feeders, transformers, sites, meters, assets, forecasts, approvals, mv_records, transactions)")


def _nb_public(nb, x):
    return dict(players=nb["players"], solve=nb["solve"], funnel={k: v for k, v in nb["funnel"].items()},
                decisions=x["network"]["decisions"], objective=x["network"]["objective"],
                homes_total=sum(d["homes"] for d in nb["dts"].values()),
                engine="Final full-site city LP (stage11e cityopt), residential players only; hard DT and feeder limits; "
                       "minimum overload first, then " + ("the coincident FDR-01 peak, then cost" if x["network"]["objective"]
                                                            == "peak_cost" else "procurement cost"))


# ---------------------------------------------------------------------------------------------- checks
def _checks(plans, flex, econ, network, comp, vb):
    out = []

    def add(name, ok, detail):
        out.append(dict(check=name, ok=bool(ok), detail=detail))
    for s, p in plans.items():
        c = p["checks"]
        add(f"{s}: energy balanced", c.get("energy_balanced"), "plan conserves energy at the site meter")
        add(f"{s}: contract demand respected", c.get("contract_respected"), "plan peak within contract demand")
    pr = plans["cement"].get("production") or {}
    add("cement: production and dispatch met", pr.get("compliant"),
        f"ground {pr.get('ground_t', 0):,.0f} t of {pr.get('target_t', 0):,.0f} t target")
    add("no simulated value is labelled measured or verified",
        all(f["kwh"] is None for f in flex["funnel"] if f["key"] in ("measured", "verified")) and
        all(v["measured_kwh"] is None and v["verified_kwh"] is None for v in vb.values()),
        "measured and verified stages carry no number")
    A = {a["id"]: a for a in network["assets"]}
    for f in ("FDR-01", "FDR-02", "FDR-03"):
        ok = np.allclose(_a(A[f]["series"]["planned"]), sum((_a(A[t]["series"]["planned"]) for t in A[f]["children"]),
                                                            np.zeros(96)), atol=0.01)
        add(f"{f} = sum of its transformers (coincident, per 15 min)", ok, "active-power aggregation")
    ok = np.allclose(_a(A["SS-A"]["series"]["planned"]), sum((_a(A[f]["series"]["planned"]) for f in ("FDR-01", "FDR-02", "FDR-03")),
                                                              np.zeros(96)), atol=0.01)
    add("SS-A = sum of feeders", ok, "active-power aggregation")
    for t, v in vb.items():
        if t == "FDR-01":
            continue
        add(f"{t}: peak reduction from coincident series", abs(v["peak_reduction_kw"] - (max(A[t]["series"]["unmanaged"]) -
                                                                                        max(A[t]["series"]["planned"]))) < 0.01,
            "max(unmanaged) − max(coordinated), not a sum of interval reductions")
    for c, e in econ.items():
        add(f"{c}: value flows reconcile (no double counting)", e["ledger"]["balanced"],
            f"sum of nets {e['ledger']['sum_of_nets_rs']:,.0f} = resource value − real costs "
            f"{e['ledger']['resource_value_minus_costs_rs']:,.0f}")
    return out


# ---------------------------------------------------------------------------------------------- persistence
def _path(rid):
    if not rid.startswith("R-") or not all(ch in "0123456789abcdef" for ch in rid[2:]) or len(rid) != 14:
        raise RunError("invalid run id")
    return RUNS / f"{rid}.json"


def save(run: dict, activate=True) -> dict:
    RUNS.mkdir(parents=True, exist_ok=True)
    _path(run["run_id"]).write_text(json.dumps(run, default=float), encoding="utf-8")
    if activate:
        (RUNS / "active.txt").write_text(run["run_id"], encoding="utf-8")
    return run


def load(rid: str) -> dict:
    p = _path(rid)
    if not p.exists():
        raise FileNotFoundError(rid)
    return json.loads(p.read_text(encoding="utf-8"))


def active() -> dict:
    a = RUNS / "active.txt"
    if a.exists():
        try:
            r = load(a.read_text(encoding="utf-8").strip())
            if r.get("version") == "3.2":                  # an earlier-format run stays on disk but is not served
                return r
        except (FileNotFoundError, RunError, json.JSONDecodeError):
            pass
    return save(compute({}))


def run(inp: dict | None = None, activate=True) -> dict:
    return save(compute(inp), activate=activate)


def listing(n=20):
    if not RUNS.exists():
        return []
    act = (RUNS / "active.txt").read_text(encoding="utf-8").strip() if (RUNS / "active.txt").exists() else None
    out = []
    for p in sorted(RUNS.glob("R-*.json"), key=lambda q: q.stat().st_mtime, reverse=True)[:n]:
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        out.append(dict(run_id=r["run_id"], version=r.get("version", "3.1"), created=r["created"], label=r.get("label"),
                        case=r["economics"]["active_case"],
                        participation_pct=r["inputs"]["network"]["participation_pct"], active=r["run_id"] == act))
    return out


def options():
    return dict(cases=list(CASES), params=[dict(key=k, label=v[0], unit=v[1], basis=v[3],
                                                values=dict(zip(CASES, v[2]))) for k, v in PARAMS.items()],
                hierarchy=HIERARCHY, network_defaults=NETWORK_DEFAULTS, site_defaults=T.DEFAULTS, sites=list(SITE_IDS),
                rules=ECONOMIC_RULES)
