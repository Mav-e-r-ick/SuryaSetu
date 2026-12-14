"""
Reliability valuation from the committed Stage 11B results (PROVISIONAL - SCENARIO LEVEL; Stage 11B is
closure-audited, not formally accepted).

Physical first: ENS by sector, customer-hours, SAIDI/SAIFI, critical unserved energy, DG fuel and exhaustion,
supply-off intervals. Monetisation is sector-gated: households only, as a HYPOTHETICAL sensitivity (WTP-based VoLL);
every other sector stays physical; hospital critical unserved energy is never monetised. No annual EENS.
"""
from __future__ import annotations

MONETISABLE_SECTORS = ("residential",)
LABEL = "PROVISIONAL - SCENARIO LEVEL"


class ValuationError(ValueError):
    pass


def physical(R):
    m = R["metrics"]
    num = lambda x, d: d if x is None else x
    crit = {k: dict(unserved_critical_kwh=round(num(v.get("unserved_critical_kwh"), 0.0), 3),
                    availability_window=None if v.get("availability_window") is None
                    else round(v["availability_window"], 6)) for k, v in m["critical"].items()}
    backup = [dict(id=b["id"], type=b.get("type"), served_kwh=round(b.get("served_kwh", 0.0) or 0.0, 3),
                   fuel_used_l=b.get("fuel_used_l"), exhausted_at=b.get("exhausted_at"))
              for b in R.get("backup", [])]
    off = {k: v for k, v in sorted(R.get("supply_off", {}).items())}
    return dict(ens_kwh=round(m["ens_kwh"], 3), customer_hours=round(m["customer_hours_interrupted"], 3),
                saidi_min=round(m["saidi_min_per_customer"], 4), saifi=round(m["saifi_per_customer"], 6),
                ens_by_sector_kwh={s: round(v["ens_kwh"], 3) for s, v in sorted(m["by_sector"].items())},
                customer_hours_by_sector={s: round(v["customer_hours"], 3) for s, v in sorted(m["by_sector"].items())},
                critical=crit, backup=backup, supply_off_intervals=off, label=LABEL,
                eens="not computed (no failure-frequency model; one outage day)")


def value_ens(sector, ens_kwh, voll_inr_kwh):
    if sector not in MONETISABLE_SECTORS:
        raise ValuationError(f"{sector} ENS is not monetised (no defensible Indian evidence)")
    return ens_kwh * voll_inr_kwh


def value_critical(*a, **k):
    raise ValuationError("hospital critical unserved energy is a safety outcome and is never monetised")
