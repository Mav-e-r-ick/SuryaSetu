"""
SuryaSetu V3: one product server.

    python -m suryasetu.v3            # http://127.0.0.1:8097

It combines, without changing them,
  * the full-site backend (suryasetu.experiments.fullsite.server): synthetic city network, joint LP planner, impact,
    renewable & market, reliability, evidence;
  * the platform API (suryasetu.platform.app): customers, sites, recommendations, permissions, simulated automation,
    DISCOM / SLDC views, MDMS adapter, operating-day studio;
and adds the V3 layer (/api/v3/*): equipment and process library, facility cases, flexibility funnel, financial model,
forecast benchmark, source register, network hierarchy and guided journeys. The UI is web/v3 (an evolution of the
earlier SuryaSetu product site, same design system).
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from ..experiments.fullsite import server as FS
from ..platform import app as PA
from . import cases as CS
from . import library as LIB
from ..s300.api import router as S300_ROUTER
from ..product.api import router as PRODUCT_ROUTER

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web" / "v3"
RES = ROOT / "results" / "v3"
HERE = Path(__file__).resolve().parent
TYPES = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png",
         ".html": "text/html"}

app = FastAPI(title="SuryaSetu", version="3.0",
              description="Distribution-level flexibility orchestration (demonstration environment).")
app.include_router(S300_ROUTER)
app.include_router(PRODUCT_ROUTER)
from ..deck.api import router as DECK_ROUTER  # deck-completion hook (add-only)
app.include_router(DECK_ROUTER)


@app.get("/", response_class=HTMLResponse)
def index():
    return (WEB / "index.html").read_text(encoding="utf-8")


@app.get("/app/{name}")
def app_static(name: str):
    f = (WEB / name).resolve()
    if f.parent != WEB.resolve() or not f.is_file() or f.suffix not in TYPES:
        raise HTTPException(404, "not found")
    return FileResponse(f, media_type=TYPES[f.suffix])


@app.get("/app/vendor/leaflet/{name}")
def app_vendor_leaflet(name: str):
    d = (WEB / "vendor" / "leaflet").resolve()
    f = (d / name).resolve()
    if f.parent != d or not f.is_file() or f.suffix not in TYPES:
        raise HTTPException(404, "not found")
    return FileResponse(f, media_type=TYPES[f.suffix])


@app.get("/platform", response_class=HTMLResponse)
def platform_index():
    """Signed-in customer / DISCOM / admin application (V2 platform UI)."""
    return FileResponse(PA.WEB / "index.html")


# ------------------------------------------------------------------------------------------------ V3 API
_cache: dict = {}
_lock = threading.Lock()


def _load(name):
    with _lock:
        if name not in _cache:
            p = RES / name
            _cache[name] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
        return _cache[name]


@app.get("/api/v3/library")
def library():
    return dict(summary=LIB.summary(), entries=LIB.LIBRARY, sources=LIB.SRC,
                label="Engineering ranges for typical Indian installations unless a source is cited; design-stage "
                      "parameters, not plant measurements.")


@app.get("/api/v3/sources")
def sources():
    return json.loads((HERE / "sources.json").read_text(encoding="utf-8"))


@app.get("/api/v3/cases")
def cases():
    stored = _load("cases.json")
    out = []
    for c in CS.catalogue():
        s = stored["cases"].get(c["id"]) if stored else None
        if s:
            site, net = s["site"], s["network"]
            A, E = site["strategies"]["A"], site["strategies"]["E"]
            c.update(bill_A_rs=A["bill_rs"], saving_E_rs=site["day_saving_rs"],
                     saving_net_rs=net["day_saving_rs"], peak_A_kw=A["peak_import_kw"],
                     peak_E_kw=E["peak_import_kw"], evening_A_kwh=A["evening_import_kwh"],
                     evening_E_kwh=E["evening_import_kwh"],
                     evening_net_kwh=net["strategies"]["E"]["evening_import_kwh"],
                     npv_rs=site["financial"].get("npv_rs"), irr=site["financial"].get("irr"),
                     payback_years=site["financial"].get("simple_payback_years"),
                     funnel={f["stage"]: dict(kwh=f["kwh"], kw=f["kw"]) for f in site["funnel"]})
        c["controllable_kw"] = sum(d["params"].get("power_kw", 0.0) for d in CS.CASES[c["id"]]["devices"]
                                   if d["kind"] != "fixed")
        out.append(c)
    return dict(cases=out, signal_rs_kwh=stored["signal_rs_kwh"] if stored else None,
                label=stored["label"] if stored else "cases not computed: run python tools/v3_cases.py")


@app.get("/api/v3/case/{cid}")
def case(cid: str, variant: str = "site"):
    stored = _load("cases.json")
    if cid not in CS.CASES:
        raise HTTPException(404, "unknown case")
    if not stored or cid not in stored["cases"]:
        return CS.run_case(cid, network_signal=3.0 if variant == "network" else 0.0)
    return stored["cases"][cid]["network" if variant == "network" else "site"]


@app.post("/api/v3/case/{cid}/run")
def case_run(cid: str, body: dict = Body(default={})):
    """Re-run a case live with the user's choices: approvals {device: false}, failures [device], pv_scale, signal."""
    if cid not in CS.CASES:
        raise HTTPException(404, "unknown case")
    names = {d["name"] for d in CS.CASES[cid]["devices"]}
    appr = {k: bool(v) for k, v in (body.get("approvals") or {}).items() if k in names}
    fails = [f for f in (body.get("failures") or []) if f in names]
    try:
        pv = float(body.get("pv_scale", 1.0))
        sig = float(body.get("network_signal", 0.0))
    except (TypeError, ValueError):
        raise HTTPException(422, "pv_scale and network_signal must be numbers")
    if not (0.0 <= pv <= 1.5) or not (0.0 <= sig <= 20.0):
        raise HTTPException(422, "pv_scale must be 0-1.5 and network_signal 0-20 Rs/kWh")
    return CS.run_case(cid, approvals=appr, failures=fails, pv_scale=pv, network_signal=sig)


