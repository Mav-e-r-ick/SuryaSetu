"""Exercise the DER API (suryasetu/api.py) the way an ADMS/DERMS would, and save the exchange for the console.

    python tools/api_demo.py      -> results/api_demo.json
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient  # noqa: E402

from suryasetu.api import app  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
c = TestClient(app)
calls = []


def call(method, url, body=None, summary="", token=None):
    r = c.request(method, url, json=body, headers={"x-api-token": token} if token else None)
    calls.append(dict(call=f"{method} {url}" + (f" {json.dumps(body)}" if body else "") + (f"  [x-api-token: {token}]" if token else ""), status=r.status_code, summary=summary(r.json()) if callable(summary) else summary))
    return r.json()


groups = call("GET", "/v1/der-groups", summary=lambda j: f"{len(j)} DER groups (transformers), {sum(g['homes'] for g in j)} homes")
call("GET", "/v1/der-groups/DT4417/forecast", summary=lambda j: f"96 blocks P10/P50/P90; risk {j['overload_risk']['pct']:.0f}% at {j['overload_risk']['at']}")
fx = call("GET", "/v1/der-groups/DT4417/flexibility", summary=lambda j: f"up to {max(j['down_kw']):.0f} kW movable in one block")
d = call("POST", "/v1/der-groups/DT4417/dispatch", dict(start="22:00", end="23:45", kw=20),
         summary=lambda j: f"{j['status']}: firm {j['firm_kw']:.0f} kW over the window")
call("GET", "/v1/der-groups/DT4417/mv", summary=lambda j: f"peak {j['peak_before_kw']:.0f} -> {j['peak_after_kw']:.0f} kW, verified")
demo = json.loads((ROOT / "results" / "p_demo.json").read_text(encoding="utf-8"))
key = demo["lake"]["meena_key"]
call("GET", f"/v1/households/{key}/plan?purpose=settlement", summary=lambda j: f"refused: {j.get('detail')}")
call("GET", f"/v1/households/{key}/plan?purpose=settlement", token="demo-discom",
     summary=lambda j: "allowed: DISCOM token + household consented to settlement" if "schedule" in j else str(j))
call("GET", f"/v1/households/{key}/plan?purpose=research", token="demo-discom", summary=lambda j: f"refused: {j.get('detail')}")
call("GET", f"/v1/households/{key}/plan?purpose=research", token="demo-research", summary=lambda j: f"refused: {j.get('detail')}")
out = dict(calls=calls, sample=json.dumps(d, indent=1)[:1600])
(ROOT / "results" / "api_demo.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
for x in calls:
    print(x["status"], x["call"], "->", x["summary"])
