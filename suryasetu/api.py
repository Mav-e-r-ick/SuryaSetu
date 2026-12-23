"""
SuryaSetu DER API, shaped for an ADMS / DERMS such as EcoStruxure ADMS / DERMS (deck slides 7-8).

A DERMS sees each enrolled transformer as one aggregated distributed energy resource (a "DER group"): it can read its
forecast, the flexibility it offers per 15-minute block, ask it to deliver a reduction, and read back verified delivery.

    uvicorn suryasetu.api:app --port 8090          # serves the latest run in results/
    GET  /v1/der-groups                            # every enrolled DT (DT #4417 + the pilot cluster)
    GET  /v1/der-groups/{dt}/forecast              # 96-block P10/P50/P90 and overload risk
    GET  /v1/der-groups/{dt}/flexibility           # kW SuryaSetu can move in each block, by appliance class
    POST /v1/der-groups/{dt}/dispatch              # {"start":"22:00","end":"23:59","kw":20} -> accepted / partial
    GET  /v1/der-groups/{dt}/mv                    # measured & verified delivery
    GET  /v1/households/{key}/plan?purpose=...     # consent-checked household schedule (x-api-token required)

Field names follow IEC 61968/CIM ideas (mRID, ratedS, p, timeSeries) without claiming CIM conformance. This is an
integration target, not a Schneider-certified interface: no EcoStruxure sandbox was available.
"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

RES = Path(__file__).resolve().parents[1] / "results"
app = FastAPI(title="SuryaSetu DER API", version="0.1.0",
              description="Transformer-level flexibility for ADMS/DERMS (EcoStruxure integration target).")


def write_openapi(path):
    """Write this app's OpenAPI document (JSON, indent 1) to `path`. Called by run_prototype.py after the demo stage.
    (Restored City-PoC Workstream A: run_prototype imported it, but it was missing from this module since c47fc52.)"""
    path = Path(path)
    path.write_text(json.dumps(app.openapi(), indent=1), encoding="utf-8")
    return path


def _load(name):
    p = RES / name
    if not p.exists():
        raise HTTPException(503, f"{name} not generated; run run_prototype.py")
    return json.loads(p.read_text(encoding="utf-8"))


def _block(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return min(95, (int(h) * 60 + int(m)) // 15)


def _groups():
    demo = _load("p_demo.json")
    g = {"DT4417": dict(mRID="DT4417", name=demo["meta"]["dt"], ratedS_kVA=demo["meta"]["rating_kva"],
                        homes=demo["meta"]["homes"], devices=demo["meta"]["devices"], source="demo")}
    pilot = RES / "p_pilot.json"
    if pilot.exists():
        for d in json.loads(pilot.read_text(encoding="utf-8"))["dts"]:
            g[d["mRID"]] = dict(mRID=d["mRID"], name=d["name"], ratedS_kVA=d["rating_kva"], homes=d["homes"],
                                devices=d["devices"], source="pilot")
    return g


@app.get("/v1/der-groups")
def der_groups():
    return list(_groups().values())


@app.get("/v1/der-groups/{dt}/forecast")
def forecast(dt: str):
    if dt != "DT4417":
        raise HTTPException(404, "forecast published for DT4417 in this prototype")
    d = _load("p_demo.json")
    f = d["forecast"]
    return dict(mRID=dt, date=d["meta"]["date_iso"], unit="kW", interval_min=15, p10=f["total"]["p10"], p50=f["total"]["p50"],
                p90=f["total"]["p90"], overload_risk=dict(pct=f["risk_pct"], at=f["risk_time"], p10=f["risk_p10"], p90=f["risk_p90"]))


@app.get("/v1/der-groups/{dt}/flexibility")
def flexibility(dt: str):
    if dt not in _groups():
        raise HTTPException(404)
    if dt != "DT4417":
        p = {x["mRID"]: x for x in _load("p_pilot.json")["dts"]}[dt]
        return dict(mRID=dt, interval_min=15, down_kw=p["flex"]["total"], store_kwh=p["flex"]["store_kwh"], note="from the pilot run")
    d = _load("p_demo.json")
    fx = d["flexibility"]
    return dict(mRID=dt, interval_min=15, unit="kW", down_kw=fx["total"], by_class=fx["by_class"], store_kwh=fx["store_kwh"], note=fx["note"])


class Dispatch(BaseModel):
    start: str = Field(..., examples=["22:00"])
    end: str = Field(..., examples=["23:59"])
    kw: float = Field(..., gt=0, examples=[20])
    program: str = "dt-peak-relief"


@app.post("/v1/der-groups/{dt}/dispatch")
def dispatch(dt: str, req: Dispatch):
    if dt not in _groups():
        raise HTTPException(404)
    from .ops import firm_offer
    if dt == "DT4417":
        flex = _load("p_demo.json")["flexibility"]
    else:
        flex = {x["mRID"]: x for x in _load("p_pilot.json")["dts"]}[dt]["flex"]
    b0, b1 = _block(req.start), _block(req.end)
    if b1 < b0:
        raise HTTPException(422, "end before start")
    o = firm_offer(flex, b0, b1, req.kw)
    return dict(mRID=dt, program=req.program, requested_kw=req.kw, window=[req.start, req.end], **o,
                note="firm = EV charging deferrable in each block + AC comfort and pump stores (energy-limited, used once) "
                     "spread over the window; best_effort = per-block upper bound. Forecast-based, not a guarantee of delivery.")


@app.get("/v1/der-groups/{dt}/mv")
def mv(dt: str):
    if dt != "DT4417":
        p = {x["mRID"]: x for x in _load("p_pilot.json")["dts"]}.get(dt)
        if not p:
            raise HTTPException(404)
        return dict(mRID=dt, peak_cut_kw=p["peak_cut_kw"], method="replayed counterfactual on real meters")
    d = _load("p_demo.json")
    m = d["mv"]
    return dict(mRID=dt, date=d["meta"]["date_iso"], peak_before_kw=m["baseline"]["peak_kw"], peak_after_kw=m["suryasetu"]["peak_kw"],
                evening_kwh_shifted=m["evening_kwh_shifted"], deployable_baseline=m.get("deployable_baseline"),
                purchase_saving_rs=m["discom_purchase_saving_rs_day"], method="IPMVP Option C-style regression baseline + replayed counterfactual")


def _authorised(token: str | None, purpose: str) -> bool:
    """Each API client gets a token bound to the purposes it may read for (set via SURYASETU_API_TOKENS, e.g.
    'discom-ops:grid_operations,settlement;university:research'). Demo default below."""
    import os
    spec = os.environ.get("SURYASETU_API_TOKENS", "demo-discom:grid_operations,settlement;demo-research:research")
    grants = {t.split(":")[0]: set(t.split(":")[1].split(",")) for t in spec.split(";") if ":" in t}
    return token is not None and purpose in grants.get(token, set())


@app.get("/v1/households/{key}/plan")
def household_plan(key: str, purpose: str = "grid_operations", x_api_token: str | None = Header(default=None)):
    if not _authorised(x_api_token, purpose):
        raise HTTPException(401, "token missing or not allowed for this purpose")
    lake = _load("p_demo.json").get("lake", {})
    rec = lake.get("consent", {}).get(key)
    if rec is None:
        raise HTTPException(404, "unknown household")
    if purpose not in rec:
        raise HTTPException(403, f"household has not consented to '{purpose}'")
    plan = lake.get("plans", {}).get(key)
    return dict(household=key, purpose=purpose, schedule=plan)
