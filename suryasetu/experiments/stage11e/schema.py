"""Stage 11E output envelope and public-output privacy scan."""
from __future__ import annotations

import numpy as np

from . import EXPERIMENT_ID, LABEL, SCHEMA_VERSION

REQUIRED = ("scenario_id", "asset_or_sector", "counterfactual", "optimisation_strategy", "price_basis", "input_hashes",
            "temporal_basis", "physical_energy_balance", "service_requirements", "network_topology_reference",
            "capacity_constraints", "procurement_cost", "financial_ledger", "evidence_class", "limitations")
PER_HOME_LENGTHS = (408, 200, 128, 80)
INTERNAL_SERIES = ("SS-1", "SS-1-BUS", "PF-1", "FDR-01", "BR-01", "BR-02", "BR-03", "DT-01", "DT-02", "DT-03",
                   "GRID-33")       # series containing residential (meter-derived) load: internal only


class SchemaError(ValueError):
    pass


class PrivacyError(RuntimeError):
    pass


def envelope(status, **k):
    d = dict(experiment=EXPERIMENT_ID, schema_version=SCHEMA_VERSION, label=LABEL, status=status, **k)
    miss = [x for x in REQUIRED if x not in d]
    if miss:
        raise SchemaError(f"missing {miss}")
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
    curves = [np.asarray(c, float) for c in internal_curves]
    for path, k, v in _walk(doc):
        if isinstance(k, str) and k.lower() in ("meter_id", "per_home", "home_bills", "household_bills"):
            raise PrivacyError(f"forbidden key {path}")
        if isinstance(v, list) and v and all(isinstance(x, (int, float)) for x in v):
            if len(v) in PER_HOME_LENGTHS:
                raise PrivacyError(f"array with one value per home at {path}")
            if len(v) in (96, 24):
                low = path.lower()
                if "price" in low or "tariff" in low:
                    raise PrivacyError(f"time-of-day price array at {path}")
                if any(f"/{s.lower()}/" in low + "/" or low.endswith("/" + s.lower()) for s in INTERNAL_SERIES):
                    raise PrivacyError(f"residential (meter-derived) series at {path}")
                a = np.asarray(v, float)
                for c in curves:
                    if c.shape == a.shape and np.allclose(a, c, atol=1e-6):
                        raise PrivacyError(f"internal curve at {path}")
    return True


def round_floats(o, k=4):
    if isinstance(o, (float, np.floating)):
        return round(float(o), k)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return [round_floats(x, k) for x in o.tolist()]
    if isinstance(o, dict):
        return {str(kk): round_floats(v, k) for kk, v in o.items()}
    if isinstance(o, (list, tuple, set, frozenset)):
        return [round_floats(v, k) for v in (sorted(o) if isinstance(o, (set, frozenset)) else o)]
    return o
