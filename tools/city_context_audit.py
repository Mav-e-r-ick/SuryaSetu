"""
Delhi context audit: validates the city-context register, re-verifies local dataset checksums, checks that no
non-Delhi dataset is described as Delhi data and that the synthetic topology is never described as TPDDL's, and
records which datasets were actually downloaded and inspected.

    python tools/city_context_audit.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from suryasetu.econ import city_context as CC   # noqa: E402


def main():
    reg = CC.load_register()
    findings = []
    inspected = []
    for sid, r in reg.items():
        v = CC.verify_local(r)
        if v is not None and r["checksum"]:
            if not all(x["checksum_ok"] for x in v):
                findings.append(dict(source=sid, issue="checksum mismatch or missing file", detail=v))
            else:
                inspected.append(sid)
    out = ROOT / "results" / "stage11d"
    texts = {p: p.read_text(encoding="utf-8") for p in list((out / "context").glob("*.json")) + [out / "reports" / "summary.json"]}
    docs = ROOT / "docs"
    for p in docs.glob("STAGE11D_*.md"):
        texts[p] = p.read_text(encoding="utf-8")
    pat = re.compile(r"(delhi (household )?smart[- ]meter (data|records))", re.I)
    for p, t in texts.items():
        for m in pat.finditer(t):
            ctx = t[max(0, m.start() - 80): m.end() + 80].lower()
            if not any(w in ctx for w in ("not ", "no ", "access", "approval", "controlled", "unavailable",
                                          "never", "cannot")):
                findings.append(dict(file=str(p.relative_to(ROOT)), issue="possible Delhi smart-meter claim",
                                     context=ctx))
        for m in re.finditer(r"tpddl('s)? (feeder|transformer|substation|network|asset)", t, re.I):
            ctx = t[max(0, m.start() - 100): m.end() + 60].lower()
            if not any(w in ctx for w in ("not ", "no ", "synthetic", "never", "cannot", "instead")):
                findings.append(dict(file=str(p.relative_to(ROOT)), issue="possible TPDDL topology claim",
                                     context=ctx))
    rep = dict(sources=len(reg), downloaded_and_inspected=inspected,
               not_downloaded=[s for s, r in reg.items() if r["access_status"] in
                               ("NOT_DOWNLOADED_NETWORK_BLOCKED", "NOT_AVAILABLE")],
               access_controlled=[s for s, r in reg.items() if r["access_status"] ==
                                  "ACCESS_CONTROLLED_APPROVAL_REQUIRED"],
               read_online_only=[s for s, r in reg.items() if r["access_status"] == "READ_ONLINE_ONLY"],
               smart_meter=CC.smart_meter_status(reg), findings=findings, clean=not findings)
    (out / "audits").mkdir(parents=True, exist_ok=True)
    (out / "audits" / "city_context_audit.json").write_text(json.dumps(rep, indent=1, sort_keys=True), encoding="utf-8")
    print(json.dumps(dict(sources=len(reg), inspected=len(inspected), findings=len(findings))))
    return rep


if __name__ == "__main__":
    main()
