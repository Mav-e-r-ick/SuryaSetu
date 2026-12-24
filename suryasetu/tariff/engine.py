"""
The one bill engine. Optimiser, backtest, UI and the older product / platform bill helpers all price energy here.

    bill(intervals, tariff_version, contract_demand=..., history_billing_demand=..., options) -> Bill

Line items (each carries amount, quantity, rate, provenance and the order reference it was computed from):
    energy            billed units (kWh or kVAh) x base energy charge (or slab / customer ToD rates)
    tod               ToD rebate / surcharge: pct x base energy charge per window, or a flat Rs per unit (order ToD table)
    wheeling          billed units x wheeling charge
    demand            billing demand x demand (fixed) charge; billing demand = max(actual MD in the billing window,
                      contract floor, history floor); MD integrated over the order's period (TPC-D: 30 min)
    contract_excess   excess of recorded MD over contract demand x multiplier x demand charge
    power_factor      PF penalty / incentive, only where the order has one (none under kVAh billing)
    load_factor       load-factor rebate on energy charges, where the order has one and its conditions hold
    bulk_rebate       rebate on bulk monthly consumption (reverse telescopic tiers), where the order has one
    export_credit     export credit under the configured scheme
    fixed             monthly per-connection charge (+ an additional charge per block of sanctioned load, where given)
    variable_adj      FAC / ZPPCA per unit: published monthly by the licensee, supplied as an option (else 0, flagged)
    prompt_payment    discount on the bill excluding taxes and duties, only if the option says the bill is paid in time
    tax:<code>        electricity duty / tax on sale: NOT_IN_ORDER (levied by the State Government), amount 0, flagged

Shared primitives used by the legacy helpers: `settle_energy`, `slab_charge`, `max_demand`, `slot_prices`.
"""
from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from .model import TariffVersion


class BillError(ValueError):
    pass


@dataclass
class BillLine:
    code: str
    label: str
    amount_inr: float
    quantity: float | None = None
    unit: str = ""
    rate: float | None = None
    provenance: str = ""
    ref: str = ""
    note: str = ""


@dataclass
class Bill:
    tariff_id: str
    tariff_provenance: str
    period_start: str | None
    period_end: str | None
    days: float
    lines: list = field(default_factory=list)
    kwh: float = 0.0
    kvah: float = 0.0
    export_kwh: float = 0.0
    recorded_md: float = 0.0                 # highest MD in any hour (demand unit)
    window_md: float = 0.0                   # highest MD inside the billing window
    billing_demand: float = 0.0
    contract_demand: float | None = None
    demand_unit: str = ""
    load_factor_pct: float | None = None
    assumptions: tuple = ()
    notes: list = field(default_factory=list)
    consumption_provenance: str = ""

    @property
    def total_inr(self) -> float:
        return float(sum(l.amount_inr for l in self.lines))

    def amount(self, code: str) -> float:
        return float(sum(l.amount_inr for l in self.lines if l.code == code))

    def line(self, code: str) -> BillLine | None:
        return next((l for l in self.lines if l.code == code), None)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["total_inr"] = round(self.total_inr, 2)
        return d


# ---------------------------------------------------------------------------------------------- primitives
def slab_breakdown(units: float, slabs) -> tuple[float, list]:
    """Telescopic slab charge and the units billed in each slab: slabs ((upto, rate), ...), last upto None."""
    billed, lo, c, rows = float(units), 0.0, 0.0, []
    for upto, rate in slabs:
        top = billed if upto is None else min(billed, upto)
        q = max(top - lo, 0.0)
        if q > 0:
            c += q * rate
            rows.append(dict(kwh=q, rate=rate))
        if upto is None or billed <= upto:
            break
        lo = upto
    return c, rows


def slab_charge(units: float, slabs) -> float:
    return slab_breakdown(units, slabs)[0]


