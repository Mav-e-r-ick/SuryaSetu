"""
Customer tariff engine. A tariff is configured per site; nothing assumes one tariff for all Indian consumers.

Schema (all money in INR, energy kWh, power kW / kVA, 15-minute intervals, IST):
    kind            flat | tod | slab | custom          (custom = ToD blocks entered by the customer)
    flat_rate       ₹/kWh                               (flat)
    blocks          [{start, end, rate}] covering 0–24  (tod / custom)
    slabs           [{upto_kwh, rate}] monthly slabs, last upto_kwh = null (slab)
    fixed_inr_month ₹/month
    demand          {basis: kW|kVA, rate_inr_month, contract_kw, floor_pct}  (floor_pct = billing-demand floor, if the tariff has one)
    power_factor    {pf, threshold, penalty_pct, incentive_threshold, incentive_pct}  (applied only if pf is known)
    export          {scheme: none|net_metering|net_billing|gross, rate}
"""
from __future__ import annotations

import numpy as np

KINDS = ("flat", "tod", "slab", "custom")
SCHEMES = ("none", "net_metering", "net_billing", "gross")


class TariffError(ValueError):
    pass


def validate(t: dict) -> dict:
    t = dict(t or {})
    kind = t.get("kind")
    if kind not in KINDS:
        raise TariffError("tariff kind must be flat, tod, slab or custom")
    out = dict(kind=kind, name=str(t.get("name", "Customer tariff")), source=str(t.get("source", "customer entered")))
    if kind == "flat":
        out["flat_rate"] = _pos(t.get("flat_rate"), "flat rate")
    elif kind in ("tod", "custom"):
        bl = t.get("blocks") or []
        hrs = np.full(24, np.nan)
        for b in bl:
            s, e, r = int(b["start"]), int(b["end"]), _pos(b["rate"], "block rate")
            if not 0 <= s < e <= 24:
                raise TariffError(f"invalid block {s}–{e}")
            if not np.isnan(hrs[s:e]).all():
                raise TariffError("tariff blocks overlap")
            hrs[s:e] = r
        if np.isnan(hrs).any():
            raise TariffError("tariff blocks must cover 00:00–24:00")
        out["blocks"] = [dict(start=int(b["start"]), end=int(b["end"]), rate=float(b["rate"])) for b in sorted(bl, key=lambda x: int(x["start"]))]
    else:
        sl = t.get("slabs") or []
        if not sl:
            raise TariffError("slab tariff needs at least one slab")
        last = 0
        for i, s in enumerate(sl):
            u = s.get("upto_kwh")
            if u is None and i != len(sl) - 1:
                raise TariffError("only the last slab may be open-ended")
            if u is not None and float(u) <= last:
                raise TariffError("slab limits must increase")
            last = float(u) if u is not None else last
            _pos(s["rate"], "slab rate")
        if sl[-1].get("upto_kwh") is not None:
            raise TariffError("the last slab must be open-ended")
        out["slabs"] = [dict(upto_kwh=None if s.get("upto_kwh") is None else float(s["upto_kwh"]), rate=float(s["rate"])) for s in sl]
    out["fixed_inr_month"] = _pos(t.get("fixed_inr_month", 0), "fixed charge")
    d = t.get("demand") or {}
    out["demand"] = dict(basis=d.get("basis", "kW"), rate_inr_month=_pos(d.get("rate_inr_month", 0), "demand rate"),
                         contract_kw=None if d.get("contract_kw") in (None, "") else _pos(d["contract_kw"], "contract demand"),
                         floor_pct=_rng(d.get("floor_pct", 0), "billing-demand floor", 0, 100))
    if out["demand"]["basis"] not in ("kW", "kVA"):
        raise TariffError("demand basis must be kW or kVA")
    p = t.get("power_factor") or {}
    out["power_factor"] = dict(pf=None if p.get("pf") in (None, "") else _rng(p["pf"], "power factor", 0.3, 1.0), threshold=_rng(p.get("threshold", 0.9), "PF threshold", 0.5, 1.0),
                               penalty_pct=_pos(p.get("penalty_pct", 0), "PF penalty"), incentive_threshold=_rng(p.get("incentive_threshold", 0.95), "PF incentive threshold", 0.5, 1.0),
                               incentive_pct=_pos(p.get("incentive_pct", 0), "PF incentive"))
    e = t.get("export") or {}
    if e.get("scheme", "none") not in SCHEMES:
        raise TariffError("export scheme must be none, net_metering, net_billing or gross")
    out["export"] = dict(scheme=e.get("scheme", "none"), rate=_pos(e.get("rate", 0), "export rate"))
    return out


def _pos(v, n):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise TariffError(f"{n} must be a number")
    if not x >= 0 or x > 1e6:
        raise TariffError(f"{n} must be ≥ 0")
    return x


def _rng(v, n, lo, hi):
    x = _pos(v, n)
    if not lo <= x <= hi:
        raise TariffError(f"{n} must be between {lo} and {hi}")
    return x


