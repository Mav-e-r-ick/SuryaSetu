"""
Stage 11C: customer-choice orchestration over the reference city (no parallel event loop).

One case = one set of customer decisions on the study day:
  1 Offer        options for every existing flexible asset (always including CONTINUE_NORMAL)
  2 Feasibility  six gates (suryasetu.feasibility) with the consent state OFFERED, before the customer's answer
  3 Decision     SYNTHETIC: personas for households, scenario settings for sites; consent ledger with valid,
                 time-stamped transitions on one simulation timeline (consent.py); late acceptances are closed
  4 Eligibility  the six gates re-assessed with the ACTUAL consent state in force at the 00:00 planning point
                 (and the full pre-authorisation check); only an executable result enters a plan
  5 Plan         sites: city_opt.plan(..., controllable=...) once at 00:00 (uncontrolled stores keep today's control
                 and stay in the node loads); homes: Engine 2 coordinated_parent with a HouseholdPolicy passed as
                 its existing household hook, applied on every warm-up day and the measured day (D1)
  6 Execution    sites: city_opt.execute(..., own_control=...); homes: Engine 2 physics
  7 Outcome      per customer and per network node
Everything customer-facing is SYNTHETIC; no behavioural validation is claimed.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import city_opt as CO
from . import consent as CS
from . import customers as CU
from . import feasibility as FE
from . import options as OP
from . import sectors as S
from .city import FlexRegistry
from .city_orch import CityRun, node_metrics
from .config import BLOCKS, DT_H
from .simulate import Override, flatten

ROOT = Path(__file__).resolve().parents[1]
TOL_HOME_KH = 1.0       # reporting threshold for "materially warmer" (not a standard)


def load_scenarios(name="choice_scenarios"):
    return json.loads((ROOT / "cities" / f"{name}.json").read_text(encoding="utf-8"))


def _r(x, k=3):
    return [round(float(v), k) for v in np.asarray(x, float)]


# ------------------------------------------------------------------------------------------------ household hook
POLICY_VERSION = "11C-final-1"


class HouseholdPolicy:
    """Engine 2 household hook (feeder_opt.chain_feeder household_fn), called on every chained day.
    standing     {(transformer, home, kind): (option kind, params, effective day offset)} standing settings, applied
                 on each chained day at or after the day they became effective (all SYNTHETIC cohort settings are
                 effective from D-4 00:00, before the first warm-up day; consent.COHORT_EFFECTIVE)
    measured_off keys withdrawn before the measured day's planning point: no flexible action on that day. A metered
                 AC returns to the household's own thermostat with physical recovery of any comfort debt carried
                 from the enrolled days (options.withdrawn_ac_own_control); an EV delay withdrawn today still ends
                 yesterday's delayed session this morning (k_yesterday)
    overrides    {transformer: [Override]} household overrides on the measured day only
    late_withdrawals {key: block} withdrawals after the planning point: the household takes control from that block
                 through the existing one-tap override (consent.withdrawal_effect)
    With nothing standing and no overrides every device is un-enrolled: Engine 2 then reproduces the unmanaged
    run bit for bit (tested)."""

    def __init__(self, net, date, standing, measured_off=(), overrides=None, late_withdrawals=None,
                 withdrawn_mode=None):
        self.net, self.date = net, pd.Timestamp(date)
        self.standing = {k: (v[0], dict(v[1]), int(v[2]) if len(v) > 2 else -CS.WARMUP_DAYS)
                         for k, v in dict(standing).items()}
        self.measured_off = set(measured_off)
        self.overrides = overrides or {}
        self.late = dict(late_withdrawals or {})
        self.withdrawn_mode = dict(withdrawn_mode or {})        # {key: "recover" | "decay"}, default recover
        self.calls = []
        self.recovering = []

    def signature(self):
        """Deterministic identity of every simulation-relevant field (sha256 of canonical JSON)."""
        doc = dict(version=POLICY_VERSION, date=str(self.date.date()),
                   standing=sorted([list(k) + [v[0], sorted(v[1].items()), v[2]] for k, v in self.standing.items()]),
                   measured_off=sorted(list(k) for k in self.measured_off),
                   overrides=sorted([t, o.home, o.kind, o.start, o.end] for t, os in self.overrides.items() for o in os),
                   late=sorted(list(k) + [b] for k, b in self.late.items()),
                   withdrawn_mode=sorted(list(k) + [m] for k, m in self.withdrawn_mode.items()))
        return hashlib.sha256(json.dumps(doc, sort_keys=True, default=str).encode()).hexdigest()

    def __call__(self, t, day, homes):
        devs = flatten(homes)
        en = np.zeros(len(devs), bool)
        dd = int((pd.Timestamp(day) - self.date).days)
        meas = dd == 0
        ovr = list(self.overrides.get(t, [])) if meas else []
        for i, d in enumerate(devs):
            key = (t, d.home, d.kind)
            o = self.standing.get(key)
            if o is None or dd < o[2]:
                continue
            k, p, _ = o
            if meas and key in self.measured_off:                   # withdrawn before the planning point
                if k.startswith("EV_DELAY_"):
                    OP.apply_ev_delay(d, self.net.dt[t], day, 0, k_yesterday=p["delay_blocks"])
                elif k.startswith("AC_BAND_"):
                    OP.apply_ac_band(d, p["band_k"])                # keep the band: inherited debt is not erased
                    if OP.withdrawn_ac_own_control(d, self.withdrawn_mode.get(key, "recover")):
                        self.recovering.append(key)
                continue
            if k.startswith("AC_BAND_"):
                OP.apply_ac_band(d, p["band_k"])
                en[i] = True
            elif k in ("PUMP_PRESHIFT", "EV_COORDINATED"):
                en[i] = True
            elif k.startswith("EV_DELAY_"):
                OP.apply_ev_delay(d, self.net.dt[t], day, p["delay_blocks"])
            if meas and key in self.late:
                ovr.append(Override(d.home, d.kind, int(self.late[key]), BLOCKS))
        out = dict(enrolled=en)
        if ovr:
            out["overrides"] = ovr
        self.calls.append(dict(transformer=t, day=str(pd.Timestamp(day).date()), day_offset=dd,
                               enrolled=int(en.sum()), measured=bool(meas)))
        return out


# ------------------------------------------------------------------------------------------------ per-device outcomes
def device_outcomes(rr):
    """{(t, home, kind): dict} from device states: AC K.h, max instantaneous deviation (K), start-of-day debt and
    energy above the household's own use (recovery); EV energy at departure."""
    out = {}
    for t, (homes, act, r) in zip(rr.tx_ids, rr.runs):
        for i, d in enumerate(flatten(homes)):
            o = dict(kwh=float(r.dev_kw[i].sum() * DT_H))
            s = r.dev_state[i, 1:]
            if d.kind == "ac":
                if d.params.get("svc"):
                    kpk = d.params.get("k_per_kwh", 0.0)
                    kb = np.clip(-s, 0, None) * kpk
                    debt = np.clip(-r.dev_state[i], 0, None)
                    o.update(start_state_kwh=float(r.dev_state[i, 0]),
                             start_debt_k=float(debt[0] * kpk), end_debt_k=float(debt[-1] * kpk),
                             debt_increase_blocks=int((np.diff(debt) > 1e-12).sum()),
                             energy_above_own_use_kwh=float(np.clip(r.dev_kw[i] - np.asarray(d.params["b"]), 0,
                                                                    None).sum() * DT_H))
                else:
                    occ = np.asarray(d.params["occ"], bool)[(np.arange(BLOCKS) + 1) % BLOCKS]
                    kb = np.where(occ, np.clip(s - d.params["tmax"], 0, None), 0.0)
                o.update(k_hours=float(kb.sum() * DT_H), max_band_k=float(kb.max()),
                         borrow_kwh=float(d.params.get("borrow", 0.0)))
            elif d.kind == "ev":
                pr = d.params
                dep = pr["depart_block"]
                due = pr.get("need_due", pr["need_kwh"])
                gap = max(0.0, due - (r.dev_state[i, dep] + r.dev_kw[i, dep] * DT_H))
                o.update(short_kwh=float(gap), ready=bool(gap <= 0.01))
            elif d.kind == "pump":
                o.update(level_min_kwh=float(r.dev_state[i].min()))
            out[(t, d.home, d.kind)] = o
    return out