def settle_energy(imp, exp, price, scheme: str, export_rate: float, zones=None, load=None, pv=None, zone_order=None):
    """(energy charge, export credit) for per-interval import / export energy and per-interval import price.

    net_metering   import and export net within each zone (zone labels, taken in zone_order; default: one zone per
                   distinct price, in ascending price) at the zone's mean price; a zone surplus is credited at the
                   export rate
    net_billing    every imported unit at its price, every exported unit at the export rate
    gross          all consumption (load) bought at the price, all generation (pv) credited at the export rate
    none           imports only
    """
    imp, exp, price = np.asarray(imp, float), np.asarray(exp, float), np.asarray(price, float)
    if scheme == "gross":
        if load is None or pv is None:
            raise BillError("gross metering needs load and pv energy")
        return float((np.asarray(load, float) * price).sum()), float(np.asarray(pv, float).sum() * export_rate)
    if scheme == "net_metering":
        z = price if zones is None else np.asarray(zones)
        order = np.unique(price).tolist() if zones is None else (list(zone_order) if zone_order else _unique(z))
        energy = credit = 0.0
        for label in order:
            m = z == label
            if not m.any():
                continue
            rate = float(price[m].mean())
            q = float(imp[m].sum() - exp[m].sum())
            energy += max(q, 0.0) * rate
            credit += max(-q, 0.0) * export_rate
        return energy, credit
    energy = float((imp * price).sum())
    credit = float(exp.sum() * export_rate) if scheme == "net_billing" else 0.0
    return energy, credit


def _unique(z):
    seen, out = set(), []
    for v in z.tolist():
        if v not in seen:
            seen.add(v)
            out.append(v)
    return out


def _in_window(hours: np.ndarray, a: float, b: float) -> np.ndarray:
    a, b = a % 24, b % 24 if b != 24 else 24
    if a < b:
        return (hours >= a) & (hours < b)
    return (hours >= a) | (hours < b)


def max_demand(units, interval_min: float, integration_min: int, alignment: str, mask=None, start_minute: float = 0.0) -> float:
    """Highest demand (units per hour) over integration blocks. `units` is energy per interval (kVAh or kWh).
    clock: blocks of integration_min starting at clock boundaries (start_minute = minute of day of the first interval);
    sliding: every run of consecutive intervals. mask (per interval) limits which blocks count (block start)."""
    u = np.asarray(units, float)
    k = int(round(integration_min / interval_min))
    if k < 1 or abs(k * interval_min - integration_min) > 1e-9:
        raise BillError(f"interval of {interval_min} min does not divide the {integration_min}-min demand period")
    if len(u) < k:
        return 0.0
    if alignment == "sliding":
        s = np.convolve(u, np.ones(k), "valid")
        starts = np.arange(len(s))
    elif alignment == "clock":
        first = int(round(((-start_minute) % integration_min) / interval_min))
        n = (len(u) - first) // k
        s = u[first:first + n * k].reshape(n, k).sum(1)
        starts = first + np.arange(n) * k
    else:
        raise BillError("alignment must be clock or sliding")
    if mask is not None:
        m = np.asarray(mask, bool)[starts]
        s = s[m]
    return float(s.max() * 60.0 / integration_min) if len(s) else 0.0


# ---------------------------------------------------------------------------------------------- intervals
@dataclass
class _Iv:
    hours: np.ndarray            # interval start, local hours [0, 24)
    months: np.ndarray | None
    dates: np.ndarray | None
    interval_min: float
    days: float
    imp_kwh: np.ndarray
    imp_kvah: np.ndarray | None
    exp_kwh: np.ndarray
    load_kwh: np.ndarray | None
    pv_kwh: np.ndarray | None
    start: str | None
    end: str | None
    start_minute: float


def contract_in_unit(tv: TariffVersion, contract_demand, contract_unit=None):
    """Contract demand in the tariff's demand unit (kW <-> kVA at the order's conversion power factor)."""
    D, cd = tv.demand, contract_demand
    if cd is not None and D is not None and contract_unit and contract_unit != D.unit:
        pfc = tv.contract.kw_to_kva_pf if tv.contract else 0.8
        cd = cd / pfc if (contract_unit == "kW" and D.unit == "kVA") else cd * pfc
    return cd


