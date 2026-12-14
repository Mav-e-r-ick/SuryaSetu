"""
Stage 11C: option generation for existing assets only, and how each accepted option is applied.

Rules:
  * every customer is always offered CONTINUE_NORMAL (keep today's behaviour);
  * options exist only for assets that exist in the model (a request for an absent asset raises NoSuchAsset);
  * no household battery offers (none exists in Engine 2);
  * protected or unclassified stores get CONTINUE_NORMAL only.

Residential options (Engine 2 devices):
  AC     AC_BAND_0.5K / AC_BAND_1.0K : the device is enrolled in the coordinated planner with an individual
         instantaneous comfort limit; svc ACs: borrow = band x 0.22 kWh/K (planner store AND physics clamp);
         modelled ACs: tmax = tset + band. Daily K.h is reported, never claimed to be hard-enforced.
  pump   PUMP_PRESHIFT : enrolled; runs only ahead of use (borrow 0), so water service is never later than today.
  EV     EV_DELAY_k (k = 1, 2, 4 blocks of 15 min): the household's charger starts k blocks after plug-in, as a
         standing setting. Applied through the availability mask (the first k plugged-in blocks are not available)
         and the delayed charging profile at the same rated power (realdt's own session construction); Engine 2
         physics then decides the energy actually delivered by the 07:30 departure. NOT enrolled.
         EV_COORDINATED : enrolled in Engine 2 with its departure-energy guarantee.
Sector options: COORDINATED_SCHEDULE for an ELIGIBLE store with an explicit envelope (the city LP may re-plan it
within its own hard service constraints); BESS-1 UTILITY_DISPATCH (utility resource, no consent).
"""
from __future__ import annotations

import copy
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from . import realdt as R
from .config import BLOCKS
from .customers import ELIGIBLE, PROTECTED, UNCLASSIFIED, UTILITY, classify_store, has_envelope

AC_KWH_PER_K = 0.22
EV_DELAYS = (1, 2, 4)
RES_OPTIONS = {"ac": ("CONTINUE_NORMAL", "AC_BAND_0.5K", "AC_BAND_1.0K"),
               "pump": ("CONTINUE_NORMAL", "PUMP_PRESHIFT"),
               "ev": ("CONTINUE_NORMAL",) + tuple(f"EV_DELAY_{k}" for k in EV_DELAYS) + ("EV_COORDINATED",)}
ENROLLING = {"AC_BAND_0.5K", "AC_BAND_1.0K", "PUMP_PRESHIFT", "EV_COORDINATED"}


class NoSuchAsset(KeyError):
    pass


@dataclass
class Option:
    option_id: str
    customer_id: str
    asset: str                  # device kind (residential) or store name (sector)
    kind: str
    params: dict
    description: str
    is_default: bool = False

    def to_json(self):
        return asdict(self)


def _desc(kind):
    if kind == "CONTINUE_NORMAL":
        return "keep today's behaviour; no control"
    if kind.startswith("AC_BAND_"):
        return f"coordinated AC within an individual {kind[8:-1]} K comfort band (instantaneous limit)"
    if kind == "PUMP_PRESHIFT":
        return "pump may run earlier than use only (tank stays ahead of use)"
    if kind.startswith("EV_DELAY_"):
        k = int(kind.split("_")[-1])
        return f"charger starts {15 * k} min after plug-in (standing setting)"
    if kind == "EV_COORDINATED":
        return "coordinated charging with the 07:30 departure-energy guarantee"
    return kind


def residential_options(profile, device_kinds):
    """Options for one household, one set per EXISTING flexible device kind."""
    out = []
    for kind in device_kinds:
        if kind not in RES_OPTIONS:
            continue
        for k in RES_OPTIONS[kind]:
            p = {}
            if k.startswith("AC_BAND_"):
                p = dict(band_k=float(k[8:-1]))
            elif k.startswith("EV_DELAY_"):
                p = dict(delay_blocks=int(k.split("_")[-1]))
            out.append(Option(f"{profile.customer_id}:{kind}:{k}", profile.customer_id, kind, k, p, _desc(k),
                              k == "CONTINUE_NORMAL"))
    return out


