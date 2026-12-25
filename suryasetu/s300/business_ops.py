"""
WP6 — the screens of the Business (mall) workspace, served under /api/product/business/* (WP11: also the real-proof
home SITE-035 under LT I (B) Residential and the fertiliser plant SITE-300 under HT I Industry):

  bill check        a month's bill recomputed line by line under the official order (REAL_PUBLIC tariff), next to the
                    hand-computed reference bill that tests/test_tariff_engine.py reproduces to the paisa
  tomorrow's plan   forecast bands, the schedule of every asset, the P90 demand guard, the reason for each action and
                    the rupees expected across the forecast band (suryasetu/core/site_optimiser.py via business_plan)
  savings           the 12-month backtest (suryasetu/backtest/, WP5): monthly rupees, peak kVA avoided, shifted vs
                    avoided, CO2 on avoided energy only, the verified P10/P50/P90 range and the placebo test
  real vs simulated every input and output with its provenance label
Approvals are in business_actions.py (one approval service: suryasetu/platform/automation.py); the device protocol
log is in suryasetu/integrations/ (WP7).

Every response carries `run_id` (the plan, backtest or bill run it shows) and `provenance` (labels of its numbers).
"""
from __future__ import annotations

import csv
import hashlib
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from ..tariff import engine as TE
from ..tariff import model as TM
from . import business_plan as BP

ROOT = Path(__file__).resolve().parents[2]
BACKTEST_DIR = ROOT / "results" / "hackathon" / "backtest"
BANNER = BP.BANNER
LABELS = ("REAL_PUBLIC", "SYNTHETIC", "SIMULATED_EXECUTION", "ASSUMED")

# The hand-computed reference bill (tests/test_tariff_engine.py::test_reference_bill_ht_ii_july_to_the_paisa)
REFERENCE = dict(
    month="2025-07", contract_demand=1400.0, history_billing_demand=[1300.0, 1600.0],
    hourly_kva=[200] * 6 + [400] * 3 + [1000] * 8 + [1200] * 5 + [300] * 2, spike=(15, "18:00", 1500.0, 2),
    expected_total_inr=4190508.40,
    description=("HT II mall, July 2025, contract demand 1,400 kVA. Load 00-06 200 kVA, 06-09 400, 09-17 1,000, "
                 "17-22 1,200, 22-24 300; on 15 July 18:00-18:30 1,500 kVA. Preceding billing demands 1,300 and "
                 "1,600 kVA. Every step computed by hand from the order's clauses (pp. 319-334)."),
    test="tests/test_tariff_engine.py::test_reference_bill_ht_ii_july_to_the_paisa")
REFERENCES = {
    BP.TARIFF_ID: REFERENCE,
    BP.HOME_TARIFF_ID: dict(
        month="2025-07", hourly_kw=[0.75] * 24, sanctioned_kw=12.0, expected_total_inr=5938.90,
        description=("LT I (B) home on a 3-phase connection, 12 kW sanctioned, July 2025: 0.75 kW all day (558 kWh, 186 kWh "
                     "in 09:00-17:00). Telescopic slabs (p.300, A-TAR-10), solar-hours rebate Rs 0.50/kWh (p.301), "
                     "wheeling 2.76 Rs/kWh, fixed Rs 160 + Rs 250 for the load above 10 kW (p.301 note a)."),
        test="tests/test_tariff_home_industry.py::test_reference_bill_home_july_to_the_paisa"),
    BP.INDUSTRY_TARIFF_ID: dict(
        month="2025-10", hourly_kva=[10000] * 9 + [8000] * 8 + [12000] * 7, contract_demand=13000.0,
        history_billing_demand=[], expected_total_inr=54041199.40,
        description=("HT I industry, October 2025, contract demand 13,000 kVA: 00-09 10,000 kVA, 09-17 8,000, 17-24 12,000 "
                     "(7,378,000 kVAh). Energy 6.11 and wheeling 0.78 Rs/kVAh (p.316), ToD -10 / 0 / -25 / +20 % (p.317), "
                     "demand Rs 400/kVA on 12,000 kVA (pp.333-334), bulk-consumption rebate (p.330, A-TAR-13)."),
        test="tests/test_tariff_home_industry.py::test_reference_bill_industry_october_to_the_paisa"),
}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def tariff(site_id: str | None = None):
    return TM.load((BP.tariff_id(site_id) if site_id else BP.TARIFF_ID) + ".json")


def tariff_source(tv=None) -> dict:
    tv = tv or tariff()
    s = tv.source
    return dict(id=tv.id, provenance=tv.provenance, **({} if s is None else s.__dict__))


def _lines(b: TE.Bill) -> list:
    return [dict(code=l.code, label=l.label, quantity=l.quantity, unit=l.unit, rate=l.rate,
                 amount_inr=round(l.amount_inr, 2), provenance=l.provenance, ref=l.ref, note=l.note) for l in b.lines]


def _bill(b: TE.Bill) -> dict:
    r1 = lambda v: None if v is None else round(v, 1)
    return dict(period=[b.period_start, b.period_end], days=b.days, kwh=round(b.kwh, 1), kvah=round(b.kvah, 1),
                window_md=r1(b.window_md), recorded_md=r1(b.recorded_md),
                billing_demand=r1(b.billing_demand), contract_demand=b.contract_demand, demand_unit=b.demand_unit,
                load_factor_pct=round(getattr(b, "load_factor_pct", 0.0) or 0.0, 2), lines=_lines(b),
                total_inr=round(b.total_inr, 2))