def demand_floor(tv: TariffVersion, contract_demand=None, history_billing_demand=()) -> float:
    """The billing demand the month already owes whatever the recorded demand: max(contract floor, history floor)."""
    D, cd = tv.demand, contract_demand
    if D is None:
        return 0.0
    cands = [0.0]
    if cd and D.contract_floor_pct:
        cands.append(D.contract_floor_pct / 100.0 * cd)
    hist = [h for h in list(history_billing_demand)[-D.history_months:] if h is not None]
    if D.history_floor_pct and hist:
        h = max(hist)
        if D.history_cap_contract and cd:
            h = min(h, cd)
        cands.append(D.history_floor_pct / 100.0 * h)
    return float(max(cands))


def billing_demand(tv: TariffVersion, window_md: float, contract_demand=None, history_billing_demand=()) -> float:
    """Billing demand under the order's rule: max(actual % x MD in the billing window, contract floor, history floor).
    The optimiser uses the same function (suryasetu/product/planner.py), so plan and bill cannot disagree."""
    D = tv.demand
    if D is None:
        return 0.0
    return float(max(D.actual_md_pct / 100.0 * window_md, demand_floor(tv, contract_demand, history_billing_demand)))


def in_window(hours, a, b):
    """Public form of the window test used for ToD and the demand window (hours in [a, b), wrapping midnight)."""
    return _in_window(np.asarray(hours, float), a, b)


def _intervals(iv, interval_min=None, days=None) -> _Iv:
    if isinstance(iv, pd.DataFrame):
        cols = {c: iv[c].to_numpy() for c in iv.columns}
    else:
        cols = {k: np.asarray(v) for k, v in dict(iv).items()}
    if "import_kwh" not in cols:
        raise BillError("intervals need import_kwh")
    imp = np.asarray(cols["import_kwh"], float)
    n = len(imp)
    if (imp < -1e-9).any():
        raise BillError("import_kwh must be >= 0")
    get = lambda k: None if k not in cols else np.asarray(cols[k], float)
    ts = cols.get("ts")
    if ts is not None:
        t = pd.to_datetime(pd.Series(ts))
        if t.dt.tz is not None:
            t = t.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
        if interval_min is None:
            d = t.diff().dropna().dt.total_seconds().unique() / 60
            if len(d) != 1:
                raise BillError("intervals must be evenly spaced and gap-free (missing intervals are never filled)")
            interval_min = float(d[0])
        hours = (t.dt.hour + t.dt.minute / 60).to_numpy(float)
        months = t.dt.month.to_numpy()
        dates = t.dt.date.to_numpy()
        start, end = str(t.iloc[0].date()), str(t.iloc[-1].date())
    else:
        interval_min = float(interval_min or 15)
        hours = (np.arange(n) * interval_min / 60.0) % 24
        months = dates = None
        start = end = None
    return _Iv(hours=hours, months=months, dates=dates, interval_min=interval_min, days=days or n * interval_min / 1440.0,
               imp_kwh=imp, imp_kvah=get("import_kvah"), exp_kwh=np.zeros(n) if get("export_kwh") is None else get("export_kwh"),
               load_kwh=get("load_kwh"), pv_kwh=get("pv_kwh"), start=start, end=end,
               start_minute=float(hours[0] * 60) if n else 0.0)


def _prices(tv: TariffVersion, x: _Iv):
    """(base energy price per billed unit, ToD adjustment per unit, labels of the ToD zone) per interval."""
    n = len(x.hours)
    base = np.full(n, float(tv.energy.rate_inr))
    adj = np.zeros(n)
    zone = np.full(n, -1)
    for i, w in enumerate(tv.tod):
        m = _in_window(x.hours, w.start_h, w.end_h)
        if w.months:
            if x.months is None:
                raise BillError(f"tariff {tv.id} has month-dependent ToD windows: intervals need timestamps")
            m &= np.isin(x.months, w.months)
        if w.rate_inr is not None:
            base[m] = w.rate_inr
        elif w.inr_per_unit is not None:
            adj[m] = w.inr_per_unit
        else:
            adj[m] = base[m] * w.pct / 100.0
        zone[m] = i
    return base, adj, zone


