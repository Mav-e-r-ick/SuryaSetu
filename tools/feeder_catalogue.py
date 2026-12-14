"""
Write the Stage 4A feeder configurations to feeders/*.json (stored, reviewable inputs).

    python tools/feeder_catalogue.py

All parameters are ILLUSTRATIVE (approved defaults: DT-01 250 kVA, DT-02 160 kVA, DT-03 100 kVA on a synthetic
11 kV feeder). They are not a utility feeder. Households come from the 84 real CEEW 2020 meters; EVs, PV and devices
are modelled. Each use case changes only the factor it demonstrates; loading is calculated afterwards, never set.

Head capacity rules (chosen before any run):
  reference          head capacity = sum of transformer ratings (510 kVA): no diversity credit
  uc_head_constraint head capacity = 0.75 x sum of ratings (382.5 kVA): a feeder section planned with a diversity
                     allowance, to exercise the feeder-level constraint accounting
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from suryasetu.feeder import FeederConfig  # noqa: E402

SEEDS = {
    "DT-01": dict(assignment=4417, ev_fleet=11, enrolment=2026, diversity=4418),
    "DT-02": dict(assignment=5417, ev_fleet=12, enrolment=2027, diversity=5418),
    "DT-03": dict(assignment=6417, ev_fleet=13, enrolment=2028, diversity=6418),
}
RATINGS = {"DT-01": 250.0, "DT-02": 160.0, "DT-03": 100.0}


def reference():
    tx = []
    for tid, br, pa in (("DT-01", "BR-01", dict(method="round_robin")),
                        ("DT-02", "BR-02", dict(method="fractions", fractions=dict(A=0.40, B=0.35, C=0.25))),
                        ("DT-03", "BR-03", dict(method="round_robin"))):
        tx.append(dict(id=tid, branch=br, rating_kva=RATINGS[tid], power_factor=0.8, capacity_limit_pu=1.0,
                       phase_allocation=pa, description=f"{tid}, {RATINGS[tid]:.0f} kVA (illustrative)",
                       scenario=dict(homes_per_kva=0.8, ev_share=0.15, pv_share=0.15, enrolment=1.0,
                                     seeds=SEEDS[tid])))
    return dict(
        name="three_dt_reference",
        description="Synthetic 11 kV feeder, three transformers on three branches (BR-03 is a lateral off BR-02); "
                    "0.8 homes/kVA everywhere, EV 15 %, PV 15 %, all eligible homes enrolled",
        feeder=dict(id="FDR-01", voltage_kv=11.0, head_capacity_kva=510.0, head_power_factor=0.8,
                    description="Common supply point (11 kV feeder head); capacity = sum of DT ratings (illustrative)"),
        branches=[dict(id="BR-01", parent="FDR-01", description="Main section 1"),
                  dict(id="BR-02", parent="FDR-01", description="Main section 2"),
                  dict(id="BR-03", parent="BR-02", description="Lateral off section 2")],
        transformers=tx, meter_policy="disjoint", meter_seed=4400)


def variant(name, desc, per_tx=None, **top):
    c = copy.deepcopy(reference())
    c["name"], c["description"] = name, desc
    for tid, kv in (per_tx or {}).items():
        t = next(x for x in c["transformers"] if x["id"] == tid)
        t["scenario"].update(kv)
    for k, v in top.items():
        if k == "head_capacity_kva":
            c["feeder"]["head_capacity_kva"] = v
        else:
            c[k] = v
    return c


def single_dt_benchmark():
    return dict(
        name="single_dt_benchmark",
        description="Regression benchmark: the accepted single-transformer DT #4417 (Stage 3 original_dt4417) wrapped "
                    "as a one-branch feeder; must reproduce the single-transformer results exactly",
        feeder=dict(id="FDR-4417", voltage_kv=11.0, head_capacity_kva=250.0, head_power_factor=0.8),
        branches=[dict(id="BR-4417", parent="FDR-4417")],
        transformers=[dict(id="DT-4417", branch="BR-4417", rating_kva=250.0, power_factor=0.8,
                           phase_allocation=dict(method="round_robin"),
                           description="Accepted DT #4417", scenario=dict())],
        meter_policy="shared")


def catalogue():
    return [
        reference(),
        variant("uc_heavy_light", "One heavily loaded transformer (DT-01 at 1.0 homes/kVA) and two lightly loaded "
                "(DT-02, DT-03 at 0.5 homes/kVA)", {"DT-01": dict(homes_per_kva=1.0),
                                                  "DT-02": dict(homes_per_kva=0.5), "DT-03": dict(homes_per_kva=0.5)}),
        variant("uc_ev_mix", "Different EV penetration: DT-01 30 %, DT-02 15 %, DT-03 5 %",
                {"DT-01": dict(ev_share=0.30), "DT-02": dict(ev_share=0.15), "DT-03": dict(ev_share=0.05)}),
        variant("uc_pv_mix", "Different rooftop PV penetration: DT-01 40 %, DT-02 15 %, DT-03 5 %",
                {"DT-01": dict(pv_share=0.40), "DT-02": dict(pv_share=0.15), "DT-03": dict(pv_share=0.05)}),
        variant("uc_density_mix", "Varying household density: DT-01 1.3, DT-02 1.0, DT-03 0.6 homes/kVA",
                {"DT-01": dict(homes_per_kva=1.3), "DT-02": dict(homes_per_kva=1.0), "DT-03": dict(homes_per_kva=0.6)}),
        variant("uc_participation_mix", "Participation differences: DT-01 100 %, DT-02 50 %, DT-03 25 % of eligible "
                "homes enrolled", {"DT-01": dict(enrolment=1.0), "DT-02": dict(enrolment=0.5),
                                   "DT-03": dict(enrolment=0.25)}),
        variant("uc_head_constraint", "Feeder-level aggregate constraint: reference loads with head capacity "
                "0.75 x sum of ratings (382.5 kVA)", head_capacity_kva=0.75 * sum(RATINGS.values())),
        variant("uc_shared_meters", "Sensitivity: reference with every transformer drawing from all 84 meters "
                "(the same real household can appear on several transformers on the same day: upper bound on "
                "cross-transformer coincidence)", meter_policy="shared"),
        single_dt_benchmark(),
    ] + stage4b()


def stage4b():
    """Stage 4B stress scenarios. Only configured LIMITS or enrolment change; household loads are never altered.
    The 0.65x and 0.55x head limits were added after a trial run showed that independent optimisation already removes
    the 0.75x head exceedance (so coordination could not be tested there); this is disclosed in the 4B report."""
    tot = sum(RATINGS.values())
    out = [
        variant("s4b_head_tight", "Head limit tighter than the sum of independent plans: 0.65 x sum of ratings "
                "(331.5 kVA)", head_capacity_kva=0.65 * tot),
        variant("s4b_head_insufficient", "Head limit beyond the available flexibility: 0.55 x sum of ratings "
                "(280.5 kVA); expected to need reinforcement", head_capacity_kva=0.55 * tot),
        variant("s4b_local_binding", "Several transformer limits binding while the head has headroom: density "
                "1.3 / 1.0 / 0.6 homes/kVA with a stiff head of 1.2 x sum of ratings (612 kVA)",
                {"DT-01": dict(homes_per_kva=1.3), "DT-02": dict(homes_per_kva=1.0), "DT-03": dict(homes_per_kva=0.6)},
                head_capacity_kva=1.2 * tot),
        variant("s4b_low_enrolment", "Low household enrolment (25 % on every transformer) under the 0.65 x head "
                "limit", {t: dict(enrolment=0.25) for t in RATINGS}, head_capacity_kva=0.65 * tot),
    ]
    br = copy.deepcopy(reference())
    br["name"] = "s4b_branch_limit"
    br["description"] = ("Branch limit: BR-02 (DT-02 + DT-03) capacity 0.8 x its downstream ratings (208 kVA, pf 0.8); "
                         "head 510 kVA")
    next(b for b in br["branches"] if b["id"] == "BR-02").update(capacity_kva=0.8 * (RATINGS["DT-02"] + RATINGS["DT-03"]),
                                                                  power_factor=0.8)
    out.append(br)
    return out


if __name__ == "__main__":
    for c in catalogue():
        print(FeederConfig.from_dict(c).save())
