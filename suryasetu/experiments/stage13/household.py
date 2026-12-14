"""
Representative household for the customer app on the full-site synthetic network ("Meena — modelled household").

Not the measured DT #4417 household. Devices (AC, pump, EV) are MODELLED (Engine 2 device models); the rest of the
home's load comes from a real CEEW meter profile (CC0 dataset; shown as a privacy courtesy only as modelled figures), so whole-home series and whole-home
bills are never returned: every figure here is computed from the modelled devices only.

Recommendations are produced by the backend: a preview run of the active configuration with this household's
devices accepted. Accept / decline / no response / another window become `customer_decisions` in the run
configuration and are re-optimised by the engine; nothing is changed on the front end only.
"""
from __future__ import annotations

import copy

import numpy as np

from suryasetu.experiments.fullsite import engine as EN
from suryasetu.experiments.remarket import ledger as RL

DT_H = 0.25
HOUSEHOLD = dict(dt="DT-02", home=48, persona="Meena — modelled household",
                 label="MODELLED household on the synthetic full-site network (not the measured DT #4417 household)",
                 selection="first home outside the 88 % enrolment cohort with both an AC and a pump (enrolment order is "
                           "the engine's seeded order), so her decisions add flexibility rather than replace it")
NAMES = dict(ac="Air conditioner", pump="Water pump", ev="EV charger")
EVE, DAY = (72, 92), (36, 68)

DEMO = dict(EN.PRESETS["base_mixed"], name="Stage 13 feasible plan (88 % households)", mode="feasibility_first",
            energy_allowance_kwh=1.0)
DEMO = copy.deepcopy(DEMO)
DEMO["segments"]["residential"]["participation_pct"] = 88
DEMO_NOTE = ("88 % of eligible households enrolled: the smallest participation at which the feasibility diagnostic "
             "finds a zero-overload schedule (ASSUMED SCENARIO participation; not observed). Energy allowance 1 kWh "
             "above the minimum-energy schedule (0.003 % of daily site energy) so that water tanks and similar stores "
             "can carry their small standing losses when operation moves earlier; with 0 kWh most pump moves are blocked.")


def _ranges(mask):
    out, t = [], 0
    m = np.asarray(mask, bool)
    while t < 96:
        if m[t]:
            s = t
            while t < 96 and m[t]:
                t += 1
            out.append(f"{s // 4:02d}:{(s % 4) * 15:02d}–{t // 4:02d}:{(t % 4) * 15:02d}".replace("24:00", "24:00"))
        else:
            t += 1
    return out


def devices_of(ctx, hh=HOUSEHOLD):
    return [d for d in ctx.inp.res[hh["dt"]].devices if d["home"] == hh["home"]]


def decisions_for(cfg, hh=HOUSEHOLD):
    return {d["kind"]: d for d in (cfg.get("customer_decisions") or []) if d["dt"] == hh["dt"] and d["home"] == hh["home"]}


def with_decisions(cfg, decisions, hh=HOUSEHOLD):
    """cfg with this household's decisions replaced (other households' decisions kept)."""
    c = copy.deepcopy(cfg)
    keep = [d for d in (c.get("customer_decisions") or []) if not (d["dt"] == hh["dt"] and d["home"] == hh["home"])]
    c["customer_decisions"] = keep + [dict(dt=hh["dt"], home=hh["home"], kind=k, **v) for k, v in decisions.items()]
    if not c["customer_decisions"]:
        c.pop("customer_decisions")
    return c


def _comp(raw, hh, kind):
    for c in raw["res"]["comps"]:
        if c["player"] == hh["dt"] and c.get("home") == hh["home"] and c["kind"] == kind:
            return c
    return None


def _constraints(d):
    pr = d["params"]
    if d["kind"] == "pump":
        return [f"water tank buffer {pr.get('cap', 1.0):.1f} kWh-equivalent; the tank may never run dry",
                f"standing loss {pr.get('loss', 0) * 100:.1f} % per 15 min of stored water-energy",
                "can run earlier than the normal time (pre-pumping), never later than the water is needed"]
    if d["kind"] == "ac":
        return [f"thermal store {pr.get('cap', 0):.2f} kWh-thermal; comfort band 1 K (borrow up to {pr.get('borrow', 0):.2f})",
                "runs only while the room is normally cooled (occupied periods)",
                f"pre-cooling decays at {pr.get('loss', 0) * 100:.1f} % per 15 min, so it costs extra energy"]
    return ["same energy delivered before departure", "charges only while plugged in"]


CLASS = dict(ac="Comfort service — timing flexible inside the comfort band; never switched off",
             pump="Water service — essential outcome, flexible timing within the tank buffer",
             ev="Transport — departure energy protected; timing flexible while plugged in")


