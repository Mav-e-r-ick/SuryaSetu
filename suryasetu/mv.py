"""
Measurement & verification: what SuryaSetu did on this transformer, in kW, kWh, rupees, degrees and hours of life.

Two baselines are reported side by side:
  * twin counterfactual - the same day replayed without SuryaSetu (ground truth, only available in simulation)
  * deployable baseline - the forecaster's P50 of 'total' load, trained only on pre-SuryaSetu history.
    This is what a DISCOM can verify against in the field (IPMVP Option C style regression baseline).
The gap between the two is the verification error we would carry in a pilot.
"""
from __future__ import annotations

import numpy as np

from .config import BLOCKS, DT_H, Config, block_of, hhmm
from .thermal import day_cycle

SOLAR = slice(block_of(9), block_of(17))
PEAK = slice(block_of(18), block_of(23))
EVENING = slice(block_of(17), block_of(24) - 1 + 1)   # 17:00-24:00, where the evening peak sits


def tod_rate(cfg: Config):
    t = cfg.tariff
    r = np.full(BLOCKS, t.normal_rs_kwh)
    r[block_of(t.solar_hours[0]):block_of(t.solar_hours[1])] *= 1 - t.solar_discount
    r[block_of(t.peak_hours[0]):block_of(t.peak_hours[1])] *= 1 + t.peak_premium
    return r


def loading(cfg, net):
    return np.abs(net) / cfg.dt.power_factor / cfg.dt.rating_kva


def summarise_run(cfg: Config, act, r):
    K = loading(cfg, r.net_kw)
    th = day_cycle(K, act.temp, cfg.dt)
    pk = int(np.argmax(r.net_kw))
    ev = r.net_kw[EVENING]
    epk = int(np.argmax(ev)) + EVENING.start
    return dict(
        evening_peak_kw=float(ev.max()), evening_peak_time=hhmm(epk),
        evening_peak_loading_pct=float(K[EVENING].max() * 100),
        peak_kw=float(r.net_kw.max()), peak_block=pk, peak_time=hhmm(pk),
        peak_loading_pct=float(K.max() * 100), min_kw=float(r.net_kw.min()),
        energy_kwh=float(r.net_kw.sum() * DT_H),
        evening_kwh=float(r.net_kw[PEAK].sum() * DT_H),
        solar_hours_kwh=float(r.net_kw[SOLAR].sum() * DT_H),
        purchase_cost_rs=float((r.net_kw * act.price).sum() * DT_H),
        hotspot_max_c=float(th["hotspot_max"].max()), loss_of_life_h=th["loss_of_life_h"],
        hotspot=th["hotspot"].tolist(), top_oil=th["top_oil"].tolist(),
        blocks_above_80pct=int((K > 0.8).sum()), blocks_above_90pct=int((K > 0.9).sum()),
        unmet={k: float(v) for k, v in r.unmet.items()},
    )


def household_bills(cfg, homes, act, devs, r, ref=None):
    """Each home's daily bill under the ToD tariff (Rs).

    With `ref` (the baseline run), energy a storage device holds at the end of the day beyond what the
    baseline holds (fuller tank, hotter geyser, fuller inverter or EV battery) is credited at the normal rate:
    it is energy the household will not buy tomorrow, so a single-day comparison stays fair."""
    rate = tod_rate(cfg)
    bills = np.zeros(len(homes))
    for h in homes:
        own = act.base_kw[h.idx] - act.solar_kw[h.idx]
        bills[h.idx] += float((np.clip(own, 0, None) * rate).sum() * DT_H)
    for i, d in enumerate(devs):
        bills[d.home] += float((r.dev_kw[i] * rate).sum() * DT_H)
        if ref is not None and (d.kind in ("pump", "geyser", "inverter", "ev") or d.params.get("svc")):
            eff = d.params.get("eta", 1.0)
            # change in stored energy over the day, vs the baseline's change (works for chained days too)
            banked = ((r.dev_state[i, -1] - r.dev_state[i, 0]) - (ref.dev_state[i, -1] - ref.dev_state[i, 0])) / eff
            bills[d.home] -= float(banked * cfg.tariff.normal_rs_kwh)
    return bills