def options_for(profile, asset_name, device_kinds=None, asset=None, cfg=None):
    """Options for one named asset of a customer; raises NoSuchAsset if the customer does not have it."""
    if profile.sector == "residential":
        if asset_name not in (device_kinds or profile.available_assets):
            raise NoSuchAsset(f"{profile.customer_id} has no {asset_name}")
        return residential_options(profile, [asset_name])
    if asset is None or asset_name not in [s.name for s in asset.stores]:
        raise NoSuchAsset(f"{profile.customer_id} has no store {asset_name}")
    return [o for o in sector_options(profile, asset, cfg) if o.asset == asset_name]


def sector_options(profile, asset, cfg):
    out = []
    for s in asset.stores:
        cl, why = classify_store(cfg, asset.id, s)
        base = f"{asset.id}:{s.name}"
        out.append(Option(f"{base}:CONTINUE_NORMAL", profile.customer_id, s.name, "CONTINUE_NORMAL",
                          dict(allowlist=cl), "keep today's control", True))
        if cl == UTILITY:
            out.append(Option(f"{base}:UTILITY_DISPATCH", profile.customer_id, s.name, "UTILITY_DISPATCH",
                              dict(allowlist=cl), "utility dispatch within the battery's operating constraints"))
        elif cl == ELIGIBLE:
            out.append(Option(f"{base}:COORDINATED_SCHEDULE", profile.customer_id, s.name, "COORDINATED_SCHEDULE",
                              dict(allowlist=cl, envelope=has_envelope(s)),
                              f"re-plan within its own hard service constraints ({s.service})"))
    return out


# ------------------------------------------------------------------------------------------------ application
def apply_ac_band(dev, band_k):
    """Individual instantaneous comfort limit (<= 1 K). svc AC: borrow; modelled AC: tmax = tset + band."""
    if band_k > 1.0 + 1e-12 or band_k < 0:
        raise ValueError("comfort band must be within 0..1 K (D2)")
    if dev.params.get("svc"):
        dev.params["borrow"] = band_k * AC_KWH_PER_K
    else:
        dev.params["tmax"] = float(dev.params["tset"]) + band_k


def _delayed(e, k):
    a2 = min(int(e["arrive"]) + int(k), BLOCKS - 1)
    av = np.asarray(e["avail"], bool).copy()
    av[int(e["arrive"]):a2] = False
    return dict(e, arrive=a2, avail=av, base=R._ev_profile(e["p"], e["need"], a2))


def ev_sessions(dt, home, date):
    """(today's session, yesterday's session) of one household EV, exactly as realdt.RealDT.day builds them."""
    di = int(np.clip((pd.Timestamp(date) - dt.rd.dates[0]).days, 0, len(dt.rd.dates) - 1))
    spec = dt.ev[home]
    e = R.ev_day(spec, home, di) if R.EV_STOCHASTIC else spec
    pev = R.ev_day(spec, home, di - 1) if R.EV_STOCHASTIC else spec
    return e, pev, spec


def apply_ev_delay(dev, dt, date, k, k_yesterday=None):
    """Standing charger delay of k blocks for one non-enrolled EV: availability mask and delayed baseline profile
    (today's evening session and the past-midnight tail of yesterday's, both delayed). k = 0 rebuilds the
    original device exactly (tested). k_yesterday (default k) is the delay that was in force for yesterday's
    session: on the day a delay is withdrawn, k = 0 and k_yesterday = the old delay, so the tail of yesterday's
    delayed session is still charged this morning."""
    e, pev, spec = ev_sessions(dt, dev.home, date)
    ed, pd_ = _delayed(e, k), _delayed(pev, k if k_yesterday is None else k_yesterday)
    dev.baseline_kw[:] = R.ev_session_blocks(ed)[0] + R.ev_session_blocks(pd_)[1]
    dev.params["avail"] = ed["avail"]
    dev.params["avail_fc"] = _delayed(spec, k)["avail"]