# ---------------------------------------------------------------------------------------------- the bill
DEFAULT_OPTIONS = dict(
    pf=None,                         # average PF used to derive kVAh from kWh when kVAh is not metered (ASSUMED input)
    pf_known=None,                   # PF for the PF rule (None = unknown: rule not applied)
    pays_within_7_days=False,        # prompt-payment discount and load-factor incentive conditions (ASSUMED: not claimed)
    variable_adjustment_inr=None,    # FAC / ZPPCA per billed unit for the month (licensee publication), else not included
    consumption_provenance="",       # label of the consumption data (REAL_PUBLIC / SYNTHETIC / SIMULATED_EXECUTION ...)
    interval_min=None,
    days=None,                       # period length override (customer tariffs: days the bill covers)
    zones="price",                   # net-metering zones: price (one per distinct price) or tod (one per ToD window)
    demand_from="import",            # import (default) or billed (gross metering: consumption) energy for MD
    sanctioned_kw=None,              # sanctioned (connected) load, for a fixed charge that grows with load (LT I note a)
)


def bill(intervals, tv: TariffVersion, contract_demand: float | None = None, contract_unit: str | None = None,
         history_billing_demand=(), options: dict | None = None) -> Bill:
    """Bill for one billing period (one calendar month, or part of one for planning: charges pro-rated)."""
    o = dict(DEFAULT_OPTIONS, **(options or {}))
    x = _intervals(intervals, o["interval_min"], o["days"])
    n = len(x.hours)
    if x.dates is not None:
        if any(not tv.valid_on(d) for d in (x.dates[0], x.dates[-1])):
            raise BillError(f"tariff {tv.id} is valid {tv.valid_from}..{tv.valid_to}; intervals run {x.start}..{x.end}")
        if tv.demand is not None and tv.demand.proration == "calendar_month" and \
                (x.dates[0].year, x.dates[0].month) != (x.dates[-1].year, x.dates[-1].month):
            raise BillError("one bill covers one calendar month; use bill_months for longer periods")
    ref = (tv.source.document + " " if tv.source else "")
    prov = tv.provenance
    out = Bill(tariff_id=tv.id, tariff_provenance=prov, period_start=x.start, period_end=x.end, days=x.days,
               assumptions=tuple(tv.assumptions), consumption_provenance=o["consumption_provenance"])
    # ---- billed units
    unit = tv.energy.unit
    if unit == "kVAh":
        if x.imp_kvah is not None:
            units = x.imp_kvah
        elif o["pf"]:
            units = x.imp_kwh / float(o["pf"])
            out.notes.append(f"kVAh derived from kWh at an ASSUMED average power factor of {o['pf']}")
        else:
            raise BillError(f"tariff {tv.id} bills kVAh: supply import_kvah or options.pf")
    else:
        units = x.imp_kwh
    out.kwh, out.export_kwh = float(x.imp_kwh.sum()), float(x.exp_kwh.sum())
    out.kvah = float(units.sum()) if unit == "kVAh" else (float(x.imp_kvah.sum()) if x.imp_kvah is not None else 0.0)
    base, adj, zone = _prices(tv, x)
    scheme, xr = tv.export.scheme, float(tv.export.rate_inr)
    load, pv = x.load_kwh, x.pv_kwh
    # ---- energy, ToD, export
    if tv.energy.slabs:
        if scheme == "gross":
            billed, exp_c = load.sum(), pv.sum()
        else:
            billed, exp_c = units.sum(), x.exp_kwh.sum()
        q = billed - (exp_c if scheme == "net_metering" else 0.0)
        if tv.energy.slab_basis == "monthly_equivalent":
            energy = slab_charge(max(q, 0.0) * 30 / x.days, tv.energy.slabs) * x.days / 30
        elif tv.energy.slab_basis == "calendar_month":       # the month's units; a part month pro-rates the slab bounds
            sf = _month_factor(x)
            energy = slab_charge(max(q, 0.0) / sf, tv.energy.slabs) * sf
        else:
            energy = slab_charge(max(q, 0.0), tv.energy.slabs)
        if scheme == "net_metering":
            credit = -q * xr if q < 0 else 0.0
        else:
            credit = exp_c * xr if scheme != "none" else 0.0
        if scheme == "net_metering" and adj.any():
            raise BillError("ToD with net metering is not modelled")
        tod_amt = float(((load if scheme == "gross" else units) * adj).sum())
        energy_rate = None
    else:
        zones = zone if o["zones"] == "tod" else None
        energy, credit = settle_energy(units, x.exp_kwh, base, scheme, xr, zones=zones, load=load, pv=pv)
        if scheme == "net_metering" and adj.any():
            raise BillError("percentage ToD with net metering is not modelled")
        bu = load if scheme == "gross" else units
        tod_amt = float((bu * adj).sum())
        energy_rate = float(base[0]) if np.allclose(base, base[0]) else None
    out.lines.append(BillLine("energy", f"Energy charge ({unit})", energy, float(units.sum()), unit, energy_rate, prov, ref + tv.energy.ref))
    if tv.tod:
        out.lines.append(BillLine("tod", "ToD rebate / surcharge", tod_amt, None, unit, None, prov,
                                  ref + "; ".join(sorted({w.ref for w in tv.tod if w.ref})),
                                  note="applied to the base energy charge" if any(w.rate_inr is None for w in tv.tod) else ""))
    if tv.energy.wheeling_inr:
        out.lines.append(BillLine("wheeling", f"Wheeling charge ({unit})", float(units.sum() * tv.energy.wheeling_inr),
                                  float(units.sum()), unit, tv.energy.wheeling_inr, prov, ref + tv.energy.ref))
    # ---- demand
    D = tv.demand
    cd = contract_in_unit(tv, contract_demand, contract_unit)
    out.contract_demand = cd
    factor = 1.0
    if D is not None:
        out.demand_unit = D.unit
        if D.unit == "kVA":
            dunits = x.imp_kvah if x.imp_kvah is not None else (units if unit == "kVAh" else x.imp_kwh)
        else:
            dunits = x.imp_kwh
        if o["demand_from"] == "billed" and scheme == "gross":
            dunits = load
        win = None if D.window is None else _in_window(x.hours, *D.window)
        out.recorded_md = max_demand(dunits, x.interval_min, D.integration_min, D.alignment, None, x.start_minute)
        out.window_md = out.recorded_md if win is None else max_demand(dunits, x.interval_min, D.integration_min, D.alignment, win, x.start_minute)
        out.billing_demand = billing_demand(tv, out.window_md, cd, history_billing_demand)
        if D.proration == "days_over_30":
            factor = x.days / 30.0
        else:
            dim = calendar.monthrange(x.dates[0].year, x.dates[0].month)[1] if x.dates is not None else 30
            factor = min(x.days / dim, 1.0)
            if factor < 1 - 1e-9:
                out.notes.append(f"part month: monthly charges pro-rated {x.days:g}/{dim} days (planning view, not a bill)")
        amt = (out.billing_demand * D.rate_inr_month * x.days / 30 if D.proration == "days_over_30"
               else out.billing_demand * D.rate_inr_month * factor) if D.rate_inr_month else 0.0
        out.lines.append(BillLine("demand", f"Demand (fixed) charge on billing demand ({D.unit})",
                                  amt, out.billing_demand, D.unit, D.rate_inr_month, prov, ref + D.ref))
        C = tv.contract
        if C is not None and cd:
            md_cmp = out.recorded_md if C.excess_window == "all" else out.window_md
            excess = max(md_cmp - cd, 0.0)
            out.lines.append(BillLine("contract_excess", "Penalty for exceeding contract demand",
                                      excess * D.rate_inr_month * C.excess_multiplier * factor, excess, D.unit,
                                      D.rate_inr_month * C.excess_multiplier, prov, ref + C.ref))
    # ---- power factor
    P = tv.power_factor
    pf_adj = 0.0
    if P.applicable and o["pf_known"] is not None:
        if o["pf_known"] < P.threshold:
            pf_adj = energy * P.penalty_pct / 100.0
        elif o["pf_known"] >= P.incentive_threshold:
            pf_adj = -energy * P.incentive_pct / 100.0
    if P.applicable or P.note:
        out.lines.append(BillLine("power_factor", "Power factor penalty / incentive", pf_adj, o["pf_known"], "pf", None,
                                  prov, ref + P.ref, note=P.note if not P.applicable else ("PF unknown: not applied" if o["pf_known"] is None else "")))
    # ---- load factor incentive
    L = tv.load_factor
    if L is not None:
        lf = None
        rebate = 0.0
        why = ""
        if cd:
            lf = float(units.sum() / (cd * 1.0 * x.days * 24.0) * 100.0)
            out.load_factor_pct = lf
            pts = max(min(lf, L.upper_pct) - L.lower_pct, 0.0) * L.rate_lower + max(lf - L.upper_pct, 0.0) * L.rate_upper
            pct = min(pts, L.cap_pct)
            if L.void_if_contract_exceeded and out.recorded_md > cd + 1e-9:
                why = "contract demand exceeded this month: incentive not payable"
            elif L.requires_prompt_payment and not o["pays_within_7_days"]:
                why = f"LF {lf:.1f} %: incentive needs payment within 7 days (not assumed)" if pct > 0 else f"LF {lf:.1f} % below {L.lower_pct:g} %"
            else:
                rebate = -(energy + tod_amt) * pct / 100.0
                why = f"LF {lf:.1f} %: rebate {pct:.2f} % of energy charges"
        else:
            why = "no contract demand: load factor not computed"
        out.lines.append(BillLine("load_factor", "Load factor incentive", rebate, lf, "%", None, prov, ref + L.ref, note=why))
    # ---- bulk consumption rebate (month-level, reverse telescopic; a part month pro-rates the tier bounds)
    R = tv.bulk_rebate
    if R is not None:
        sf = _month_factor(x)
        tot = float(units.sum())
        pct_units = slab_charge(tot / sf, R.tiers) * sf            # sum over tiers of units x pct
        charge = energy + (tod_amt if R.basis == "energy_and_tod" else 0.0)
        va = o["variable_adjustment_inr"]
        charge += 0.0 if va is None else tot * float(va)
        avg_pct = pct_units / tot if tot > 0 else 0.0
        out.lines.append(BillLine("bulk_rebate", "Rebate on bulk consumption", -charge * avg_pct / 100.0, tot, unit, avg_pct, prov,
                                  ref + R.ref, note=R.note or f"{avg_pct:.3f} % of the energy charge ({'energy + ToD' if R.basis == 'energy_and_tod' else 'energy'}{' + FAC' if va is not None else ''})"))
    # ---- export, fixed, variable adjustment
    if scheme != "none":
        out.lines.append(BillLine("export_credit", f"Export credit ({scheme})", -credit, out.export_kwh, "kWh", xr, prov, ref + tv.export.ref,
                                  note=tv.export.note))
    if tv.fixed.inr_month:
        F = tv.fixed
        month = F.inr_month
        fnote = ""
        if F.extra_inr_per_block:
            sk = o["sanctioned_kw"]
            if sk is None:
                fnote = f"additional Rs {F.extra_inr_per_block:g} per {F.extra_block_kw:g} kW above {F.extra_above_kw:g} kW not applied: sanctioned load not supplied"
            else:
                blocks = int(np.ceil(max(float(sk) - F.extra_above_kw, 0.0) / F.extra_block_kw - 1e-9))
                month += blocks * F.extra_inr_per_block
                fnote = f"sanctioned load {float(sk):g} kW: {blocks} x Rs {F.extra_inr_per_block:g} additional"
        if D is None and tv.energy.slab_basis == "calendar_month" and tv.energy.slabs:   # a monthly bill, not days / 30
            famt = month * _month_factor(x)
        else:
            famt = month * x.days / 30 if (D is None or D.proration == "days_over_30") else month * factor
        out.lines.append(BillLine("fixed", "Fixed charge", famt, None, "month", month, prov, ref + F.ref, note=fnote))
    if tv.variable_adjustments:
        va = o["variable_adjustment_inr"]
        out.lines.append(BillLine("variable_adj", "FAC / ZPPCA (variable adjustment)", 0.0 if va is None else float(units.sum() * va),
                                  float(units.sum()), unit, va, "REAL_PUBLIC" if va is not None else "ASSUMED", "; ".join(tv.variable_adjustments),
                                  note="not included: monthly rate not supplied" if va is None else "monthly rate supplied by caller"))
    # ---- prompt payment, taxes
    if tv.prompt_payment_pct:
        pre = sum(l.amount_inr for l in out.lines)
        disc = -pre * tv.prompt_payment_pct / 100.0 if o["pays_within_7_days"] else 0.0
        out.lines.append(BillLine("prompt_payment", "Prompt payment discount", disc, None, "", tv.prompt_payment_pct, prov, ref,
                                  note="" if o["pays_within_7_days"] else "not claimed (payment timing not assumed)"))
    for t in tv.taxes:
        amt = 0.0 if t.status == "NOT_IN_ORDER" or t.pct_of_energy is None else energy * t.pct_of_energy / 100.0
        out.lines.append(BillLine("tax:" + t.code, t.label, amt, None, "", t.pct_of_energy, "NOT_IN_ORDER" if t.status == "NOT_IN_ORDER" else prov,
                                  "", note=t.note))
    return out


