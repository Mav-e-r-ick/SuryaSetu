"""D1 · Household view for Meena (DT #4417): comfort rules, consent scopes, a one-tap override, Rs/month from A1.

    py -3 -m suryasetu.deck.household          # precomputes Meena's event day with and without a one-tap override (~3 min)

Meena is the replay's own demonstration home (`run_prototype.G["dt"].meena`, a real CEEW meter). Her figures come
from the A1 run (her year of ToD bills, usual vs SuryaSetu, and her no-loss credit) and from one A1 event day
re-run twice with the existing replay: as planned, and with her one-tap override (`simulate.Override`, 30 min).

Access (the WP9 role rules, platform/security.py, unchanged): the demo persona `meena4417` (role residential) is
created at run time in the same platform database as the Business personas. A household sees only its own home:
every other user, the admin and the DISCOM included, is refused (`security.site_access` customer isolation).
"""
from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd

from . import common as C

VERSION = "deck-household/1"
PERSONA = "meena4417"
CUSTOMER = "CUS-DT4417-MEENA"
SITE = "DT4417-MEENA"
RULES = [("ac_max_warmer_c", "AC never more than 1 °C warmer than you set it", "एसी आपकी सेटिंग से 1 °C से ज़्यादा गर्म कभी नहीं"),
         ("ac_never_on", "SuryaSetu never switches your AC on", "सूर्यसेतु आपका एसी कभी चालू नहीं करता"),
         ("earlier_not_later", "pump / geyser runs earlier, never later", "मोटर / गीज़र पहले चलेगा, बाद में कभी नहीं")]
SCOPES = {"grid_operations": "Use my meter data to plan DT #4417", "settlement": "Use my bills to pay my no-loss credit",
          "aggregated_reporting": "Include my home, unnamed, in DISCOM totals", "automation": "Let SuryaSetu shift my pump, geyser and AC",
          "research": "Share my data, unnamed, for research"}
DEFAULT_CONSENT = {"grid_operations": True, "settlement": True, "aggregated_reporting": True, "automation": True, "research": False}
OVERRIDE_MIN = 30


# ---------------------------------------------------------------------------------------------- persona (runtime, append-only rows)
def ensure_persona(d=None) -> dict:
    """Idempotent: Meena's customer, home and demo user in the platform database the Business personas use."""
    from ..platform import security as SEC
    from ..s300 import business_actions as BA
    d = d or BA.db()
    BA.seed(d)
    if d.get("customers", CUSTOMER) is None:
        d.insert("customers", dict(id=CUSTOMER, org_id=None, discom_id=None, segment="residential",
                                   display_name="Meena (DT #4417 replay home)", consumer_category="LT residential",
                                   tariff_id=None, created_at=time.time(), demo=1))
        d.insert("sites", dict(id=SITE, customer_id=CUSTOMER, name="Meena's home, DT #4417 (real CEEW meter, replay)",
                               subtype="home", state="Uttar Pradesh", discom_area="DT #4417 replay", smart_meter=1,
                               solar_status="none", json=dict(provenance="REAL meter, SYNTHETIC devices, SIMULATED_EXECUTION")))
        for k, v in DEFAULT_CONSENT.items():
            SEC.set_consent(d, CUSTOMER, k, v, "deck-seed")
    if d.one("SELECT id FROM users WHERE username = ?", (PERSONA,)) is None:
        import secrets
        SEC.create_user(d, PERSONA, secrets.token_hex(16), "residential", customer_id=CUSTOMER, demo=True)
    return d.one("SELECT id, username, role, customer_id FROM users WHERE username = ?", (PERSONA,))


def authorise(token: str | None, perm: str = "site:read") -> dict:
    """The caller may open Meena's home only as Meena (security.site_access); raises security.AccessDenied."""
    from ..platform import security as SEC
    from ..s300 import business_actions as BA
    d = BA.db()
    ensure_persona(d)
    u = SEC.user_for_token(d, token)
    SEC.site_access(d, u, SITE, perm)
    return u


def consents(d=None) -> dict:
    from ..platform import security as SEC
    from ..s300 import business_actions as BA
    d = d or BA.db()
    return {k: dict(granted=SEC.has_consent(d, CUSTOMER, k), text=SCOPES[k]) for k in SCOPES}


def set_consent(scope: str, granted: bool, actor: str) -> dict:
    from ..platform import security as SEC
    from ..s300 import business_actions as BA
    SEC.set_consent(BA.db(), CUSTOMER, scope, bool(granted), actor)
    return consents()