# ---------------------------------------------------------------------------------------------- backtest run
def backtest_runs(site_id: str | None = None) -> list:
    """Full-year backtest runs on disk (newest first): (folder, statement)."""
    out = []
    if not BACKTEST_DIR.exists():
        return out
    for p in BACKTEST_DIR.glob("BT-*"):
        f = p / "savings_statement.json"
        if not f.exists():
            continue
        st = json.loads(f.read_text(encoding="utf-8"))
        if site_id and st["site"]["site_id"] != site_id:
            continue
        out.append((p, st))
    return sorted(out, key=lambda x: x[0].stat().st_mtime, reverse=True)


def backtest_run(site_id: str, early_start: float = 0.0):
    for p, st in backtest_runs(site_id):
        if float(st["config"].get("baseline_early_start_h", 0.0)) == early_start:
            return p, st
    return None, None


@lru_cache(maxsize=8)
def _intervals(folder: str):
    return pd.read_parquet(Path(folder) / "intervals.parquet")


def _no_run(site_id):
    return dict(available=False, run_id=None, banner=BANNER, provenance=dict(note="no backtest run on disk"),
                note=(f"No 12-month backtest for {site_id} yet. Run: python tools/backtest_year.py --site {site_id} "
                      f"--tariff {BP.tariff_id(site_id) if site_id in BP.SITES else BP.TARIFF_ID}.json --year 2025"))


# ---------------------------------------------------------------------------------------------- bill check
def reference_bill(tv=None) -> dict:
    """The hand-computed reference bill of a tariff version (each one a test reproduced to the paisa)."""
    tv = tv or tariff()
    R = REFERENCES[tv.id]
    ts = pd.date_range(f"{R['month']}-01", periods=pd.Period(R["month"]).days_in_month * 96, freq="15min")
    if "hourly_kw" in R:                                    # kWh tariff: no kVA, no contract
        kwh = np.asarray(R["hourly_kw"], float)[ts.hour] * 0.25
        b = TE.bill(pd.DataFrame(dict(ts=ts, import_kwh=kwh)), tv, options=dict(sanctioned_kw=R["sanctioned_kw"]))
    else:
        kva = np.asarray(R["hourly_kva"], float)[ts.hour]
        if R.get("spike"):
            d, hm, val, n = R["spike"]
            i = int(np.where(ts == pd.Timestamp(f"{R['month']}-{d:02d} {hm}"))[0][0])
            kva[i:i + n] = val
        kvah = kva * 0.25
        b = TE.bill(pd.DataFrame(dict(ts=ts, import_kwh=kvah * 0.98, import_kvah=kvah)), tv, R["contract_demand"], "kVA",
                    R["history_billing_demand"])
    out = _bill(b)
    out.update(description=R["description"], expected_total_inr=R["expected_total_inr"],
               matches_hand_computation=abs(b.total_inr - R["expected_total_inr"]) < 0.005, test=R["test"])
    return out


def bill_check(site_id: str, month: str | None = None) -> dict:
    """The official order applied line by line: the reference bill, and the mall's own month from the backtest's
    meter series (baseline twin and SuryaSetu-managed twin)."""
    tv = tariff(site_id)
    ref = reference_bill(tv)
    run_id = "BILL-" + _sha(json.dumps([tv.id, REFERENCES[tv.id]], sort_keys=True).encode())[:12].upper()
    out = dict(run_id=run_id, site_id=site_id, banner=BANNER, tariff=tariff_source(tv), reference=ref,
               provenance=dict(tariff="REAL_PUBLIC: " + (tv.source.order_no if tv.source else tv.id),
                               reference_load="ASSUMED: a stated test profile, not a meter",
                               mall_load="SYNTHETIC (baseline twin) / SIMULATED_EXECUTION (managed twin)",
                               site_kind=BP.kind(site_id),
                               not_in_order="fuel adjustment charge and electricity duty are published separately "
                                            "(A-BT-11)"))
    folder, st = backtest_run(site_id)
    if folder is None:
        out["mall"] = _no_run(site_id)
        return out
    iv = _intervals(str(folder))
    pre, rep = iv[iv.period == "pre"], iv[iv.period == "report"]
    months = sorted(set(rep.ts.dt.strftime("%Y-%m")))
    month = month if month in months else ("2025-07" if "2025-07" in months else months[0])
    cd, unit = st["site"]["contract_demand"], st["site"]["contract_unit"]
    opts = dict(pf=st["config"].get("pf", BP.PF))
    if site_id not in BP.MALLS:                       # the run's own billing inputs (runner.simulate_flex)
        fs = BP.flex_site(site_id)
        opts = dict(pf=fs.pf or opts["pf"], sanctioned_kw=fs.labels["sanctioned_kw"])
    pf = opts["pf"]
    from ..backtest import runner as BR
    D = len(pre) // 96
    hist = BR.history_billing_demand(tv, [pd.Timestamp(t).date() for t in pre.ts.iloc[::96]],
                                     pre.baseline_import_kw.to_numpy().reshape(D, 96), cd, pf) if tv.demand else []
    bills = {}
    for twin in ("baseline", "managed"):
        fr = pd.DataFrame(dict(ts=rep.ts, import_kwh=np.clip(rep[f"{twin}_import_kw"].to_numpy(), 0, None) * 0.25))
        bm = TE.bill_months(fr, tv, cd, unit, hist, opts)
        bills[twin] = next(b for b in bm if b.period_start[:7] == month)
    lines = []
    for lb, lm in zip(_lines(bills["baseline"]), _lines(bills["managed"])):
        lines.append(dict(lb, managed_amount_inr=lm["amount_inr"], managed_quantity=lm["quantity"],
                          saving_inr=round(lb["amount_inr"] - lm["amount_inr"], 2)))
    out["run_id"] = st["run_id"]
    out["mall"] = dict(available=True, run_id=st["run_id"], month=month, months=months,
                       baseline=_bill(bills["baseline"]), managed=_bill(bills["managed"]), lines=lines,
                       saving_inr=round(bills["baseline"].total_inr - bills["managed"].total_inr, 2),
                       contract_demand=cd, contract_unit=unit, contract_note=st["site"].get("contract_note"),
                       history_note=("11-month history floor from the baseline year under the FY2025-26 rule (A-BT-08)"
                                     if tv.demand else "no demand charge in this tariff: no billing-demand history"))
    return out