def price_vector(t: dict, n: int = 96) -> np.ndarray:
    """₹/kWh for each 15-minute slot of a day (energy component; slab tariffs return the marginal rate at 0 kWh)."""
    h = (np.arange(n) * 24 // n)
    if t["kind"] == "flat":
        return np.full(n, t["flat_rate"])
    if t["kind"] in ("tod", "custom"):
        hr = np.zeros(24)
        for b in t["blocks"]:
            hr[b["start"]:b["end"]] = b["rate"]
        return hr[h]
    return np.full(n, t["slabs"][0]["rate"])


def _slab_charge(kwh_month: float, slabs) -> float:
    rest, last, c = kwh_month, 0.0, 0.0
    for s in slabs:
        cap = (s["upto_kwh"] - last) if s["upto_kwh"] is not None else rest
        q = max(0.0, min(rest, cap))
        c += q * s["rate"]
        rest -= q
        last = s["upto_kwh"] or last
        if rest <= 0:
            break
    return c


def bill(t: dict, load_kw: np.ndarray, pv_kw: np.ndarray | None = None, net_kw: np.ndarray | None = None, days: float | None = None) -> dict:
    """Bill for a period of 15-minute intervals. load and pv in kW. net = load − pv − battery/other if given."""
    load = np.asarray(load_kw, float)
    pv = np.zeros_like(load) if pv_kw is None else np.asarray(pv_kw, float)
    net = load - pv if net_kw is None else np.asarray(net_kw, float)
    n = len(net)
    days = days or n / 96
    imp, exp = np.maximum(net, 0), np.maximum(-net, 0)
    sch = t["export"]["scheme"]
    pr = np.tile(price_vector(t), int(np.ceil(n / 96)))[:n]
    note = ""
    if sch == "gross":                       # all consumption bought, all PV sold
        imp_b, exp_c = load.clip(0), pv.clip(0)
        note = "gross metering: all consumption billed, all solar credited"
    elif sch == "net_metering":
        imp_b, exp_c = imp, exp
        note = "net metering: export offsets import in the same billing period" + (" (per ToD block)" if t["kind"] in ("tod", "custom") else "")
    else:
        imp_b, exp_c = imp, exp
    if t["kind"] == "slab":
        q_imp = imp_b.sum() / 4
        q = q_imp - (exp_c.sum() / 4 if sch == "net_metering" else 0)
        energy = _slab_charge(max(q, 0) * 30 / days, t["slabs"]) * days / 30
        credit = 0.0 if sch == "net_metering" else exp_c.sum() / 4 * t["export"]["rate"] * (sch != "none")
        if sch == "net_metering" and q < 0:
            credit = -q * t["export"]["rate"]
        note = (note + "; " if note else "") + "slab charge on the monthly-equivalent consumption"
    elif sch == "net_metering":
        if t["kind"] in ("tod", "custom"):
            energy, credit = 0.0, 0.0
            for rate in np.unique(pr):
                m = pr == rate
                q = (imp_b[m].sum() - exp_c[m].sum()) / 4
                energy += max(q, 0) * rate
                credit += max(-q, 0) * t["export"]["rate"]
        else:
            q = (imp_b.sum() - exp_c.sum()) / 4
            energy, credit = max(q, 0) * pr[0], max(-q, 0) * t["export"]["rate"]
    else:
        energy = float((imp_b * pr).sum() / 4)
        credit = float(exp_c.sum() / 4 * t["export"]["rate"]) if sch != "none" else 0.0
    d = t["demand"]
    pf = t["power_factor"]["pf"]
    peak_kw = float(imp.max()) if n else 0.0
    peak = peak_kw / pf if (d["basis"] == "kVA" and pf) else peak_kw
    billed_peak = max(peak, d["floor_pct"] / 100 * d["contract_kw"]) if (d["contract_kw"] and d.get("floor_pct")) else peak   # floor only if the tariff order has one
    demand = billed_peak * d["rate_inr_month"] * days / 30 if d["rate_inr_month"] else 0.0
    fixed = t["fixed_inr_month"] * days / 30
    pfp = t["power_factor"]
    pf_adj = 0.0
    if pf is not None:
        if pf < pfp["threshold"]:
            pf_adj = energy * pfp["penalty_pct"] / 100
        elif pf >= pfp["incentive_threshold"]:
            pf_adj = -energy * pfp["incentive_pct"] / 100
    total = energy - credit + demand + fixed + pf_adj
    return dict(total=round(float(total), 2), energy=round(float(energy), 2), export_credit=round(float(credit), 2), demand=round(float(demand), 2),
                fixed=round(float(fixed), 2), power_factor=round(float(pf_adj), 2), import_kwh=round(float(imp.sum() / 4), 3), export_kwh=round(float(exp.sum() / 4), 3),
                peak_kw=round(peak_kw, 3), days=round(float(days), 3), note=note, pf_known=pf is not None)