@app.get("/api/v3/forecast")
def forecast():
    f = _load("forecast_benchmark.json")
    if f is None:
        raise HTTPException(404, "benchmark not computed: python -m suryasetu.v3.forecast_bench")
    return f


@app.get("/api/v3/network")
def network():
    """Two substations: SS-1 (full-site synthetic city network) and SS-2 (platform demonstration: feeder F-1 with DT-01
    and feeder F-2 with three DTs from the feeder engine)."""
    from ..platform import network as NW
    db = PA.get_db()
    summary = PA._summary()
    tx = NW.transformers(db, summary)
    f2 = NW.feeder_view("fd_f2", summary)
    lay = FS.city_layout()
    return PA._j(dict(ss2=dict(transformers=tx, feeder_f2=f2, tree=NW.tree(db, None, summary)), ss1_layout=lay,
                label="SS-1: representative synthetic network (full-site model). SS-2: demonstration network (DT-01 "
                      "homes modelled from 84 real meters; F-2 from the Stage 4A/4B feeder engine). Active power only."))


@app.get("/api/v3/overview")
def overview():
    """KPI definitions for the landing page; values are computed in the browser from the named sources."""
    return dict(kpis=[
        dict(id="sites", label="Sites modelled", definition="residential, commercial and industrial facility cases in "
             "this demonstration (each is a modelled site, not a customer)", source="/api/v3/cases", cls="ASSUMED"),
        dict(id="homes", label="Homes represented", definition="homes on the demonstration networks; DT-01's 150 homes "
             "are modelled from 84 real meters; SS-1 homes are synthetic", source="/api/datasets", cls="MODELLED"),
        dict(id="flex_kw", label="Controllable capacity", definition="sum of rated power of controllable, non-critical "
             "equipment in the facility cases (kW)", source="/api/v3/cases", cls="ASSUMED"),
        dict(id="evening_peak", label="Unmanaged evening peak", definition="highest 15-min import 18:00-23:00 at the "
             "selected asset, unmanaged run (kW)", source="/api/runs", cls="MODELLED"),
    ])