def ev_delay_shortfall(dt, home, date, k):
    """Screening (usual pattern, expected): energy that a k-block delay would leave undelivered by departure,
    assuming charging at rated power from the delayed start until departure. Realised days are decided by physics."""
    _, _, spec = ev_sessions(dt, home, date)
    a2 = min(int(spec["arrive"]) + int(k), BLOCKS - 1)
    dep = int(spec.get("depart", 30))
    blocks = (BLOCKS - a2) + dep
    return max(float(spec["need"]) - spec["p"] * 0.25 * blocks, 0.0)


def ev_delay_shift(dt, home, date, k):
    """(source blocks, destination blocks, kW) of a k-block charger delay on the usual pattern: the delay removes
    charging from the first k blocks after plug-in and adds it after the original end of the session."""
    _, _, spec = ev_sessions(dt, home, date)
    b0 = R._ev_profile(spec["p"], spec["need"], int(spec["arrive"]))
    b1 = R._ev_profile(spec["p"], spec["need"], min(int(spec["arrive"]) + int(k), BLOCKS - 1))
    return (b0 > b1 + 1e-12), (b1 > b0 + 1e-12), float(spec["p"])


WITHDRAWN_MODES = ("recover", "decay")


def withdrawn_ac_own_control(dev, mode="recover"):
    """Measured-day state of a metered (svc) AC whose household withdrew before the planning point. Not enrolled:
    the planner does not control it; it never pre-cools and never borrows anew. Engine 2's svc physics has fixed
    per-day parameters and the hook cannot see the device's state at midnight, so two exact modes are provided and
    the right one is chosen from the actual initial state (choice_sim.ChoiceRun.run_case, a second Engine 2 pass
    only when needed):
      recover  start state <= 0 (comfort debt or none): own thermostat; the AC runs its own measured use b and,
               while the room is warmer than the household's setting, harder up to its rating until the debt is
               repaid. Store cap 0 (no pre-cooling); the accepted band is kept so the clamp never erases debt.
               Exact for a start state <= 0; it would discard a POSITIVE start state, hence the second mode.
      decay    start state > 0 (stored cooling from the warm-up days): the AC runs its own measured use b; the
               stored cooling is kept and decays at the device's own loss rate (existing physics); cap unchanged
               (it is never refilled: the AC never runs above b), borrow 0 (no new debt). No state discontinuity.
    Recovery energy (above b) is real consumption and is reported."""
    if mode not in WITHDRAWN_MODES:
        raise ValueError(mode)
    pr = dev.params
    if not pr.get("svc"):
        return False                       # modelled AC: its non-enrolled thermostat already returns to tset
    b = np.asarray(pr["b"], float)
    if mode == "recover":
        pr["cap"] = 0.0
        dev.baseline_kw = np.maximum(b, float(dev.p_max))
    else:
        pr["borrow"] = 0.0
        dev.baseline_kw = b.copy()
    return True


def bounded_copy(asset, changes):
    """Deep copy of an asset with bounded changes to named stores; the canonical asset is never mutated.
    changes: {store name: dict(p_min=..., s_min=..., ...)} (arrays of the store's own shape)."""
    a = copy.deepcopy(asset)
    for s in a.stores:
        for k, v in changes.get(s.name, {}).items():
            setattr(s, k, np.asarray(v, float) if isinstance(v, (list, np.ndarray)) else v)
    return a


__all__ = ["Option", "NoSuchAsset", "residential_options", "sector_options", "options_for", "apply_ac_band",
           "apply_ev_delay", "ev_delay_shortfall", "bounded_copy", "ENROLLING", "RES_OPTIONS", "PROTECTED",
           "UNCLASSIFIED"]