# ---------------------------------------------------------------------------------------------- tomorrow's plan
def _segments(mask):
    out, i, n = [], 0, len(mask)
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]:
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


def _hm(k):
    h = k / 4
    return f"{int(h) % 24:02d}:{int(round((h % 1) * 60)):02d}" if k < 96 else "24:00"


def tod_label(tv, date, pf: float | None = None):
    sp = TE.slot_prices(tv, pd.Timestamp(date).date(), pf=pf or BP.PF)
    return np.asarray(sp["price_per_kwh"], float)


def actions(plan: dict, tv=None, pf: float | None = None) -> list:
    """The plan's changes as actions: each contiguous stretch where an asset runs above or below its usual schedule,
    with the price it moves from or to and why."""
    tv = tv or tariff(plan.get("site_id") if plan.get("site_id") in BP.SITES else None)
    price = tod_label(tv, plan["date"], pf)
    surcharge = any((w.pct or 0) > 0 or (w.inr_per_unit or 0) > 0 for w in tv.tod)   # LT I (B): none (p.301)
    out = []
    for a in plan["assets"]:
        if not a.get("planned"):
            continue
        u, p = np.asarray(a["usual_kw"], float), np.asarray(a["plan_kw"], float)
        d = p - u
        tol = max(0.02 * max(np.abs(u).max(), 1.0), 0.5)
        for sign, mask in (("increase", d > tol), ("reduce", d < -tol)):
            for i, j in _segments(mask):
                kwh = float(np.abs(d[i:j]).sum() * 0.25)
                if kwh < 1.0:
                    continue
                pr = float(np.average(price[i:j], weights=np.abs(d[i:j])))
                out.append(dict(asset_id=a["asset_id"], asset=a["name"], type=a["type"], action=sign,
                                start=_hm(i), end=_hm(j), start_block=i, end_block=j,
                                max_change_kw=round(float(np.abs(d[i:j]).max()), 1), energy_kwh=round(kwh, 1),
                                price_inr_kwh=round(pr, 2), reason=_reason(a, sign, i, j, pr, price, plan, surcharge)))
    return sorted(out, key=lambda x: (x["start_block"], x["asset_id"]))


def _reason(a, sign, i, j, pr, price, plan, surcharge: bool = True):
    lo, hi = float(np.min(price)), float(np.max(price))
    when = "a low-price (ToD rebate) period" if pr <= lo + 0.25 * (hi - lo) else \
        ("the evening ToD surcharge" if surcharge else "the full-rate hours (no ToD rebate)") \
        if pr >= hi - 0.25 * (hi - lo) else "a mid-price period"
    ex = a.get("extra") or {}
    if a["type"] == "chiller":
        if sign == "increase":
            return (f"Pre-cool the mall during {when} (₹{pr:.2f}/kWh) so the plant can run lighter later; the zone stays "
                    f"inside the {ex.get('band', [23, 25.5])} °C comfort band (WP4 model).")
        return (f"Coast on the stored coolth during {when} (₹{pr:.2f}/kWh); comfort band held, demand guard "
                f"{plan['site'].get('guard_kw', 0):.0f} kW respected.")
    if a["type"] in ("ev_ac_charger", "ev_smart_charger"):
        return (f"{'Charge the car' if sign == 'increase' else 'Hold the usual evening charge'} "
                f"{'during ' + when if sign == 'increase' else 'out of ' + when} (₹{pr:.2f}/kWh incl. wheeling); the "
                "car still gets the same energy before departure.")
    if a["type"] == "packing_line":
        return (f"{'Run' if sign == 'increase' else 'Move'} the 2-hour packing block "
                f"{'in ' + when if sign == 'increase' else 'out of ' + when} (₹{pr:.2f}/kWh); inside the plant's approved "
                "window 10:00-16:00, product buffers stay within 388-676 t (A-BT-18).")
    if a["type"] == "ev_fleet":
        return (f"{'Charge' if sign == 'increase' else 'Hold charging'} during {when} (₹{pr:.2f}/kWh); every EV still "
                "gets its energy by departure (check 4).")
    if a["type"].startswith("lighting"):
        return f"Dim non-essential decorative lighting during {when} (₹{pr:.2f}/kWh); essential lighting untouched."
    if a["type"] == "ahu":
        return (f"{'Recover' if sign == 'increase' else 'Trim'} air-handling fan power during {when} "
                f"(₹{pr:.2f}/kWh), with the rebound counted.")
    return f"{sign.title()} during {when} (₹{pr:.2f}/kWh)."


