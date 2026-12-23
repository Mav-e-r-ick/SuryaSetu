"""Write results/provenance/history_manifest.json: git blob hashes of the files that history checks compare against.

    python tools/history_manifest.py      # run in the full development repository (needs the reference commits)
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from suryasetu.econ.inputs import PARENT_COMMIT  # noqa: E402

CHECKS = {   # commit -> paths, as used by tests and suryasetu/econ/inputs.py
    "998d83f": ["results/stage11e", "results/stage11e_corrected", "results/stage11d", "results/stage11",
                "results/stage11c", "results/stage11c_corrected", "results/city", "results/renewable_flexibility_experiment"],
    "b0ef67c": ["results/stage11e"],
    "829e96b": ["results/stage11c", "results/stage11c_corrected", "results/stage11", "results/stage11d",
                "results/renewable_flexibility_experiment", "results/city"],
    PARENT_COMMIT: ["results/stage11c_final", "results/stage11/reliability"],
}
out = {}
for c, paths in CHECKS.items():
    full = subprocess.run(["git", "-C", str(ROOT), "rev-parse", c], capture_output=True, text=True, check=True).stdout.strip()
    ls = subprocess.run(["git", "-C", str(ROOT), "ls-tree", "-r", full, "--", *paths], capture_output=True, text=True,
                        check=True).stdout.splitlines()
    out[full] = {l.split("\t", 1)[1]: l.split()[2] for l in ls}
p = ROOT / "results/provenance/history_manifest.json"
p.write_text(json.dumps(dict(note="git blob hashes at reference commits; see suryasetu/provenance.py", commits=out), indent=1, sort_keys=True), encoding="utf-8")
print(p, {k[:7]: len(v) for k, v in out.items()})
