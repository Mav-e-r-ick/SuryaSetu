"""
Output schema (version 11D-1.0), privacy scanning and the 11G interface.

`scan_public` refuses an output that carries per-home records, meter identifiers, arrays with one value per home,
or any internal (IEX) price array.
"""
from __future__ import annotations

import numpy as np

from . import SCHEMA_VERSION

SECTIONS = ("metadata", "scenario", "counterfactual", "physical", "flows", "customer_ledger", "discom_ledger",
            "society_ledger", "reconciliation", "appraisal", "sensitivity", "city_context", "data_provenance",
            "limitations", "labels")
FORBIDDEN_KEYS = ("meter_id", "per_home", "home_bills", "bills_baseline", "bills_suryasetu", "household_bill_records")
HOME_COUNTS = (234, 408)


class PrivacyError(RuntimeError):
    pass


class SchemaError(ValueError):
    pass


def validate(doc):
    missing = [s for s in SECTIONS if s not in doc]
    if missing:
        raise SchemaError(f"missing sections {missing}")
    if doc["metadata"].get("schema_version") != SCHEMA_VERSION:
        raise SchemaError("schema version")
    return True


def _walk(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield path + "/" + str(k), k, v
            yield from _walk(v, path + "/" + str(k))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _walk(v, f"{path}[{i}]")


def scan_public(doc, internal_arrays=(), allow_96=True):
    """Raise PrivacyError on per-home leakage or an internal price curve in a public output."""
    for path, k, v in _walk(doc):
        if isinstance(k, str) and k.lower() in FORBIDDEN_KEYS:
            raise PrivacyError(f"forbidden key {path}")
        if isinstance(v, list) and v and all(isinstance(x, (int, float)) for x in v):
            if len(v) in HOME_COUNTS:
                raise PrivacyError(f"array with one value per home at {path}")
            if len(v) == 96:
                if not allow_96:
                    raise PrivacyError(f"96-block array at {path}")
                arr = np.asarray(v, float)
                for ia in internal_arrays:
                    if np.allclose(arr, ia, atol=1e-6) or np.allclose(arr, np.asarray(ia) * 1000, atol=1e-3):
                        raise PrivacyError(f"internal price curve at {path}")
    return True