def _band_saving(plan: dict, site, state, tv) -> dict:
    """Saving under the low / central / high ends of the forecast band (demand q10 / q50 / q90 with solar q90 / q50 /
    q10), each costed with the bill engine against the month-to-date state."""
    s = plan["site"]
    uc, pc = np.asarray(s["usual_controllable_kw"], float), np.asarray(s["plan_controllable_kw"], float)
    ts = pd.date_range(plan["date"], periods=96, freq="15min")
    res = {}
    for name, b, pv in (("high_demand_low_solar", "base_q90", "pv_q10"), ("central", "base_q50", "pv_q50"),
                        ("low_demand_high_solar", "base_q10", "pv_q90")):
        base, sol = np.asarray(s[b], float), np.asarray(s[pv], float)
        other = np.maximum(base - uc, 0)                      # base_q* is the whole site demand on the usual schedule;
        c = {}                                                # the rest of the site never goes below zero (as the planner)
        for k, ctrl in (("usual", uc), ("plan", pc)):
            net = other + ctrl - sol
            fr = dict(ts=ts, import_kwh=np.clip(net, 0, None) * 0.25, export_kwh=np.clip(-net, 0, None) * 0.25)
            c[k] = TE.day_cost(fr, tv, site.contract_demand, site.contract_unit, state, dict(pf=site.pf))["total_inr"]
        res[name] = round(c["usual"] - c["plan"], 2)
    v = sorted(res.values())
    return dict(by_scenario=res, p10=v[0], p50=res["central"], p90=v[-1],
                note=("Range of tomorrow's saving across the forecast band: the plan and the usual schedule costed under "
                      "low demand with high solar, the central forecast and high demand with low solar (bill engine, "
                      "day cost incl. any new monthly peak). Not a probability statement beyond the forecast's own "
                      "P10/P90."))


def tomorrow(site_id: str, date: str = "2026-03-20") -> dict:
    site = BP.site(site_id)
    tv = site.tariff
    plan = BP.plan_day(site_id, date)
    state = BP.month_state(site, date)
    acts = actions(plan, tv, site.pf)
    s = plan["site"]
    return dict(run_id=plan["run_id"], site_id=site_id, date=date, banner=BANNER, status=plan["plan_status"],
                kind=BP.kind(site_id), tariff=tariff_source(tv), site_note=site.labels.get("locked_note"),
                provenance=dict(plan["provenance"], prices="REAL_PUBLIC: " + (tv.source.order_no if tv.source else tv.id),
                                expected_saving="MODELLED on SYNTHETIC forecast; not a measured saving"),
                forecast=dict(load_q10=s["base_q10"], load_q50=s["base_q50"], load_q90=s["base_q90"], pv_q10=s["pv_q10"],
                              pv_q50=s["pv_q50"], pv_q90=s["pv_q90"], source=plan["provenance"].get("forecast")),
                schedule=dict(usual_kw=s["usual_kw"], plan_kw=s["plan_kw"], stressed_plan_kw=s["stressed_plan_kw"],
                              price_inr_kwh=[round(x, 3) for x in tod_label(tv, date, site.pf)],
                              assets=[dict(asset_id=a["asset_id"], name=a["name"], type=a["type"], usual_kw=a["usual_kw"],
                                           plan_kw=a["plan_kw"], planned=a.get("planned", False),
                                           est_saving_inr=a.get("est_saving_inr"),
                                           zone_c=(a.get("extra") or {}).get("temp_c"),
                                           usual_zone_c=(a.get("extra") or {}).get("usual_temp_c"),
                                           band_c=(a.get("extra") or {}).get("band")) for a in plan["assets"]]),
                demand_guard=(dict(plan["demand"], guard_kw=s.get("guard_kw"),
                                   note=("P90 demand guard: the plan's high-demand, low-solar case stays at or below the "
                                         "month's billing-demand floor unless raising it pays (WP2)"))
                              if "demand" in plan else dict(guard_kw=None, note=f"no demand charge in {tv.category}: no demand guard")),
                actions=acts, expected_saving_inr=_band_saving(plan, site, state, tv),
                money=dict(saving_q50=plan["money"]["saving_q50"], saving_guarded=plan["money"]["saving_guarded"],
                           usual_cost_inr=plan["money"]["usual_cost"]["total_inr"],
                           plan_cost_inr=plan["money"]["plan_cost"]["total_inr"], basis=plan["money"]["basis"]),
                energy=plan["energy_accounting"] if "energy_accounting" in plan else plan["energy"],
                days=BP.package_days())