# ------------------------------------------------------------------------------------------------ the run
class ChoiceRun:
    def __init__(self, rd, scen_cfg=None, cust_cfg=None, log=print):
        self.sc = scen_cfg or load_scenarios()
        self.cfg = cust_cfg or CU.load_config(self.sc["base"]["customers"])
        b = self.sc["base"]
        self.cr = CityRun(b["city"], b["scenario"], rd, log=lambda *a: None)
        self.log = log
        self.date = b["date"]
        assert self.cr.date == self.date
        self.city, self.assets = self.cr.city, self.cr.assets
        self.adapter = self.cr.adapter
        self.net0 = self.adapter.network()
        self.profiles = CU.build_all(self.city, self.assets, self.net0, self.date, self.cfg)
        self.by_id = {p.customer_id: p for p in self.profiles}
        self.res_fc = self.adapter.forecast_head(self.date)
        self._res_cache = {}
        self.asset_hash0 = self._asset_hash()
        h_day = {t: self.net0.dt[t].day(pd.Timestamp(self.date))[0] for t in self.net0.dt}
        self.devices = {(t, d.home, d.kind): d for t, hs in h_day.items() for d in flatten(hs)}
        self.T = {k: tuple(v) for k, v in self.sc["decision_time"].items() if isinstance(v, list)}
        self.ctx = self.network_context()

    def _asset_hash(self):
        h = hashlib.sha256()
        for a in self.assets:
            for s in a.stores:
                for v in (s.p_min, s.p_max, s.s_min, s.s_max, s.draw, s.draw_fc):
                    h.update(np.ascontiguousarray(np.asarray(v, float)).tobytes())
        return h.hexdigest()[:16]

    # -------------------------------------------------------------- network context for the electrical gate
    def network_context(self):
        """Limits and planner-forecast (expected, unmanaged) loading of every rated element, from existing data:
        Engine 2 transformers (rating x pf x capacity_limit_pu; persistence base + device forecasts, as
        ResidentialFeederAdapter.forecast_head), the FDR-01 head limit, and the city nodes (expected site load
        = fixed forecast - PV forecast + expected unmanaged store schedules, plus the FDR-01 forecast)."""
        from . import realdt as R
        from .twin import ac_baseline, ac_warm_start
        net, d = self.net0, pd.Timestamp(self.date)
        nodes = {}
        for t in net.cfg.transformers:
            dt = net.dt[t.id]
            homes, act = dt.day(d)
            e = np.asarray(R.persistence_forecast(dt, d), float).copy()
            for dv in flatten(homes):
                e += ac_baseline(dv, act.temp, ac_warm_start(dv, act.temp))[0] \
                    if (dv.kind == "ac" and not dv.params.get("svc")) else \
                    np.asarray(dv.params.get("b_fc", dv.baseline_kw), float)
            nodes[t.id] = dict(kind="transformer", required=True, expected_kw=e,
                               limit_kw=float(t.rating_kva) * float(t.power_factor) * float(t.capacity_limit_pu))
        for b in net.cfg.branches:
            nodes[b.id] = dict(kind="branch", required=False, expected_kw=None, limit_kw=b.limit_kw())
        nodes[self.cr.rnode] = dict(kind="feeder_head", required=True, expected_kw=np.asarray(self.res_fc, float),
                                    limit_kw=float(net.cfg.head_limit_kw()))
        for nid, n in self.city.nodes.items():
            if nid == self.cr.rnode or n.limit_kw is None:
                continue
            under = set(self.city.assets_under(nid))
            e = np.zeros(BLOCKS)
            for a in self.assets:
                if a.id in under:
                    if a.fixed:
                        e += sum(f.kw_fc for f in a.fixed)
                    if a.pv_kw_fc is not None:
                        e -= a.pv_kw_fc
                    for st in a.stores:
                        e += CO._ref(st)
            if nid in self.city.path_to_root(self.cr.rnode):
                e += self.res_fc
            nodes[nid] = dict(kind=n.type, required=True, expected_kw=e, limit_kw=float(n.limit_kw))
        return FE.NetworkContext(nodes=nodes, scenario_note=f"{self.sc['base']['scenario']}, no fault")

    # -------------------------------------------------------------- unmanaged reference
    def unmanaged(self):
        if "unmanaged" in self._res_cache:
            return self._res_cache["unmanaged"]
        t0 = time.time()
        base = self.adapter.run(self.date, "baseline")
        ex = {a.id: CO.unmanaged(a) for a in self.assets}
        u = dict(base=base, ex=ex, runtime_s=time.time() - t0)
        self._res_cache["unmanaged"] = u
        return u

    # -------------------------------------------------------------- residential decisions
    def residential_decisions(self, led, share, dtime=None, late_withdrawals=None):
        """Timeline (consent.py, choice_scenarios.json decision_time): programme offer D-5 09:00, cohort decision
        D-5 12:00 effective D-4 00:00; withdrawal D-1 23:00 (effective at the D 00:00 planning point); late
        joiners offered D-1 17:00 for day D only and answering D 07:00 (EXPIRED: no valid planning point left);
        overrides D 18:00-20:00. late_withdrawals: {customer_id: block} after the planning point (tests)."""
        T = self.T
        rc = self.cfg["residential"]
        elig = [p for p in self.profiles if p.sector == "residential" and p.flexible_assets]
        parts = CU.nested_participants([p.customer_id for p in elig], share, rc["participation_seed"])
        rank = {c: i for i, c in enumerate(parts)}
        ev = rc["events"]
        PP = T["planning_point"]
        standing, off, ovr, late = {}, set(), {}, {}
        rows = []
        for p in elig:
            t, home = p.transformer_id, int(p.customer_id.split("-")[-1])
            part = p.customer_id in rank
            k = rank.get(p.customer_id, -1)
            withdraw = part and (k % ev["withdraw_every"]) == ev["withdraw_every"] - 1
            pending = part and not withdraw and (k % ev["pending_every"]) == ev["pending_every"] - 2
            override = part and not withdraw and not pending and (k % ev["override_every"]) == ev["override_every"] // 2
            persona = rc["personas"][p.persona]
            for kind in p.flexible_assets:
                dev = self.devices[(t, home, kind)]
                opts = OP.residential_options(p, [kind])
                offer_id = f"{led.scenario}:{p.customer_id}:{kind}"
                con = led.consent(p.customer_id, kind)
                con.to("ELIGIBLE", CS.t_str(T["programme_open"]), "household with an existing flexible device",
                       at=T["programme_open"])
                want = persona[kind] if part else "CONTINUE_NORMAL"
                opt = next(o for o in opts if o.kind == want)
                if pending:
                    con.to("OFFERED", CS.t_str(T["late_offer"]), "offer for day D only", at=T["late_offer"])
                else:
                    con.to("OFFERED", CS.t_str(T["programme_offer"]), "standing programme offer",
                           at=T["programme_offer"])
                led.step(offer_id, "Offer", options=[o.kind for o in opts], label=CU.SYNTH,
                         issued=CS.t_str(T["late_offer"] if pending else T["programme_offer"]))
                # the SAME option is assessed here and at Eligibility: the one the customer chooses
                # (CONTINUE_NORMAL for a household that keeps normal operation: no flexible action is authorised)
                fr0 = FE.assess_residential(opt, p, dev=dev, dt=self.net0.dt[t], date=self.date,
                                            consent_state="OFFERED", ctx=self.ctx)
                led.step(offer_id, "Feasibility", option=fr0.option_kind, status=fr0.status,
                         failed=fr0.failed_conditions, outstanding=[c["text"] for c in fr0.outstanding_conditions],
                         note=("continuing normal operation; no flexible action is authorised"
                               if opt.kind == "CONTINUE_NORMAL" else ""))
                technical_fail = any(g["outcome"] in ("FAIL", "UNKNOWN") for n, g in fr0.gates.items()
                                     if n != "participation")
                if want == "CONTINUE_NORMAL":
                    dec = "REJECTED"
                    t_dec = T["late_decision"] if pending else T["cohort_decision"]
                    con.to("REJECTED", CS.t_str(t_dec),
                           "non-participant" if not part else f"persona {p.persona} keeps normal behaviour",
                           at=t_dec)
                    rec = led.decide(p.customer_id, offer_id, kind, "REJECTED", "EXPLICIT_OFFER",
                                     t_dec, "chose CONTINUE_NORMAL")
                elif technical_fail:
                    dec = "INFEASIBLE"
                    t_off = T["late_offer"] if pending else T["programme_offer"]
                    con.to("INFEASIBLE", CS.t_str(t_off), "; ".join(
                        fr0.failed_conditions or fr0.unknown_conditions), at=t_off)
                    rec = led.decide(p.customer_id, offer_id, kind, "INFEASIBLE", "NONE", t_off,
                                     "option not feasible")
                elif pending:
                    dec = "PENDING_EXPIRED"
                    con.to("ACCEPTED", CS.t_str(T["late_decision"]), f"accepted {want} after the planning point",
                           at=T["late_decision"])
                    rec = led.decide(p.customer_id, offer_id, kind, "ACCEPTED", "EXPLICIT_OFFER",
                                     T["late_decision"], f"accepted {want}", restrictions=opt.params,
                                     valid_until=T["day_end"], planning_point=PP)
                    con.to("EXPIRED", CS.t_str(T["day_end"]), rec.closure_reason, at=T["day_end"])
                else:
                    dec = "ACCEPTED"
                    con.to("ACCEPTED", CS.t_str(T["cohort_decision"]), f"accepted {want} (standing)",
                           at=T["cohort_decision"])
                    rec = led.decide(p.customer_id, offer_id, kind, "ACCEPTED", "STANDING_ENROLMENT",
                                     T["cohort_decision"], f"accepted {want}", restrictions=opt.params,
                                     valid_until=T["day_end"], planning_point=CS.COHORT_EFFECTIVE,
                                     effective_from=CS.COHORT_EFFECTIVE)
                    standing[(t, home, kind)] = (opt.kind, opt.params, int(T["cohort_effective"][0]))
                    if withdraw:
                        dec = "WITHDRAWN"
                        con.to("WITHDRAWN", CS.t_str(T["household_withdrawal"]), "withdrew (SYNTHETIC event)",
                               at=T["household_withdrawal"])
                        off.add((t, home, kind))
                        led.decide(p.customer_id, offer_id, kind, "WITHDRAWN", "EXPLICIT_OFFER",
                                   T["household_withdrawal"], "withdrawal before the planning point")
                    elif p.customer_id in (late_withdrawals or {}):
                        b = int(late_withdrawals[p.customer_id])
                        dec = "WITHDRAWN_AFTER_PLANNING"
                        late[(t, home, kind)] = b
                    elif override and kind == "ac":
                        h0, h1 = rc["events"]["override_window_hours"]
                        ovr.setdefault(t, []).append(Override(home, "ac", h0 * 4, h1 * 4))
                        dec = "OVERRIDDEN"
                # final assessment with the consent state in force at the planning point
                st_pp = con.state_at(PP)
                fr = FE.assess_residential(opt, p, dev=dev, dt=self.net0.dt[t], date=self.date,
                                           consent_state=st_pp, decision_status=rec.decision_status, ctx=self.ctx)
                if dec == "WITHDRAWN_AFTER_PLANNING":
                    con.to("WITHDRAWN", CS.t_str((0, late[(t, home, kind)])), "withdrew after the planning point",
                           at=(0, late[(t, home, kind)]))
                    led.decide(p.customer_id, offer_id, kind, "WITHDRAWN", "EXPLICIT_OFFER",
                               (0, late[(t, home, kind)]),
                               str(CS.withdrawal_effect((0, late[(t, home, kind)]), PP)))
                if dec == "OVERRIDDEN":
                    h0, h1 = rc["events"]["override_window_hours"]
                    con.to("OVERRIDDEN", f"D {h0:02d}:00", "household override (SYNTHETIC event)", at=(0, h0 * 4))
                    con.to("ACCEPTED", f"D {h1:02d}:00", "override window ended", at=(0, h1 * 4))
                fr = FE.finalise(fr, rec.decision)
                in_plan = bool(fr.executable and opt.kind in OP.ENROLLING)
                standing_setting = bool(fr.executable and opt.kind.startswith("EV_DELAY_"))
                if (t, home, kind) in standing and not (in_plan or standing_setting) and dec != "WITHDRAWN":
                    raise RuntimeError(f"{offer_id}: standing setting without an executable assessment")
                led.step(offer_id, "Decision", decision=rec.decision, decision_status=rec.decision_status,
                         decision_id=rec.decision_id, decided_at=rec.sim_time, final_state=dec)
                led.step(offer_id, "Eligibility", option=fr.option_kind, consent_at_planning_point=st_pp, status=fr.status,
                         action_class=FE.action_class(fr, rec.consent_basis),
                         executable=fr.executable, in_day_ahead_plan=in_plan, standing_setting=standing_setting,
                         outstanding=[c["text"] for c in fr.outstanding_conditions],
                         failed=fr.failed_conditions, reason=rec.resulting_availability)
                rows.append(dict(customer_id=p.customer_id, t=t, home=home, kind=kind, persona=p.persona,
                                 participant=part, option=opt.kind, state=dec, consent=con.state,
                                 feasibility=fr.status, executable=fr.executable, offer_id=offer_id,
                                 band_k=opt.params.get("band_k")))
        policy = HouseholdPolicy(self.adapter.network(), self.date, standing, off, ovr, late)
        return policy, rows, dict(eligible_households=len(elig), participants=len(parts), share=share)

    # -------------------------------------------------------------- sector decisions
    def preauths(self):
        out = {}
        for x in self.sc["pre_authorisations"]:
            out[x["customer_id"]] = CS.PreAuthorisation(
                x["customer_id"], list(x.get("assets", [])), list(x.get("scope", [])), tuple(x.get("window_hours", ())),
                dict(x.get("max_action") or {}), dict(x.get("max_impact") or {}), list(x.get("scenarios", [])),
                x.get("effective_from", ""), x.get("expiry", ""), bool(x.get("withdrawn", False)))
        return out

    def preauth_check(self, pa, prof, st, opt):
        """Ex-ante check: the offer window is the store's active window; the proposed action is the most it could
        shift (its expected requirement); the impact is the expected shortfall (0: the requirement is hard in the
        LP). Ex-post, the audit checks the realised shift and shortfall against the same limits."""
        on = np.where(np.asarray(st.p_max, float) > 0)[0]
        win = (int(on.min()), int(on.max()) + 1) if on.size else (0, 0)
        need = float(sum(v for _, v in st.req)) if st.req else float(np.sum(CO._ref(st)) * DT_H)
        act = {CS.ACTION_METRIC.get(st.kind, "?"): need}
        imp = {CS.IMPACT_METRIC.get(st.kind, "?"): 0.0}
        return pa.check(prof.customer_id, st.name, st.kind, opt.kind, self.sc["base"]["scenario"], self.date, win,
                        act, imp), dict(offer_window=win, action=act, impact=imp)

    def sector_decisions(self, led, fdec, reqs, dtime=None):
        T = self.T
        PP = T["planning_point"]
        pre = self.preauths()
        req_by = {(r["asset"], r["store"]): r for r in reqs}
        ctrl, reasons, planning_assets, rows = set(), {}, {}, []
        for a in self.assets:
            prof = self.by_id.get(a.id) or self.by_id.get(f"UTILITY-{a.id}")
            choice = fdec.get(a.id, "REJECT")
            changes = {}
            for st in a.stores:
                opts = OP.sector_options(prof, a, self.cfg)
                mine = [o for o in opts if o.asset == st.name]
                offer_id = f"{led.scenario}:{a.id}:{st.name}"
                led.step(offer_id, "Offer", options=[o.kind for o in mine], issued=CS.t_str(T["site_offer"]))
                cand = [o for o in mine if not o.is_default]
                opt = cand[0] if cand else mine[0]
                r = req_by.get((a.id, st.name))
                pst, note = None, None
                if r is not None:
                    pst, note = _requirement_copy(st, r), r["note"]
                utility = opt.kind == "UTILITY_DISPATCH"
                fr0 = FE.assess_store(opt, prof, a, st, self.cfg, consent_state=None if utility else "OFFERED",
                                      planning_store=pst, scenario_note=note, ctx=self.ctx)
                led.step(offer_id, "Feasibility", option=fr0.option_kind, status=fr0.status, failed=fr0.failed_conditions,
                         binding=fr0.binding_constraints, evidence=fr0.gates["operational"]["evidence"])
                technical_fail = any(g["outcome"] in ("FAIL", "UNKNOWN") for n, g in fr0.gates.items()
                                     if n != "participation")
                con = led.consent(prof.customer_id, st.name)
                td, to_ = T["site_decision"], T["site_offer"]
                pa_res, pa_info, basis = None, None, "EXPLICIT_OFFER"
                rec = None
                if utility:
                    dec, basis = "UTILITY_RESOURCE", "UTILITY_RESOURCE"
                elif opt.kind == "CONTINUE_NORMAL":
                    dec, basis = "NOT_OFFERED", "NONE"
                    con.to("INFEASIBLE", CS.t_str(to_), f"{opt.params.get('allowlist')}: only CONTINUE_NORMAL", at=to_)
                else:
                    con.to("ELIGIBLE", CS.t_str(to_), at=to_)
                    if choice == "PRE_AUTHORISED" and prof.customer_id in pre:
                        pa_res, pa_info = self.preauth_check(pre[prof.customer_id], prof, st, opt)
                        basis = "PRE_AUTHORISATION"
                        if pa_res[0]:
                            con.to("PRE_AUTHORISED", CS.t_str(to_), "standing pre-authorisation", at=to_)
                        else:
                            con.to("OFFERED", CS.t_str(to_), "outside the pre-authorisation: explicit offer", at=to_)
                    else:
                        con.to("OFFERED", CS.t_str(to_), "offer sent", at=to_)
                    if technical_fail:
                        dec = "ACCEPTED" if choice in ("ACCEPT", "PRE_AUTHORISED", "WITHDRAW", "LATE") else "REJECTED"
                        if choice == "PRE_AUTHORISED" and not (pa_res and pa_res[0]):
                            dec = "NO_ANSWER"
                        con.to("INFEASIBLE", CS.t_str(td), f"customer {dec.lower()}; technically "
                               f"{fr0.status}: {'; '.join(fr0.failed_conditions or fr0.unknown_conditions)}", at=td)
                    elif choice == "PRE_AUTHORISED" and pa_res and pa_res[0]:
                        dec = "ACCEPTED"
                        con.to("ACCEPTED", CS.t_str(td), "within every pre-authorisation limit", at=td)
                    elif choice == "ACCEPT":
                        dec = "ACCEPTED"
                        con.to("ACCEPTED", CS.t_str(td), "site accepted", at=td)
                    elif choice == "WITHDRAW":
                        dec = "ACCEPTED"
                        con.to("ACCEPTED", CS.t_str(td), "site accepted", at=td)
                        led.decide(prof.customer_id, offer_id, st.name, "ACCEPTED", basis, td, "site accepted")
                        dec = "WITHDRAWN"
                        con.to("WITHDRAWN", CS.t_str(T["site_withdrawal"]), "site withdrew before the planning point",
                               at=T["site_withdrawal"])
                    elif choice == "LATE":
                        dec = "ACCEPTED"
                        con.to("ACCEPTED", CS.t_str(T["late_decision"]), "accepted after the planning point",
                               at=T["late_decision"])
                        rec = led.decide(prof.customer_id, offer_id, st.name, "ACCEPTED", basis, T["late_decision"],
                                         "site accepted late", valid_until=T["day_end"], planning_point=PP)
                        con.to("EXPIRED", CS.t_str(T["day_end"]), rec.closure_reason, at=T["day_end"])
                    elif choice == "EXPIRE" or (choice == "PRE_AUTHORISED" and not (pa_res and pa_res[0])):
                        dec = "NO_ANSWER"
                        con.to("EXPIRED", CS.t_str(PP), "no answer by the planning point; offer for day D only",
                               at=PP)
                    else:
                        dec = "REJECTED"
                        con.to("REJECTED", CS.t_str(td), "site refused", at=td)
                at = T["late_decision"] if choice == "LATE" else (T["site_withdrawal"] if dec == "WITHDRAWN" else td)
                if rec is None:
                    rec = led.decide(prof.customer_id, offer_id, st.name, dec, basis, at,
                                     f"{choice}; technical {fr0.status}", restrictions=dict(service=st.service),
                                     valid_until=T["day_end"], planning_point=PP)
                st_pp = None if utility else con.state_at(PP)
                fr = FE.assess_store(opt, prof, a, st, self.cfg, consent_state=st_pp,
                                     decision_status=rec.decision_status if rec.decision == "ACCEPTED" else None,
                                     planning_store=pst, scenario_note=note, ctx=self.ctx,
                                     preauth=pa_res if basis == "PRE_AUTHORISATION" else None)
                ok = bool(fr.executable and opt.kind != "CONTINUE_NORMAL")
                if ok:
                    ctrl.add((a.id, st.name))
                    if pst is not None:
                        changes[st.name] = {k: getattr(pst, k) for k in ("p_min", "s_min")}
                else:
                    reasons[(a.id, st.name)] = f"{dec}; {fr.status}" + (
                        f" ({'; '.join(fr.failed_conditions or [c['text'] for c in fr.outstanding_conditions])})"
                        if (fr.failed_conditions or fr.outstanding_conditions) else "")
                FE.finalise(fr, dec)
                led.step(offer_id, "Decision", decision=dec, basis=basis, decision_id=rec.decision_id,
                         decision_status=rec.decision_status, decided_at=rec.sim_time)
                led.step(offer_id, "Eligibility", option=fr.option_kind, consent_at_planning_point=st_pp, status=fr.status,
                         action_class=FE.action_class(fr, basis),
                         executable=fr.executable, controllable=ok,
                         reason=reasons.get((a.id, st.name), "controllable"),
                         preauthorisation=None if pa_res is None else dict(covered=pa_res[0], reasons=pa_res[1],
                                                                           **pa_info))
                rows.append(dict(asset=a.id, store=st.name, sector=a.sector, option=opt.kind, decision=dec,
                                 choice=choice, basis=basis, consent=con.state, consent_at_planning_point=st_pp,
                                 technical_status=fr0.status, feasibility=fr.status, executable=fr.executable,
                                 controllable=ok, binding=fr.binding_constraints, failed=fr.failed_conditions,
                                 evidence=fr.gates["operational"]["evidence"], offer_id=offer_id,
                                 preauthorisation=None if pa_res is None else dict(
                                     covered=pa_res[0], reasons=pa_res[1], **pa_info),
                                 feasibility_result=fr.to_json()))
            planning_assets[a.id] = OP.bounded_copy(a, changes) if changes else a
        return ctrl, reasons, planning_assets, rows

    # -------------------------------------------------------------- one case
    def _residential(self, case_id, share, policy, parent):
        key = self.residential_key(policy, parent)
        if key in self._res_cache:
            return self._res_cache[key], True, key
        self.log(f"[{case_id}] Engine 2 coordinated_parent at {share:.0%} participation ...")
        rr = self.adapter.run(self.date, "coordinated_parent", parent_limit_kw=parent, household_policy=policy)
        self._res_cache[key] = rr
        return rr, False, key

    @staticmethod
    def _positive_withdrawn(rr, policy):
        """Withdrawn metered ACs run in 'recover' mode whose measured-day start state is positive (stored cooling)."""
        out = []
        for t, (h, a, r) in zip(rr.tx_ids, rr.runs):
            for i, d in enumerate(flatten(h)):
                key = (t, d.home, d.kind)
                if d.kind == "ac" and d.params.get("svc") and key in policy.measured_off and \
                        policy.withdrawn_mode.get(key, "recover") == "recover" and r.dev_state[i, 0] > 1e-12:
                    out.append(key)
        return out

    def residential_key(self, policy, parent):
        return (policy.signature(), hashlib.sha256(np.ascontiguousarray(np.round(parent, 9)).tobytes()).hexdigest())

    def run_case(self, case_id, share, fdec=None, reqs=(), late_withdrawals=None):
        t0 = time.time()
        fdec = dict(self.sc["facility_decisions"], **(fdec or {}))
        led = CS.Ledger(case_id, self.date)
        policy, hrows, hinfo = self.residential_decisions(led, share, late_withdrawals=late_withdrawals)
        ctrl, reasons, pa, srows = self.sector_decisions(led, fdec, reqs)
        A = [pa[a.id] for a in self.assets]
        own = {a.id: {s.name for s in a.stores if (a.id, s.name) not in ctrl} for a in A}
        plans, pinfo = CO.plan(A, "coordinated", self.city.tariff, city=self.city,
                               background={self.cr.rnode: self.res_fc}, controllable=ctrl)
        ex = {a.id: CO.execute(a, plans[a.id], own_control=own[a.id]) for a in A}
        planned = {a.id: CO.execute(a, plans[a.id], realised=False, own_control=own[a.id])[1] for a in A}
        parent = np.full(BLOCKS, np.inf)
        for nid in self.city.ancestors(self.cr.rnode):
            L = self.city.nodes[nid].limit_kw
            if L is None:
                continue
            other = sum((planned[a] for a in self.city.assets_under(nid)), np.zeros(BLOCKS))
            parent = np.minimum(parent, L - other)
        parent = np.clip(parent, 0.0, None)
        rr, reused, key = self._residential(case_id, share, policy, parent)
        positive = self._positive_withdrawn(rr, policy)
        two_pass = sorted("|".join(map(str, k)) for k in positive)
        if positive:
            # a withdrawn AC starts the day with stored cooling: re-run with it in 'decay' mode (the warm-up days are
            # identical, so its start state is unchanged); see options.withdrawn_ac_own_control
            policy = HouseholdPolicy(policy.net, self.date, policy.standing, policy.measured_off, policy.overrides,
                                     policy.late, {**policy.withdrawn_mode, **{k: "decay" for k in positive}})
            rr, reused, key = self._residential(case_id, share, policy, parent)
            assert not self._positive_withdrawn(rr, policy), "stored-cooling mode selection did not converge"
        reg = FlexRegistry(self.city)
        for a in A:
            reg.add_asset(a, S.default_schedule, controllable=ctrl, reasons=reasons)
        out = self._outcomes(case_id, share, led, policy, hrows, hinfo, srows, ex, rr, plans, pinfo, own, A, reg)
        out["residential_cache_key"] = list(key)
        out["residential"]["withdrawn_stored_cooling_second_pass"] = two_pass
        out["residential_run_reused"] = reused
        out["canonical_assets_unchanged"] = self._asset_hash() == self.asset_hash0
        out["runtime_s"] = round(time.time() - t0, 1)
        return out

    # -------------------------------------------------------------- outcomes
    def _outcomes(self, case_id, share, led, policy, hrows, hinfo, srows, ex, rr, plans, pinfo, own, A, reg):
        u = self.unmanaged()
        base = u["base"]
        dv, dvb = device_outcomes(rr), device_outcomes(base)
        sec_net = {aid: v[1] for aid, v in ex.items()}
        series = self.cr.node_series(sec_net, rr.tx_net())
        useries = self.cr.node_series({aid: v[1] for aid, v in u["ex"].items()}, base.tx_net())
        bit = {t: bool(np.array_equal(r.net_kw, rb.net_kw) and np.array_equal(r.dev_kw, rb.dev_kw))
               for t, (_, _, r), (_, _, rb) in zip(rr.tx_ids, rr.runs, base.runs)}
        idx = {}
        for t, (h, a, r), (_, _, rb) in zip(rr.tx_ids, rr.runs, base.runs):
            for j, d in enumerate(flatten(h)):
                idx[(t, d.home, d.kind)] = (r, rb, j, d)
        nonpart_identical = True
        homes = {}
        for row in hrows:
            k = (row["t"], row["home"], row["kind"])
            o, ob = dv[k], dvb[k]
            r, rb, i, d = idx[k]
            moved = float(0.5 * np.abs(r.dev_kw[i] - rb.dev_kw[i]).sum() * DT_H)
            planned_dev = float(0.5 * np.abs(r.cmd_kw[i] - rb.dev_kw[i]).sum() * DT_H) if r.cmd_kw is not None else None
            if not row["participant"] and not np.array_equal(r.dev_kw[i], rb.dev_kw[i]):
                nonpart_identical = False
            led.step(row["offer_id"], "Plan", planner="Engine 2 coordinated_parent (00:00 day-ahead, hourly re-plan)"
                     if row["option"] in OP.ENROLLING and row["state"] in ("ACCEPTED", "OVERRIDDEN",
                                                                         "WITHDRAWN_AFTER_PLANNING") else
                     "none (normal behaviour, own control or standing setting)",
                     commanded_deviation_kwh=None if planned_dev is None else round(planned_dev, 4))
            led.step(row["offer_id"], "Execution", energy_moved_kwh=round(moved, 4))
            oc = {}                                # no per-home metered kWh is reported (licence)
            if row["kind"] == "ac":
                lim = row["band_k"] if row["state"] in ("ACCEPTED", "OVERRIDDEN", "WITHDRAWN",
                                                        "WITHDRAWN_AFTER_PLANNING") else None
                oc.update(k_hours=round(o["k_hours"], 4), k_hours_unmanaged=round(ob["k_hours"], 4),
                          max_band_k=round(o["max_band_k"], 4), band_limit_k=lim,
                          start_debt_k=round(o.get("start_debt_k", 0.0), 4), end_debt_k=round(o.get("end_debt_k", 0.0), 4),
                          debt_increase_blocks=o.get("debt_increase_blocks", 0),
                          recovery_kwh=round(o.get("energy_above_own_use_kwh", 0.0), 4)
                          if row["state"] == "WITHDRAWN" else None)
                if row["state"] == "WITHDRAWN" and d.params.get("svc"):
                    oc.update(start_stored_cooling_kwh=round(max(o["start_state_kwh"], 0.0), 6),
                              withdrawn_mode=policy.withdrawn_mode.get(k, "recover"),
                              state_balance_error_kwh=float(np.abs(
                                  np.diff(r.dev_state[i]) - (r.dev_kw[i] - np.asarray(d.params["b"])) * DT_H
                                  + np.where(r.dev_state[i, :-1] > 0, d.params["loss"] * r.dev_state[i, :-1], 0.0)
                              ).max()))
                if row["state"] == "WITHDRAWN_AFTER_PLANNING" and d.params.get("svc"):
                    b0 = int(policy.late[k])
                    debt = np.clip(-r.dev_state[i], 0, None)
                    oc.update(late_withdrawal_block=b0,
                              debt_increase_blocks_after_withdrawal=int((np.diff(debt[b0:]) > 1e-12).sum()))
            if row["kind"] == "ev":
                oc.update(ready=o["ready"], short_kwh=round(o["short_kwh"], 4), ready_unmanaged=ob["ready"])
            if row["kind"] == "pump":
                oc.update(tank_never_empty=bool(o["level_min_kwh"] >= -1e-9))
            led.step(row["offer_id"], "Outcome", **oc)
            row.update(outcome=oc, energy_moved_kwh=round(moved, 4))
            h = homes.setdefault(row["customer_id"], dict(persona=row["persona"], participant=row["participant"],
                                                         t=row["t"], dK=0.0, K=0.0, ev_short=0.0, states=[]))
            h["states"].append(row["state"])
            if row["kind"] == "ac":
                h["dK"] += o["k_hours"] - ob["k_hours"]
                h["K"] += o["k_hours"]
            if row["kind"] == "ev":
                h["ev_short"] += o["short_kwh"]
        # sector trace completion
        for row in srows:
            aid, sn = row["asset"], row["store"]
            o = ex[aid][0][sn]
            ou = u["ex"][aid][0][sn]
            st_ = {a.id: {x.name: x for x in a.stores} for a in A}[aid][sn]
            led.step(row["offer_id"], "Plan", controllable=row["controllable"],
                     planned_deviation_kwh=round(float(0.5 * np.abs(plans[aid][sn] - CO._ref(st_)).sum() * DT_H), 4))
            mv = float(0.5 * np.abs(o["p"] - ou["p"]).sum() * DT_H)
            led.step(row["offer_id"], "Execution", own_control=bool(o.get("own_control", False)),
                     energy_moved_vs_unmanaged_kwh=round(mv, 4), service_protection_kwh=round(
                         o["protect_up_kwh"] + o["protect_down_kwh"], 4))
            met = bool(o["bounds_ok"] and all(r_["met"] for r_ in o.get("requirements", []))
                       and o.get("recovery", {}).get("met", True) and o.get("ready", True))
            short = float(o.get("short_kwh", 0.0))
            led.step(row["offer_id"], "Outcome", service_met=met, bounds_ok=bool(o["bounds_ok"]),
                     short_kwh=round(short, 4))
            row.update(energy_moved_kwh=round(mv, 4), service_met=met, short_kwh=round(short, 4))
        # aggregates
        res_out = self.adapter.outcomes(rr, base)
        acs = [r for r in hrows if r["kind"] == "ac"]
        band_ok = all(r["outcome"]["max_band_k"] <= r["outcome"]["band_limit_k"] + 1e-9 for r in acs
                      if r["outcome"].get("band_limit_k") is not None)
        wd = [r for r in acs if r["state"] == "WITHDRAWN"]
        withdrawn = dict(
            withdrawn_households=len({r["customer_id"] for r in hrows if r["state"] == "WITHDRAWN"}),
            withdrawn_ac=len(wd),
            withdrawn_ac_with_start_debt=sum(r["outcome"]["start_debt_k"] > 1e-9 for r in wd),
            withdrawn_ac_with_end_debt=sum(r["outcome"]["end_debt_k"] > 1e-9 for r in wd),
            withdrawn_ac_debt_increase_blocks=sum(r["outcome"]["debt_increase_blocks"] for r in wd),
            recovery_kwh=round(sum(r["outcome"]["recovery_kwh"] or 0.0 for r in wd), 4),
            max_k_hours=round(max([r["outcome"]["k_hours"] for r in wd], default=0.0), 4),
            max_start_debt_k=round(max([r["outcome"]["start_debt_k"] for r in wd], default=0.0), 4),
            recovering_devices=len(policy.recovering))
        dKs = np.array([h["dK"] for h in homes.values()]) if homes else np.zeros(0)
        Ks = np.array([h["K"] for h in homes.values()]) if homes else np.zeros(0)
        comfort = dict(households_assessed=len(homes), mean_dK_hours=round(float(dKs.mean()), 4) if dKs.size else 0.0,
                       max_home_k_hours=round(float(Ks.max()), 4) if Ks.size else 0.0,
                       max_home_dK_hours=round(float(dKs.max()), 4) if dKs.size else 0.0,
                       max_deviation_k=round(max([r["outcome"]["max_band_k"] for r in acs], default=0.0), 4),
                       homes_over_1Kh_warmer=int((dKs > TOL_HOME_KH).sum()),
                       homes_over_10Kh_warmer=int((dKs > 10.0).sum()),
                       homes_warmer_than_unmanaged=int((dKs > 1e-9).sum()),
                       note="1 K.h and 10 K.h are reporting thresholds, not comfort standards")
        bill = self._bill_stats(res_out)
        persona_tab = {}
        for h in homes.values():
            g = persona_tab.setdefault(h["persona"] if h["participant"] else "non-participant",
                                       dict(households=0, ac_dK_hours=0.0, warmer_than_unmanaged_over_1Kh=0,
                                            ev_short_kwh=0.0))
            g["households"] += 1
            g["ac_dK_hours"] += h["dK"]
            g["warmer_than_unmanaged_over_1Kh"] += int(h["dK"] > TOL_HOME_KH)
            g["ev_short_kwh"] += h["ev_short"]
        for g in persona_tab.values():
            g["ac_dK_hours"], g["ev_short_kwh"] = round(g["ac_dK_hours"], 3), round(g["ev_short_kwh"], 4)
        states = {}
        for r in hrows:
            states[r["state"]] = states.get(r["state"], 0) + 1
        nodes = {k: dict(node_metrics(s, lim), type=typ) for k, (s, lim, typ) in series.items()}
        unodes = {k: dict(node_metrics(s, lim), type=typ) for k, (s, lim, typ) in useries.items()}
        sect = self.cr._sector_outcomes(ex, sec_net, self.city.tariff)
        for o in sect["assets"].values():
            o.pop("_p_flex", None)
        ev_groups = self._ev_groups(hrows, idx)
        pumps = [r for r in hrows if r["kind"] == "pump"]
        return dict(
            case=case_id, date=self.date, participation_share=share, participation=hinfo,
            residential=dict(device_states=states, enrolled_on_measured_day=sum(
                c["enrolled"] for c in policy.calls if c["measured"]),
                warmup_calls=sum(not c["measured"] for c in policy.calls),
                household_policy_calls=policy.calls, policy_signature=policy.signature(),
                outcomes=res_out, persona_outcomes=persona_tab, comfort=comfort, bill=bill,
                withdrawn=withdrawn, ac_individual_band_respected=band_ok,
                ac_homes_warmer_than_unmanaged_over_1Kh=comfort["homes_over_1Kh_warmer"],
                non_participant_devices_identical_to_unmanaged=nonpart_identical,
                ev_ready=sum(1 for r in hrows if r["kind"] == "ev" and r["outcome"]["ready"]),
                ev_total=sum(1 for r in hrows if r["kind"] == "ev"), ev_groups=ev_groups,
                pump_service=dict(pumps=len(pumps), never_empty=sum(r["outcome"]["tank_never_empty"] for r in pumps),
                                  water_unmet_kwh=round(float(sum(rr_.unmet.get("water_kwh", 0.0)
                                                                  for _, _, rr_ in rr.runs)), 4)),
                bit_identical_to_unmanaged=bit,
                parent_limit_kw=None if rr.parent_limit is None else _r(rr.parent_limit, 2),
                head_series=_r(rr.head_net(), 2)),
            sectors=dict(decisions=srows, outcomes=sect, controllable=sorted(f"{a}:{s}" for a, s in
                                                                           {(x["asset"], x["store"]) for x in srows
                                                                            if x["controllable"]}),
                         plan_info={k: v for k, v in pinfo.items() if not k.endswith("_s")}),
            network=dict(nodes=nodes, unmanaged_nodes=unodes),
            registry_excluded=[dict(id=e.id, reason=e.excluded) for e in reg.excluded()],
            ledger=led.to_json(),
            labels=dict(customers=CU.SYNTH, households="synthetic population from 84 real CEEW meters",
                        sectors="SYNTHETIC / ASSUMED", network="SYNTHETIC, active power only",
                        revision="Stage 11C corrected revision (stage11c-corrections)"))

    @staticmethod
    def _bill_stats(o):
        """Household ToD bill change per home with flexible devices (Engine 1 bill definition, ASSUMED tariff)."""
        b = o["bill_change_rs_day"]
        return dict(mean_rs_day=round(b["mean"], 4), median_rs_day=round(b["median"], 4),
                    max_increase_rs_day=round(b["max"], 4), p05=round(b["p05"], 4), p95=round(b["p95"], 4),
                    higher_bill_homes=o["worse_off"], lower_bill_homes=o["better_off"],
                    higher_by_more_than_rs1=o["worse_off_material"],
                    statement="Customer economic benefit has not been demonstrated.")

    def _ev_groups(self, hrows, idx):
        """Rebound evidence: aggregate measured-day EV power by accepted option vs the unmanaged run."""
        out = {}
        for row in hrows:
            if row["kind"] != "ev":
                continue
            g = row["option"] if row["state"] == "ACCEPTED" else "normal_or_other"
            r, rb, i, _ = idx[(row["t"], row["home"], "ev")]
            G = out.setdefault(g, dict(n=0, p=np.zeros(BLOCKS), pb=np.zeros(BLOCKS)))
            G["n"] += 1
            G["p"] += r.dev_kw[i]
            G["pb"] += rb.dev_kw[i]
        res = {}
        tot, totb = np.zeros(BLOCKS), np.zeros(BLOCKS)
        for g, G in sorted(out.items()):
            tot += G["p"]
            totb += G["pb"]
            res[g] = dict(n=G["n"], energy_kwh=round(float(G["p"].sum() * DT_H), 3),
                          energy_unmanaged_kwh=round(float(G["pb"].sum() * DT_H), 3),
                          peak_kw=round(float(G["p"].max()), 3), peak_block=int(G["p"].argmax()),
                          peak_unmanaged_kw=round(float(G["pb"].max()), 3), peak_unmanaged_block=int(G["pb"].argmax()))
        res["all"] = dict(peak_kw=round(float(tot.max()), 3), peak_block=int(tot.argmax()),
                          peak_unmanaged_kw=round(float(totb.max()), 3), peak_unmanaged_block=int(totb.argmax()))
        return res


def _requirement_copy(st, r):
    """A copy of one store with a scenario's process / service requirement (the canonical store is untouched)."""
    import copy
    s = copy.deepcopy(st)
    win = S.window(*r["hours"])
    if r["type"] == "min_power_equals_reference":
        ref = CO._ref(st)
        s.p_min = np.where(win, np.maximum(ref, np.asarray(st.p_min, float)), np.asarray(st.p_min, float))
    elif r["type"] == "min_level":
        cap = float(st.meta.get("reservoir_m3", np.max(st.s_max)))
        smin = np.asarray(st.s_min, float).copy()
        steps = st.steps()
        smin[win[steps]] = np.maximum(smin[win[steps]], r["level"] * cap)
        s.s_min = smin
    else:
        raise ValueError(r["type"])
    return s


def canonical_hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()