@app.get("/api/v3/integrations")
def integrations():
    from ..platform import ami as AMI
    h = AMI.health(PA.get_db())
    last = h.get("last_successful_reading")
    R = [
        dict(name="Consumer smart meters via MDMS", type="interval energy (15-min)", owner="DISCOM / AMISP",
             method="authorised MDMS export: REST, SFTP batch or event push (IEC 61968-9 content)",
             fields="consumer_id, meter_id, interval_start, import/export kWh, V, I, kW, pf, VEE status",
             frequency="daily batch or near-real-time", quality="mapping, gaps, duplicates, order, range, VEE flags",
             authorisation="data-sharing agreement + consumer consent", status="demo adapter", last=last),
        dict(name="Distribution-transformer and feeder meters", type="interval energy and power", owner="DISCOM",
             method="MDMS export (same contract)", fields="meter_id, kWh, kW, kVA, V, pf", frequency="15-min",
             quality="as above + energy balance against downstream consumers", authorisation="DISCOM agreement",
             status="not connected"),
        dict(name="CEEW household meter data (84 homes, 2020)", type="historical interval data", owner="CEEW",
             method="file import (research dataset held locally)", fields="kW per 15 min", frequency="historical",
             quality="as-of imputation, gap flags", authorisation="research use", status="historical file"),
        dict(name="Weather and solar resource", type="irradiance, temperature", owner="NASA POWER",
             method="file import (public API download)", fields="GHI, air temperature", frequency="hourly / 15-min",
             quality="range and gap checks", authorisation="public", status="historical file"),
        dict(name="Electricity market prices", type="IEX day-ahead (P-DAM)", owner="IEX", method="file import",
             fields="15-min prices (internal), hourly means (published)", frequency="daily", quality="date match flagged",
             authorisation="IEX terms", status="historical file"),
        dict(name="Retail tariffs", type="tariff orders", owner="state commissions / DISCOMs", method="configuration",
             fields="slabs, ToD windows, demand charge, settlement", frequency="per order",
             quality="source and label per tariff", authorisation="public", status="configured"),
        dict(name="Rooftop inverters and batteries", type="telemetry and set-points", owner="customer / installer",
             method="vendor cloud API or Modbus/SunSpec gateway", fields="PV kW, SoC, power set-point",
             frequency="1-5 min", quality="range, staleness", authorisation="customer consent", status="mock adapter"),
        dict(name="EV chargers", type="charging sessions and profiles", owner="charge-point operator",
             method="OCPP 1.6 / 2.0.1 smart charging via CSMS", fields="session, kW limit profile", frequency="event",
             quality="acknowledgement, profile echo", authorisation="operator agreement", status="mock adapter"),
        dict(name="Building management systems", type="HVAC set-points and sequencing", owner="building owner",
             method="BACnet/IP or Modbus via an edge gateway", fields="zone temperatures, set-points, chiller status",
             frequency="1-5 min", quality="comfort-band monitor", authorisation="written operating authorisation",
             status="mock adapter"),
        dict(name="Industrial DCS / PLC (SCADA)", type="process schedules and auxiliary set-points", owner="plant",
             method="read-only OPC UA first; schedule hand-off to operators; control only with written authorisation",
             fields="silo/tank levels, mill status, production plan", frequency="1-15 min",
             quality="process-limit monitor", authorisation="plant safety approval", status="not connected"),
        dict(name="DISCOM / SLDC event exchange", type="demand-response events and reports", owner="DISCOM",
             method="OpenADR 2.0b (VTN/VEN)", fields="event window, target kW, reports", frequency="event",
             quality="signature, acknowledgement", authorisation="programme agreement", status="mock adapter"),
    ]
    return dict(registry=R, mode=AMI.MODE)