# ---------------------------------------------------------------------------------------------- savings (backtest)
def savings(site_id: str) -> dict:
    folder, st = backtest_run(site_id)
    if folder is None:
        return _no_run(site_id)
    mon = pd.read_csv(folder / "monthly.csv").fillna("")
    cols = ["month", "baseline_bill_inr", "managed_bill_inr", "true_saving_inr", "mv_saving_p10_inr", "mv_saving_p50_inr",
            "mv_saving_p90_inr", "baseline_window_md", "managed_window_md", "md_avoided_true", "mv_md_avoided_p10",
            "mv_md_avoided_p50", "mv_md_avoided_p90", "net_import_avoided_kwh", "shifted_kwh", "avoided_kwh",
            "rebound_kwh", "baseline_above_band_ch", "managed_above_band_ch", "flags"]
    _, sens = backtest_run(site_id, 1.0)
    charts = sorted(p.name for p in (folder / "charts").glob("*.png"))
    return dict(available=True, run_id=st["run_id"], site_id=site_id, banner=BANNER, labels=st["labels"],
                kind=st["site"].get("kind", "Mall"), job=st.get("job"), contract_unit=st["site"].get("contract_unit"),
                option_b=st.get("option_b"), mv_warnings=st["headline"].get("mv_warnings", []),
                tariff_id=st["tariff"]["id"],
                provenance=dict(st["labels"], verified="M&V estimate from the meter series only (IPMVP Option C style)",
                                true="simulation only: the twins' bill difference; a pilot never sees this"),
                period=st["period"], headline=st["headline"], by_line_item=st["by_line_item"], energy=st["energy"],
                co2=st["co2"], comfort=st["comfort"], placebo=st["placebo"], baseline_model=st["baseline_model"],
                plans=st["plans"], forecast=st["forecast"], bad_months=st["bad_months"], ledger=st["ledger"],
                discom_procurement_view=st["discom_procurement_view"], limits=st["limits"],
                monthly=mon[[c for c in cols if c in mon.columns]].to_dict(orient="records"),
                charts=[f"/api/product/business/backtest/{st['run_id']}/charts/{c}" for c in charts],
                command=st["command"],
                sensitivity=None if sens is None else dict(
                    run_id=sens["run_id"], note="usual control starts cooling 1 h before opening (A-BT-14)",
                    verified_saving_inr=sens["headline"]["verified_saving_inr"],
                    simulated_true_saving_inr=sens["headline"]["simulated_true_saving_inr"],
                    placebo_passed=sens["placebo"]["passed"]))


def chart_file(run_id: str, name: str) -> Path:
    if not (run_id.startswith("BT-") and run_id[3:].isalnum() and name.endswith(".png") and "/" not in name
            and "\\" not in name and ".." not in name):
        raise FileNotFoundError(name)
    f = (BACKTEST_DIR / run_id / "charts" / name).resolve()
    if f.parent != (BACKTEST_DIR / run_id / "charts").resolve() or not f.is_file():
        raise FileNotFoundError(name)
    return f


# ---------------------------------------------------------------------------------------------- real vs simulated
def _assumptions(prefixes=("A-OPT", "A-MALL", "A-BT", "A-TAR", "A-FC", "A-IMP")) -> list:
    p = ROOT / "data" / "catalogue" / "ASSUMPTIONS_REGISTER.csv"
    rows = list(csv.DictReader(p.read_text(encoding="utf-8").splitlines()))
    return [dict(id=r["assumption_id"], parameter=r["parameter"], value=r["value"], units=r["units"],
                 label="ASSUMED", classification=r["classification"], basis=r["basis_or_source"])
            for r in rows if r.get("assumption_id", "").startswith(prefixes)]


