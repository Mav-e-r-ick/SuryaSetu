"""Output schema, provenance block and the public-output privacy scan (no raw 15-min IEX curve, no per-home rows)."""
from __future__ import annotations

import numpy as np

from . import EXPERIMENT_ID, SCHEMA_VERSION, STATUS

REQUIRED = ("data_provenance", "reference_period", "source_year", "price_market_type", "geographic_scope",
            "assumptions", "temporal_resolution", "energy_balance", "physical_constraints", "evidence_class",
            "uncertainty", "limitations")
HOME_COUNTS = (150,)


class PrivacyError(RuntimeError):
    pass


class SchemaError(ValueError):
    pass


def envelope(**k):
    d = dict(experiment=EXPERIMENT_ID, schema_version=SCHEMA_VERSION, status=STATUS, **k)
    missing = [x for x in REQUIRED if x not in d]
    if missing:
        raise SchemaError(f"missing {missing}")
    return d


def _walk(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield path + "/" + str(k), k, v
            yield from _walk(v, path + "/" + str(k))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _walk(v, f"{path}[{i}]")


def scan_public(doc, internal_curves=()):
    """Refuse raw internal market curves (any 96-value array matching an IEX day), any 96-value price array, or an
    array with one value per home."""
    curves = [np.asarray(c, float) for c in internal_curves]
    for path, k, v in _walk(doc):
        if isinstance(k, str) and k.lower() in ("meter_id", "per_home", "home_bills"):
            raise PrivacyError(f"forbidden key {path}")
        if isinstance(v, list) and v and all(isinstance(x, (int, float)) for x in v):
            if len(v) in HOME_COUNTS:
                raise PrivacyError(f"per-home array at {path}")
            if len(v) in (96, 24):
                a = np.asarray(v, float)
                if "price" in path.lower() or "tariff" in path.lower():
                    raise PrivacyError(f"time-of-day price array at {path}")
                for c in curves:
                    if c.shape == a.shape and np.allclose(a, c, atol=1e-6):
                        raise PrivacyError(f"internal curve at {path}")
    return True


def round_floats(o, k=4):
    if isinstance(o, float):
        return round(o, k)
    if isinstance(o, np.floating):
        return round(float(o), k)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.ndarray):
        return [round_floats(x, k) for x in o.tolist()]
    if isinstance(o, dict):
        return {str(kk): round_floats(v, k) for kk, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [round_floats(v, k) for v in o]
    return o