def bill_months(intervals: pd.DataFrame, versions, contract_demand=None, contract_unit=None, history_billing_demand=(),
                options: dict | None = None) -> list[Bill]:
    """Consecutive monthly bills; each month uses the version valid on its first day and the running billing-demand
    history (preceding months, as the order's history floor needs)."""
    vs = [versions] if isinstance(versions, TariffVersion) else list(versions)
    df = intervals.copy()
    t = pd.to_datetime(df["ts"])
    hist = list(history_billing_demand)
    bills = []
    for (y, m), part in df.groupby([t.dt.year, t.dt.month], sort=True):
        day = dt.date(int(y), int(m), 1)
        first = pd.to_datetime(part["ts"].iloc[0]).date()
        tv = next((v for v in vs if v.valid_on(first)), None)
        if tv is None:
            raise BillError(f"no tariff version valid on {first}")
        b = bill(part.reset_index(drop=True), tv, contract_demand, contract_unit, hist, options)
        bills.append(b)
        hist.append(b.billing_demand)
    return bills


# ---------------------------------------------------------------------------------------------- month state, day cost
@dataclass
class MonthState:
    """What the month has already recorded before the day being planned (tariff demand unit, e.g. kVA)."""
    md_window: float = 0.0                 # highest demand so far inside the billing-demand window
    md_recorded: float = 0.0               # highest demand so far at any hour (compared with contract demand)
    history_billing_demand: tuple = ()     # billing demand of the preceding months, oldest first
    days: int = 0                          # days of the month already recorded
    provenance: str = "SYNTHETIC"
    note: str = ""

    def after(self, b: "Bill") -> "MonthState":
        return MonthState(max(self.md_window, b.window_md or 0.0), max(self.md_recorded, b.recorded_md or 0.0),
                          tuple(self.history_billing_demand), self.days + int(round(b.days)), self.provenance, self.note)


