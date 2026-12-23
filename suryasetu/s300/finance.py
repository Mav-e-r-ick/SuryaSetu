"""
SuryaSetu financial engine (Surya Nagar 300).

Four independent stakeholder accounts (consumers, aggregator, DISCOM, SLDC) plus a consolidated whole-system account in
which transfers between parties are eliminated. Everything is computed from the physical result of an engine run
(baseline and coordinated site power, delivered and rebound energy, tariffs) and an explicit, classified set of
assumptions. Nothing is typed in as a result.

Design rules (see docs/finance/FINANCIAL_MODEL_METHODOLOGY.md):
* Consumer incentives default to ₹0. A positive DISCOM result must come from a tariff design, a contracted service or a
  defensible avoided cost, never from removing a genuine cash flow.
* Every item carries value, unit, method, source, evidence class (VERIFIED / CALCULATED / ASSUMED / NOT SUPPORTED) and
  whether it is a TRANSFER between parties or a REAL resource benefit or cost.
* Unsupported benefits (network deferral, loss reduction, deviation savings, capacity procurement, SLDC balancing value)
  are zero, with the reason.
* 28-day results are annualised ×365/28 and labelled CONDITIONAL; they are not validated annual forecasts.
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass

import numpy as np

from . import engine as EN

PERIOD = "₹ per 28 days"
EVENING = (17, 22)
CATS = ("Home", "Mall", "Office", "Fertiliser")
CAT_NAME = {"Home": "Homes", "Mall": "Malls", "Office": "Offices", "Fertiliser": "Fertiliser plant"}
SITE_CAPEX = {"Home": 2200.0, "Mall": 180000.0, "Office": 95000.0, "Fertiliser": 800000.0}   # Surya300 package method (engine.py)

V, C, A, N = "VERIFIED", "CALCULATED", "ASSUMED", "NOT SUPPORTED"

# ------------------------------------------------------------------ assumption registry
# key: (default, unit, label, source, class, group)
REG = {
    "incentive_inr_kwh": (0.0, "₹/kWh moved", "Consumer incentive per moved kWh (DISCOM → consumer)", "SuryaSetu default: no per-kWh incentive", A, "Programme"),
    "procurement_peak_inr_kwh": (8.0, "₹/kWh", "DISCOM energy purchase cost in tariff peak slots", "Surya300 package assumption", A, "Procurement"),
    "procurement_offpeak_inr_kwh": (3.0, "₹/kWh", "DISCOM energy purchase cost in other slots", "Surya300 package assumption", A, "Procurement"),
    "peak_coincidence": (1.0, "share 0–1", "Coincidence of the removed peak-slot energy with the costly purchase hours", "1 = as simulated; sensitivity only", A, "Procurement"),
    "tariff_multiplier": (1.0, "×", "Scaling of retail tariffs and purchase costs (conservative 0.75 / upside 1.25)", "Surya300 package cases", A, "Procurement"),
    "fee_home_day": (0.8, "₹/home-day", "Platform subscription, home", "Surya300 package assumption", A, "Platform"),
    "fee_mall_day": (45.0, "₹/mall-day", "Platform subscription, mall", "Surya300 package assumption", A, "Platform"),
    "fee_office_day": (25.0, "₹/office-day", "Platform subscription, office", "Surya300 package assumption", A, "Platform"),
    "fee_plant_day": (320.0, "₹/plant-day", "Platform subscription, plant", "Surya300 package assumption", A, "Platform"),
    "discom_licence_inr_year": (0.0, "₹/year", "DISCOM platform licence paid to SuryaSetu (Model 2)", "Commercial input; 0 unless a contract is modelled", A, "Platform"),
    "aggregator_opex_day": (650.0, "₹/day", "Aggregator operating cost", "Surya300 package assumption", A, "Operating cost"),
    "discom_opex_day": (220.0, "₹/day", "DISCOM programme operating cost", "Surya300 package assumption", A, "Operating cost"),
    "sldc_opex_day": (120.0, "₹/day", "SLDC data-exchange operating cost", "Surya300 package assumption", A, "Operating cost"),
    "opex_multiplier": (1.0, "×", "Scaling of all operating costs", "sensitivity", A, "Operating cost"),
    "aggregator_capex": (600000.0, "₹", "Aggregator platform build and integration", "Surya300 package assumption", A, "Capital"),
    "discom_capex": (400000.0, "₹", "DISCOM integration capital", "Surya300 package assumption", A, "Capital"),
    "sldc_capex": (250000.0, "₹", "SLDC interface capital", "Surya300 package assumption", A, "Capital"),
    "capex_multiplier": (1.0, "×", "Scaling of all capital including site hardware", "sensitivity", A, "Capital"),
    "wear_plant_inr_kwh": (1.0, "₹/kWh moved", "Plant packing wear", "Surya300 package assumption", A, "Operating cost"),
    "wear_other_inr_kwh": (0.15, "₹/kWh moved", "Other equipment wear", "Surya300 package assumption", A, "Operating cost"),
    "discount": (0.10, "per year", "Discount rate", "Surya300 package assumption", A, "Finance"),
    "years": (5, "years", "Cash-flow horizon and capital-recovery life", "Five-year DCF (brief)", A, "Finance"),
    "sldc_balancing_inr_kwh": (0.0, "₹/kWh moved", "SLDC balancing value", "No settlement or deviation data: NOT SUPPORTED", N, "Unsupported"),
}
UNSUPPORTED = [
    ("Avoided capacity or peak procurement", "No capacity contract or peak-purchase data. The ₹8/kWh peak energy price already carries the peak value; a separate capacity value would double count."),
    ("Verified network-loss reduction", "No validated loss model or metered feeder losses; the package loss proxy is not evidence."),
    ("Verified network augmentation deferral", "No bank exceeds the 80 % planning margin and no utility capital plan exists."),
    ("Avoided deviation or balancing costs", "No DSM schedule, deviation price or settlement data."),
    ("SLDC balancing value", "No balancing-market or settlement data; the package's ₹0.25/kWh illustration is set to zero."),
]


def defaults() -> dict:
    return {k: v[0] for k, v in REG.items()}


@dataclass
class Spec:
    scenario: str = "A"          # A ToD + zero incentive | B flat tariff | C contracted flexibility | D custom tariff | P package reference
    case: str = "base"           # low | base | high (tariff_multiplier 0.75 / 1 / 1.25)
    a: dict = None               # assumptions
    contract: dict = None
    custom: dict = None
    demand_charge: str = "package"   # package | none
    delivery_scale: float = 1.0      # linear scaling of this run's shift (sensitivity)

    @staticmethod
    def parse(d: dict | None) -> "Spec":
        d = d or {}
        a = defaults()
        for k, v in (d.get("assumptions") or {}).items():
            if k not in REG:
                raise ValueError(f"unknown assumption {k}")
            v = float(v)
            if not math.isfinite(v) or v < 0:
                raise ValueError(f"{k} must be a non-negative number")
            a[k] = int(v) if k == "years" else v
        if not 1 <= a["years"] <= 25:
            raise ValueError("years must be 1–25")
        if a["peak_coincidence"] > 1:
            raise ValueError("peak_coincidence must be between 0 and 1")
        sc = str(d.get("scenario", "A")).upper()
        if sc not in ("A", "B", "C", "D", "P"):
            raise ValueError("scenario must be A, B, C, D or P")
        case = d.get("case", "base")
        if case not in ("low", "base", "high"):
            raise ValueError("case must be low, base or high")
        if sc == "P":                       # the Surya300 package method, reproduced (₹0.5 incentive, SLDC illustration)
            a["incentive_inr_kwh"], a["sldc_balancing_inr_kwh"] = 0.5, 0.25
        dc = d.get("demand_charge", "package")
        if dc not in ("package", "none"):
            raise ValueError("demand_charge must be package or none")
        ds = float(d.get("delivery_scale", 1.0))
        if not 0 <= ds <= 5:
            raise ValueError("delivery_scale must be 0–5")
        return Spec(sc, case, a, _contract(d.get("contract")), _custom(d.get("custom")), dc, ds)


CONTRACT_KEYS = dict(contracted_kw=None, availability_inr_kw_month=0.0, delivered_inr_kwh=2.5, penalty_inr_kwh=2.5,
                     settlement_days=7, customer_share=0.0, tariff_basis="flat", window_from=17, window_to=22)


def _contract(c):
    out = dict(CONTRACT_KEYS)
    for k, v in (c or {}).items():
        if k not in CONTRACT_KEYS:
            raise ValueError(f"unknown contract field {k}")
        out[k] = v
    if out["tariff_basis"] not in ("flat", "tod"):
        raise ValueError("contract tariff_basis must be flat or tod")
    for k in ("availability_inr_kw_month", "delivered_inr_kwh", "penalty_inr_kwh", "customer_share"):
        out[k] = float(out[k])
        if out[k] < 0:
            raise ValueError(f"{k} must be ≥ 0")
    if out["customer_share"] > 1:
        raise ValueError("customer_share must be 0–1")
    out["settlement_days"] = int(out["settlement_days"])
    if out["settlement_days"] not in (1, 7, 14, 28):
        raise ValueError("settlement_days must be 1, 7, 14 or 28")
    if out["contracted_kw"] is not None:
        out["contracted_kw"] = float(out["contracted_kw"])
        if out["contracted_kw"] < 0:
            raise ValueError("contracted_kw must be ≥ 0")
    if not (0 <= int(out["window_from"]) < int(out["window_to"]) <= 24):
        raise ValueError("contract window hours invalid")
    out["window_from"], out["window_to"] = int(out["window_from"]), int(out["window_to"])
    return out


CUSTOM_DEFAULT = dict(
    blocks={c: [dict(start=0, end=10, inr_kwh=r - 1 if c != "Fertiliser" else r - 1), dict(start=10, end=16, inr_kwh=r - 1.5),
                dict(start=16, end=17, inr_kwh=r), dict(start=17, end=22, inr_kwh=r + 2), dict(start=22, end=24, inr_kwh=r)]
            for c, r in (("Home", 6.0), ("Mall", 8.0), ("Office", 8.0), ("Fertiliser", 7.0))},
    purchase=[dict(start=0, end=10, inr_kwh=3.0), dict(start=10, end=16, inr_kwh=2.5), dict(start=16, end=17, inr_kwh=4.0),
              dict(start=17, end=22, inr_kwh=8.0), dict(start=22, end=24, inr_kwh=4.0)],
    demand_inr_kw_month={"Home": 0.0, "Mall": 220.0, "Office": 190.0, "Fertiliser": 300.0},
    fixed_inr_month={"Home": 50.0, "Mall": 5000.0, "Office": 3000.0, "Fertiliser": 50000.0},
    export_inr_kwh=3.0, settlement="15-minute net per block (import billed, export credited)")


def _blocks(b, name):
    hrs = np.full(24, np.nan)
    for x in b:
        s, e, p = int(x["start"]), int(x["end"]), float(x["inr_kwh"])
        if not (0 <= s < e <= 24) or p < 0 or not math.isfinite(p):
            raise ValueError(f"{name}: invalid block {x}")
        if not np.all(np.isnan(hrs[s:e])):
            raise ValueError(f"{name}: overlapping blocks")
        hrs[s:e] = p
    if np.isnan(hrs).any():
        raise ValueError(f"{name}: blocks must cover 0–24 h")
    return hrs


def _custom(c):
    out = copy.deepcopy(CUSTOM_DEFAULT)
    for k, v in (c or {}).items():
        if k not in out:
            raise ValueError(f"unknown custom-tariff field {k}")
        if isinstance(out[k], dict) and isinstance(v, dict):
            out[k].update(v)
        else:
            out[k] = v
    for cat in CATS:
        _blocks(out["blocks"][cat], f"tariff {cat}")
        if float(out["demand_inr_kw_month"][cat]) < 0 or float(out["fixed_inr_month"][cat]) < 0:
            raise ValueError("charges must be ≥ 0")
    _blocks(out["purchase"], "purchase cost")
    if float(out["export_inr_kwh"]) < 0:
        raise ValueError("export compensation must be ≥ 0")
    return out


# ------------------------------------------------------------------ small finance helpers
def npv(rate: float, capital: float, annual: float, years: int) -> float:
    return -capital + sum(annual / (1 + rate) ** t for t in range(1, years + 1))


def irr(capital: float, annual: float, years: int):
    """IRR only for a conventional profile: one outlay, positive equal annual flows that recover more than the outlay."""
    if capital <= 0 or annual <= 0 or annual * years <= capital:
        return None
    lo, hi = 0.0, 10.0
    f = lambda x: -capital + sum(annual / (1 + x) ** t for t in range(1, years + 1))
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
    return (lo + hi) / 2


def crf(rate: float, years: int) -> float:
    return rate / (1 - (1 + rate) ** -years) if rate > 0 else 1 / years


def payback(capital: float, annual: float):
    return capital / annual if capital > 0 and annual > 0 else None


def item(key, label, value, method, source, cls, kind, counterparty=None, unit=PERIOD):
    return dict(key=key, label=label, value=float(value), unit=unit, method=method, source=source, cls=cls, kind=kind,
                counterparty=counterparty)


# ------------------------------------------------------------------ core evaluation
def _arrays(run: EN.Run, scale: float):
    p0, p1 = run.site["p0"], run.site["p1"]
    dl, rb = run.site["delivered"], run.site["rebound"]
    if scale != 1.0:
        p1 = p0 + scale * (p1 - p0)
        dl, rb = dl * scale, rb * scale
    return p0, p1, dl, rb


def evaluate(run: EN.Run, spec: Spec | dict | None = None) -> dict:
    s = spec if isinstance(spec, Spec) else Spec.parse(spec)
    a, M = s.a, run.model
    mult = {"low": .75, "base": 1.0, "high": 1.25}[s.case] * a["tariff_multiplier"]
    days, T = M.days, M.T
    hour = (np.arange(T) % 96) // 4
    p0, p1, dl, rb = _arrays(run, s.delivery_scale)
    kind = np.asarray(M.kind)
    cat_mask = {c: kind == c for c in CATS}
    tod = M.price * mult                                   # T × N retail ToD tariff (package), scaled by case
    peak_slot = M.price > M.rate                           # package's purchase classification (tariff peak slots)

    # ---- retail tariff per scenario
    basis = s.scenario
    if basis == "C":
        basis = "B" if s.contract["tariff_basis"] == "flat" else "A"
    export = M.C["export_inr"]
    if basis in ("A", "P"):
        price, tariff_name, tariff_cls = tod, "Surya300 ToD tariff (package)", A
        md = M.md.astype(float)
    elif basis == "B":
        imp0 = np.maximum(p0, 0)
        flat = (imp0 * tod).sum(0) / np.maximum(imp0.sum(0), 1e-9)        # revenue-neutral at the baseline, per site
        price, tariff_name, tariff_cls = np.broadcast_to(flat, p0.shape), "Flat energy tariff, revenue-neutral at the unmanaged baseline", A
        md = M.md.astype(float)
    else:                                                   # D custom
        cu = s.custom
        price = np.zeros_like(p0)
        for c in CATS:
            price[:, cat_mask[c]] = _blocks(cu["blocks"][c], c)[hour][:, None] * mult
        md = np.array([float(cu["demand_inr_kw_month"][k]) for k in kind])
        export = float(cu["export_inr_kwh"])
        tariff_name, tariff_cls = "Custom time-block tariff (user input)", A
    if s.demand_charge == "none":
        md = np.zeros_like(md)

    def bill(p):
        return (np.maximum(p, 0) * price + np.minimum(p, 0) * export * mult).sum(0) / 4
    e_saving = bill(p0) - bill(p1)                                           # per site, 28 days
    d_saving = (p0.max(0) - p1.max(0)) * md * days / 30
    fixed = np.zeros(M.N)
    if basis == "D":
        fixed = np.array([float(s.custom["fixed_inr_month"][k]) for k in kind]) * days / 30
    bill0, bill1 = bill(p0) + p0.max(0) * md * days / 30 + fixed, bill(p1) + p1.max(0) * md * days / 30 + fixed

    # ---- procurement (DISCOM purchase cost of the site-level energy change; counted once)
    dp = (p0 - p1)
    if basis == "D":
        pp = _blocks(s.custom["purchase"], "purchase")[hour][:, None] * mult
        avoided = float((dp * pp).sum() / 4)
        avoided_peak = float((dp * pp)[(hour >= 17) & (hour < 22)].sum() / 4)
        proc_method = "Σ (unmanaged − coordinated site power) × custom purchase cost per block × 0.25 h"
    else:
        po, pk = a["procurement_offpeak_inr_kwh"] * mult, a["procurement_peak_inr_kwh"] * mult
        eff_peak = po + a["peak_coincidence"] * (pk - po)
        unit = np.where(peak_slot, eff_peak, po)
        avoided = float((dp * unit).sum() / 4)
        avoided_peak = float((dp * np.where(peak_slot, eff_peak, 0)).sum() / 4)
        proc_method = (f"Σ (unmanaged − coordinated site power) × purchase cost × 0.25 h; ₹{pk:g} in tariff peak slots "
                       f"(coincidence {a['peak_coincidence']:g}), ₹{po:g} otherwise. Extra daytime energy is a purchase cost.")

    moved = dl.sum(0) / 4
    wear = moved * np.where(np.asarray(M.plant), a["wear_plant_inr_kwh"], a["wear_other_inr_kwh"])
    consent = np.asarray(M.consent).astype(bool) & ~np.isin(np.asarray(M.sid), run.params.opt_out)
    fee_day = np.select([cat_mask["Home"], cat_mask["Mall"], cat_mask["Office"]], [a["fee_home_day"], a["fee_mall_day"], a["fee_office_day"]], a["fee_plant_day"])
    fees = np.where(consent, fee_day * days, 0.0)
    if s.scenario == "P":
        fees = fee_day * days                               # package charges every site
    inc = moved * a["incentive_inr_kwh"]
    cm = a["capex_multiplier"]
    site_capex = np.array([SITE_CAPEX[k] for k in kind]) * cm
    if s.scenario != "P":
        site_capex = np.where(consent, site_capex, 0.0)
    opx = a["opex_multiplier"]

    # ---- contracted flexibility (scenario C)
    con = None
    if s.scenario == "C":
        c = s.contract
        wmask = (hour >= c["window_from"]) & (hour < c["window_to"])
        wh = c["window_to"] - c["window_from"]
        day_ev = np.array([dl[d * 96:(d + 1) * 96][wmask[:96]].sum() / 4 for d in range(days)])   # window kWh removed, per day
        firm_default = float(np.percentile(day_ev / wh, 10))
        ckw = firm_default if c["contracted_kw"] is None else c["contracted_kw"]
        per = c["settlement_days"]
        short = 0.0
        delivered_window = float(day_ev.sum())
        paid_kwh = 0.0
        for k in range(0, days, per):
            got = float(day_ev[k:k + per].sum())
            due = ckw * wh * len(day_ev[k:k + per])
            short += max(0.0, due - got)
            paid_kwh += min(got, due)
        months = days / 30
        avail = ckw * c["availability_inr_kw_month"] * months
        energy_pay = paid_kwh * c["delivered_inr_kwh"]
        penalty = short * c["penalty_inr_kwh"]
        gross = max(0.0, avail + energy_pay - penalty)
        to_cust = gross * c["customer_share"]
        con = dict(contracted_kw=round(ckw, 1), contracted_kw_default=round(firm_default, 1), window=f"{c['window_from']:02d}–{c['window_to']:02d} h",
                   delivered_window_kwh=round(delivered_window, 1), paid_kwh=round(paid_kwh, 1), shortfall_kwh=round(short, 1),
                   availability_payment=round(avail, 2), delivered_payment=round(energy_pay, 2), penalty=round(penalty, 2),
                   payment=round(gross, 2), customer_payments=round(to_cust, 2), settlement_days=per, tariff_basis=c["tariff_basis"],
                   method="Per settlement period: paid kWh = min(delivered window kWh, contracted kW × window hours × days); shortfall × penalty "
                          "is deducted; payment floored at zero. Delivered kWh are SIMULATED, not metered.")
    contract_pay = con["payment"] if con else 0.0
    cust_comp = con["customer_payments"] if con else 0.0
    cust_comp_site = (cust_comp * moved / moved.sum()) if (con and moved.sum() > 0) else np.zeros(M.N)

    cls_sim = C
    tod_word = {"A": "ToD", "P": "ToD", "B": "flat", "D": "custom"}[basis]
    # ---------------- ledgers (signed, party perspective, 28 days)
    cons = [
        item("energy_bill", f"Energy bill saving ({tod_word} tariff)", e_saving.sum(), "Σ sites (bill unmanaged − bill coordinated); import × tariff, export × compensation", tariff_name, cls_sim, "transfer", "DISCOM"),
        item("demand_bill", "Demand-charge saving", d_saving.sum(), "Σ (unmanaged max kW − coordinated max kW) × ₹/kW-month × days/30" + (" (demand charges switched off)" if s.demand_charge == "none" else ""), "package demand rates" if basis != "D" else "custom demand rates", cls_sim, "transfer", "DISCOM"),
        item("incentive", "Incentive received", inc.sum(), "moved kWh × incentive rate", REG["incentive_inr_kwh"][3], A, "transfer", "DISCOM"),
        item("compensation", "Compensation from the aggregator", cust_comp, "contract payment × customer share", "contract input", A, "transfer", "Aggregator"),
        item("subscription", "Platform subscription paid", -fees.sum(), "enrolled sites × ₹/site-day × days", "package fees", A, "transfer", "Aggregator"),
        item("wear", "Equipment wear from shifting", -wear.sum(), "moved kWh × wear rate", "package wear rates", A, "real"),
    ]
    disc = [
        item("avoided_energy", "Avoided energy procurement", avoided, proc_method, "procurement costs ASSUMED; energy change SIMULATED", cls_sim, "real"),
        item("avoided_capacity", "Avoided capacity / peak procurement", 0, UNSUPPORTED[0][1], "—", N, "real"),
        item("loss_reduction", "Verified network-loss reduction", 0, UNSUPPORTED[1][1], "—", N, "real"),
        item("deferral", "Verified augmentation deferral", 0, UNSUPPORTED[2][1], "—", N, "real"),
        item("deviation", "Avoided deviation / balancing cost", 0, UNSUPPORTED[3][1], "—", N, "real"),
        item("lost_energy_revenue", "Lost retail energy revenue", -e_saving.sum(), "= consumers' energy bill saving", tariff_name, cls_sim, "transfer", "Consumers"),
        item("lost_demand_revenue", "Lost demand-charge revenue", -d_saving.sum(), "= consumers' demand-charge saving", "demand rates", cls_sim, "transfer", "Consumers"),
        item("incentive", "Consumer incentives paid", -inc.sum(), "moved kWh × incentive rate", REG["incentive_inr_kwh"][3], A, "transfer", "Consumers"),
        item("contract", "Flexibility service payment to the aggregator", -contract_pay, con["method"] if con else "no contract in this scenario", "PROPOSED commercial arrangement" if con else "—", A, "transfer", "Aggregator"),
        item("licence", "Platform licence", -a["discom_licence_inr_year"] * days / 365, "annual licence × days/365", REG["discom_licence_inr_year"][3], A, "transfer", "Aggregator"),
        item("opex", "Programme operating cost", -a["discom_opex_day"] * days * opx, "₹/day × days", REG["discom_opex_day"][3], A, "real"),
    ]
    aggr = [
        item("subscriptions", "Subscriptions from consumers", fees.sum(), "enrolled sites × ₹/site-day × days", "package fees", A, "transfer", "Consumers"),
        item("contract", "Flexibility service revenue from the DISCOM", contract_pay, "see DISCOM", "PROPOSED commercial arrangement" if con else "—", A, "transfer", "DISCOM"),
        item("licence", "Platform licence revenue", a["discom_licence_inr_year"] * days / 365, "annual licence × days/365", REG["discom_licence_inr_year"][3], A, "transfer", "DISCOM"),
        item("compensation", "Payments to customers", -cust_comp, "contract payment × customer share (default 0)", "contract input", A, "transfer", "Consumers"),
        item("opex", "Platform and operating cost", -a["aggregator_opex_day"] * days * opx, "₹/day × days", REG["aggregator_opex_day"][3], A, "real"),
    ]
    sldc_v = moved.sum() * a["sldc_balancing_inr_kwh"] * mult
    sldc = [
        item("balancing", "Balancing value", sldc_v, "moved kWh × ₹/kWh" if sldc_v else UNSUPPORTED[4][1], REG["sldc_balancing_inr_kwh"][3] if not sldc_v else "illustrative only", N if not sldc_v else A, "real"),
        item("opex", "Data-exchange operating cost", -a["sldc_opex_day"] * days * opx, "₹/day × days", REG["sldc_opex_day"][3], A, "real"),
    ]
    capital = dict(Consumers=float(site_capex.sum()), Aggregator=a["aggregator_capex"] * cm, DISCOM=a["discom_capex"] * cm, SLDC=a["sldc_capex"] * cm)
    r_, y_ = a["discount"], int(a["years"])

    def account(name, items):
        net = sum(i["value"] for i in items)
        ann = net * 365 / days
        cap = capital[name]
        return dict(party=name, items=[dict(i, value=round(i["value"], 2)) for i in items], net_28d=round(net, 2),
                    benefit_28d=round(sum(i["value"] for i in items if i["value"] > 0), 2), cost_28d=round(sum(i["value"] for i in items if i["value"] < 0), 2),
                    transfers_28d=round(sum(i["value"] for i in items if i["kind"] == "transfer"), 2),
                    real_28d=round(sum(i["value"] for i in items if i["kind"] == "real"), 2),
                    annual_conditional=round(ann, 0), capital=round(cap, 0), capital_recovery_year=round(cap * crf(r_, y_), 0),
                    annual_after_capital_recovery=round(ann - cap * crf(r_, y_), 0),
                    npv=round(npv(r_, cap, ann, y_), 0), irr=None if irr(cap, ann, y_) is None else round(irr(cap, ann, y_), 4),
                    payback_years=None if payback(cap, ann) is None else round(payback(cap, ann), 2),
                    irr_note=None if irr(cap, ann, y_) is not None else ("annual cash flow is negative: no IRR or payback" if ann <= 0 else "cash flows do not recover the capital within the horizon"))
    acc = [account("Consumers", cons), account("Aggregator", aggr), account("DISCOM", disc), account("SLDC", sldc)]

    # ---------------- whole system: transfers must cancel
    raw = [i for x in (cons, aggr, disc, sldc) for i in x]
    transfers = sum(i["value"] for i in raw if i["kind"] == "transfer")      # unrounded: must cancel exactly
    real = sum(i["value"] for i in raw if i["kind"] == "real")
    cap_all = sum(capital.values())
    ann = real * 365 / days
    system = dict(real_benefit_28d=round(sum(i["value"] for x in (cons, disc, aggr, sldc) for i in x if i["kind"] == "real" and i["value"] > 0), 2),
                  real_cost_28d=round(sum(i["value"] for x in (cons, disc, aggr, sldc) for i in x if i["kind"] == "real" and i["value"] < 0), 2),
                  transfers_28d=round(transfers, 6) + 0.0, real_net_28d=round(real, 2), annual_conditional=round(ann, 0), capital=round(cap_all, 0),
                  npv=round(npv(r_, cap_all, ann, y_), 0), irr=None if irr(cap_all, ann, y_) is None else round(irr(cap_all, ann, y_), 4),
                  payback_years=None if payback(cap_all, ann) is None else round(payback(cap_all, ann), 2),
                  sum_of_parties_28d=round(sum(x["net_28d"] for x in acc), 2))
    recon = [dict(party=x["party"], benefit_28d=x["benefit_28d"], cost_28d=x["cost_28d"], transfers_28d=x["transfers_28d"], real_28d=x["real_28d"], net_28d=x["net_28d"]) for x in acc]
    recon.append(dict(party="Consolidated", benefit_28d=None, cost_28d=None, transfers_28d=round(transfers, 6), real_28d=round(real, 2), net_28d=round(real, 2)))

    # ---------------- consumers by category
    bycat = []
    for c in CATS:
        m = cat_mask[c] & consent
        if not m.any():
            continue
        n = int(m.sum())
        ann_c = (e_saving[m].sum() + d_saving[m].sum() + inc[m].sum() + cust_comp_site[m].sum() - fees[m].sum() - wear[m].sum()) * 365 / days
        capc = float(site_capex[m].sum())
        bycat.append(dict(category=CAT_NAME[c], sites=n, bill_before_28d=round(float(bill0[m].sum()), 0), bill_after_28d=round(float(bill1[m].sum()), 0),
                          energy_saving_28d=round(float(e_saving[m].sum()), 0), demand_saving_28d=round(float(d_saving[m].sum()), 0),
                          incentive_28d=round(float(inc[m].sum()), 0), compensation_28d=round(float(cust_comp_site[m].sum()), 0),
                          subscription_28d=round(float(fees[m].sum()), 0), wear_28d=round(float(wear[m].sum()), 0),
                          net_annual_conditional=round(ann_c, 0), net_annual_per_site=round(ann_c / n, 0), capital=round(capc, 0),
                          capital_per_site=round(capc / n, 0), payback_years=None if payback(capc, ann_c) is None else round(payback(capc, ann_c), 2),
                          npv=round(npv(r_, capc, ann_c, y_), 0)))
    return dict(run_id=run.run_id, scenario=s.scenario, case=s.case, tariff=tariff_name, demand_charge=s.demand_charge, delivery_scale=s.delivery_scale,
                days=days, period=PERIOD, annualisation="CONDITIONAL: 28-day replay × 365/28; not a validated annual forecast",
                accounts=acc, system=system, reconciliation=recon, consumers_by_category=bycat, contract=con,
                avoided_peak_component_28d=round(avoided_peak, 2), moved_kwh=round(float(moved.sum()), 1),
                assumptions=a, unsupported=[dict(item=k, value=0, reason=v) for k, v in UNSUPPORTED],
                checks=dict(transfers_cancel=abs(transfers) < 1e-6, procurement_counted_once=sum(1 for x in acc for i in x["items"] if i["key"] == "avoided_energy") == 1,
                            unsupported_zero=all(i["value"] == 0 for x in acc for i in x["items"] if i["cls"] == N),
                            system_equals_sum_of_parties=abs(system["sum_of_parties_28d"] - real) < 0.05))


def account(res: dict, party: str) -> dict:
    return next(x for x in res["accounts"] if x["party"] == party)


# ------------------------------------------------------------------ break-even analysis (every point is an evaluation)
def _with(d: dict, **kw) -> dict:
    out = copy.deepcopy(d or {})
    a = dict(out.get("assumptions") or {})
    for k, v in kw.items():
        if k in REG:
            a[k] = v
        else:
            out[k] = v
    out["assumptions"] = a
    return out


def _disc(run, d) -> float:
    return account(evaluate(run, d), "DISCOM")["net_28d"]


def _solve(f, lo, hi, it=60):
    """Root of a monotone function on [lo, hi] by bisection; None when there is no sign change."""
    flo, fhi = f(lo), f(hi)
    if flo == 0:
        return lo
    if flo * fhi > 0:
        return None
    for _ in range(it):
        mid = (lo + hi) / 2
        fm = f(mid)
        if fm == 0:
            return mid
        lo, flo, hi = (mid, fm, hi) if fm * flo > 0 else (lo, flo, mid)
    return (lo + hi) / 2


def breakeven(run, d: dict | None = None) -> dict:
    d = d or {}
    base = evaluate(run, d)
    sp = Spec.parse(d)
    dsc = account(base, "DISCOM")
    days = base["days"]
    a = base["assumptions"]
    out = dict(run_id=run.run_id, scenario=base["scenario"], discom_net_28d=dsc["net_28d"])
    # minimum procurement spread (peak purchase cost with the off-peak cost held)
    if base["scenario"] != "D":
        po = a["procurement_offpeak_inr_kwh"]
        x = _solve(lambda pk: _disc(run, _with(d, procurement_peak_inr_kwh=pk)), po, po + 60)
        out["min_spread_inr_kwh"] = None if x is None else round(x - po, 4)
        out["min_peak_cost_inr_kwh"] = None if x is None else round(x, 4)
        out["current_spread_inr_kwh"] = round(a["procurement_peak_inr_kwh"] - po, 3)
    # minimum delivered flexibility (linear scaling of this run's shift)
    k = _solve(lambda s: _disc(run, dict(copy.deepcopy(d), delivery_scale=s)), 0.0, 5.0)
    out["min_delivery_scale"] = None if k is None else round(k, 4)
    out["min_delivered_kwh_28d"] = None if k is None else round(k * base["moved_kwh"], 0)
    pre_licence = dsc["net_28d"] + a["discom_licence_inr_year"] * days / 365
    out["max_affordable_licence_inr_year"] = round(max(0.0, pre_licence) * 365 / days, 0)
    pre_opex = dsc["net_28d"] + a["discom_opex_day"] * days * a["opex_multiplier"]
    out["max_programme_opex_inr_day"] = round(max(0.0, pre_opex) / days, 0)
    out["discom_capital_recoverable_inr"] = round(max(0.0, dsc["annual_conditional"]) / crf(a["discount"], int(a["years"])), 0)
    # incentive the DISCOM could afford (break-even incentive per moved kWh)
    if base["moved_kwh"] > 0:
        out["max_incentive_inr_kwh"] = round(max(0.0, dsc["net_28d"] + account(base, "Consumers")["items"][2]["value"]) / base["moved_kwh"], 3)
    out["consumer_savings_by_tariff_28d"] = {lab: round(sum(i["value"] for i in account(evaluate(run, _with(d, scenario=sc)), "Consumers")["items"][:2]), 0)
                                             for sc, lab in (("A", "ToD (package)"), ("B", "Flat"), ("D", "Custom"))}
    out["system_real_net_28d"] = base["system"]["real_net_28d"]
    out["note"] = ("Every value above is obtained by re-evaluating the financial engine: the spread and delivery break-evens by bisection, "
                   "the licence, opex and incentive limits as the DISCOM net before that item. Delivery scaling is linear on this run's shift.")
    return out


# ------------------------------------------------------------------ one-dimensional sensitivities
SWEEPS = {
    "procurement_peak_inr_kwh": ("Peak purchase cost (₹/kWh)", [4, 5, 6, 7, 8, 9, 10, 12]),
    "peak_coincidence": ("Coincidence with costly purchase hours", [0, .25, .5, .75, 1.0]),
    "delivery_scale": ("Delivered flexibility (× this run)", [0, .25, .5, .75, 1.0, 1.25, 1.5]),
    "tariff": ("Retail tariff structure", ["A", "B", "D"]),
    "demand_charge": ("Demand-charge treatment", ["package", "none"]),
    "discom_licence_inr_year": ("DISCOM platform licence (₹/yr)", [0, 100000, 250000, 500000, 1000000]),
    "opex_multiplier": ("Operating costs (×)", [.5, .75, 1, 1.5, 2]),
    "capex_multiplier": ("Capital costs (×)", [.5, .75, 1, 1.5, 2]),
    "fee_multiplier": ("Platform subscription fees (×)", [0, .5, 1, 1.5, 2]),
    "incentive_inr_kwh": ("Consumer incentive (₹/kWh)", [0, .25, .5, 1.0]),
}


def sweep(run, d: dict | None, key: str) -> dict:
    if key not in SWEEPS:
        raise ValueError(f"unknown sweep {key}")
    d = d or {}
    label, vals = SWEEPS[key]
    rows = []
    for v in vals:
        if key == "delivery_scale":
            dd = dict(copy.deepcopy(d), delivery_scale=v)
        elif key == "tariff":
            dd = dict(copy.deepcopy(d), scenario=v)
        elif key == "demand_charge":
            dd = dict(copy.deepcopy(d), demand_charge=v)
        elif key == "fee_multiplier":
            dd = _with(d, **{f: REG[f][0] * v for f in ("fee_home_day", "fee_mall_day", "fee_office_day", "fee_plant_day")})
        else:
            dd = _with(d, **{key: v})
        r = evaluate(run, dd)
        rows.append(dict(value=v, discom_28d=account(r, "DISCOM")["net_28d"], consumers_28d=account(r, "Consumers")["net_28d"],
                         aggregator_28d=account(r, "Aggregator")["net_28d"], system_real_28d=r["system"]["real_net_28d"],
                         system_npv=r["system"]["npv"], discom_npv=account(r, "DISCOM")["npv"]))
    return dict(key=key, label=label, rows=rows, scenario=Spec.parse(d).scenario)


# ------------------------------------------------------------------ go-to-market models
def gtm(run, d: dict | None = None, c_and_i: dict | None = None, model2: dict | None = None) -> dict:
    d = d or {}
    ci = dict(implementation_multiplier=1.0, premium_inr_year=0.0, maintenance_inr_year=0.0)
    ci.update(c_and_i or {})
    m2 = dict(licence_inr_year=240000.0)
    m2.update(model2 or {})
    A_ = evaluate(run, d)
    a = A_["assumptions"]
    r_, y_ = a["discount"], int(a["years"])
    fee_year = {"Malls": a["fee_mall_day"] * 365, "Offices": a["fee_office_day"] * 365, "Fertiliser plant": a["fee_plant_day"] * 365}
    hw = {"Malls": SITE_CAPEX["Mall"], "Offices": SITE_CAPEX["Office"], "Fertiliser plant": SITE_CAPEX["Fertiliser"]}
    m1 = []
    for c in A_["consumers_by_category"]:
        if c["category"] not in fee_year:
            continue
        n = c["sites"]
        gross = (c["energy_saving_28d"] + c["demand_saving_28d"]) / n * 365 / A_["days"]
        wear = c["wear_28d"] / n * 365 / A_["days"]
        sub = fee_year[c["category"]]
        opx = sub + ci["premium_inr_year"] + ci["maintenance_inr_year"] + wear
        cap = hw[c["category"]] * ci["implementation_multiplier"] * a["capex_multiplier"]
        net = gross - opx
        m1.append(dict(segment=c["category"], sites=n, bill_saving_year=round(gross, 0), energy_part_year=round(c["energy_saving_28d"] / n * 365 / A_["days"], 0),
                       demand_part_year=round(c["demand_saving_28d"] / n * 365 / A_["days"], 0), subscription_year=round(sub, 0),
                       premium_year=ci["premium_inr_year"], maintenance_year=ci["maintenance_inr_year"], wear_year=round(wear, 0),
                       implementation_and_hardware=round(cap, 0), net_year=round(net, 0), payback_years=None if payback(cap, net) is None else round(payback(cap, net), 2),
                       npv=round(npv(r_, cap, net, y_), 0), irr=None if irr(cap, net, y_) is None else round(irr(cap, net, y_), 4),
                       supplier_revenue_year=round(sub + ci["premium_inr_year"] + ci["maintenance_inr_year"], 0)))
    # Model 2: DISCOM platform contract under each tariff arrangement
    m2rows = []
    for sc, lab in (("A", "ToD tariff, ₹0 incentive"), ("B", "Flat tariff (conditional)"), ("C", "Contracted flexibility (proposed)")):
        r = evaluate(run, _with(d, scenario=sc, discom_licence_inr_year=m2["licence_inr_year"]))
        x = account(r, "DISCOM")
        pre = x["net_28d"] + m2["licence_inr_year"] * r["days"] / 365          # DISCOM net before the licence
        be = dict(max_affordable_licence_inr_year=round(max(0.0, pre) * 365 / r["days"], 0))
        m2rows.append(dict(arrangement=lab, scenario=sc, net_28d=x["net_28d"], annual_conditional=x["annual_conditional"], capital=x["capital"],
                           npv=x["npv"], irr=x["irr"], payback_years=x["payback_years"], max_affordable_licence_inr_year=be["max_affordable_licence_inr_year"],
                           justified_by=[dict(label=i["label"], value=i["value"], cls=i["cls"]) for i in x["items"] if i["value"] > 0]))
    # Model 3: aggregator under the contracted service
    rc = evaluate(run, _with(d, scenario="C"))
    ag = account(rc, "Aggregator")
    return dict(run_id=run.run_id, c_and_i=dict(inputs=ci, rows=m1, note="Customer value = ToD energy and demand-charge bill savings from this run's coordinated operation (CALCULATED on ASSUMED tariffs). Subscriptions are package fees; hardware is the package site capital."),
                discom_platform=dict(licence_inr_year=m2["licence_inr_year"], rows=m2rows,
                                     note="A licence is a DISCOM expense. It is justified only by the positive items listed for each arrangement."),
                aggregator=dict(account=ag, contract=rc["contract"],
                                note="Aggregator gross revenue = subscriptions + DISCOM flexibility payment (+ licence when modelled); customer payments default to 0."))


# ------------------------------------------------------------------ participation × availability (engine runs)
def participation(d: dict | None = None, shares=(1.0, 0.75, 0.5, 0.25), avail=(1.0, 0.75, 0.5)) -> dict:
    """Each cell is a separate engine run (sites opted out or equipment unavailable), then evaluated by this engine."""
    import hashlib
    import json
    from . import evaluator as EVL, provider as PR, service as SV
    d = d or {}
    key = hashlib.sha1(json.dumps([d, list(shares), list(avail), PR.status().get("run_id")], sort_keys=True, default=str).encode()).hexdigest()[:16]
    path = PR.VAR / f"finance_participation_{key}.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            pass
    m = SV.model()
    flex = [m.sid[j] for j in range(m.N) if m.consent[j] and not m.plant[j]]
    cells = []
    for pa in shares:
        out = EVL._subset(flex, 1 - pa)
        rest = [x for x in flex if x not in out]
        for av in avail:
            un = EVL._subset(rest, 1 - av)
            run = SV.compute(dict(opt_out=out, unavailable=un))
            row = dict(participation=pa, availability=av, run_id=run.run_id, moved_kwh=round(float(run.summary["delivered_kwh"]), 0))
            for sc in ("A", "B", "C"):
                r = evaluate(run, _with(d, scenario=sc))
                row[f"discom_{sc}_28d"] = account(r, "DISCOM")["net_28d"]
                row[f"consumers_{sc}_28d"] = account(r, "Consumers")["net_28d"]
            row["system_real_28d"] = r["system"]["real_net_28d"]
            row["system_npv"] = r["system"]["npv"]
            cells.append(row)
    res = dict(cells=cells, shares=list(shares), availability=list(avail),
               method="Participation: share of non-plant enrolled sites kept (the rest opt out: no subscription, no hardware). Availability: share of "
                      "participating sites whose equipment is available (the rest stay enrolled and pay, but deliver nothing). Deterministic subsets; the plant stays in. "
                      "Each cell is an engine run evaluated by the financial engine under scenarios A, B and C.")
    PR.VAR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(res), encoding="utf-8")
    return res


def compare(run, d: dict | None = None) -> dict:
    out = []
    for sc, lab, status in (("P", "Package method (before): ₹0.5/kWh incentive + SLDC illustration", "SUPERSEDED"),
                            ("A", "A · Existing ToD tariff, ₹0 incentive (default)", "CALCULATED"),
                            ("B", "B · Flat retail tariff, ₹0 incentive", "CONDITIONAL TARIFF SENSITIVITY"),
                            ("C", "C · Contracted flexibility service", "PROPOSED ARRANGEMENT"),
                            ("D", "D · Custom tariff (user input)", "USER INPUT")):
        r = evaluate(run, _with(d or {}, scenario=sc))
        row = dict(scenario=sc, label=lab, status=status, system_real_28d=r["system"]["real_net_28d"], system_npv=r["system"]["npv"])
        for x in r["accounts"]:
            row[x["party"]] = dict(net_28d=x["net_28d"], annual=x["annual_conditional"], npv=x["npv"], irr=x["irr"], payback=x["payback_years"])
        row["discom_items"] = [dict(key=i["key"], label=i["label"], value=i["value"], cls=i["cls"], kind=i["kind"]) for i in account(r, "DISCOM")["items"]]
        out.append(row)
    return dict(run_id=run.run_id, rows=out)


def registry() -> dict:
    return dict(assumptions=[dict(key=k, value=v[0], unit=v[1], label=v[2], source=v[3], cls=v[4], group=v[5]) for k, v in REG.items()],
                unsupported=[dict(item=k, value=0, reason=v) for k, v in UNSUPPORTED], contract=CONTRACT_KEYS, custom=CUSTOM_DEFAULT,
                classes={V: "supported by appropriate real-world evidence (none in this demonstration)", C: "correctly calculated from model inputs",
                         A: "entered as an illustrative assumption", N: "insufficient data; set to zero"})