def verify(cfg: Config, homes, act, base, ss, devs, deployable_baseline=None):
    b, s = summarise_run(cfg, act, base), summarise_run(cfg, act, ss)
    diff = base.net_kw - ss.net_kw
    shifted_evening = float(np.clip(diff[PEAK], 0, None).sum() * DT_H)
    moved_into_solar = float(np.clip(-diff[SOLAR], 0, None).sum() * DT_H)
    purchase_saving = b["purchase_cost_rs"] - s["purchase_cost_rs"]
    conservative = shifted_evening * cfg.tariff.conservative_spread_rs
    bb, bs = household_bills(cfg, homes, act, devs, base), household_bills(cfg, homes, act, devs, ss, ref=base)
    hh_saving = bb - bs
    flex_homes = [h.idx for h in homes if h.devices]
    # share of each home's shifted use that it saved (deck: 10-20% ToD savings on use they shift)
    rate = tod_rate(cfg)
    shifted_value = 0.0
    for i, d in enumerate(devs):
        shifted_value += float((np.clip(base.dev_kw[i] - ss.dev_kw[i], 0, None) * rate).sum() * DT_H)
    days = cfg.days_per_year
    annual_conservative = conservative * days
    annual_actual = purchase_saving * days
    payback_m = cfg.hardware_rs / max(annual_conservative - cfg.software_rs_yr, 1) * 12
    out = dict(
        baseline=b, suryasetu=s,
        peak_reduction_kw=b["evening_peak_kw"] - s["evening_peak_kw"],
        peak_reduction_pct=(b["evening_peak_kw"] - s["evening_peak_kw"]) / b["evening_peak_kw"] * 100,
        daily_peak_reduction_kw=b["peak_kw"] - s["peak_kw"],
        evening_kwh_shifted=shifted_evening,
        solar_hours_kwh_added=moved_into_solar,
        extra_energy_kwh=s["energy_kwh"] - b["energy_kwh"],
        discom_purchase_saving_rs_day=purchase_saving,
        discom_saving_conservative_rs_day=conservative,
        discom_saving_conservative_rs_yr=annual_conservative,
        discom_saving_actual_curve_rs_yr=annual_actual,
        household_tod_saving_rs_day_total=float(hh_saving.sum()),
        household_tod_saving_pct_of_shifted=float(hh_saving.sum() / max(shifted_value, 1e-9) * 100),
        discom_net_after_tod_rs_day=purchase_saving - float(hh_saving.sum()),
        households_worse_off=int((hh_saving[flex_homes] < -0.01).sum()),
        households_worse_off_material=int((hh_saving[flex_homes] < -1.0).sum()),
        worst_household_shortfall_rs_day=float(max(-hh_saving[flex_homes].min(), 0.0)) if flex_homes else 0.0,
        no_loss_credit_rs_day=float(np.clip(-hh_saving, 0, None).sum()),
        discom_net_after_tod_and_credit_rs_day=purchase_saving - float(hh_saving.sum()) - float(np.clip(-hh_saving, 0, None).sum()),
        households_better_off=int((hh_saving[flex_homes] > -0.01).sum()), households_with_devices=len(flex_homes),
        payback_months=payback_m,
        loss_of_life_reduction_pct=(1 - s["loss_of_life_h"] / max(b["loss_of_life_h"], 1e-9)) * 100,
        co2_t_yr_upper_bound=shifted_evening * days * cfg.grid_ef_t_per_mwh / 1000,
        bills_baseline=bb.tolist(), bills_suryasetu=bs.tolist(),
    )
    if deployable_baseline is not None:
        est = deployable_baseline - ss.net_kw
        est_evening = float(np.clip(est[PEAK], 0, None).sum() * DT_H)
        out["deployable_baseline"] = dict(
            evening_kwh_shifted_estimated=est_evening,
            verification_error_pct=(est_evening - shifted_evening) / max(shifted_evening, 1e-9) * 100,
            peak_reduction_estimated_kw=float(deployable_baseline[EVENING].max() - ss.net_kw[EVENING].max()),
        )
    return out
