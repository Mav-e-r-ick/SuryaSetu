"""WP10: the one-command demo, the launcher and the hackathon documents."""
from __future__ import annotations

import importlib.util
import os
import re
import socket
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "hackathon"


def _load(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_generated_docs_are_up_to_date():
    gen = _load(ROOT / "tools" / "hackathon_docs.py")
    for f, text in gen.targets().items():
        assert f.exists(), f.name
        assert f.read_text(encoding="utf-8").replace("\r\n", "\n") == text, \
            f"{f.name} is out of date: run  py -3 tools/hackathon_docs.py"


def test_assumptions_page_lists_every_register_row():
    import csv
    rows = list(csv.DictReader(open(ROOT / "data" / "catalogue" / "ASSUMPTIONS_REGISTER.csv", encoding="utf-8")))
    page = (DOCS / "ASSUMPTIONS.md").read_text(encoding="utf-8")
    assert f"All {len(rows)} rows" in page
    for r in rows:
        assert f"| {r['assumption_id'].strip()} |" in page, r["assumption_id"]


def test_hackathon_documents_exist_and_their_links_resolve():
    need = ["README.md", "DEMO_SCRIPT.md", "REAL_VS_SIMULATED.md", "BACKTEST_RESULTS.md", "ASSUMPTIONS.md", "LIMITATIONS.md",
            "WP11_HOME_INDUSTRY.md", "BACKTEST_HOME.md", "BACKTEST_INDUSTRY.md"]
    for n in need:
        assert (DOCS / n).is_file(), n
    for f in [DOCS / n for n in need] + [ROOT / "README.md"]:
        text = f.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)#\s]+)\)", text):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            assert (f.parent / target).resolve().exists(), f"{f.name}: broken link {target}"


def test_top_level_readme_section_and_launcher():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "## Hackathon real-proof build" in readme and "docs/hackathon/README.md" in readme
    bat = (ROOT / "run_hackathon.bat").read_bytes()
    assert b"\r\n" in bat and b"tools\\hackathon_demo.py" in bat and b"requirements.txt" in bat
    assert (ROOT / "run_surya300.bat").exists()


def test_honest_wording_in_the_documents():
    for n in ("README.md", "DEMO_SCRIPT.md", "LIMITATIONS.md", "REAL_VS_SIMULATED.md"):
        t = (DOCS / n).read_text(encoding="utf-8").lower()
        assert "shifted" not in t or "never called saved" in t or "not called saved" in t or "no \"saved\" for shifted" in t, n
        assert not re.search(r"\b(nation|india)[- ]wide\b", t), n
    lim = (DOCS / "LIMITATIONS.md").read_text(encoding="utf-8")
    assert "WP8" in lim and "synthetic" in lim.lower()


def test_demo_tool_cli_and_fault_injector():
    demo = _load(ROOT / "tools" / "hackathon_demo.py")
    with pytest.raises(SystemExit) as e:
        demo.main(["--help"])
    assert e.value.code == 0
    inj = _load(ROOT / "tools" / "sim" / "inject_fault.py")
    assert inj.CODES == {"drop": 1, "delay": 2, "malformed": 3, "reject": 4, "none": 0}
    assert inj.main(["none", "--port", str(_free())]) == 1              # nothing listening: a clear refusal


def _free() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.skipif(not os.environ.get("SURYASETU_DATA_ROOT") and not (ROOT / "surya300_path.txt").exists(),
                    reason="Surya300 package not available")
def test_demo_check_end_to_end_with_live_failsafe():
    """The demo exactly as a judge runs it, as three processes on free localhost ports: bill check, plan, approve,
    dispatch over Modbus TCP and OCPP 1.6J, savings, then a real connection drop and the fail-safe re-plan."""
    from suryasetu.s300 import business_ops as BO
    if BO.backtest_run("SITE-281")[0] is None:
        pytest.skip("no committed backtest run")
    env = dict(os.environ, PYTHONUTF8="1")
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "hackathon_demo.py"), "--check", "--port", str(_free()),
                        "--bms-port", str(_free()), "--ocpp-port", str(_free())],
                       cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    out = r.stdout + r.stderr
    assert r.returncode == 0 and "CHECK PASSED" in out, out[-3000:]
    assert "matches the hand computation" in out and "mode CONTROLLED" in out
    assert "fail-safe after" in out and "failsafe_replan recorded" in out
