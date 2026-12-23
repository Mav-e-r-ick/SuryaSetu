"""
Economic Input Adapter (D1).

Reads the committed, immutable Stage 11B and 11C results after checking that each file's git blob equals the blob
at the Stage 11D parent commit (ac26780), and the aggregate export written by tools/econ_export.py after checking
each file against the export manifest. Every quantity used downstream keeps its source path.

The same interface (`EconomicInputs.case(name)`) can later be fed by Stage 11E event-timeline outputs with the
same export schema.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PARENT_COMMIT = "ac2678030374d33b0ebc34759ed66da903357cfe"
R11C = ROOT / "results" / "stage11c_final"
R11B = ROOT / "results" / "stage11" / "reliability"
EXPORT = ROOT / "results" / "stage11d" / "inputs"
UPSTREAM_STATUS = {
    "stage11b": "CLOSURE-AUDITED, NOT FORMALLY ACCEPTED (inputs: PROVISIONAL - SCENARIO LEVEL)",
    "stage11c": "INDEPENDENT REVIEW B (ACCEPT WITH CONDITIONS); FORMAL OWNER ACCEPTANCE NOT RECORDED",
}


class InputIntegrityError(RuntimeError):
    pass


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, check=True).stdout.strip()


def committed_blob_ok(path, commit=PARENT_COMMIT):
    """The file equals its blob at `commit` (from git history, or from the history manifest in a history-free copy)."""
    from suryasetu import provenance as PV
    rel = Path(path).resolve().relative_to(ROOT).as_posix()
    want = PV.blob_at(commit, rel)
    return want is not None and _git("hash-object", rel) == want


def verify_upstream(paths):
    out, bad = {}, []
    for p in paths:
        ok = committed_blob_ok(p)
        out[Path(p).relative_to(ROOT).as_posix()] = dict(sha256=sha256(p), matches_parent_commit=ok)
        if not ok:
            bad.append(str(p))
    if bad:
        raise InputIntegrityError(f"upstream result files differ from commit {PARENT_COMMIT[:7]}: {bad}")
    return out


class EconomicInputs:
    CASES_11C = ("C1_p00", "C1_p30", "C1_p60", "C1_p90", "C2", "C3", "C4")
    R_CASES = ("R1", "R2a", "R2b", "R3", "R4", "R6a", "R6b")

    def __init__(self, export_dir=EXPORT):
        self.export_dir = Path(export_dir)
        man = self.export_dir / "export_manifest.json"
        if not man.exists():
            raise InputIntegrityError("aggregate export missing: run tools/econ_export.py")
        self.manifest = json.loads(man.read_text(encoding="utf-8"))
        if not all(v["ok"] for v in self.manifest["hash_gate"].values()):
            raise InputIntegrityError("export hash gate did not pass")
        up = [R11C / f"{c}.json" for c in self.CASES_11C] + [R11C / "comparison.json", R11C / "reproducibility.json"]
        up += [R11B / f"{r}__{m}.json" for r in self.R_CASES for m in ("unmanaged", "multi_sector")]
        self.upstream = verify_upstream(up)
        self._cache = {}

    def export(self, name):
        if name not in self._cache:
            p = self.export_dir / f"{name}.json"
            txt = p.read_text(encoding="utf-8")
            if hashlib.sha256(txt.encode()).hexdigest() != self.manifest["files"].get(name):
                raise InputIntegrityError(f"export file {name} does not match its manifest hash")
            self._cache[name] = json.loads(txt)
        return self._cache[name]

    def c11(self, case):
        return json.loads((R11C / f"{case}.json").read_text(encoding="utf-8"))

    def r11b(self, rid, method="multi_sector"):
        return json.loads((R11B / f"{rid}__{method}.json").read_text(encoding="utf-8"))

    def source(self, name):
        return f"results/stage11d/inputs/{name}.json"