def real_vs_simulated(site_id: str) -> dict:
    tv = tariff(site_id)
    k = BP.kind(site_id)
    noun = {"Mall": "Mall", "Home": "Home", "Fertiliser": "Plant"}[k]
    src = tariff_source(tv)
    folder, st = backtest_run(site_id)
    weather = {}
    for f in sorted((ROOT / "data" / "external" / "nasa_power").glob("Mumbai*.json")):
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
            weather[f.stem] = j.get("sha256")
        except (OSError, ValueError):
            pass
    I = [
        ("Tariff: energy, wheeling, ToD, demand and contract-excess rules", "REAL_PUBLIC",
         f"{src.get('commission', '')} {src.get('order_no', '')}, {src.get('page_ref', '')}", src.get("url", ""),
         f"sha256 {src.get('sha256', '')[:16]}…"),
        ("Fuel adjustment charge, electricity duty", "ASSUMED", "not modelled (published separately); A-BT-11", "", ""),
        (f"{noun} attributes (area, opening hours, equipment, PV size)", "SYNTHETIC", "Surya300 package (read-only)", "",
         "checksum-verified package"),
        ((f"{noun} load and solar, 15-min", "SYNTHETIC", "Surya300 package; WP4 model calibrated to it; A-BT-02 noise", "", "")
         if k == "Mall" else
         (f"{noun} load, 15-min", "SYNTHETIC", "Surya300 one-year volume set S300-365-balanced, days drawn by season and "
          "day type (A-BT-15); the package's flexible job on its own days (A-BT-16)", "", "")),
        ("Weather (temperature, irradiance, humidity)", "REAL_PUBLIC", "NASA POWER hourly, two Mumbai grid cells (A-MALL-15)",
         "https://power.larc.nasa.gov/", "; ".join(f"{k} {str(v)[:12]}…" for k, v in weather.items())),
        ("Day-ahead weather forecast", "ASSUMED", "actual + daily error (A-BT-03); no archived forecast", "", ""),
        ("Load forecast P10/P50/P90", "SYNTHETIC", "WP3 LightGBM quantile service trained on synthetic history", "", ""),
        *([("Building physics (RC zone, plant curve, comfort band)", "ASSUMED", "published benchmarks, A-MALL-01…15", "", ""),
           ("Contract demand, power factor", "ASSUMED", "A-OPT-02 (110 % of highest unmanaged demand), A-OPT-01 pf 0.98", "", "")]
          if k == "Mall" else
          [("What is planned", "ASSUMED", "only the package's eligible job; locked devices stay in the base load (A-BT-17)"
            + ("; packing window and buffers A-BT-18" if k == "Fertiliser" else ""), "", ""),
           ("Contract demand, power factor", "ASSUMED" if k == "Fertiliser" else "SYNTHETIC",
            "A-OPT-02 sizing; Surya300 site power factor 0.96" if k == "Fertiliser"
            else "no contract demand in LT I (B); 3-phase connection and 12 kW sanctioned load (A-TAR-11); smart meter (A-TAR-12)",
            "", "")]),
        ("Plan execution, device response", "SIMULATED_EXECUTION", "no real equipment controlled; protocol simulators (WP7)",
         "", ""),
        ("Grid emission factor", "REAL_PUBLIC", "CEA CO2 Baseline Database v21, 0.710 tCO2/MWh (P_EF_GRID)", "", ""),
        ("IEX day-ahead prices (DISCOM view only)", "REAL_PUBLIC", "IEX DAM MCP, ends Sep 2025 (A-BT-13)", "", ""),
    ]
    O = [
        ("Bill lines and totals", "REAL_PUBLIC rules on SYNTHETIC / SIMULATED_EXECUTION consumption", "tariff engine (WP1)"),
        ("Tomorrow's plan and its expected ₹", "SYNTHETIC", "site optimiser on synthetic forecasts (WP2-WP4)"),
        ("Backtest true saving", "SIMULATED_EXECUTION", "twin bill difference (simulation only)"),
        ("Verified saving P10/P50/P90", "SIMULATED_EXECUTION", "M&V on the simulated meter (WP5)"),
        ("CO2 avoided", "SIMULATED_EXECUTION", "net import avoided × CEA factor; none on shifted kWh"),
        ("Device protocol log", "SIMULATED_EXECUTION", "real Modbus TCP / OCPP 1.6J stacks against local simulators (WP7)"),
    ]
    return dict(run_id=st["run_id"] if st else None, site_id=site_id, banner=BANNER, labels=list(LABELS),
                provenance=dict(note="labels: REAL_PUBLIC, SYNTHETIC, SIMULATED_EXECUTION, ASSUMED; simulated and real "
                                     "data never share a series"),
                inputs=[dict(item=a, label=b, source=c, url=d, check=e) for a, b, c, d, e in I],
                outputs=[dict(item=a, label=b, how=c) for a, b, c in O],
                assumptions=_assumptions())


# ---------------------------------------------------------------------------------------------- grid impact (slide 9)
# The submitted deck's slide 9 ("Impact & feasibility"), as stated there: these are the deck's figures, not results.
DECK = dict(
    source="Submitted deck, slide 9 (08 · Impact & feasibility)",
    per_dt=dict(peak_before_kw=180, peak_after_kw=135, peak_cut_pct=25, into_solar_kwh_day=110, discom_saving_rs_yr=1.65e5,
                payback_months=9, hardware_rs=1.2e5, software_rs_yr=12e3),
    national=dict(dts=100000, evening_flex_gw=4.5, solar_twh_yr=3.3, discom_saving_cr_yr=1650, co2_mt_yr=3.0,
                  co2_factor_t_mwh=0.92),
    pilot=dict(dts=10, homes=1500, hardware_rs=12e5, saving_rs_yr=16.5e5),
    model=("250 kVA transformer, 150 homes, 0.3 kW shiftable evening load per home, 2.45 h window, 300 days/yr, "
           "Rs 5/kWh spread (Rs 7.5 observed, June 2025), Rs 1.2 lakh hardware + Rs 12k/yr software"),
    context=[("4.2 GW evening shortfall on 25 April 2026", "Business Standard (cited on the slide)"),
             ("2.3 TWh of solar curtailed in 2025", "Ember (cited on the slide)"),
             ("RDSS smart meters: Maharashtra 83.7 lakh, Uttar Pradesh 62.5 lakh, Assam 47.3 lakh", "PIB, RDSS, Dec 2025 (cited on the slide)"),
             ("Under 8 % of distribution-transformer meters installed", "the slide; the claims check notes CEA reports 42 % of "
              "transformers metered, so restate it as communicating smart DT meters under RDSS")])
IMPACT_FILES = ("results/p_annual.json", "results/p_pilot.json", "results/claims.json")


def _iex_june_2025() -> dict | None:
    """The slide's spread check on the IEX DAM data the prototype already holds (REAL_PUBLIC, analysis only)."""
    try:
        from .. import realdata as RD
        P = RD.iex_dam()
    except (FileNotFoundError, OSError, ImportError):
        return None
    j = P[(P.index >= "2025-06-01") & (P.index < "2025-07-01")].to_numpy(float)
    if not len(j):
        return None
    sol, eve = float(j[:, 36:64].mean()), float(j[:, 72:92].mean())
    return dict(days=int(len(j)), solar_09_16_inr=sol, evening_18_23_inr=eve, mean_spread_inr=eve - sol,
                mean_daily_max_min_inr=float((j.max(1) - j.min(1)).mean()))


