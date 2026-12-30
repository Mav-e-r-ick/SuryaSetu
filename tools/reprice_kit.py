"""
Re-price the kit on results already on disk, after a change to the prices in `suryasetu/economics.py`.

Only cost arithmetic is redone: every simulated quantity (purchase saving, ToD revenue given up, no-loss credits,
loading, hours above rating) is read back unchanged from `results/p_annual.json` and `results/p_pilot.json`.
The replay itself (`run_prototype.py`) needs Linux `fork` and is not re-run.

    python tools/reprice_kit.py          # rewrite the economics blocks
    python tools/reprice_kit.py --check  # exit 1 if they are out of date
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from suryasetu.economics import KIT, PRICING, dt_economics, kit_cost  # noqa: E402

RES = ROOT / "results"


def annual(a: dict) -> dict:
    g, pv = a["annual"], a["meta"]["provenance"]
    old = a["economics"]
    relief_full = old["full_kit"]["value_dfpo_upside_rs_yr"] / 2_000
    relief_ev = old["ev_only_kit"]["value_dfpo_upside_rs_yr"] / 2_000
    out = {}
    for owned, tag in ((False, ""), (True, "_owned")):    # devices supplied by SuryaSetu / already in the homes
        full = kit_cost(pv["ev_homes"], pv["ac_controllers"], pv["pump_relays"], owned=owned)
        evk = kit_cost(pv["ev_homes"], 0, 0, owned=owned)
        out["full_kit" + tag] = dt_economics(g["saving_iex_rs_yr"], full, g["hours100_base_yr"], g["max_loading_ss_pct"],
                                             relief_full, tod_loss_rs_yr=g["household_saving_rs_yr_total"],
                                             credit_rs_yr=g["no_loss_credit_rs_yr"])
        out["ev_only_kit" + tag] = dt_economics(g["evonly_saving_iex_rs_yr"], evk, g["hours100_base_yr"],
                                                g["max_loading_evonly_pct"], relief_ev,
                                                tod_loss_rs_yr=g["evonly_hh_saving_rs_yr"],
                                                credit_rs_yr=g["evonly_no_loss_credit_rs_yr"])
    return out


def pilot(p: dict) -> dict:
    for d in p["dts"]:
        d["ev_kit_rs"] = kit_cost(d["devices"]["ev"], 0, 0)["capex_rs"]
        d["ev_kit_owned_rs"] = kit_cost(d["devices"]["ev"], 0, 0, owned=True)["capex_rs"]
    p["total"]["ev_kit_rs"] = sum(d["ev_kit_rs"] for d in p["dts"])
    p["total"]["ev_kit_owned_rs"] = sum(d["ev_kit_owned_rs"] for d in p["dts"])
    return p


def main(check: bool) -> int:
    pa, pp = RES / "p_annual.json", RES / "p_pilot.json"
    a, p = json.loads(pa.read_text(encoding="utf-8")), json.loads(pp.read_text(encoding="utf-8"))
    a2 = dict(a, economics=annual(a))
    a2["meta"] = dict(a["meta"], kit_prices=dict(KIT), fee_after_kit_payback=PRICING["fee_after_kit_payback"],
                      kit_repriced="tools/reprice_kit.py: kit prices from suryasetu/economics.py; simulated values unchanged")
    p2 = pilot(json.loads(json.dumps(p)))
    stale = a2 != a or p2 != p
    if check:
        print("out of date" if stale else "up to date")
        return 1 if stale else 0
    pa.write_text(json.dumps(a2), encoding="utf-8")
    pp.write_text(json.dumps(p2), encoding="utf-8")
    e, f = a2["economics"]["ev_only_kit"], a2["economics"]["full_kit"]
    print(f"EV-first kit Rs {e['kit']['capex_rs']:,}: payback {e['payback_months_headline']:.1f} months "
          f"(fee from day one {e['payback_months_after_fee']:.1f}); full kit Rs {f['kit']['capex_rs']:,}; "
          f"pilot kit Rs {p2['total']['ev_kit_rs']:,}")
    for k in ("ev_only_kit_owned", "full_kit_owned"):
        o = a2["economics"][k]
        pb = o["payback_months_headline"]
        print(f"devices already owned, {k}: Rs {o['kit']['capex_rs']:,}, net before fee Rs {o['discom_net_before_fee_rs_yr']:,.0f}, "
              f"payback {'none' if pb is None else f'{pb:.1f} months'}; pilot Rs {p2['total']['ev_kit_owned_rs']:,}")
    return 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
