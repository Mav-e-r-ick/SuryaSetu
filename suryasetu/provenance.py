"""
Reference-commit checks that also work in a copy of the repository without its development history.

Several tests (and the Stage 11D input gate) assert that historical result files are unchanged since a reviewed commit.
With the history present they use git directly, exactly as before. In a history-free copy (for example the public
snapshot), they compare each file's git blob hash with `results/provenance/history_manifest.json`, which records the
blob hash of every file under the checked paths at each reference commit (written by tools/history_manifest.py).
The check is equally strict: every recorded file must exist and match byte for byte.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "results/provenance/history_manifest.json"


def _git(*a, check=True):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, check=check)


def has_commit(commit: str) -> bool:
    return _git("cat-file", "-e", f"{commit}^{{commit}}", check=False).returncode == 0


def _manifest(commit: str) -> dict:
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))["commits"]
    key = next((k for k in m if k.startswith(commit) or commit.startswith(k)), None)
    if key is None:
        raise KeyError(f"commit {commit} not in {MANIFEST.name}")
    return m[key]


def blob_at(commit: str, rel: str) -> str | None:
    """Git blob hash of `rel` at `commit`, from git if available, else from the manifest."""
    if has_commit(commit):
        r = _git("rev-parse", f"{commit}:{rel}", check=False)
        return r.stdout.strip() if r.returncode == 0 else None
    return _manifest(commit).get(rel)


def blob_of(rel: str) -> str:
    return _git("hash-object", rel).stdout.strip()


def unchanged_since(commit: str, paths) -> tuple[bool, list[str]]:
    """True when no file tracked at `commit` under `paths` has changed or gone (the semantics of git diff --quiet)."""
    if has_commit(commit):
        r = _git("diff", "--quiet", commit, "--", *paths, check=False)
        return r.returncode == 0, []
    files = _manifest(commit)
    pre = tuple(p.rstrip("/") + "/" for p in paths)
    bad = [f for f, b in files.items() if (f.startswith(pre) or f in paths)
           and (not (ROOT / f).exists() or blob_of(f) != b)]
    return not bad, bad
