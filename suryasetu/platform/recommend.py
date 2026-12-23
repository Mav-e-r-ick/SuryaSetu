"""
Explainable recommendations from a schedule comparison (habitual A vs SuryaSetu E).

For every flexible device whose schedule changes, one recommendation states: what to do, why, the preferred window,
an alternative, the energy moved, the expected bill impact (that device alone, under the customer's tariff and export
settlement), the customer impact, a confidence grade and the approval options. Savings are computed by re-billing the
day with only that device changed; they are never typed in. A device whose move saves less than Rs 0.50 a day is not
recommended (noise, not advice).
"""
from __future__ import annotations

import numpy as np

from .flexibility import _hh
from .forecasting import windows
from .scheduler import BLOCKS, DT_H, evaluate, static_schedule

MIN_SAVING_RS = 0.5


def _span(kw):
    on = np.where(np.asarray(kw) > 1e-6)[0]
    if not len(on):
        return None
    return int(on.min()), int(on.max()) + 1


def _runs(mask) -> list[tuple[int, int]]:
    """Contiguous runs of True blocks, (start, end) with end exclusive."""
    m = np.asarray(mask, bool)
    out, s = [], None
    for t in range(len(m)):
        if m[t] and s is None:
            s = t
        if not m[t] and s is not None:
            out.append((s, t))
            s = None
    if s is not None:
        out.append((s, len(m)))
    return out


def _window_text(kw):
    """Human window for a 96-block power profile; 'all day' when it runs in every block (never '00:00-00:00')."""
    on = np.abs(np.asarray(kw, float)) > 1e-6
    if not on.any():
        return None
    if on.all():
        return "all day"
    return _fmt_runs(_runs(on))


def _fmt_runs(runs, limit=2, gap=2) -> str:
    """'10:15-12:30', or an overnight run joined across midnight ('23:00-05:30'). Runs separated by at most `gap`
    blocks are shown as one period (the exact block-by-block schedule is in profile_kw)."""
    if not runs:
        return "-"
    r = []
    for a, b in runs:
        if r and a - r[-1][1] <= gap:
            r[-1] = (r[-1][0], b)
        else:
            r.append((a, b))
    if len(r) > 1 and r[0][0] == 0 and r[-1][1] == BLOCKS:          # wraps midnight
        r = [(r[-1][0], r[0][1] + BLOCKS)] + r[1:-1]
    r = sorted(r, key=lambda x: x[1] - x[0], reverse=True)[:limit] if len(r) > limit else r
    txt = [f"{_hh(a % BLOCKS)}-{_hh(b % BLOCKS) if b != BLOCKS else '24:00'}" for a, b in sorted(r)]
    return " and ".join(txt) + (" (main periods)" if len(runs) > len(r) and len(r) == limit else "")