def view(ctx, raw, preview_raw, run_out, hh=HOUSEHOLD, tariff="ASSUMED_base"):
    """Customer-app payload: home, equipment, recommendations (from preview_raw) and the active run's schedule."""
    price = ctx.prices["P-DAM"]
    rate = np.asarray(ctx.hh_tariffs[tariff].rate, float)
    pv = -np.asarray(raw["base"]["leaf"].get(f"{hh['dt']}-PV", np.zeros(96)), float)
    fb = RL.flows_of(raw, raw["base"]["leaf"])
    fr = raw["res"]["flows"]
    dec = decisions_for(raw["cfg"], hh)
    rows = []
    for d in devices_of(ctx, hh):
        k = d["kind"]
        b = np.asarray(d["base_kw"], float)
        cur = _comp(raw, hh, k)
        pre = _comp(preview_raw, hh, k) if preview_raw else None
        rec = np.asarray(pre["p"], float) if pre is not None else None
        av = np.asarray(d["params"].get("avail", np.ones(96)), float) > 0
        if k == "ac":
            av = b > 0
        e_b = float(b.sum() * DT_H)

        def sched(x):
            x = np.asarray(x, float)
            on = x > 1e-3
            w = x.sum()
            dl = x - b
            return dict(times=_ranges(on), energy_kwh=float(w * DT_H),
                        evening_kwh=float(x[EVE[0]:EVE[1]].sum() * DT_H), daytime_kwh=float(x[DAY[0]:DAY[1]].sum() * DT_H),
                        mean_dam_rs_kwh=float((x * price).sum() / w) if w > 1e-9 else None,
                        mean_solar_kw_dt=float((x * pv).sum() / w) if w > 1e-9 else None,
                        bill_change_rs=float((dl * rate).sum() * DT_H),
                        evening_reduction_kwh=float(-dl[EVE[0]:EVE[1]].sum() * DT_H),
                        net_change_kwh=float(dl.sum() * DT_H))
        mv = (b - rec > 1e-3) if rec is not None else np.zeros(96, bool)       # blocks the recommendation moves away from
        to = (rec - b > 1e-3) if rec is not None else np.zeros(96, bool)
        pct = lambda a, m: float((np.abs(fb[a])[m].max() / raw["lims"][a]) * 100) if m.any() else None
        net_reason = dict(
            asset="FDR-01", limit_kw=float(raw["lims"]["FDR-01"]),
            unmanaged_loading_where_moved_from_pct=pct("FDR-01", mv),
            unmanaged_loading_where_moved_to_pct=pct("FDR-01", to),
            dt=hh["dt"], dt_limit_kw=float(raw["lims"][hh["dt"]]),
            dt_loading_where_moved_from_pct=pct(hh["dt"], mv), dt_loading_where_moved_to_pct=pct(hh["dt"], to),
            basis="unmanaged loading (no flexibility) in the blocks the recommendation moves energy away from / to")
        rows.append(dict(
            kind=k, name=NAMES[k], rated_kw=float(d["p_max"]), daily_energy_kwh=e_b,
            normal=sched(b), required_duration_h=e_b / float(d["p_max"]) if d["p_max"] else None,
            permitted_window=_ranges(av | (b > 0)) if k != "ac" else _ranges(b > 0),
            classification=CLASS[k], constraints=_constraints(d), evidence="MODELLED (Engine 2 device model)",
            decision=dec.get(k, {}).get("decision", "not asked"), window=dec.get(k, {}).get("window"),
            scheduled_in_run=cur is not None,
            run_schedule=sched(cur["p"]) if cur is not None else None,
            recommendation=sched(rec) if rec is not None else None,
            recommendation_moves=bool(rec is not None and float((b - rec)[EVE[0]:EVE[1]].sum() * DT_H) > 0.05),
            moved_from=_ranges(mv), moved_to=_ranges(to),
            network_reason=net_reason))
    other = dict(status="WITHHELD", reason="real CEEW meter profile (privacy courtesy): no whole-home series or bill")
    return dict(household=hh, devices=rows, other_household_load=other, tariff=tariff,
                tariff_label="ASSUMED residential ToD tariff (Stage 11D registry)",
                price_label="IEX DAM 2025-06-20, energy-weighted mean over the device's operating blocks",
                today=dict(modelled_device_energy_kwh=sum(r["daily_energy_kwh"] for r in rows),
                           eligible_flexible_devices=len(rows)),
                run_id=run_out.get("run_id"), run_status=(run_out.get("plan") or {}).get("status"),
                fdr01_hourly_unmanaged_kw=[round(float(np.mean(fb["FDR-01"][h * 4:(h + 1) * 4])), 1) for h in range(24)],
                fdr01_hourly_run_kw=[round(float(np.mean(np.asarray(fr["FDR-01"])[h * 4:(h + 1) * 4])), 1)
                                     for h in range(24)])


def reward(raw, nd_row, budget, hh=HOUSEHOLD):
    """Household reward in one delivery scenario: verified evening kWh of her scheduled devices x the delivery
    reward, scaled by the programme's pro-rata factor (budget cap). Nothing for enrolment, notification or Accept."""
    from suryasetu.experiments.remarket import ledger as L
    sc = next(s for s in L.scenarios(raw) if s["code"] == nd_row["code"])
    ver = deliv = 0.0
    for c in raw["res"]["comps"]:
        if c["player"] == hh["dt"] and c.get("home") == hh["home"]:
            d = dict(sector="residential", kind=c["kind"], delta=np.asarray(c["p"], float) - np.asarray(c["base"], float))
            x = sc["deliver"](d)
            red = float(-x[EVE[0]:EVE[1]].sum() * DT_H)
            deliv += red
            if sc["verified"](d):
                ver += red
    rate = budget["params"]["delivery_reward_rs_per_verified_kwh"]
    f = budget["payments"]["pro_rata_factor"]
    ver_pos = max(0.0, ver)
    return dict(scenario=nd_row["code"], delivered_evening_kwh=deliv, verified_evening_kwh=ver_pos,
                verified_kw_avg=ver_pos / 5.0, rate_rs_per_kwh=rate, pro_rata_factor=f,
                reward_rs=ver_pos * rate * f,
                rule="Reward = verified evening kWh x delivery reward x programme pro-rata factor. Enrolment, "
                     "notification and pressing Accept earn nothing.",
                points="SuryaSetu Flex Credits: programme bill-credit points, not carbon credits or RECs")