# ------------------------------------------------------------------------------------------------ Tomorrow + batch
@app.get("/api/v3/tomorrow/sites")
def tomorrow_sites():
    from . import tomorrow as T
    return dict(sites=[dict(id=k, name=v["name"], type=v["type"], pv=v["pv"], battery=v["battery"],
                            production=v.get("production"), equipment=T.site_equipment(k)) for k, v in T.SITES.items()],
                defaults=T.DEFAULTS, modes=T.MODES)


@app.post("/api/v3/tomorrow/{site_id}")
def tomorrow_plan(site_id: str, body: dict = Body(default={})):
    from . import tomorrow as T
    if site_id not in T.SITES:
        raise HTTPException(404, "unknown site")
    from . import integrated as IR
    try:
        return PA._j(IR._plan(site_id, body))          # same cache as the integrated run: one calculation
    except T.ScenarioError as e:
        raise HTTPException(422, str(e))


@app.get("/api/v3/batch/options")
def batch_options():
    from . import batch as BT, tomorrow as T
    return dict(sites={k: v["name"] for k, v in T.SITES.items()}, network_option=True,
                scenarios={k: dict(label=v["label"], sites=v.get("sites")) for k, v in BT.SCENARIOS.items()},
                modes=T.MODES)


@app.post("/api/v3/batch")
def batch_submit(body: dict = Body(default={})):
    from . import batch as BT
    try:
        job = BT.submit(body)
    except BT.BatchError as e:
        raise HTTPException(422, str(e))
    v = BT.view(job)
    v["duplicate"] = bool(job.get("duplicate"))
    return v


@app.get("/api/v3/batch")
def batch_list():
    from . import batch as BT
    return dict(batches=BT.listing())


@app.get("/api/v3/batch/{bid}")
def batch_get(bid: str):
    from . import batch as BT
    j = BT.get(bid)
    if j is None:
        raise HTTPException(404, "unknown batch")
    return PA._j(BT.view(j))


@app.post("/api/v3/batch/{bid}/retry")
def batch_retry(bid: str):
    from . import batch as BT
    try:
        return BT.view(BT.retry(bid))
    except KeyError:
        raise HTTPException(404, "unknown batch")
    except BT.BatchError as e:
        raise HTTPException(409, str(e))


@app.post("/api/v3/batch/{bid}/cancel")
def batch_cancel(bid: str):
    from . import batch as BT
    try:
        return BT.view(BT.cancel(bid))
    except KeyError:
        raise HTTPException(404, "unknown batch")
    except BT.BatchError as e:
        raise HTTPException(409, str(e))


@app.get("/api/v3/batch/{bid}/report")
def batch_report(bid: str):
    from fastapi.responses import PlainTextResponse
    from . import batch as BT
    try:
        md = BT.report(bid)
    except KeyError:
        raise HTTPException(404, "unknown batch")
    return PlainTextResponse(md, media_type="text/markdown",
                             headers={"Content-Disposition": f'attachment; filename="suryasetu_{bid}.md"'})


# ------------------------------------------------------------------------------------------------ integrated run (V3.1)
_RUN_LOCK = threading.Lock()


def _lite(r: dict, lite: bool):
    if not lite:
        return r
    r = dict(r)
    r["sites"] = {k: dict(financial=v["financial"], checks=v["checks"], weather=dict(label=v["weather"]["label"]),
                          site=v["site"], production=v.get("production"), scenario=v["scenario"])
                  for k, v in r["sites"].items()}
    return r


@app.get("/api/v3/run/options")
def run_options():
    from . import integrated as IR
    return PA._j(IR.options())


@app.get("/api/v3/run")
def run_active(lite: int = 0):
    from . import integrated as IR
    with _RUN_LOCK:
        return PA._j(_lite(IR.active(), bool(lite)))