def grid_impact() -> dict:
    """Slide 9 told by the prototype: one transformer (the DT #4417 twin, WP-era year replay on real CEEW household
    meters, real weather and IEX prices), the 10-transformer pilot, and the deck's own national scale (per-transformer
    result x 1 lakh transformers). Read from the recorded runs (run_prototype.py, claims.py); nothing is re-modelled."""
    raw = {}
    for f in IMPACT_FILES:
        p = ROOT / f
        raw[f] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    ann, pilot, claims = (raw[f] for f in IMPACT_FILES)
    if not ann:
        return dict(available=False, run_id=None, provenance=dict(note="no year replay"),
                    note="No transformer year replay recorded. Run: python run_prototype.py && python claims.py")
    A, E, meta = ann["annual"], ann["economics"], ann["meta"]
    sc, ek = A["scale_1lakh"], E["ev_only_kit"]
    run_id = "IMPACT-" + _sha(json.dumps([meta, A], sort_keys=True, default=float).encode())[:12].upper()
    mon = sorted(ann["monthly"].values(), key=lambda m: -m["base_peak"])[:4]                 # the four heaviest months
    before, after = float(np.mean([m["base_peak"] for m in mon])), float(np.mean([m["ss_peak"] for m in mon]))
    co2_dt = A["co2_mt_1lakh_grid_mix"] * 1e6 / 1e5 if A.get("co2_mt_1lakh_grid_mix") is not None else None
    status = {}
    for c in (claims or {}).get("claims", []):
        if "Slide 9" in c.get("where", ""):
            status[c["claim"]] = c["status"]
    D = DECK
    per_dt = [
        dict(item="Evening peak cut", deck=f"{D['per_dt']['peak_before_kw']} → {D['per_dt']['peak_after_kw']} kW (−{D['per_dt']['peak_cut_pct']} %)",
             prototype=f"−{A['peak_cut_kw_mean']:.0f} kW ({A['peak_cut_pct_mean']:.0f} %) on the mean day; heaviest four months "
                       f"{before:.0f} → {after:.0f} kW; heaviest fifth of days −{A['peak_cut_kw_top20']:.0f} kW ({A['peak_cut_pct_top20']:.0f} %)",
             value=A["peak_cut_kw_mean"], unit="kW", label="SIMULATED_EXECUTION"),
        dict(item="Energy used in solar hours", deck=f"+{D['per_dt']['into_solar_kwh_day']} kWh/day",
             prototype=f"+{A['into_solar_kwh_day_mean']:.0f} kWh/day into solar hours; {A['shifted_kwh_day_mean']:.0f} kWh/day moved out of 18-23 h "
                       "(much of it to the night: EVs)", value=A["into_solar_kwh_day_mean"], unit="kWh/day", label="SIMULATED_EXECUTION"),
        dict(item="DISCOM power-purchase saving", deck=f"₹{D['per_dt']['discom_saving_rs_yr'] / 1e5:.2f} lakh/yr (₹5 spread × 300 days)",
             prototype=f"₹{A['saving_iex_rs_yr'] / 1e5:.2f} lakh/yr at real IEX 2024 prices (₹{A['saving_5spread_rs_300d'] / 1e5:.2f} lakh by the "
                       f"slide's ₹5 × 300-day method); ₹{A['discom_net_after_tod_rs_yr'] / 1e5:.2f} lakh after the households' ToD discount",
             value=A["saving_iex_rs_yr"], unit="₹/yr", label="REAL_PUBLIC prices · SIMULATED_EXECUTION"),
        dict(item="Payback", deck=f"~{D['per_dt']['payback_months']} months on ₹{D['per_dt']['hardware_rs'] / 1e5:.1f} lakh hardware",
             prototype=f"{A['payback_months_5spread_300d']:.0f} months by the slide's method; EV-first kit ₹{ek['kit']['capex_rs'] / 1e5:.2f} lakh: "
                       f"{ek['payback_months_bottom_up']:.0f} months before the SuryaSetu fee, {ek['payback_months_after_fee']:.0f} after a "
                       f"{ek['fee_share'] * 100:.0f} % fee", value=ek["payback_months_bottom_up"], unit="months", label="ASSUMED device prices"),
        dict(item="Transformer overload", deck="—",
             prototype=f"highest loading {A['max_loading_base_pct']:.0f} % → {A['max_loading_ss_pct']:.0f} % of nameplate; hours above nameplate "
                       f"{A['hours100_base_yr']:.1f} → {A['hours100_ss_yr']:.1f} per year", value=A["max_loading_ss_pct"], unit="%",
             label="SIMULATED_EXECUTION"),
        dict(item="Households", deck="—", prototype=f"₹{A['household_saving_rs_yr_total']:,.0f}/yr across {meta['homes']} homes "
             f"(about ₹{A['household_saving_rs_yr_total'] / meta['homes']:,.0f} each) from the ToD discount on the use they move",
             value=A["household_saving_rs_yr_total"], unit="₹/yr", label="SIMULATED_EXECUTION"),
    ]
    pick = lambda key: next((v for k, v in status.items() if key in k), "")
    for r, key in zip(per_dt, ("less evening peak", "110 kWh/day", "₹1.65 lakh", "Payback", "\0", "\0")):
        r["status"] = pick(key) if key != "\0" else "NEW"
    N = D["national"]["dts"]
    national = [
        dict(item="Evening peak flexibility", deck=f"{D['national']['evening_flex_gw']} GW", prototype=f"{sc['evening_flex_gw']:.1f} GW "
             f"({sc['evening_flex_gw_summer']:.1f} GW April–September)", value=sc["evening_flex_gw"], unit="GW"),
        dict(item="Energy moved into solar hours", deck=f"{D['national']['solar_twh_yr']} TWh/yr", prototype=f"{sc['solar_twh_yr']:.1f} TWh/yr "
             f"({sc['shifted_twh_yr']:.1f} TWh/yr moved out of the evening)", value=sc["solar_twh_yr"], unit="TWh/yr"),
        dict(item="DISCOM power-purchase saving", deck=f"₹{D['national']['discom_saving_cr_yr']:,} cr/yr",
             prototype=f"₹{sc['discom_saving_cr_yr_iex']:,.0f} cr/yr at real IEX 2024 prices (₹{sc['discom_saving_cr_yr_5spread']:,.0f} cr at ₹5 spread)",
             value=sc["discom_saving_cr_yr_iex"], unit="₹ cr/yr"),
        dict(item="CO₂ (hourly-intensity view, not 'avoided')", deck=f"~{D['national']['co2_mt_yr']:g} Mt/yr at {D['national']['co2_factor_t_mwh']} t/MWh on every shifted kWh",
             prototype=(f"~{A['co2_mt_1lakh_grid_mix']:.2f} Mt/yr: each moved kWh valued at the Grid-India intensity of its 15-min block "
                        "(evening ~0.74, midday ~0.53, night ~0.76 t/MWh)" if co2_dt is not None else "—"),
             value=A.get("co2_mt_1lakh_grid_mix"), unit="Mt/yr"),
    ]
    for r, key in zip(national, ("4.5 GW", "3.3 TWh", "₹1,650 cr", "3 Mt")):
        r["status"] = pick(key)
    out = dict(
        available=True, run_id=run_id, banner=BANNER,
        scale=dict(dts=N, rule=f"per-transformer year result × {N:,} transformers (the deck's scale), linear (A-IMP-01)",
                   label="ASSUMED (scale-up arithmetic)"),
        transformer=dict(id="DT #4417", rating_kva=250, homes=meta["homes"], real_meters=meta["provenance"]["real_meters"],
                         repeats=meta["provenance"]["repeats"], days=A["days"], generated=meta["generated"],
                         ev_homes=meta["provenance"]["ev_homes"], pv_homes=meta["provenance"]["pv_homes"], inputs=meta["inputs"],
                         peak_before_kw=before, peak_after_kw=after, peak_note="mean daily peak of the four heaviest months of the replay"),
        deck=D, per_dt=per_dt, national=national,
        co2=dict(per_dt_t_yr=co2_dt, national_mt_yr=A.get("co2_mt_1lakh_grid_mix"), deck_method_mt_yr=sc["co2_mt_yr_upper"],
                 label="REAL_PUBLIC intensity (Grid-India mix) on SIMULATED_EXECUTION shifts",
                 note=("A shift moves energy; it avoids none. This view values each moved kWh at the difference in grid intensity between "
                       "the block it left and the block it went to (A-IMP-02). Moving use to midday lowers it; moving EV charging to late "
                       "night can raise it. It is never called CO₂ saved; the avoided-energy CO₂ stays separate. The slide's method "
                       "(0.92 t/MWh on every shifted kWh) is withdrawn.")),
        pilot=None if not pilot else dict(deck=D["pilot"], dts=pilot["total"]["dts"], homes=pilot["total"]["homes"], evs=pilot["total"]["evs"],
                                          kit_rs=pilot["total"]["ev_kit_rs"], saving_rs_yr=pilot["total"]["saving_rs_yr"],
                                          overloaded_without=pilot["total"]["overloaded_without"], overloaded_with=pilot["total"]["overloaded_with"],
                                          note="10 more transformers (100-400 kVA, 5-30 % EV homes), 12 real days each × 365/12"),
        spread_check=_iex_june_2025(),
        context=[dict(fact=a, source=b, label="SOURCED (deck, not checked by the prototype)") for a, b in D["context"]],
        mvp=dict(twin="built: DT #4417 with real meters, real weather and real prices", relay="not done: the live relay on a real load "
                 "needs real hardware (WP8, awaiting the owner's go-ahead)"),
        claims_status=status,
        provenance=dict(meters="REAL_PUBLIC: CEEW smart meters, Mathura and Bareilly, 2020 (repeats of real meters fill the DT)",
                        weather="REAL_PUBLIC: NASA POWER", prices="REAL_PUBLIC: IEX DAM 2024 (analysis only: POC licence)",
                        evs_pv="SYNTHETIC: modelled EVs and rooftop PV", control="SIMULATED_EXECUTION",
                        scale="ASSUMED: × 1 lakh transformers (A-IMP-01)", grid_mix="REAL_PUBLIC: Grid-India 15-min mix (A-IMP-02)",
                        files=list(IMPACT_FILES), command="python run_prototype.py && python claims.py"))
    return out
