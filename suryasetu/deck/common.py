"""Shared helpers for the deck modules: paths, labels, run ids and the deck assumptions register."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "outputs" / "deck"     # outside results/: the experiments guard every change under results/
DOCS = ROOT / "docs" / "deck"
REGISTER = ROOT / "data" / "catalogue" / "ASSUMPTIONS_REGISTER_DECK.csv"
LABELS = ("REAL_PUBLIC", "SYNTHETIC", "SIMULATED_EXECUTION", "ASSUMED")
BANNER = "REAL METERS · SYNTHETIC DEVICES · SIMULATED EXECUTION"
FORBIDDEN = ("LIVE", "VERIFIED", "CONNECTED", "DEPLOYED", "SAVED")     # never said of a simulated result


def sha(obj) -> str:
    b = obj if isinstance(obj, (bytes, bytearray)) else json.dumps(obj, sort_keys=True, default=str).encode()
    return hashlib.sha256(b).hexdigest()


def run_id(prefix: str, inputs) -> str:
    return f"{prefix}-{sha(inputs)[:12].upper()}"


def jdump(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False,
                               default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)), encoding="utf-8")
    return path


def jload(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def assumptions(prefix: str | None = None) -> list[dict]:
    rows = list(csv.DictReader(open(REGISTER, encoding="utf-8")))
    return [r for r in rows if prefix is None or r["assumption_id"].startswith(prefix)]


def assumption(aid: str) -> dict:
    for r in assumptions():
        if r["assumption_id"] == aid:
            return r
    raise KeyError(f"{aid} is not in {REGISTER.name}")


def latest(prefix: str) -> Path | None:
    """The newest run folder outputs/deck/<prefix>-*/ holding a statement.json."""
    runs = sorted((p for p in RESULTS.glob(f"{prefix}-*") if (p / "statement.json").exists()),
                  key=lambda p: (p / "statement.json").stat().st_mtime)
    return runs[-1] if runs else None
