"""
Local web server for the SuryaSetu full-site demonstrator (FastAPI, already used by suryasetu/api.py).

    python tools/fullsite_serve.py            # http://127.0.0.1:8095
    (or) uvicorn suryasetu.experiments.fullsite.server:app --port 8095

Every POST /api/run executes the real backend (engine.run -> Stage 11E simultaneous LP) for the submitted
configuration; the page only displays what the backend returns. Runs are stored in memory and under
results/full_site_demo/runs/<run id>/ (git-ignored), keyed by the configuration hash, so each displayed result is
traceable to its configuration.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse

from . import STATUS
from . import engine as EN
from . import impact as IM
from . import pitch as PI
from . import replay4417 as R4
from . import studio as ST

ROOT = Path(__file__).resolve().parents[3]
WEB = ROOT / "web" / "fullsite"
APP = ROOT / "web" / "suryasetu"
RUNS = ROOT / "results" / "full_site_demo" / "runs"
app = FastAPI(title="SuryaSetu product website (operations, planner, evidence)", version="2.0")
_lock = threading.RLock()
# public_safe: withhold single-household series and bills (one real CEEW meter; privacy courtesy)
_state = dict(ctx=None, runs={}, public_safe=False)
STATIC_TYPES = {".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml"}


def ctx():
    if _state["ctx"] is None:
        with _lock:
            if _state["ctx"] is None:
                _state["ctx"] = EN.Context()
    return _state["ctx"]


@app.get("/", response_class=HTMLResponse)
def index():
    """The SuryaSetu product website: operations, flexibility planner, verification and evidence."""
    return (APP / "index.html").read_text(encoding="utf-8")


@app.get("/legacy", response_class=HTMLResponse)
def legacy():
    """The earlier five-step full-site demonstrator page (kept unchanged)."""
    return (WEB / "index.html").read_text(encoding="utf-8")


@app.get("/app/{name}")
def app_static(name: str):
    f = (APP / name).resolve()
    if f.parent != APP.resolve() or not f.is_file() or f.suffix not in STATIC_TYPES:
        raise HTTPException(404, "not found")
    return FileResponse(f, media_type=STATIC_TYPES[f.suffix])


@app.get("/api/datasets")
def datasets():
    """The two demonstrator contexts. They share no population, date, transformer or price day and are never merged."""
    reg = ctx().registry
    res = reg["segments"]["residential"]
    return dict(public_safe=_state["public_safe"], datasets=[
        R4.summary(),
        dict(id="fullsite", title="Full-site planning network — synthetic distribution system",
             homes=res["homes_total"], eligible_homes=res["eligible_homes"], real_meters=84,
             reference_date="2020-06-20", price_date="2025-06-20", kind="LIVE BACKEND (joint LP per run)",
             interactive=True,
             capabilities=["overview", "transformer / asset loading (no thermal model)", "customer (aggregate only)",
                           "DISCOM network console", "field suggestions (rule-based)", "planner", "strategy comparison"])],
        rule="Never combined: DT #4417 (251 homes, 19 Jun 2020) and the full-site network (408 homes, 20 Jun 2020) "
             "are separate demonstrators.")


@app.get("/api/dt4417")
def dt4417():
    return R4.load(public_safe=_state["public_safe"])


@app.get("/static/chart.umd.js")
def chartjs():
    return FileResponse(ROOT / "dashboard" / "vendor" / "chart.umd.js", media_type="application/javascript")


@app.get("/api/registry")
def get_registry():
    c = ctx()
    return EN.public(dict(registry=c.registry, presets=EN.PRESETS, preset_label=EN.PRESET_LABEL,
                          objectives=EN.OBJECTIVES, prices={k: c.price_meta[k] for k in EN.PRICES},
                          windows={k: v[2] for k, v in EN.WIN.items()}, status=STATUS))


@app.get("/api/presets")
def get_presets():
    return dict(presets=EN.PRESETS, label=EN.PRESET_LABEL)


@app.post("/api/run")
def post_run(cfg: dict):
    try:
        cfg = EN.validate(cfg)
        EN.scaled_limits(ctx(), cfg)                    # rejects an unknown network scope before any solve
    except EN.ConfigError as e:
        raise HTTPException(422, str(e))
    rid = EN.config_hash(cfg)
    if rid in _state["runs"]:
        return _state["runs"][rid]
    return _execute(cfg, rid)


def _execute(cfg, rid):
    t0 = time.time()
    with _lock:
        out = EN.public(EN.run(ctx(), cfg))
    out["run_id"] = rid
    out["dataset"] = "fullsite"
    for a in out["field_alerts"]:
        a["run_ref"] = rid
    out["completed_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    d = RUNS / rid
    d.mkdir(parents=True, exist_ok=True)
    (d / "config.json").write_text(json.dumps(cfg, indent=1, sort_keys=True), encoding="utf-8")
    out["stages"].append(dict(stage=f"result saved to results/full_site_demo/runs/{rid}/", ended_s=round(time.time() - t0, 3)))
    (d / "result.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    _state["runs"][rid] = out
    return out


def _run_cached(cfg):
    cfg = EN.validate(cfg)
    rid = EN.config_hash(cfg)
    return _state["runs"].get(rid) or _execute(cfg, rid)


@app.post("/api/strategies")
def strategies(cfg: dict):
    """Investment comparison: reference, flexibility alone, BESS alone, flexibility + BESS. Each strategy is its own
    joint LP on the same network, day, price, objective and PV; nothing is added across runs."""
    try:
        cfgs = EN.strategy_configs(cfg)
    except EN.ConfigError as e:
        raise HTTPException(422, str(e))
    out = {}
    for code, c in cfgs.items():
        o = _run_cached(c)
        out[code] = dict(run_id=o["run_id"], name=o["config"]["name"], summary=EN.summary_row(o),
                         bess=o["pv_bess"]["bess"], players=o["players"],
                         economics={k: o["economics"][k] for k in ("modelled_procurement_cost_reduction_rs",
                                    "procurement_cost_unmanaged_rs", "procurement_cost_optimised_rs",
                                    "bess_throughput_wear_rs", "bess_annualised_rs_day_eq",
                                    "residential_programme_rs_day_eq", "facility_programme_cost")},
                         perspectives=o["economics"]["perspectives"], network=dict(
                             overloaded=o["network"]["overloaded"], zero_margin=o["network"]["zero_margin"],
                             total_overload_kwh=o["network"]["total_overload_kwh"]),
                         energy={k: o["energy"][k] for k in ("evening_peak_optimised_kw", "day_peak_optimised_kw",
                                 "daytime_peak_optimised_kw", "shifted_kwh", "net_daily_change_kwh",
                                 "rebound_outside_evening_kw")},
                         customers=o["customers"]["household_bills"] if isinstance(o["customers"]["household_bills"], str)
                         else {k: {x: v[x] for x in ("worse_off", "better_off", "homes_with_devices", "mean")}
                               for k, v in o["customers"]["household_bills"].items()})
    for code, v in out.items():
        rel = ST.reliability(ctx(), _get(v["run_id"]))
        v["restoration_tie12_hospital_first"] = rel["tie_transfer"]["DT-H1 only (hospital first)"]["optimised"]["feasible"]
        v["network_feasible"] = v["network"]["total_overload_kwh"] <= 1e-3
    feas = [k for k, v in out.items() if v["network_feasible"]]
    best = max(feas, key=lambda k: out[k]["perspectives"]["society_resource_upper_bound_rs_day_eq"]) if feas else None
    least = dict(code=best, rule="among strategies with no network overload, the highest society result (upper bound; "
                                 "facility programme costs not computed, reinforcement not compared)",
                 note=None if best else "No strategy meets every network limit under this configuration.")
    red = {k: v["summary"]["modelled_procurement_cost_reduction_rs"] for k, v in out.items()}
    interaction = dict(value_rs=red["C"] - red["A"] - red["B"] + red["REF"],
                       note="C minus (A + B) from separate joint runs: positive = complementary, negative = the two "
                            "compete for the same value. Each strategy is solved on its own; nothing is added.")
    return dict(strategies=out, interaction=interaction, reinforcement=EN.REINFORCEMENT, least_cost_feasible=least,
                lifecycle="NOT_COMPUTED: facility programme costs, reinforcement costs and a representative year are "
                          "missing; only daily-equivalent BESS and residential programme costs exist.",
                basis="Same synthetic network, load day (2020-06-20), price basis, objective and PV for all strategies.")


@app.get("/api/evidence")
def evidence():
    man = ROOT / "results" / "full_site_demo" / "manifest.json"
    return dict(fullsite_manifest=json.loads(man.read_text(encoding="utf-8")) if man.exists() else None,
                field_rules=EN.FIELD_RULES, public_safe=_state["public_safe"],
                dt4417_source=dict(file="results/p_demo.json", commit=R4.SOURCE_COMMIT))


@app.get("/api/runs")
def list_runs():
    return [dict(run_id=k, name=v["config"]["name"], price=v["config"]["price"], objective=v["config"]["objective"],
                 completed_at=v.get("completed_at")) for k, v in _state["runs"].items()]


def _get(rid):
    if rid not in _state["runs"]:
        f = RUNS / rid / "result.json"                      # runs stored by an earlier server process
        if not (len(rid) == 16 and all(c in "0123456789abcdef" for c in rid) and f.is_file()):
            raise HTTPException(404, "unknown run")
        _state["runs"][rid] = json.loads(f.read_text(encoding="utf-8"))
    return _state["runs"][rid]


@app.get("/api/runs/{rid}")
def get_run(rid: str):
    return _get(rid)


@app.get("/api/runs/{rid}/download/{kind}")
def download(rid: str, kind: str):
    out = _get(rid)
    name = f"suryasetu_{rid}"
    if kind == "json":
        return PlainTextResponse(json.dumps(out, indent=1), media_type="application/json",
                                 headers={"Content-Disposition": f'attachment; filename="{name}.json"'})
    if kind == "csv":
        return PlainTextResponse(EN.intervals_csv(out), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="{name}_intervals.csv"'})
    if kind == "summary":
        return PlainTextResponse(EN.rows_csv([EN.summary_row(out)]), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="{name}_summary.csv"'})
    if kind == "scenario_report":
        i, src = _intensity()
        txt = ST.scenario_report(out, ST.market(ctx(), out), ST.reliability(ctx(), out), IM.fullsite(out, i, src),
                                 FULLSITE_LIMITATIONS)
        return PlainTextResponse(txt, media_type="text/markdown",
                                 headers={"Content-Disposition": f'attachment; filename="{name}_scenario_report.md"'})
    if kind == "report":
        return PlainTextResponse(EN.report_md(out), media_type="text/markdown",
                                 headers={"Content-Disposition": f'attachment; filename="{name}_report.md"'})
    raise HTTPException(404, "kind must be json, csv, summary, report or scenario_report")


@app.get("/api/compare")
def compare(ids: str):
    rows = [EN.summary_row(_get(i)) for i in ids.split(",") if i]
    return dict(rows=rows)


@app.get("/api/compare.csv")
def compare_csv(ids: str):
    rows = [EN.summary_row(_get(i)) for i in ids.split(",") if i]
    return PlainTextResponse(EN.rows_csv(rows), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="suryasetu_comparison.csv"'})


FULLSITE_LIMITATIONS = [
    "One reference day: load 20 Jun 2020 with IEX prices of 20 Jun 2025 (non-contemporaneous).",
    "Perfect-foresight planning: no forecast error, no intraday re-planning.",
    "Synthetic facilities, network and BESS (representative system; not an actual TPDDL network).",
    "Participation values are ASSUMED SCENARIO inputs; no consent, willingness or empirical availability.",
    "No actual device or utility control; every plan is a simulation / recommendation.",
    "Active-power capacity proxy only: no AC power flow, voltage, reactive power, phase balance or protection.",
    "No emergency restoration feasibility check (Stage 11E finding F01).",
    "Facility programme costs NOT_COMPUTED and incentives NOT_MODELLED: society and DISCOM views are upper bounds.",
    "No representative-year commercial validation: no annual, NPV, IRR, BCR or payback figures.",
    "408 homes are modelled from 84 real CEEW meter profiles repeated across households; 480 counts devices.",
    "No transformer thermal model and no forecast in the full-site network."]

# Integration modules that exist in the repository, with an honest status. A generated message or an API shape is
# not a physical-device integration.
PROTOCOLS = [
    dict(name="DLMS/COSEM (IS 15959 / IS 16444) block load profile", module="suryasetu/dlms.py",
         artefact="results/p_demo.json (lake summary)", status="SIMULATED METER",
         detail="A simulated meter serves real CEEW readings as GET.response PDUs; the gateway decodes and "
                "quality-checks them. No physical meter or head-end has been read."),
    dict(name="OpenADR 2.0b (VTN ↔ VEN)", module="suryasetu/openadr.py, tools/openadr_live.py",
         artefact="results/openadr_live_log.json", status="LOCAL SOFTWARE EXCHANGE",
         detail="A local openleadr VTN and VEN exchanged the event and report on one machine, signatures disabled. "
                "No DISCOM or SLDC system was connected; not certified."),
    dict(name="OCPP 1.6J smart charging", module="suryasetu/ocpp.py", artefact="results/ocpp_profiles.json",
         status="MESSAGES GENERATED", detail="TxDefaultProfile (SetChargingProfile.req) messages are generated from "
                                             "EV plans. No central system or charger was used."),
    dict(name="MQTT edge gateway and ESP32 relay", module="suryasetu/edge.py, firmware/relay_esp32/",
         artefact="firmware/README.md", status="CODE ONLY (host-compiled)",
         detail="Gateway logic and firmware exist; the firmware is compiled against stubs and has not been bench-tested "
                "or connected to a household load in this repository."),
    dict(name="DERMS / ADMS REST API (DER groups)", module="suryasetu/api.py", artefact="results/openapi.json",
         status="API SHAPE (serves recorded runs)", detail="FastAPI endpoints for forecast, flexibility, dispatch and "
                                                            "M&V of the recorded DT #4417 run. No ADMS/DERMS integration."),
    dict(name="Consent-tagged data lake", module="suryasetu/lake.py, suryasetu/consent.py",
         artefact="results/p_demo.json (lake.access_log)", status="SOFTWARE MODEL",
         detail="Pseudonymous household keys, purpose-limited reads and an access log, exercised in simulation."),
    dict(name="Full-site planner API", module="suryasetu/experiments/fullsite/server.py",
         artefact="POST /api/run", status="LOCAL BACKEND (this website)",
         detail="Runs the Stage 11E joint LP for a configuration. Results are simulations; nothing is sent to an asset.")]


@app.get("/api/limitations")
def limitations():
    reg = ctx().registry
    return dict(fullsite=FULLSITE_LIMITATIONS, fullsite_not_modelled=reg["not_modelled"],
                dt4417=R4.load(public_safe=True)["limitations"])


@app.get("/api/protocols")
def protocols():
    return [dict(p, artefact_present=(ROOT / p["artefact"].split(" ")[0]).exists()
                 if p["artefact"].startswith(("results/", "firmware/")) else None) for p in PROTOCOLS]


_INT = {}


def _intensity():
    """Grid-India 15-min average generation-mix intensity for 20 Jun (same calendar date, Grid-India year 2025-26)."""
    if "v" not in _INT:
        try:
            from suryasetu import gridfeeds as GF
            _INT["v"] = (GF.intensity_for(6, 20), "Grid-India 15-min generation mix, 20 Jun 2026 (same calendar date as "
                         "the 2020 load day) × ASSUMED per-source factors (suryasetu.gridfeeds)") if GF.available() else (None, None)
        except Exception:                                                     # noqa: BLE001
            _INT["v"] = (None, None)
    return _INT["v"]


def _run_or_default(run):
    if run:
        return _get(run)
    return _run_cached(EN.PRESETS["base_mixed"])


@app.get("/api/impact")
def impact(dataset: str = "fullsite", run: str | None = None, scen: str = "suryasetu"):
    """Canonical Impact & Performance view for one dataset (never both)."""
    if dataset == "dt4417":
        if scen not in R4.SCEN or scen == "baseline":
            raise HTTPException(422, "scen must be suryasetu, offline or battery")
        return IM.dt4417(scen, public_safe=_state["public_safe"])
    if dataset != "fullsite":
        raise HTTPException(422, "dataset must be dt4417 or fullsite")
    i, src = _intensity()
    return IM.fullsite(_run_or_default(run), i, src)


def price_context():
    v = R4.load(public_safe=True)
    h = v["series"]["price_rs_kwh_hourly"]
    ev, mid = sum(h[72:92]) / 20, sum(h[40:60]) / 20
    data = json.loads((ROOT / "results" / "p_data.json").read_text(encoding="utf-8"))
    return dict(day_spread=ev - mid, day="2025-06-19 (IEX DAM, hourly means; evening 18–23 minus midday 10–15)",
                annual={y: d["spread_mean"] for y, d in data["iex"]["years"].items()},
                annual_note="IEX DAM yearly mean of the daily evening − solar-hours spread (results/p_data.json)")


@app.get("/api/impact/slide9")
def impact_slide9():
    """Slide 9 told by the prototype: one transformer (DT #4417 year replay), the 10-transformer pilot and the deck's
    national scale, each beside the deck's figure. Aggregated replay results; no customer data."""
    return PI.slide9()


@app.get("/api/pitch")
def pitch(run: str | None = None):
    bc = PI.derived_business_case()
    i, src = _intensity()
    fs = IM.fullsite(_run_or_default(run), i, src)
    dt = IM.dt4417("suryasetu", public_safe=True)
    pilot = json.loads((ROOT / "results" / "p_pilot.json").read_text(encoding="utf-8"))["total"]
    pilot = {k: pilot[k] for k in ("dts", "homes", "overloaded_without", "overloaded_with", "peak_cut_kw")}
    sp = price_context()
    return dict(deck=dict(file=str(PI.DECK.relative_to(ROOT)), sha256=PI.deck_sha256(), slides=len(PI.deck_text())),
                labels=dict(business=PI.LABEL, national=PI.NATIONAL_LABEL, context=PI.CONTEXT_LABEL),
                business=[dict(key=k, label=l, value=v, unit=u, slide=s, quote=q) for k, l, v, u, s, q in PI.BUSINESS],
                national=[dict(key=k, label=l, value=v, unit=u, slide=s, quote=q) for k, l, v, u, s, q in PI.NATIONAL],
                context=[dict(text=t, slide=s, figure=f, date=d, source=src_) for t, s, f, d, src_ in PI.CONTEXT],
                derived=bc, derived_national=PI.derived_national(bc), quote_check=PI.verify(),
                layers=dict(
                    pitch=dict(homes=150, flex_kw=bc["theoretical_flex_kw"], kwh_day=bc["energy_kwh_day"],
                               peak_cut_pct=bc["peak_cut_pct"], gross_rs_year=bc["gross_rs_year"],
                               payback_months=bc["payback_months"], co2_mt=3, label="HISTORICAL ASSUMPTIONS"),
                    dt4417=dict(energy=dt["energy"], network=dt["network"], economics=dt["economics"]["procurement"],
                                carbon=dt["carbon"]["time_specific"], label="RECORDED REPLAY, SIMULATED INTERVENTION",
                                homes=251, date="2020-06-19", price_date="2025-06-19"),
                    fullsite=dict(run_id=fs["run_id"], run_name=fs["run_name"], energy=fs["energy"], network=fs["network"],
                                  economics=fs["economics"]["procurement"],
                                  society=fs["economics"]["society_discom_waterfall"], carbon=fs["carbon"]["average"],
                                  label="REPRESENTATIVE SYNTHETIC NETWORK SIMULATION", homes=408, eligible=234,
                                  date="2020-06-20", price_date="2025-06-20")),
                claims=PI.claims(bc, PI.derived_national(bc), dt, fs, pilot, sp), status_rules=PI.STATUS_RULES,
                evidence_types=PI.EVIDENCE_TYPES, price_context=sp, pilot=pilot)


# ================================================================================================= studio
@app.get("/api/city/layout")
def city_layout():
    return ST.layout(ctx())


@app.get("/api/asset/{aid}")
def asset(aid: str, run: str | None = None):
    try:
        return ST.asset_detail(ctx(), _get(run) if run else None, aid)
    except KeyError:
        raise HTTPException(404, "unknown asset")


@app.get("/api/market")
def market(run: str):
    return ST.market(ctx(), _get(run))


@app.get("/api/reliability")
def reliability(run: str):
    return ST.reliability(ctx(), _get(run))


@app.get("/api/explain")
def explain(run: str, q: str):
    o = _get(run)
    i, src = _intensity()
    try:
        return ST.explain(o, q, IM.fullsite(o, i, src), ST.market(ctx(), o))
    except KeyError:
        raise HTTPException(422, f"q must be one of {list(ST.QUESTIONS)}")


@app.get("/api/formulation")
def formulation():
    return dict(ST.FORMULATION, questions=ST.QUESTIONS, trading_needs=ST.TRADING_NEEDS,
                fixed=dict(site="Full-site planning network (the only network the optimiser runs on)",
                           horizon="one reference day, 96 × 15-min blocks (2020-06-20 load)",
                           bess=dict(energy_kwh=600, power_kw=250, eff_charge=0.95, eff_discharge=0.95, soc="10–90 %",
                                     terminal="SoC ≥ start", wear_rs_kwh=ctx().wear,
                                     note="fixed ASSUMED parameters; only power availability is configurable")),
                network_limit_options=sorted(ctx().lims))


# ================================================================ Stage 12: renewable energy & market opportunity
# Additive endpoints. They re-evaluate a stored run's configuration (suryasetu.experiments.remarket) and never change
# the engine, its runs or any earlier result.
from fastapi import Request  # noqa: E402

from suryasetu.experiments.remarket import adoption as RA  # noqa: E402
from suryasetu.experiments.remarket import flexbess as RF  # noqa: E402
from suryasetu.experiments.remarket import ledger as RL  # noqa: E402
from suryasetu.experiments.remarket import sources as RS  # noqa: E402

_raw_cache: dict = {}


def _raw(cfg):
    cfg = EN.validate(cfg)
    h = EN.config_hash(cfg)
    with _lock:
        if h not in _raw_cache:
            if len(_raw_cache) > 24:
                _raw_cache.pop(next(iter(_raw_cache)))
            _raw_cache[h] = RL.solve_raw(ctx(), cfg)
        return _raw_cache[h]


def _params(request: Request, keys):
    q = {k: v for k, v in request.query_params.items() if k in keys}
    if "allow_sale" in q:
        q["allow_sale"] = q["allow_sale"] in ("1", "true", "True", "yes")
    return q


def _portfolio(request: Request):
    try:
        return RL.portfolio(_params(request, RL.PORTFOLIO_DEFAULT))
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/api/re/national")
def re_national():
    """Level A context, source register, data-readiness matrix and market rules (no city simulation involved)."""
    return EN.public(dict(national=RS.national_context(), register=RS.register(), readiness=RS.readiness(),
                          market_rules=RS.MARKET_RULES, energy_kinds=RL.ENERGY_KINDS,
                          portfolio_default=RL.PORTFOLIO_DEFAULT, portfolio_label=RL.PORTFOLIO_LABEL))


@app.get("/api/re/absorption")
def re_absorption(request: Request, run: str | None = None):
    o = _run_or_default(run)
    p = _portfolio(request)
    out = RL.absorption(_raw(o["config"]), p)
    out["run_id"] = o["run_id"]
    return EN.public(out)


@app.get("/api/re/procurement")
def re_procurement(request: Request, run: str | None = None):
    o = _run_or_default(run)
    p = _portfolio(request)
    out = RL.procurement(_raw(o["config"]), ctx(), p)
    out["benefit"]["engine_all_energy_at_run_price_rs"] = o["economics"]["modelled_procurement_cost_reduction_rs"]
    out["benefit"]["engine_price_basis"] = o["config"]["price"]
    out["run_id"] = o["run_id"]
    return EN.public(out)


@app.get("/api/re/risk")
def re_risk(request: Request, run: str | None = None):
    o = _run_or_default(run)
    p = _portfolio(request)
    out = RL.non_delivery(_raw(o["config"]), ctx(), p)
    out["run_id"] = o["run_id"]
    return EN.public(out)


@app.post("/api/re/flexbess")
def re_flexbess(body: dict):
    cfg = body.get("config") or EN.PRESETS["base_mixed"]
    try:
        p = RL.portfolio(body.get("portfolio"))
        cfgs = RF.configs(cfg)
    except (ValueError, EN.ConfigError) as e:
        raise HTTPException(422, str(e))
    runs = {code: _run_cached(c) for code, c in cfgs.items()}
    return EN.public(RF.compare(ctx(), cfg, runs, p))


@app.get("/api/re/adoption")
def re_adoption(request: Request, run: str | None = None, scen: str = "R100"):
    o = _run_or_default(run)
    p = _portfolio(request)
    nd = RL.non_delivery(_raw(o["config"]), ctx(), p)
    row = next((r for r in nd["scenarios"] if r["code"] == scen), None)
    if row is None:
        raise HTTPException(422, f"scen must be one of {[r['code'] for r in nd['scenarios']]}")
    seg = o["segments"]
    enrolled_kw = sum(v["participation"].get("participating_max_down_kw", 0.0) for k, v in seg.items()
                      if isinstance(v, dict) and k not in ("residential", "bess", "pv") and "participation" in v)
    bess_only = next(r for r in nd["scenarios"] if r["code"] == "R0")["procurement"]["benefit_vs_baseline_rs"]
    prog = o["economics"]["residential_programme_rs_day_eq"]
    try:
        b = RA.budget(row, prog, enrolled_kw, _params(request, RA.INCENTIVE_DEFAULT), bess_only_rs=bess_only,
                      network_change_kwh=row["network"]["change_vs_baseline_kwh"])
    except ValueError as e:
        raise HTTPException(422, str(e))
    return EN.public(dict(run_id=o["run_id"], scenario=scen, budget=b, funnel=RA.funnel(o, row),
                          content=RA.content(), scenarios=[r["code"] for r in nd["scenarios"]],
                          budgets_all={r["code"]: RA.budget(r, prog, enrolled_kw, _params(request, RA.INCENTIVE_DEFAULT),
                                                            bess_only_rs=bess_only,
                                                            network_change_kwh=r["network"]["change_vs_baseline_kwh"])
                                       for r in nd["scenarios"]}))


# ================================================================ Stage 13: customer-led flexibility, feasible plans
# Additive endpoints. Customer decisions are run configuration (customer_decisions) re-optimised by the engine.
import json as _json  # noqa: E402

from suryasetu.experiments.stage13 import household as HH  # noqa: E402

DIAG_FILE = ROOT / "results/stage13/feasibility_diagnostic.json"
_nd_cache: dict = {}


def _nd(o, p=None):
    p = RL.portfolio(p)
    key = (o["run_id"], _json.dumps(p, sort_keys=True))
    with _lock:
        if key not in _nd_cache:
            if len(_nd_cache) > 24:
                _nd_cache.pop(next(iter(_nd_cache)))
            _nd_cache[key] = RL.non_delivery(_raw(o["config"]), ctx(), p)
        return _nd_cache[key]


def _budget(o, nd, scen, params=None):
    row = next((r for r in nd["scenarios"] if r["code"] == scen), None)
    if row is None:
        raise HTTPException(422, f"scen must be one of {[r['code'] for r in nd['scenarios']]}")
    seg = o["segments"]
    enrolled_kw = sum(v["participation"].get("participating_max_down_kw", 0.0) for k, v in seg.items()
                      if isinstance(v, dict) and k not in ("residential", "bess", "pv") and "participation" in v)
    bess_only = next(r for r in nd["scenarios"] if r["code"] == "R0")["procurement"]["benefit_vs_baseline_rs"]
    b = RA.budget(row, o["economics"]["residential_programme_rs_day_eq"], enrolled_kw, params,
                  bess_only_rs=bess_only, network_change_kwh=row["network"]["change_vs_baseline_kwh"])
    return row, b


@app.get("/api/stage13/diagnostic")
def stage13_diagnostic():
    if not DIAG_FILE.exists():
        raise HTTPException(404, "run: python -m suryasetu.experiments.stage13.diagnose")
    return _json.loads(DIAG_FILE.read_text(encoding="utf-8"))


@app.get("/api/stage13/demo")
def stage13_demo():
    return EN.public(dict(config=EN.validate(HH.DEMO), note=HH.DEMO_NOTE, household=HH.HOUSEHOLD,
                          modes=EN.MODES, decisions=EN.DECISIONS))


@app.get("/api/household")
def household(run: str | None = None, scen: str = "R100"):
    """Customer-app payload for the modelled household, from the active run plus a backend preview with her devices
    accepted (the recommendation). Whole-home series and bills are withheld (CEEW base load)."""
    o = _run_or_default(run)
    raw = _raw(o["config"])
    dec = HH.decisions_for(o["config"])
    kinds = [d["kind"] for d in HH.devices_of(ctx())]
    prev_cfg = HH.with_decisions(o["config"], {k: (dict(decision=dec[k]["decision"], window=dec[k]["window"])
                                                   if dec.get(k, {}).get("decision") == "other_window"
                                                   else dict(decision="accept")) for k in kinds})
    prev = _raw(prev_cfg)
    v = HH.view(ctx(), raw, prev, o)
    nd = _nd(o)
    row, b = _budget(o, nd, scen)
    v["reward"] = HH.reward(raw, row, b)
    v["programme"] = dict(scenario=scen, verified_kwh=b["verified_kwh"], paid_rs=b["payments"]["paid_rs"],
                          budget_cap_rs=b["budget_cap_rs"], net_system_value_rs=b["net_system_value_rs"],
                          programme_cost_rs=b["costs"]["programme_operating_rs"], network_flag=b["network_flag"],
                          value_scope=b["value_scope"])
    v["scenarios"] = [r["code"] for r in nd["scenarios"]]
    v["plan"] = o.get("plan")
    v["config"] = o["config"]
    return EN.public(v)


@app.get("/api/discom")
def discom(run: str | None = None, scen: str = "R100"):
    """DISCOM view of one run: demand, participation, confirmed vs delivered flexibility, revised procurement,
    headroom, constraints, BESS support and market adjustment."""
    o = _run_or_default(run)
    raw = _raw(o["config"])
    nd = _nd(o)
    row, b = _budget(o, nd, scen)
    proc = RL.procurement(raw, ctx())
    lims = raw["lims"]
    flows = raw["res"]["flows"]
    head = {a: dict(limit_kw=float(L), min_headroom_kw=float(L - max(abs(float(x)) for x in flows[a])),
                    peak_kw=float(max(abs(float(x)) for x in flows[a]))) for a, L in lims.items()}
    seg = o["segments"]
    res_p = seg["residential"]["participation"]
    bess = o["pv_bess"]["bess"]
    return EN.public(dict(
        run_id=o["run_id"], scenario=scen, plan_status=(o.get("plan") or {}).get("status"),
        demand=dict(unmanaged_kwh=proc["markets"]["baseline"]["drawal_kwh"],
                    expected_kwh=proc["markets"]["case"]["forecast_kwh"],
                    evening_peak_unmanaged_kw=o["energy"]["evening_peak_unmanaged_kw"],
                    evening_peak_planned_kw=o["energy"]["evening_peak_optimised_kw"],
                    evening_peak_scenario_kw=row["evening_peak_kw"]["actual"]),
        participation=dict(eligible_homes=res_p.get("eligible_homes"), enrolled_homes=res_p.get("enrolled_homes"),
                           enrolled_devices=res_p.get("enrolled_devices"),
                           customer_decisions=res_p.get("customer_decisions"),
                           facilities={k: v["participation"].get("share_pct") for k, v in seg.items()
                                       if k not in ("residential", "pv", "bess") and isinstance(v, dict)}),
        flexibility=dict(recommended_kwh=row["evening_reduction_kwh"]["recommended"],
                         confirmed_kwh=row["evening_reduction_kwh"]["confirmed"],
                         delivered_kwh=row["evening_reduction_kwh"]["delivered"],
                         verified_kwh=row["evening_reduction_kwh"]["verified"], non_delivery_kwh=row["non_delivery_kwh"]),
        procurement=dict(planned=dict(dam=proc["markets"]["case"]["dam_kwh"], gdam=proc["markets"]["case"]["gdam_kwh"]),
                         scenario=row["procurement"], benefit_planned_rs=proc["benefit"]["rs"]),
        headroom=head, constraints=row["network"],
        bess=dict(discharge_kwh=bess.get("discharge_kwh"), charge_kwh=bess.get("charge_kwh"),
                  note="BESS-1 is at PF-1: it supports PF-1 / SS-1, not FDR-01"),
        backup=dict(rtm_buy_kwh=row["procurement"]["rtm_buy_kwh"], rtm_cost_rs=row["procurement"]["rtm_cost_rs"],
                    unresolved_kwh=row["procurement"]["unresolved_kwh"],
                    note="RTM volume at the historical price is ASSUMED available; no reserve capacity is invented"),
        incentive=dict(paid_rs=b["payments"]["paid_rs"], net_system_value_rs=b["net_system_value_rs"])))
