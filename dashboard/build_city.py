"""
City PoC dashboard: inject the GENERATED city results into dashboard/city_template.html.
    python tools/city_run.py && python dashboard/build_city.py   ->  dashboard/city.html (open locally, offline)
Reads results/city/S*.json, adapter_check.json and engine1_household_impact.json. Nothing is hardcoded: every value
on the page comes from those files. Chart.js is inlined from dashboard/vendor/ (MIT, see CHARTJS_LICENSE.md).
"""
import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results" / "city"


def opt(name):
    p = RES / name
    return json.loads(p.read_text()) if p.exists() else None


scen = {p.stem: json.loads(p.read_text()) for p in sorted(RES.glob("S*.json"))}
data = dict(scenarios=scen, adapter_check=opt("adapter_check.json"), engine1_impact=opt("engine1_household_impact.json"),
            provenance=dict(built=time.strftime("%Y-%m-%d %H:%M"),
                            commit=subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                                  text=True).stdout.strip(),
                            runs={k: v.get("provenance") for k, v in scen.items()}))
tpl = (ROOT / "dashboard" / "city_template.html").read_text()
cj = ROOT / "dashboard" / "vendor" / "chart.umd.js"
safe = json.dumps(data, separators=(",", ":"), default=float).replace("</", "<\\/")
page = tpl.replace("/*CITYDATA*/null", safe).replace("/*CHARTJS*/", cj.read_text().replace("</script", "<\\/script")
                                                     if cj.exists() else "")
out = ROOT / "dashboard" / "city.html"
out.write_text('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
               '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"></head><body>\n'
               + page + "\n</body></html>\n")
print(f"wrote {out.relative_to(ROOT)} {out.stat().st_size // 1024} KB from {len(scen)} scenario file(s)")
