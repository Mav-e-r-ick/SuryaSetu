"""
Secure, consent-tagged data lake (deck slide 7, "Ingest & process").

  * Every reading is stored under a pseudonymous household key (HMAC-SHA256 of the meter id with a DISCOM-held secret),
    never the consumer number.
  * Each household's consent record lists the purposes it agreed to. Reads go through `query(purpose)`, which returns
    only households that consented to that purpose, and every read is written to an access log. Purposes follow the
    DPDP Act 2023 idea of purpose limitation:
        grid_operations     forecasting and scheduling the transformer (needed for SuryaSetu to work)
        settlement          ToD bills, savings and the no-loss credit
        research            anonymised analysis beyond this transformer (opt-in)
  * Partitioned by transformer and date (Parquet), with the quality flags from dlms.quality.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

PURPOSES = ("grid_operations", "settlement", "research")


def pseudonym(meter_id: str, secret: bytes) -> str:
    return "hh_" + hmac.new(secret, meter_id.encode(), hashlib.sha256).hexdigest()[:16]


@dataclass
class Lake:
    root: Path
    secret: bytes = field(default_factory=lambda: __import__("os").environ.get(
        "SURYASETU_LAKE_SECRET", "dev-only-secret-set-SURYASETU_LAKE_SECRET").encode())   # held by the DISCOM, rotated
    consent: dict = field(default_factory=dict)          # pseudonym -> set of purposes
    log: list = field(default_factory=list)

    def enrol(self, meter_id: str, purposes=("grid_operations", "settlement")) -> str:
        bad = set(purposes) - set(PURPOSES)
        if bad:
            raise ValueError(f"unknown purpose {bad}")
        k = pseudonym(meter_id, self.secret)
        self.consent[k] = set(purposes)
        return k

    def withdraw(self, meter_id: str, purpose: str):
        self.consent.get(pseudonym(meter_id, self.secret), set()).discard(purpose)

    def write(self, dt_id: str, date: str, meter_id: str, df: pd.DataFrame, qc: dict):
        k = pseudonym(meter_id, self.secret)
        if k not in self.consent:
            raise PermissionError("no consent record for this household")
        p = self.root / f"dt={dt_id}" / f"date={date}"
        p.mkdir(parents=True, exist_ok=True)
        out = df.reset_index().assign(household=k, usable_for_mv=qc["usable_for_mv"], missing=qc["missing"])
        out.to_parquet(p / f"{k}.parquet", index=False)

    def query(self, purpose: str, dt_id: str, date: str, who="suryasetu-optimiser") -> pd.DataFrame:
        if purpose not in PURPOSES:
            raise ValueError(purpose)
        p = self.root / f"dt={dt_id}" / f"date={date}"
        allowed = {k for k, v in self.consent.items() if purpose in v}
        parts = [pd.read_parquet(f) for f in sorted(p.glob("*.parquet")) if f.stem in allowed]
        self.log.append(dict(t=time.strftime("%Y-%m-%d %H:%M:%S"), who=who, purpose=purpose, dt=dt_id, date=date,
                             households=len(parts), refused=len(list(p.glob("*.parquet"))) - len(parts)))
        return pd.concat(parts) if parts else pd.DataFrame()

    def save_registry(self):
        (self.root / "consent.json").write_text(json.dumps({k: sorted(v) for k, v in self.consent.items()}, indent=1), encoding="utf-8")
        (self.root / "access_log.json").write_text(json.dumps(self.log, indent=1), encoding="utf-8")