@app.post("/api/v3/run")
def run_submit(body: dict = Body(default={}), lite: int = 0, activate: int = 1):
    from . import integrated as IR, tomorrow as T
    try:
        with _RUN_LOCK:
            return PA._j(_lite(IR.run(body, activate=bool(activate)), bool(lite)))
    except (IR.RunError, T.ScenarioError) as e:
        raise HTTPException(422, str(e))


@app.get("/api/v3/hierarchy")
def hierarchy():
    from . import integrated as IR
    return dict(entities=IR.HIERARCHY, levels=["SLDC", "DISCOM", "circle", "division", "primary substation", "feeder",
                                               "distribution transformer / HT connection", "consumer connection", "site",
                                               "meter / asset"])


@app.get("/api/v3/neighbourhood/homes")
def neighbourhood_homes(dt: str = "DT-01"):
    """Households with a controllable device (modelled devices only), for the decision editor."""
    from . import integrated as IR, neighbourhood as N
    if dt not in N.RES_DTS:
        raise HTTPException(404, "unknown transformer")
    r = IR.active()
    homes = (r.get("discom") or {}).get("connected_customers") or {}
    try:
        elig = [h["home"] for h in N.eligible_homes() if h["dt"] == dt]
    except N.NeighbourhoodUnavailable:
        raise HTTPException(503, "network data not downloaded: run run_v3.bat or data\\fetch_data.ps1")
    return dict(dt=dt, eligible_homes=elig, enrolled=homes.get(dt, []), run_id=r["run_id"])


@app.get("/api/v3/runs")
def run_list():
    from . import integrated as IR
    return dict(runs=IR.listing())


@app.get("/api/v3/run/{rid}")
def run_get(rid: str, lite: int = 0):
    from . import integrated as IR
    try:
        return PA._j(_lite(IR.load(rid), bool(lite)))
    except IR.RunError as e:
        raise HTTPException(422, str(e))
    except FileNotFoundError:
        raise HTTPException(404, "unknown run")


@app.post("/api/v3/run/{rid}/activate")
def run_activate(rid: str):
    from . import integrated as IR
    try:
        r = IR.load(rid)
    except IR.RunError as e:
        raise HTTPException(422, str(e))
    except FileNotFoundError:
        raise HTTPException(404, "unknown run")
    if r.get("version") != "3.2":
        raise HTTPException(409, "this run was made by an earlier version; recalculate to use it")
    IR.save(r, activate=True)
    return dict(run_id=rid, active=True)


@app.exception_handler(FileNotFoundError)
def _missing_data(request, exc):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=503, content=dict(detail="Public data not downloaded on this computer. Windows: "
                        "double-click run_v3.bat (it downloads the data) or run data\\fetch_data.ps1; Linux/macOS: "
                        "bash data/fetch_data.sh. Missing file: " + Path(str(exc.filename or "")).name))


app.router.routes.extend([r for r in FS.app.router.routes
                          if getattr(r, "path", "") not in ("/", "/app/{name}", "/docs", "/redoc", "/openapi.json",
                                                            "/docs/oauth2-redirect")])
app.router.routes.extend([r for r in PA.app.router.routes
                          if getattr(r, "path", "") not in ("/", "/docs", "/redoc", "/openapi.json",
                                                            "/docs/oauth2-redirect")])
for h in PA.app.exception_handlers.items():
    app.add_exception_handler(*h)


def main():
    import argparse
    import uvicorn
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8097)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    try:
        FS.ctx()
    except FileNotFoundError as e:
        print("NOTE: public data is not downloaded (" + Path(str(e.filename)).name + "). The network, planner, market "
              "and city pages need it: run data\\fetch_data.ps1 (Windows) or bash data/fetch_data.sh. Tomorrow's "
              "Energy Plan, facility models and batch runs work without it.")
    PA.get_db()
    print(f"SuryaSetu: http://{a.host}:{a.port}")
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