def day_cost(intervals, tv: TariffVersion, contract_demand=None, contract_unit=None, state: MonthState | None = None,
             options: dict | None = None) -> dict:
    """What one day adds to the month's bill: its energy-type charges (energy, ToD, wheeling, export credit, FAC if
    supplied, PF adjustment) plus the increase in the month's demand charge and contract-excess penalty over the
    month-to-date state. Demand amounts are whole-month amounts (not pro-rated): a new peak costs its full increase.
    Fixed charges and the load-factor incentive are month-level and not part of a day's decision cost."""
    st = state or MonthState()
    b = bill(intervals, tv, contract_demand, contract_unit, st.history_billing_demand, options)
    energy = float(sum(b.amount(c) for c in ("energy", "tod", "wheeling", "export_credit", "variable_adj", "power_factor")))
    D, C, cd = tv.demand, tv.contract, b.contract_demand
    hist = st.history_billing_demand
    rate = D.rate_inr_month if D is not None else 0.0
    bd0 = billing_demand(tv, st.md_window, cd, hist) if D is not None else 0.0
    bd1 = billing_demand(tv, max(st.md_window, b.window_md or 0.0), cd, hist) if D is not None else 0.0
    ex0 = ex1 = 0.0
    mult = C.excess_multiplier if (C is not None and cd) else 0.0
    if mult:
        allh = C.excess_window == "all"
        m0 = st.md_recorded if allh else st.md_window
        m1 = max(m0, (b.recorded_md if allh else b.window_md) or 0.0)
        ex0, ex1 = max(m0 - cd, 0.0), max(m1 - cd, 0.0)
    dem, exc = rate * (bd1 - bd0), rate * mult * (ex1 - ex0)
    return dict(tariff_id=tv.id, energy_inr=energy, demand_increase_inr=dem, excess_increase_inr=exc,
                total_inr=energy + dem + exc, window_md=b.window_md, recorded_md=b.recorded_md,
                billing_demand_before=bd0, billing_demand_after=bd1, excess_before=ex0, excess_after=ex1,
                kwh=b.kwh, kvah=b.kvah, demand_unit=b.demand_unit, contract_demand=cd, bill=b)


