"""
Economic parameter registry (data/catalogue/ECONOMIC_PARAMETERS.csv).

Every parameter is typed and carries a unit, a currency and a reference year. Values are never converted between
years: there is no sourced deflator, so `convert_year` refuses. Mixing reference years inside one calculation is
allowed only when it is recorded (see `Calc.note_years`).
"""
from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / "data" / "catalogue" / "ECONOMIC_PARAMETERS.csv"

TYPES = ("PROCUREMENT_PRICE", "PROCUREMENT_SHAPE", "RETAIL_TARIFF", "TARIFF_FACTOR", "CAPEX", "OPEX", "INCENTIVE",
         "VOLL", "EMISSION_FACTOR", "FUEL_PRICE", "FRACTION", "DISCOUNT_RATE", "LIFETIME", "FX", "CYCLES")
CLASSES = ("REAL - MEASURED", "REAL - OFFICIAL STATISTICS", "REAL - INDUSTRY BENCHMARK",
           "MODELLED FROM REAL INPUTS", "SYNTHETIC / ASSUMED")
CURRENCIES = ("INR", "USD", "-")
CASES = ("low", "base", "high")
LEGACY_EMISSION_FACTOR = 0.92       # Ember upper bound used by the prototype deck economics: rejected in 11D


class ParamError(ValueError):
    pass


class TypeMismatch(TypeError):
    """A parameter of one economic type was used where another is required (e.g. retail tariff as procurement)."""


class NonContemporaneousError(ValueError):
    pass


@dataclass(frozen=True)
class Param:
    id: str
    name: str
    type: str
    unit: str
    currency: str
    reference_year: int
    low: float
    base: float
    high: float
    source_ids: str
    classification: str
    confidence: str
    risk_bearer: str
    notes: str = ""

    def value(self, case="base"):
        if case not in CASES:
            raise ParamError(f"unknown case {case!r}")
        return getattr(self, case)


def _validate(p: Param):
    if p.type not in TYPES:
        raise ParamError(f"{p.id}: unknown type {p.type!r}")
    if not p.unit.strip():
        raise ParamError(f"{p.id}: unit missing")
    if p.currency not in CURRENCIES:
        raise ParamError(f"{p.id}: currency {p.currency!r} not one of {CURRENCIES}")
    if not (1990 <= p.reference_year <= 2030):
        raise ParamError(f"{p.id}: reference year {p.reference_year} out of range")
    if p.classification not in CLASSES:
        raise ParamError(f"{p.id}: classification {p.classification!r} not one of the five project classes")
    lo, hi = min(p.low, p.high), max(p.low, p.high)
    if not (lo - 1e-12 <= p.base <= hi + 1e-12):
        raise ParamError(f"{p.id}: base {p.base} outside [{p.low}, {p.high}]")
    if p.type == "EMISSION_FACTOR" and p.unit == "tCO2/MWh" and LEGACY_EMISSION_FACTOR in (p.low, p.base, p.high):
        raise ParamError(f"{p.id}: legacy emission factor 0.92 is not permitted in Stage 11D")
    if p.type in ("PROCUREMENT_PRICE", "RETAIL_TARIFF", "CAPEX", "OPEX", "INCENTIVE", "VOLL", "FUEL_PRICE") \
            and p.currency == "-":
        raise ParamError(f"{p.id}: monetary parameter without currency")


class ParamSet:
    def __init__(self, params: dict, path=None, digest=None, overrides=None):
        self.p = dict(params)
        self.path = path
        self.sha256 = digest
        self.overrides = dict(overrides or {})

    @classmethod
    def load(cls, path=DEFAULT):
        path = Path(path)
        raw = path.read_bytes()
        rows = list(csv.DictReader(raw.decode().splitlines()))
        out = {}
        for r in rows:
            p = Param(r["param_id"], r["name"], r["type"], r["unit"], r["currency"], int(r["reference_year"]),
                      float(r["low"]), float(r["base"]), float(r["high"]), r["source_ids"], r["classification"],
                      r["confidence"], r["risk_bearer"], r.get("notes", ""))
            _validate(p)
            if p.id in out:
                raise ParamError(f"duplicate parameter {p.id}")
            out[p.id] = p
        return cls(out, str(path), hashlib.sha256(raw).hexdigest())

    def param(self, pid) -> Param:
        if pid not in self.p:
            raise ParamError(f"unknown parameter {pid}")
        return self.p[pid]

    def get(self, pid, expect=None):
        """Current value (base unless overridden by a sensitivity case). `expect` enforces the economic type."""
        p = self.param(pid)
        if expect is not None and p.type not in ((expect,) if isinstance(expect, str) else tuple(expect)):
            raise TypeMismatch(f"{pid} is {p.type}, required {expect}")
        o = self.overrides.get(pid, "base")
        return p.value(o) if isinstance(o, str) else float(o)

    def case_of(self, pid):
        return self.overrides.get(pid, "base")

    def with_overrides(self, **ov):
        for k, v in ov.items():
            self.param(k)
            if isinstance(v, str) and v not in CASES:
                raise ParamError(f"{k}: bad case {v}")
        return ParamSet(self.p, self.path, self.sha256, {**self.overrides, **ov})

    def replaced(self, pid, **fields):
        """A copy with one parameter definition changed (tests and mutation checks); re-validated."""
        q = replace(self.param(pid), **fields)
        _validate(q)
        return ParamSet({**self.p, pid: q}, self.path, None, self.overrides)

    def ids(self):
        return sorted(self.p)

    def describe(self, pid):
        p = self.param(pid)
        return dict(id=p.id, name=p.name, type=p.type, unit=p.unit, currency=p.currency,
                    reference_year=p.reference_year, low=p.low, base=p.base, high=p.high, value=self.get(pid),
                    case=self.case_of(pid), sources=p.source_ids, classification=p.classification,
                    confidence=p.confidence, risk_bearer=p.risk_bearer)


def convert_year(value, from_year, to_year):
    """No sourced price index is held, so no silent inflation conversion is possible."""
    if from_year == to_year:
        return value
    raise NonContemporaneousError(f"no sourced deflator to convert {from_year} -> {to_year}; report both years")