# ---------------------------------------------------------------------------------------------- the precomputed day
def _meena_day(date: str, override: bool) -> dict:
    from . import transformer_backtest as TB
    from ..simulate import Override, flatten
    from ..config import block_of
    RP, g = TB._rp(), TB._setup()
    m = g["dt"].meena
    h0, a0 = g["dt"].day(pd.Timestamp(date))
    kinds = [dv.kind for dv in h0[m].devices]
    kind = "ac" if "ac" in kinds else (kinds[0] if kinds else None)
    ov = (Override(m, kind, block_of(22, 15), block_of(22, 45)),) if (override and kind) else ()
    h, a, base = RP.chain(date, "baseline")
    _, _, r = RP.chain(date, "suryasetu", overrides=ov)
    mb, ms = RP.day_metrics(g["cfg"], h, a, base), RP.day_metrics(g["cfg"], h, a, r, base=base)
    devs = flatten(h)
    idx = [i for i, dv in enumerate(devs) if dv.home == m]
    return dict(date=date, override=dict(kind=kind, start="22:15", end="22:45") if ov else None, kinds=kinds,
                devices=[dict(kind=devs[i].kind, p_max=float(devs[i].p_max), usual_kw=base.dev_kw[i].round(3).tolist(),
                              suryasetu_kw=r.dev_kw[i].round(3).tolist()) for i in idx],
                home_usual_kw=(a.base_kw[m] + sum(base.dev_kw[i] for i in idx)).round(3).tolist(),
                home_suryasetu_kw=(a.base_kw[m] + sum(r.dev_kw[i] for i in idx)).round(3).tolist(),
                bill_usual_inr=float(mb["bills"][m]), bill_suryasetu_inr=float(ms["bills"][m]),
                dt_evening_peak_kw=float(r.net_kw[68:].max()), meter=h0[m].rules.get("meter"), city=h0[m].rules.get("city"))


def run(force: bool = False, progress=print) -> dict:
    from . import transformer_backtest as TB
    from .discom import event_day
    f1 = C.latest("BT-DT4417")
    if f1 is None:
        raise FileNotFoundError("needs the A1 run (transformer_backtest)")
    a1 = C.jload(f1 / "statement.json")
    g = TB._setup()
    m = int(g["dt"].meena)
    daily = pd.read_csv(f1 / "daily.csv")
    date = str(daily.date[event_day(f1)])
    inputs = dict(version=VERSION, a1=a1["run_id"], home=m, date=date)
    rid = C.run_id("HH", inputs)
    folder = C.RESULTS / rid
    if (folder / "statement.json").exists() and not force:
        return C.jload(folder / "statement.json")
    t = time.time()
    plan, ov = _meena_day(date, False), _meena_day(date, True)
    hh = pd.read_csv(f1 / "households.csv").set_index("home").loc[m]
    months_with_events = sum(1 for r in a1["monthly"] if r["event_days"] > 0)
    st = dict(run_id=rid, version=VERSION, generated=time.strftime("%Y-%m-%d %H:%M"), inputs=inputs,
              banner="REAL METER · SYNTHETIC DEVICES · SIMULATED EXECUTION", persona=PERSONA, site=SITE, home=m,
              meter=plan["meter"], city=plan["city"], rules=[dict(id=i, en=e, hi=h) for i, e, h in RULES],
              scopes=SCOPES, default_consent=DEFAULT_CONSENT,
              money=dict(label="SIMULATED_EXECUTION · ASSUMED tariff (A-DK-BT-05) · A1 run " + a1["run_id"],
                         year_usual_inr=float(hh.bill_usual_inr), year_suryasetu_inr=float(hh.bill_suryasetu_inr),
                         year_change_inr=float(hh.change_inr), no_loss_credit_inr=float(hh.no_loss_credit_inr),
                         year_after_credit_inr=float(hh.bill_after_credit_inr),
                         per_month_inr=float(-(hh.bill_after_credit_inr - hh.bill_usual_inr) / 12),
                         per_event_month_inr=float(-(hh.bill_after_credit_inr - hh.bill_usual_inr) / max(months_with_events, 1)),
                         note=f"SuryaSetu acted on {a1['events']['committed']} event days in {months_with_events} months of 2020; "
                              "the rest of the year is unchanged."),
              day=plan, with_override=ov,
              override_effect=dict(minutes=OVERRIDE_MIN, kind=ov["override"]["kind"] if ov["override"] else None,
                                   bill_change_inr=ov["bill_suryasetu_inr"] - plan["bill_suryasetu_inr"],
                                   dt_peak_change_kw=ov["dt_evening_peak_kw"] - plan["dt_evening_peak_kw"],
                                   label="SIMULATED_EXECUTION"),
              seconds=round(time.time() - t, 1), command="py -3 -m suryasetu.deck.household")
    C.jdump(folder / "statement.json", st)
    progress(f"[deck D1] {rid}: Rs {st['money']['per_month_inr']:.2f}/month")
    return st


def view(token: str | None) -> dict:
    """What Meena sees (after authorise)."""
    authorise(token)
    f = C.latest("HH")
    if f is None:
        raise FileNotFoundError("run py -3 -m suryasetu.deck.household first")
    st = C.jload(f / "statement.json")
    from . import household_ev as HEV
    return dict(st, consent=consents(), ev=HEV.latest())   # her e-car year, if run (household_ev)


def override(token: str | None, minutes: int = OVERRIDE_MIN) -> dict:
    """One tap: recorded in the audit log; the effect shown is the precomputed override of the event day."""
    from ..s300 import business_actions as BA
    u = authorise(token, "automation:override")
    st = view(token)
    BA.db().audit(u["username"], "automation:override", SITE, "ok", minutes=int(minutes), simulated=True)
    return dict(ok=True, minutes=int(minutes), effect=st["override_effect"], label="SIMULATED_EXECUTION: nothing was switched")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true")
    st = run(ap.parse_args(argv).force)
    print(f"{st['run_id']}: Meena (home {st['home']}, meter {st['meter']}) Rs {st['money']['per_month_inr']:.2f}/month; "
          f"override changes her day bill by Rs {st['override_effect']['bill_change_inr']:+.2f}")


if __name__ == "__main__":
    main()