def build(site: dict, devices: list[dict], cmp: dict, base_kw, pv_fc: dict, temp_c, tariff: dict,
          monthly_kwh=200.0, connected_kw=3.0, target_date="", data_class: dict | None = None) -> list[dict]:
    flex = [d for d in devices if d["kind"] != "fixed"]
    A = [np.asarray(x) for x in cmp["strategies"]["A"]["device_kw"]]
    if "E" not in cmp["strategies"]:
        return [dict(status="infeasible", reasons=cmp["infeasible"].get("E", []))]
    E = [np.asarray(x) for x in cmp["strategies"]["E"]["device_kw"]]
    pv50 = np.asarray(pv_fc["p50"])
    pv10 = np.asarray(pv_fc["p10"])
    base = np.asarray(base_kw, float) + sum((np.asarray(d["params"]["profile_kw"]) for d in devices
                                             if d["kind"] == "fixed"), np.zeros(BLOCKS))
    evA = evaluate(flex, A, base, pv50, tariff, monthly_kwh, connected_kw)
    evE = evaluate(flex, E, base, pv50, tariff, monthly_kwh, connected_kw)
    bill_A, bill_E = evA["bill"]["total_rs"], evE["bill"]["total_rs"]
    x_rate = float(tariff["settlement"].get("export_rate_rs_kwh", 0.0))
    sw = windows(pv50 > 0.3 * max(pv50.max(), 1e-9)) if pv50.max() > 0 else []
    peak_sun = (sw[0] if sw else None)
    recs = []
    for i, d in enumerate(flex):
        if np.allclose(A[i], E[i], atol=1e-3):
            continue
        trial = list(A)
        trial[i] = E[i]
        ev = evaluate(flex, trial, base, pv50, tariff, monthly_kwh, connected_kw)
        saving = bill_A - ev["bill"]["total_rs"]                   # this device alone, everything else as today
        rest = list(E)
        rest[i] = A[i]
        contribution = evaluate(flex, rest, base, pv50, tariff, monthly_kwh, connected_kw)["bill"]["total_rs"] - bill_E
        if max(saving, contribution) < MIN_SAVING_RS:            # complements (e.g. a battery) count within the plan
            continue
        export_given_up = max(0.0, float((evA["export_kw"] - ev["export_kw"]).sum() * DT_H))
        a_span, e_span = _span(A[i]), _span(E[i])
        moved = float(np.clip(A[i] - E[i], 0, None).sum() * DT_H)
        eve_cut = float(np.clip(A[i] - E[i], 0, None)[72:92].sum() * DT_H)
        in_sun = float((E[i] * (pv50 > 0.05)).sum() * DT_H)
        # confidence: does the device's solar-hour energy fit inside the P10 / P50 surplus?
        sur10 = float(np.clip(pv10 - base, 0, None).sum() * DT_H)
        sur50 = float(np.clip(pv50 - base, 0, None).sum() * DT_H)
        if in_sun <= 1e-6:
            conf, why = "high", "tariff-based: depends only on your ToD tariff"
        elif in_sun <= sur10:
            conf, why = "high", "fits inside the pessimistic (P10) solar surplus"
        elif in_sun <= sur50:
            conf, why = "medium", "fits the expected (P50) surplus but not the pessimistic one"
        else:
            conf, why = "low", "relies on more solar than the expected surplus; part may come from the grid"
        if data_class and data_class.get(d.get("id")) == "ESTIMATED" and conf == "high":
            conf, why = "medium", why + "; device parameters are estimates"
        alt = _span(static_schedule(d, temp_c))
        kind = d.get("asset_type", d["kind"])
        start, end = (e_span or (0, 0))
        on_E = E[i] > 1e-6
        runs = _runs(on_E)
        window = _fmt_runs(runs)
        p_ = d["params"]
        if d["kind"] == "thermal":
            more, less = _runs(E[i] > A[i] + 0.05), _runs(A[i] > E[i] + 0.05)
            window = _fmt_runs(more) if more else window
            impact = (f"temperature stays within {p_['comfort_min_c']:.0f}-{p_['comfort_max_c']:.0f} degC while "
                      f"occupied; it works harder earlier and less later")
            action = (f"Pre-cool with your {d['name']} during {_fmt_runs(more)}"
                      + (f" and let it run less during {_fmt_runs(less)}" if less else "") + ".")
        elif d["kind"] == "battery":
            ch, dis = _runs(E[i] > 1e-6), _runs(E[i] < -1e-6)
            impact = "stores daytime solar for the evening; ends the day at least as charged as it started"
            action = (f"Charge the battery during {_fmt_runs(ch)} and use it during {_fmt_runs(dis)}.")
            window = _fmt_runs(ch)
        elif d["kind"] == "ev":
            impact = f"vehicle still receives {p_['need_kwh']:.1f} kWh before {_hh(p_['plugged'][1])}"
            action = (f"Charge your EV during {window}" + (f" instead of from {_hh(a_span[0])} on arrival" if a_span
                                                          else "") + f"; it is still ready by {_hh(p_['plugged'][1])}.")
        else:
            impact = "same energy and duration, different time; service needs met"
            action = (f"Run your {d['name']} during {window}"
                      + (f" instead of at {_hh(a_span[0])}" if a_span else "") + ".")
        sun_txt = (f"Tomorrow, solar generation is expected to be highest between {_hh(peak_sun[0])} and "
                   f"{_hh(peak_sun[1])}. " if peak_sun and in_sun > 0 else "")
        text = (f"{sun_txt}{action} Estimated evening grid-import reduction: {eve_cut:.2f} kWh. Estimated bill "
                f"impact: Rs {saving:.2f} for the day, subject to your tariff ({tariff['id']}, "
                f"{tariff['settlement']['mode'].replace('_', ' ')}).")
        recs.append(dict(
            site_id=site["id"], asset_id=d.get("id"), asset_name=d["name"], asset_type=kind, model=d["kind"],
            target_date=target_date, text=text,
            reason=("moves energy into forecast solar surplus" if in_sun > 0 else "moves energy out of the peak tariff")
            + ("" if eve_cut <= 0 else " and out of the evening peak"),
            start_block=int(start), end_block=int(end), window=window, runtime_min=int(on_E.sum()) * 15,
            usual_window=_window_text(A[i]),
            alternative=(f"a fixed timer at {_window_text(static_schedule(d, temp_c))}"
                         if alt and alt != e_span else "keep the usual time"),
            energy_shifted_kwh=moved, evening_reduction_kwh=eve_cut, expected_saving_rs=float(saving),
            saving_basis="this device alone, re-billed under the customer's tariff and settlement (day-equivalent)",
            plan_contribution_rs=float(contribution),
            export_given_up_kwh=export_given_up, export_opportunity_cost_rs=export_given_up * x_rate,
            identified_condition=("forecast solar surplus " + (f"{_hh(peak_sun[0])}-{_hh(peak_sun[1])}" if peak_sun
                                                               else "") if in_sun > 0.1 else
                                  "peak-tariff hours in today's usual schedule"),
            supporting_data=dict(pv_forecast_kwh=float(pv50.sum() * DT_H), surplus_p50_kwh=sur50,
                                 surplus_p10_kwh=sur10, device_energy_in_sun_kwh=in_sun),
            risk=("solar may fall short of the forecast; the shortfall is bought from the grid at the ToD price"
                  if in_sun > 0 else "low: depends only on the tariff"),
            approval_required=("standing permission or one-time approval; device must have a compatible controller"
                               if d.get("controller") else "the customer acts by hand (no controller registered)"),
            customer_impact=impact, confidence=conf, confidence_reason=why,
            power_kw=float(np.max(np.abs(E[i]))), profile_kw=E[i].tolist(),
            conditions_met={"the tank requires filling": True, "hot water is needed": True},
            options=["approve once", "reject", "modify the time", "approve and create a standing permission"],
            label="MODELLED"))
    return recs


def no_action(site, bill_A, bill_E, reason=None) -> dict:
    """The explicit 'keep today's schedule' answer, shown when no change is worth MIN_SAVING_RS."""
    return dict(site_id=site["id"], asset_id=None, asset_name="No change recommended", model="none",
                text=(reason or f"Keeping today's schedule is the right call for tomorrow: the best plan would save "
                      f"only Rs {max(bill_A - bill_E, 0):.2f}, below the Rs {MIN_SAVING_RS:.2f} threshold per action."),
                expected_saving_rs=0.0, label="MODELLED", status="no_action")