# ---------------------------------------------------------------------------------------------- optimiser view
def _month_factor(x) -> float:
    """Share of a calendar month the intervals cover (1 for a whole month; days / 30 without timestamps)."""
    if x.dates is None:
        return x.days / 30.0
    dim = calendar.monthrange(x.dates[0].year, x.dates[0].month)[1]
    return min(x.days / dim, 1.0)


def energy_price(tv: TariffVersion, n: int = 96, months=None) -> np.ndarray:
    """Energy charge per billed unit for each of n equal slots of a day (base + ToD; slab tariffs: the first slab's
    rate, i.e. the marginal rate at zero consumption). Month-dependent windows need `months` (one value or per slot)."""
    hours = np.arange(n) * 24.0 / n
    mo = None if months is None else np.broadcast_to(np.asarray(months), (n,))
    x = _Iv(hours=hours, months=mo, dates=None, interval_min=1440.0 / n, days=1.0, imp_kwh=np.zeros(n), imp_kvah=None,
            exp_kwh=np.zeros(n), load_kwh=None, pv_kwh=None, start=None, end=None, start_minute=0.0)
    base, adj, _ = _prices(tv, x)
    if tv.energy.slabs:
        return np.full(n, float(tv.energy.slabs[0][1])) + adj
    return base + adj


