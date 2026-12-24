"""
Tariff data model: one `TariffVersion` per tariff category and validity period.

A version is either
  REAL_PUBLIC        transcribed from an official tariff order (source_url, order_no, page_ref and the PDF's sha256 are
                     stored; every value carries the page/table it came from), or
  CUSTOMER_ENTERED   a tariff a customer typed into onboarding (suryasetu/product/tariff.py schema), or
  ASSUMED            a modelling placeholder (the platform demonstration tariffs).

Interpretations of an order that the order itself does not state are never silent: they are listed in
`TariffVersion.assumptions` (ids in data/catalogue/ASSUMPTIONS_REGISTER.csv) and can be switched in the engine options.

Units: energy kWh or kVAh, demand kW or kVA, money INR, time IST, intervals of 15 minutes (any length that divides the
demand integration period works).
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

PROVENANCE = ("REAL_PUBLIC", "CUSTOMER_ENTERED", "ASSUMED")
SCHEMES = ("none", "net_metering", "net_billing", "gross")


class TariffModelError(ValueError):
    pass


@dataclass(frozen=True)
class SourceRef:
    commission: str
    order_no: str
    order_date: str
    document: str
    url: str
    sha256: str
    retrieved: str
    page_ref: str = ""


@dataclass(frozen=True)
class EnergyRate:
    unit: str = "kWh"                          # kWh | kVAh: the unit energy and wheeling are billed in
    rate_inr: float = 0.0                      # base energy charge per unit (ignored when slabs are given)
    wheeling_inr: float = 0.0                  # wheeling charge per unit (no ToD adjustment)
    slabs: tuple = ()                          # ((upto_units | None, rate), ...) telescopic monthly slabs
    slab_basis: str = "monthly_equivalent"     # monthly_equivalent: units scaled to 30 days, then scaled back;
                                               # calendar_month: the month's own units (a part month pro-rates the bounds)
    ref: str = ""


@dataclass(frozen=True)
class TodWindow:
    start_h: float                             # [start_h, end_h) local time; end <= start wraps past midnight
    end_h: float
    pct: float = 0.0                           # % of the base energy charge (rebate negative, surcharge positive)
    rate_inr: float | None = None              # absolute energy rate in this window (customer ToD blocks)
    inr_per_unit: float | None = None          # flat adjustment per billed unit (rebate negative), e.g. TPC-D LT I solar hours
    months: tuple = ()                         # calendar months it applies in; empty = every month
    label: str = ""
    ref: str = ""


@dataclass(frozen=True)
class DemandCharge:
    unit: str = "kVA"                          # kVA | kW
    rate_inr_month: float = 0.0
    integration_min: int = 30                  # maximum demand = energy in the block x 60 / integration_min
    alignment: str = "clock"                   # clock (blocks start on the hour) | sliding
    window: tuple | None = (6.0, 22.0)         # hours whose demand counts for billing demand; None = all day
    actual_md_pct: float = 100.0               # share of the recorded MD that enters billing demand (LT: 65 %)
    contract_floor_pct: float = 0.0            # billing demand >= pct x contract demand
    history_floor_pct: float = 0.0             # billing demand >= pct x highest billing demand of the preceding months
    history_months: int = 11
    history_cap_contract: bool = True          # the history floor is limited to the contract demand
    proration: str = "calendar_month"          # calendar_month | days_over_30
    ref: str = ""


@dataclass(frozen=True)
class ContractDemandRule:
    excess_multiplier: float = 1.5             # additional charge = multiplier x demand rate x excess
    excess_window: str = "all"                 # all | billing_window : which hours' MD is compared with the contract
    kw_to_kva_pf: float = 0.8                  # order's conversion when a contract is stated in kW
    ref: str = ""


@dataclass(frozen=True)
class PowerFactorRule:
    applicable: bool = False
    threshold: float = 0.9
    penalty_pct: float = 0.0                   # % of the energy charge when pf < threshold
    incentive_threshold: float = 0.95
    incentive_pct: float = 0.0                 # % of the energy charge (credit) when pf >= incentive_threshold
    note: str = ""
    ref: str = ""


@dataclass(frozen=True)
class ExportRule:
    scheme: str = "none"
    rate_inr: float = 0.0
    note: str = ""
    ref: str = ""


@dataclass(frozen=True)
class FixedCharge:
    inr_month: float = 0.0                     # per connection per month (demand-independent)
    extra_inr_per_block: float = 0.0           # additional charge per block of load above extra_above_kw (or part of one)
    extra_block_kw: float = 0.0
    extra_above_kw: float = 0.0
    ref: str = ""


@dataclass(frozen=True)
class BulkRebate:
    """Rebate on monthly consumption, reverse telescopic: each tier's units earn the tier's percentage."""
    tiers: tuple = ()                          # ((upto_units | None, pct), ...) monthly, oldest tier first
    basis: str = "energy_and_tod"              # energy | energy_and_tod : the charge the percentage applies to (+ FAC)
    ref: str = ""
    note: str = ""


@dataclass(frozen=True)
class LoadFactorIncentive:
    lower_pct: float = 75.0
    upper_pct: float = 85.0
    rate_lower: float = 0.75                   # % of energy charge per LF point between lower and upper
    rate_upper: float = 1.0                    # % per LF point above upper
    cap_pct: float = 15.0
    requires_prompt_payment: bool = True
    void_if_contract_exceeded: bool = True
    ref: str = ""


@dataclass(frozen=True)
class TaxItem:
    code: str
    label: str
    status: str = "NOT_IN_ORDER"               # NOT_IN_ORDER: levied by another authority, not computed here
    pct_of_energy: float | None = None
    note: str = ""


@dataclass(frozen=True)
class TariffVersion:
    id: str
    state: str
    discom: str
    category: str
    fy: str
    valid_from: str                            # ISO date, inclusive
    valid_to: str                              # ISO date, inclusive
    provenance: str = "ASSUMED"
    voltage: str = ""
    energy: EnergyRate = field(default_factory=EnergyRate)
    tod: tuple = ()
    tod_applies_to: str = "energy"             # energy | energy_and_wheeling  (see assumptions)
    demand: DemandCharge | None = None
    contract: ContractDemandRule | None = None
    power_factor: PowerFactorRule = field(default_factory=PowerFactorRule)
    export: ExportRule = field(default_factory=ExportRule)
    fixed: FixedCharge = field(default_factory=FixedCharge)
    load_factor: LoadFactorIncentive | None = None
    bulk_rebate: BulkRebate | None = None
    prompt_payment_pct: float | None = None    # % of the bill (excluding taxes and duties)
    variable_adjustments: tuple = ()           # e.g. FAC / ZPPCA: published monthly, supplied as an option
    taxes: tuple = ()
    source: SourceRef | None = None
    assumptions: tuple = ()
    notes: tuple = ()

    # ------------------------------------------------------------------ validation and (de)serialisation
    def __post_init__(self):
        if self.provenance not in PROVENANCE:
            raise TariffModelError(f"provenance must be one of {PROVENANCE}")
        if self.energy.unit not in ("kWh", "kVAh"):
            raise TariffModelError("energy unit must be kWh or kVAh")
        if self.export.scheme not in SCHEMES:
            raise TariffModelError(f"export scheme must be one of {SCHEMES}")
        if self.provenance == "REAL_PUBLIC" and (self.source is None or not self.source.url or not self.source.order_no):
            raise TariffModelError("a REAL_PUBLIC tariff needs source.url and source.order_no")
        if self.demand is not None and self.demand.proration not in ("calendar_month", "days_over_30"):
            raise TariffModelError("demand proration must be calendar_month or days_over_30")
        if self.bulk_rebate is not None and self.bulk_rebate.basis not in ("energy", "energy_and_tod"):
            raise TariffModelError("bulk rebate basis must be energy or energy_and_tod")
        for w in self.tod:
            if sum(x is not None for x in (w.rate_inr, w.inr_per_unit)) + bool(w.pct) > 1:
                raise TariffModelError(f"ToD window {w.label or (w.start_h, w.end_h)} sets more than one of pct, rate_inr, inr_per_unit")
        if dt.date.fromisoformat(self.valid_to) < dt.date.fromisoformat(self.valid_from):
            raise TariffModelError("valid_to is before valid_from")

    def valid_on(self, day: dt.date) -> bool:
        return dt.date.fromisoformat(self.valid_from) <= day <= dt.date.fromisoformat(self.valid_to)

    def to_dict(self) -> dict:
        return _plain(asdict(self))

    @staticmethod
    def from_dict(d: dict) -> "TariffVersion":
        d = dict(d)
        sub = dict(energy=EnergyRate, demand=DemandCharge, contract=ContractDemandRule, power_factor=PowerFactorRule,
                   export=ExportRule, fixed=FixedCharge, load_factor=LoadFactorIncentive, bulk_rebate=BulkRebate,
                   source=SourceRef)
        for k, cls in sub.items():
            if d.get(k) is not None:
                d[k] = _build(cls, d[k])
        d["tod"] = tuple(_build(TodWindow, w) for w in d.get("tod", ()))
        d["taxes"] = tuple(_build(TaxItem, t) for t in d.get("taxes", ()))
        for k in ("assumptions", "notes", "variable_adjustments"):
            d[k] = tuple(d.get(k, ()))
        known = {f.name for f in fields(TariffVersion)}
        extra = set(d) - known
        if extra:
            raise TariffModelError(f"unknown tariff fields: {sorted(extra)}")
        return TariffVersion(**d)


def _build(cls, v):
    if isinstance(v, cls):
        return v
    v = dict(v)
    for k in ("slabs", "months", "window", "tiers"):
        if k in v and isinstance(v[k], list):
            v[k] = tuple(tuple(x) if isinstance(x, list) else x for x in v[k])
    known = {f.name for f in fields(cls)}
    extra = set(v) - known
    if extra:
        raise TariffModelError(f"unknown {cls.__name__} fields: {sorted(extra)}")
    return cls(**v)


def _plain(x):
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    return x


# ---------------------------------------------------------------------------------------------- loading
TARIFF_DIR = Path(__file__).resolve().parents[2] / "data" / "tariffs"


def load(path: str | Path) -> TariffVersion:
    p = Path(path)
    if not p.is_absolute() and not p.exists():
        p = TARIFF_DIR / p
    d = json.loads(p.read_text(encoding="utf-8"))
    d.pop("$schema_note", None)
    return TariffVersion.from_dict(d)


def catalogue(directory: str | Path | None = None) -> list[TariffVersion]:
    root = Path(directory) if directory else TARIFF_DIR
    return [load(p) for p in sorted(root.glob("*.json"))]


def find(category_id: str, day: dt.date, directory: str | Path | None = None) -> TariffVersion:
    """The version of a tariff id prefix (e.g. 'MH_TPC-D_HT-II-Commercial') valid on a day."""
    hits = [t for t in catalogue(directory) if t.id.startswith(category_id) and t.valid_on(day)]
    if not hits:
        raise TariffModelError(f"no version of {category_id} is valid on {day}")
    if len(hits) > 1:
        raise TariffModelError(f"overlapping versions of {category_id} on {day}: {[t.id for t in hits]}")
    return hits[0]


# ---------------------------------------------------------------------------------------------- adapters
def from_product(t: dict) -> TariffVersion:
    """A customer-entered tariff (suryasetu/product/tariff.py validated schema) as a TariffVersion."""
    kind = t["kind"]
    if kind == "flat":
        energy = EnergyRate(unit="kWh", rate_inr=float(t["flat_rate"]))
        tod = ()
    elif kind in ("tod", "custom"):
        energy = EnergyRate(unit="kWh", rate_inr=0.0)
        tod = tuple(TodWindow(start_h=b["start"], end_h=b["end"], rate_inr=float(b["rate"])) for b in t["blocks"])
    else:
        energy = EnergyRate(unit="kWh", slabs=tuple((s["upto_kwh"], float(s["rate"])) for s in t["slabs"]),
                            slab_basis="monthly_equivalent")
        tod = ()
    d = t["demand"]
    floor = d.get("floor_pct") or 0.0
    demand = DemandCharge(unit=d["basis"], rate_inr_month=float(d["rate_inr_month"]), integration_min=15,
                          alignment="clock", window=None, contract_floor_pct=float(floor) if d.get("contract_kw") else 0.0,
                          proration="days_over_30")
    p = t["power_factor"]
    pf = PowerFactorRule(applicable=True, threshold=p["threshold"], penalty_pct=p["penalty_pct"],
                         incentive_threshold=p["incentive_threshold"], incentive_pct=p["incentive_pct"])
    return TariffVersion(id="CUSTOMER:" + t.get("name", "tariff"), state="", discom="", category=kind, fy="",
                         valid_from="2000-01-01", valid_to="2099-12-31", provenance="CUSTOMER_ENTERED",
                         energy=energy, tod=tod, demand=demand, power_factor=pf,
                         export=ExportRule(scheme=t["export"]["scheme"], rate_inr=float(t["export"]["rate"])),
                         fixed=FixedCharge(inr_month=float(t["fixed_inr_month"])),
                         notes=(t.get("source", "customer entered"),))
