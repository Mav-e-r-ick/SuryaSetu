"""City PoC Workstream A: Engine 1 demo path. The demo stage imported suryasetu.api.write_openapi, which was missing
(ImportError after p_demo.json was written, since c47fc52), and every run overwrote tracked results/. The full demo
stage takes minutes, so it is checked by tools (see docs/IMPLEMENTATION_STATUS.md); these tests cover the pieces."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_write_openapi_writes_the_apps_schema(tmp_path):
    from suryasetu.api import app, write_openapi
    p = write_openapi(tmp_path / "openapi.json")
    d = json.loads(p.read_text(encoding="utf-8"))
    assert d["info"]["title"] == app.title and "/v1/der-groups" in d["paths"]


def test_run_prototype_accepts_an_output_folder(tmp_path):
    """--out redirects every write; the openadr stage (reads p_demo.json from the same folder) runs there."""
    src = json.loads((ROOT / "results" / "p_demo.json").read_text(encoding="utf-8"))
    (tmp_path / "p_demo.json").write_text(json.dumps(src), encoding="utf-8")
    before = {p: p.stat().st_mtime_ns for p in (ROOT / "results").glob("openadr_*.xml")}
    r = subprocess.run([sys.executable, "run_prototype.py", "--stage", "openadr", "--out", str(tmp_path)], cwd=ROOT,
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    assert (tmp_path / "openadr_distribute_event.xml").exists() and (tmp_path / "openadr_update_report.xml").exists()
    assert {p: p.stat().st_mtime_ns for p in (ROOT / "results").glob("openadr_*.xml")} == before