def slot_prices(tv: TariffVersion, day: dt.date, interval_min: float = 15, pf: float | None = None) -> dict:
    """Marginal energy price per interval of a day (base + ToD + wheeling, per billed unit; also per kWh at pf)
    and the demand-charge terms the optimiser needs."""
    n = int(round(1440 / interval_min))
    ts = pd.date_range(pd.Timestamp(day), periods=n, freq=f"{int(interval_min)}min")
    x = _intervals(dict(ts=ts, import_kwh=np.zeros(n)), interval_min)
    base, adj, _ = _prices(tv, x)
    if tv.energy.slabs:                  # slab tariffs: the first slab's rate (the bill engine prices the month's slabs)
        base = np.full(n, float(tv.energy.slabs[0][1]))
    unit_price = base + adj * (1.0) + tv.energy.wheeling_inr
    if tv.tod_applies_to == "energy_and_wheeling" and tv.energy.wheeling_inr:
        unit_price = unit_price + adj / np.where(base > 0, base, 1) * tv.energy.wheeling_inr
    per_kwh = unit_price / pf if (tv.energy.unit == "kVAh" and pf) else (unit_price if tv.energy.unit == "kWh" else None)
    D = tv.demand
    return dict(tariff_id=tv.id, unit=tv.energy.unit, price_per_unit=unit_price, price_per_kwh=per_kwh,
                demand=None if D is None else dict(unit=D.unit, rate_inr_month=D.rate_inr_month, integration_min=D.integration_min,
                                                    window=D.window, contract_floor_pct=D.contract_floor_pct,
                                                    excess_multiplier=tv.contract.excess_multiplier if tv.contract else 0.0),
                provenance=tv.provenance)
