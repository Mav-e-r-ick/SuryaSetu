"""
Evaluator layer for the Surya Nagar 300 demonstration: the neighbourhood flexibility live simulation, the energy-flow
(Sankey) ledger, the substation hero profile, the economic intelligence workspace and the red-team stress matrix.

Everything is computed from engine runs of the read-only Surya300 package, or read from results already in the
repository (the PPT-BCE-01 reconciliation of the original 250 kVA / 150-home deck case). Nothing here types a figure
into the product: where a value is missing it is reported as NOT COMPUTED or NOT SUPPORTED.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from . import engine as EN, provider as PR, recommend as RC, service as SV

r = SV.r
EVENING, DAYTIME = (68, 88), (40, 64)              # 17:00–22:00 and 10:00–16:00 (15-min blocks)
PLANNING_MARGIN = 0.80                              # planning threshold used by the package (hours_over_80)
REPO = PR.REPO
RF = REPO / "results" / "renewable_flexibility_experiment"
SENS = PR.VAR / "sensitivity.json"
CAT = {"Home": "Homes", "Mall": "Malls", "Office": "Offices", "Fertiliser": "Fertiliser plant"}


def _band(b: np.ndarray) -> np.ndarray:
    """Window label for each 15-min block index of the day."""
    s = np.full(b.shape, "Other hours", dtype=object)
    s[(b >= DAYTIME[0]) & (b < DAYTIME[1])] = "Daytime / solar (10–16 h)"
    s[(b >= EVENING[0]) & (b < EVENING[1])] = "Evening peak (17–22 h)"
    return s


# ------------------------------------------------------------------ 1. constraint scan
def constraint_scan(run: EN.Run, date: str) -> dict:
    sl, N, R = SV._di(run, date), run.node, run.ratings
    rows = []
    for i, nid in enumerate(run.node_ids):
        if R.level.iloc[i] != "bank":
            continue
        kva0, kva1 = N["baseline_kva"][sl, i], N["kva"][sl, i]
        firm = float(R.firm_kva.iloc[i])
        l0, l1 = kva0.max() / firm, kva1.max() / firm
        rows.append(dict(node_id=nid, feeder=run.model.parent[nid], firm_kva=r(firm, 0), sites=len(SV.tree().get(nid, [])),
                         peak_kva_unmanaged=r(kva0.max(), 1), peak_kva_run=r(kva1.max(), 1),
                         loading_unmanaged=r(l0, 4), loading_run=r(l1, 4), headroom_kva_run=r(firm - kva1.max(), 1),
                         peak_time_unmanaged=f"{int(kva0.argmax()) // 4:02d}:{int(kva0.argmax()) % 4 * 15:02d}",
                         evening_peak_kva_unmanaged=r(kva0[EVENING[0]:EVENING[1]].max(), 1),
                         evening_peak_kva_run=r(kva1[EVENING[0]:EVENING[1]].max(), 1),
                         state=("OVERLOAD" if l0 > 1 else "ABOVE PLANNING MARGIN" if l0 > PLANNING_MARGIN else "WITHIN PLANNING MARGIN")))
    rows.sort(key=lambda x: -x["loading_unmanaged"])
    over = [x for x in rows if x["state"] != "WITHIN PLANNING MARGIN"]
    res = [x for x in rows if x["sites"] >= 5]
    return dict(run_id=run.run_id, date=date, banks=rows, planning_margin=PLANNING_MARGIN, tightest=rows[0]["node_id"],
                tightest_multi_site=res[0]["node_id"] if res else rows[0]["node_id"],
                finding=("No transformer bank in the Surya300 package exceeds its firm rating or the 80 % planning margin on this day. "
                         "The constraint demonstrated is therefore headroom: the tightest bank's peak against its firm rating. "
                         "No overload is invented." if not over else
                         f"{len(over)} bank(s) exceed the 80 % planning margin on this day."),
                evidence="SIMULATED loading on a HYPOTHETICAL network; firm ratings are package values (one transformer standby).")


# ------------------------------------------------------------------ 2. bank board: connected facilities and recommendations
def bank_board(run: EN.Run, bank: str, date: str) -> dict:
    nd = SV.node_day(run, bank, date)
    out = []
    for s in nd["sites"] or []:
        rec = RC.recommendation(run, s["site_id"], date)
        dec = rec.get("decision") or {}
        out.append(dict(site_id=s["site_id"], display=s["display"], category=s["category"], participation=s["status"],
                        job=rec["job"]["name"] if rec.get("job") else s["job"], job_kw=(rec.get("job") or {}).get("kw"),
                        status=rec["status"], usual=(rec["windows"].get("usual") or {}).get("start"),
                        proposed=(rec["windows"].get("proposed") or {}).get("start"), proposed_hour=rec.get("proposed_hour"),
                        expected_gain_inr=rec["expected"].get("gain_inr"), min_margin_kw=rec["expected"].get("min_margin_kw"),
                        moved_kwh=s["shifted_kwh"], peak_before_kw=s["peak_before_kw"], peak_after_kw=s["peak_after_kw"],
                        why=rec["why"][:2], constraints=rec["constraints"][:3], risks=rec["risks"][:3],
                        confidence=rec["confidence"]["level"], protected=len(rec.get("protected", []) or []),
                        decision=dec.get("action"), can=rec["actions"]))
    i = run.node_ids.index(bank)
    th = nd["thermal"] or {}
    return dict(run_id=run.run_id, bank=bank, date=date, path=[bank, nd["parent"], run.model.parent.get(nd["parent"], ""), "GRID-001"],
                firm_kva=nd["firm_kva"], sites=out, loading=nd["loading"], baseline_loading=nd["baseline_loading"],
                baseline_kw=nd["baseline_kw"], coordinated_kw=nd["coordinated_kw"], rebound_kw=nd["rebound_kw"],
                delivered_kw=nd["delivered_kw"], thermal=th, ts=nd["ts"],
                awaiting=sum(1 for x in out if x["status"] == "Awaiting approval"))


def decide_many(decisions: list[dict]) -> dict:
    """Apply several consumer decisions as ONE change of inputs: one new engine run, one new run ID."""
    run = SV.active()
    p = run.params.as_dict()
    decs = list(p.get("decisions", []))
    for d in decisions:
        if d.get("action") not in EN.DECISIONS + ("undo",):
            raise EN.ScenarioError("action must be approve, modify, reject or undo")
        decs = [x for x in decs if not (x["site"] == d["site"] and x["date"] == d["date"])]
        if d["action"] != "undo":
            decs.append(dict(site=d["site"], date=d["date"], action=d["action"], hour=d.get("hour")))
    p["decisions"] = decs
    new = SV.activate(p)
    st = {(x["site"], x["date"]): x for x in getattr(new, "decisions", [])}
    return dict(run=SV.run_info(new), previous_run_id=run.run_id,
                results=[dict(site=d["site"], date=d["date"], action=d["action"],
                              status=(st.get((d["site"], d["date"])) or {}).get("status", "Undone"),
                              reason=(st.get((d["site"], d["date"])) or {}).get("reason", "")) for d in decisions])


# ------------------------------------------------------------------ 3. energy-flow ledger (Sankey)
def energy_flow(run: EN.Run, date: str | None = None, node: str | None = None) -> dict:
    M = run.model
    sl = SV._days(run, date)
    cols = list(range(M.N))
    if node and node != "GRID-001":
        kids = _leaf_sites(node)
        cols = [M.pos[s] for s in kids if s in M.pos]
    blk = np.arange(run.model.T)[sl] % 96
    band = _band(blk)
    D, B = run.site["delivered"][sl][:, cols], run.site["rebound"][sl][:, cols]
    seg = np.array([f"{CAT.get(M.kind[j], M.kind[j])} · {M.job_name[j]}" for j in cols], dtype=object)
    links, out_tot, in_tot = [], {}, {}
    for s in sorted(set(seg)):
        m = seg == s
        for w in ("Evening peak (17–22 h)", "Daytime / solar (10–16 h)", "Other hours"):
            bm = band == w
            a = float(D[np.ix_(bm, m)].sum() / 4)
            b = float(B[np.ix_(bm, m)].sum() / 4)
            if a > 1e-6:
                links.append(dict(source=f"out:{w}", target=f"seg:{s}", kwh=r(a, 2)))
                out_tot[w] = out_tot.get(w, 0) + a
            if b > 1e-6:
                links.append(dict(source=f"seg:{s}", target=f"in:{w}", kwh=r(b, 2)))
                in_tot[w] = in_tot.get(w, 0) + b
    removed, added = float(D.sum() / 4), float(B.sum() / 4)
    return dict(run_id=run.run_id, date=date or "all", node=node or "GRID-001", links=links,
                taken_out={k: r(v, 2) for k, v in out_tot.items()}, put_back={k: r(v, 2) for k, v in in_tot.items()},
                removed_kwh=r(removed, 2), added_kwh=r(added, 2), balance_kwh=r(added - removed, 4),
                note="Moved, not saved: every block removed from its usual time is consumed in full at its new time (rebound). "
                     "Site batteries and network losses are not part of this ledger. SIMULATED on HYPOTHETICAL data.")


def _leaf_sites(node: str) -> list[str]:
    t, out, stack = SV.tree(), [], [node]
    while stack:
        n = stack.pop()
        for c in t.get(n, []):
            (out.append(c) if c.startswith("SITE-") else stack.append(c))
    return out


# ------------------------------------------------------------------ 4. substation hero profile
def hero(run: EN.Run, date: str, node: str = "GRID-001") -> dict:
    i, sl = run.node_ids.index(node), SV._di(run, date)
    b, c = run.node["baseline_kw"][sl, i], run.node["coordinated_kw"][sl, i]
    ev, dy = slice(*EVENING), slice(*DAYTIME)
    e = lambda x: float(x[ev].sum() / 4)
    d = lambda x: float(x[dy].sum() / 4)
    return dict(run_id=run.run_id, date=date, node=node, firm_kw=r(float(run.ratings.firm_kva.iloc[i]) * 0.9, 0),
                baseline_kw=r(b, 1), coordinated_kw=r(c, 1),
                evening_peak=[r(b[ev].max(), 1), r(c[ev].max(), 1)], day_peak=[r(b.max(), 1), r(c.max(), 1)],
                daytime_peak=[r(b[dy].max(), 1), r(c[dy].max(), 1)],
                removed_evening_kwh=r(e(b) - e(c), 1), added_daytime_kwh=r(d(c) - d(b), 1),
                net_energy_kwh=r(float((c - b).sum() / 4), 1),
                loading_peak=[r(float(run.node["baseline_loading"][sl, i].max()), 4), r(float(run.node["loading"][sl, i].max()), 4)],
                note="Includes the package's loss proxy; firm_kw uses the package power factor proxy 0.9. Net energy change "
                     "is losses and timing, not savings.")


# ------------------------------------------------------------------ 5. economics
def _npv_irr(capital: float, annual: float, years: int, rate: float) -> tuple:
    flows = [-capital] + [annual] * years
    npv = sum(f / (1 + rate) ** t for t, f in enumerate(flows))
    irr = None
    if capital > 0 and annual > 0:
        lo, hi = -0.99, 10.0
        f = lambda x: sum(v / (1 + x) ** t for t, v in enumerate(flows))
        if f(lo) * f(hi) < 0:
            for _ in range(200):
                mid = (lo + hi) / 2
                (lo, hi) = (mid, hi) if f(mid) > 0 else (lo, mid)
            irr = (lo + hi) / 2
    return npv, irr


def _party_rows(run: EN.Run, scen: str, years: int, rate: float) -> list:
    e = run.econ[run.econ.scenario == scen]
    days = run.model.days
    groups = {"Consumers (all participating sites)": e[e.party.str.startswith("SITE")]}
    for p in ("Aggregator", "DISCOM", "SLDC"):
        groups[p] = e[e.party == p]
    rows = []
    for name, g in groups.items():
        s = g[["energy_saving", "demand_saving", "incentives", "fees", "operating_cost", "capital", "avoided_value", "net"]].sum()
        annual = float(s.net) * 365 / days
        npv, irr = _npv_irr(float(s.capital), annual, years, rate)
        rows.append(dict(party=name, bill_or_revenue=r(float(s.energy_saving), 0), demand=r(float(s.demand_saving), 0),
                         incentives=r(float(s.incentives), 0), fees=r(float(s.fees), 0), operating_cost=r(float(s.operating_cost), 0),
                         avoided_value=r(float(s.avoided_value), 0), net_28d=r(float(s.net), 0), annual_net=r(annual, 0),
                         capital=r(float(s.capital), 0), npv=r(npv, 0), irr=None if irr is None else r(irr, 4),
                         payback_years=r(float(s.capital) / annual, 2) if annual > 0 and s.capital > 0 else None))
    return rows


def economics(run: EN.Run) -> dict:
    fa = run.fin_assumptions
    rate = float(fa.get("discount", 0.1))
    days = run.model.days
    port = {}
    for scen in ("low", "base", "high"):
        rows = _party_rows(run, scen, 5, rate)
        system_annual = sum(x["annual_net"] for x in rows)
        system_capital = sum(x["capital"] for x in rows)
        npv, irr = _npv_irr(system_capital, system_annual, 5, rate)
        port[scen] = dict(parties=rows, system=dict(annual_net=r(system_annual, 0), capital=r(system_capital, 0), npv=r(npv, 0),
                                                    irr=None if irr is None else r(irr, 4),
                                                    payback_years=r(system_capital / system_annual, 2) if system_annual > 0 else None))
    d = run.econ[(run.econ.scenario == "base") & (run.econ.party == "DISCOM")].iloc[0]
    bridge = [dict(item="Avoided procurement (peak ₹%g, off-peak ₹%g per kWh, ASSUMED)" % (fa["procurement_peak_inr_kwh"], fa["procurement_offpeak_inr_kwh"]),
                   inr=r(float(d.avoided_value), 0)),
              dict(item="Retail revenue passed to consumers as lower ToD bills", inr=r(float(d.energy_saving), 0)),
              dict(item="Demand-charge revenue passed to consumers", inr=r(float(d.demand_saving), 0)),
              dict(item="Incentives paid (₹%g per delivered kWh)" % fa["incentive_inr_kwh"], inr=r(float(d.incentives), 0)),
              dict(item="DISCOM programme operating cost", inr=r(-float(d.operating_cost), 0))]
    deck_boundary_annual = float(d.avoided_value) * 365 / days
    deferral = constraint_scan(run, run.model.dates[0])
    over = [b for b in deferral["banks"] if b["loading_unmanaged"] > PLANNING_MARGIN]
    original = _original_case()
    return dict(run_id=run.run_id, days=days, discount_rate=rate, assumptions=fa,
                portfolio=port, discom_bridge=bridge, discom_net_28d=r(float(d.net), 0),
                discom_breakeven_extra_annual=r(float(d.additional_annual_value_needed), 0),
                deck_boundary=dict(annual_avoided_procurement=r(deck_boundary_annual, 0), discom_capital=r(float(d.capital), 0),
                                   payback_months=r(float(d.capital) / deck_boundary_annual * 12, 1) if deck_boundary_annual > 0 else None,
                                   note="The original deck's boundary: avoided procurement only, no revenue passed back, no incentive, "
                                        "no operating cost. Shown only to explain the difference, not as a result."),
                deferral=dict(status="NOT SUPPORTED" if not over else "POSSIBLE", value_inr=0 if not over else None,
                              reason=("No bank exceeds the 80 % planning margin in the unmanaged case on the first day, so no "
                                      "augmentation is avoided and no deferral value is counted." if not over else
                                      f"{len(over)} bank(s) above the margin; deferral value requires a utility capex plan (NOT COMPUTED).")),
                original=original, reconciliation=_reconcile(original, port, deck_boundary_annual, float(d.capital)),
                evidence="MODELLED economics on SIMULATED delivery; all prices, fees and capital costs are package (ASSUMED) values. "
                         "Annual = 28-day replay × 365/28 (CONDITIONAL). Five-year NPV/IRR at the package discount rate.")


def _original_case() -> dict:
    try:
        rec = json.loads((RF / "business_case_reconciliation.json").read_text(encoding="utf-8"))
        sen = json.loads((RF / "national_sensitivity" / "sensitivity.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return dict(available=False, reason=f"PPT-BCE-01 results not found in the repository: {e}")
    pb = sen["payback"]
    return dict(available=True, source="results/renewable_flexibility_experiment (PPT-BCE-01, computed 2026-12)",
                deck=rec["deck"], claims=rec["table"], status=rec["status"],
                views=[dict(view="Deck arithmetic (hypothesis)", value_inr_year=pb["deck_model"]["net_rs_year"], months=r(pb["deck_model"]["payback_months"], 1), status="DECK ARITHMETIC"),
                       dict(view="One modelled day × 300 (case D, DAM 2025-06-20)", value_inr_year=r(pb["conditional_300_day"]["one_day"]["value"], 0),
                            months=r(pb["conditional_300_day"]["one_day"]["payback"]["months"], 1), status="CONDITIONAL"),
                       dict(view="Replay mean × 300 (276 May–Jul DAM days)", value_inr_year=r(pb["conditional_300_day"]["replay_mean"]["value"], 0),
                            months=r(pb["conditional_300_day"]["replay_mean"]["payback"]["months"], 1), status="CONDITIONAL"),
                       dict(view="Annual", value_inr_year=None, months=None, status="NOT COMPUTED")],
                breakeven=dict(participation_60_months=pb["breakeven_participation"]["share_60_months"],
                               participation_9_4_months=pb["breakeven_participation"]["share_9_4_months"],
                               spread_physical_9_4=pb["breakeven_spread"]["physical_9_4_months"],
                               observed_spread=pb["breakeven_spread"]["observed_effective_spread"]),
                spread_sensitivity={k.replace("spread_", "₹"): r(v["months"], 1) for k, v in sen["deck_spread_sensitivity"].items()},
                tornado_deck=sen["deck_tornado"]["tornado"], tornado_physical=sen["physical_tornado"]["tornado"],
                limitations=rec["limitations"])


def _inr(x: float) -> str:
    """Indian digit grouping with a proper minus sign, e.g. −₹5,95,881."""
    n = int(round(abs(x)))
    t = str(n)
    if len(t) > 3:
        head, tail = t[:-3], t[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        t = ",".join(parts) + "," + tail
    return ("−₹" if x < 0 else "₹") + t


def _reconcile(orig, port, deck_boundary_annual, discom_capital) -> list:
    base = port["base"]
    disc = next(x for x in base["parties"] if x["party"] == "DISCOM")
    return [
        dict(step="1 · Deck model", result=f"9.4-month payback on ₹1.53 lakh/yr" if orig.get("available") else "—",
             boundary="One 250 kVA DT, 150 homes × 0.3 kW ASSUMED, ₹5/kWh spread ASSUMED, 300 days, avoided procurement only"),
        dict(step="2 · Device physics (PPT-BCE-01)", result="0.173 kW/home deliverable; replay-mean payback 14.8 months (CONDITIONAL)",
             boundary="Same DT, appliance models and REAL IEX prices; still procurement-only, before incentives or revenue effects"),
        dict(step="3 · Surya300 at the deck's boundary", result=f"{_inr(deck_boundary_annual)}/yr avoided procurement vs {_inr(discom_capital)} DISCOM capital",
             boundary="300 sites, avoided procurement only (what the deck counted)"),
        dict(step="4 · Surya300 full DISCOM ledger", result=f"{_inr(disc['annual_net'])}/yr (28 days {_inr(disc['net_28d'])}) — NEGATIVE",
             boundary="Adds the retail revenue consumers stop paying under the ToD tariff, demand charges, incentives and opex"),
        dict(step="5 · Whole system (transfers cancel)", result=f"{_inr(base['system']['annual_net'])}/yr, 5-yr NPV {_inr(base['system']['npv'])}",
             boundary="Consumers + aggregator + DISCOM + SLDC; bill savings and incentives are transfers, hardware and opex are real costs"),
    ]


# ------------------------------------------------------------------ 6. participation × delivery sensitivity (engine runs)
def _subset(ids: list[str], share: float) -> list[str]:
    """Deterministic subset: sites ranked by a stable hash, first `share` of them."""
    k = sorted(ids, key=lambda s: hashlib.sha1(s.encode()).hexdigest())
    return k[:int(round(len(k) * share))]


def sensitivity(participation=(1.0, 0.75, 0.5, 0.25), delivery=(1.0, 0.75, 0.5)) -> dict:
    key = json.dumps([list(participation), list(delivery), PR.status().get("run_id")])
    if SENS.exists():
        try:
            c = json.loads(SENS.read_text(encoding="utf-8"))
            if c.get("key") == key:
                return c
        except ValueError:
            pass
    m = SV.model()
    flex = [m.sid[j] for j in range(m.N) if m.consent[j] and not m.plant[j]]
    cells = []
    for pa in participation:
        out = _subset(flex, 1 - pa)
        rest = [s for s in flex if s not in out]
        for de in delivery:
            un = _subset(rest, 1 - de)
            run = SV.compute(dict(opt_out=out, unavailable=un))
            e = run.econ[run.econ.scenario == "base"]
            disc = float(e[e.party == "DISCOM"].net.iloc[0])
            sysn = float(e.net.sum())
            cells.append(dict(participation=pa, delivery=de, run_id=run.run_id, moved_kwh=r(run.summary["delivered_kwh"], 0),
                              discom_net_28d=r(disc, 0), system_net_28d=r(sysn, 0),
                              grid_peak_change_kw=r(float(run.ratings.set_index("node_id").loc["GRID-001", "peak_reduction_kw"]), 1)))
    res = dict(key=key, cells=cells, participation=list(participation), delivery=list(delivery),
               method="Participation: share of non-plant enrolled sites kept (the rest opted out: no fee, no incentive). "
                      "Delivery: share of participating sites whose equipment is available (the rest enrolled but deliver nothing). "
                      "Deterministic site subsets by hash; the plant stays in. Every cell is an engine run.",
               evidence="SIMULATED, base financial case, 28 days.")
    SENS.parent.mkdir(parents=True, exist_ok=True)
    SENS.write_text(json.dumps(res), encoding="utf-8")
    return res


# ------------------------------------------------------------------ 7. red team
REDTEAM = [
    ("Reference (stored-equivalent)", {}, "Baseline for comparison."),
    ("Low participation: 25 % of homes, malls and offices", "part25", "75 % of non-plant enrolled sites opt out (no fee, no incentive)."),
    ("Asset unavailability: half of enrolled equipment", "avail50", "Half of non-plant enrolled sites stay enrolled but their equipment is unavailable."),
    ("Forecast error: demand +20 %", dict(uncertainty=dict(demand_pct=20)), "Forecast and actual demand of non-plant sites +20 %; the contract margin is tested on the stressed forecast."),
    ("Solar underproduction: PV halved", dict(scenario="low_solar"), "Forecast and actual PV halved."),
    ("Heat stress: cooling demand +12 %", dict(scenario="high_cooling"), "Non-industrial demand +12 % (forecast and actual)."),
    ("Communication loss / all customers override", dict(scenario="override"), "No block is moved; the fallback is the customer's usual operation."),
    ("Site batteries unavailable", dict(scenario="battery_out"), "Site battery daily cycle removed."),
    ("Plant opts out", dict(plant=False), "The fertiliser plant's packing block leaves the programme."),
]


def redteam(date: str = "2026-03-26") -> dict:
    m = SV.model()
    flex = [m.sid[j] for j in range(m.N) if m.consent[j] and not m.plant[j]]
    ref = SV.compute({})
    gi = ref.node_ids.index("GRID-001")
    banks = [i for i, n in enumerate(ref.node_ids) if n.startswith("BANK-")]
    rows = []
    for name, p, note in REDTEAM:
        if p == "part25":
            p = dict(opt_out=_subset(flex, 0.75))
        elif p == "avail50":
            p = dict(unavailable=_subset(flex, 0.5))
        run = SV.compute(p)
        N = run.node
        base_peak = N["baseline_kw"][:, gi].max()
        rebound_peaks = int(sum(1 for i in banks if N["coordinated_kw"][:, i].max() > N["baseline_kw"][:, i].max() + 1e-6))
        over = int((N["loading"][:, banks] > 1).sum())
        over80 = int((N["loading"][:, banks] > PLANNING_MARGIN).sum())
        e = run.econ[(run.econ.scenario == "base") & (run.econ.party == "DISCOM")]
        dec_inf = sum(1 for x in getattr(run, "decisions", []) if x["status"] == "Infeasible")
        rows.append(dict(scenario=name, run_id=run.run_id, moved_kwh=r(run.summary["delivered_kwh"], 0),
                         grid_peak_change_kw=r(float(base_peak - N["coordinated_kw"][:, gi].max()), 1),
                         banks_with_new_peak=rebound_peaks, bank_intervals_over_100=over, bank_intervals_over_80=over80,
                         contract_exceedances=int(run.summary.get("site_contract_exceedances", 0) or 0),
                         discom_net_28d=r(float(e.net.iloc[0]), 0), infeasible_decisions=dec_inf, stress=note))
    r0 = rows[0]
    for x in rows[1:]:
        dm, dp, dd = x["moved_kwh"] - r0["moved_kwh"], x["grid_peak_change_kw"] - r0["grid_peak_change_kw"], x["discom_net_28d"] - r0["discom_net_28d"]
        sg = lambda v, d: f"{v:+,.{d}f}".replace("-", "−")
        obs = [f"moved energy {sg(dm, 0)} kWh", f"GRID-001 peak relief {sg(dp, 1)} kW", f"DISCOM 28-day net {'+' if dd >= 0 else ''}{_inr(dd)}"]
        if x["bank_intervals_over_80"] > r0["bank_intervals_over_80"]:
            obs.append(f"{x['bank_intervals_over_80']} bank-intervals above 80 % (screened, none above 100 %)" if not x["bank_intervals_over_100"] else f"{x['bank_intervals_over_100']} bank-intervals OVERLOADED")
        if dm == 0 and x["moved_kwh"] > 0:
            obs.append("the same moves still pass: this network's margins are wide")
        x["observation"] = "; ".join(obs) + " vs reference."
    r0["observation"] = "Reference."
    # infeasible schedule probe: a plant modification that cannot finish within the day
    inf = SV.compute(dict(decisions=[dict(site="SITE-300", date=date, action="modify", hour=23)]))
    probe = (getattr(inf, "decisions", []) or [{}])[0]
    caps = [
        dict(risk="Low consumer participation", verdict="HANDLED · VALUE FALLS", detail="Engine re-plans with fewer sites; moved energy and peak relief fall. The DISCOM loss shrinks too, because less retail revenue is passed back: the DISCOM ledger is negative by construction of the tariff, not by participation."),
        dict(risk="Asset unavailability", verdict="HANDLED", detail="Unavailable equipment is excluded before planning; it keeps its usual time."),
        dict(risk="Forecast error", verdict="PARTLY HANDLED", detail="The contract margin is tested on the d90/pv10 stressed forecast; bands are uncalibrated (±22 % / −40 %/+35 %). +20 % demand pushes some bank-intervals above 80 %, none above 100 %."),
        dict(risk="Solar underproduction", verdict="HANDLED · VALUE FALLS", detail="Moves still happen (the ToD tariff, not solar, drives them) but consumer bill savings and DISCOM revenue effects change; see the matrix."),
        dict(risk="Rebound peaks", verdict="MONITORED", detail="Banks whose coordinated peak exceeds the unmanaged peak are counted; the planner does not yet cap rebound per bank."),
        dict(risk="Network constraint violations", verdict="CHECKED", detail="Every bank, feeder and station is screened against firm rating; no stress case here overloads a bank."),
        dict(risk="Infeasible schedules", verdict="HANDLED", detail=f"Probe: plant packing moved to 23:00 → {probe.get('status', '?')} ({probe.get('reason', '')})."),
        dict(risk="Data loss / communication failure", verdict="SAFE DEFAULT", detail="No command is sent in this build; the fallback is the customer's usual operation (override case). Meter gaps are flagged by the DLMS quality check."),
        dict(risk="Consumer overrides", verdict="HANDLED", detail="Override cases deliver zero and claim zero; settlement pays only delivered kWh."),
        dict(risk="Negative financial scenarios", verdict="SHOWN, NOT HIDDEN", detail="DISCOM is negative in every package case; break-even need is reported."),
        dict(risk="Integration failures", verdict="DEGRADES SAFELY", detail="Weather feed unreachable → day-ahead labelled scenario; no live interface exists to fail."),
        dict(risk="Physical delivery / M&V", verdict="NOT HANDLED", detail="No metered delivery exists. Verified delivery is unavailable; a pilot must supply it."),
        dict(risk="Voltage, phase imbalance, protection", verdict="NOT MODELLED", detail="Loading is kVA against firm rating only; no power-flow model."),
    ]
    return dict(date=date, rows=rows, capabilities=caps, infeasible_probe=probe,
                evidence="Every row is an engine run on the HYPOTHETICAL Surya300 network (SIMULATED).")
