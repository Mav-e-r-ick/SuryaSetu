"""
Write the Stage 3 scenario catalogue to scenarios/*.json (stored, reviewable configurations).

    python tools/scenario_catalogue.py

Each sensitivity scenario changes ONE factor from the original DT #4417 configuration. No scenario chooses its
home count to reach a loading: density scenarios set homes per kVA, and loading is calculated afterwards.
"""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from suryasetu.scenario import Scenario  # noqa: E402

BASE = Scenario()      # original_dt4417: 250 kVA, 251 homes (1.004 homes/kVA), EV 15%, PV 15%, all enrolled


def catalogue():
    v = lambda name, desc, **kw: replace(BASE, name=name, description=desc, **kw)
    return [
        BASE,
        v("density_low", "Lower household density: 0.6 homes/kVA (150 homes on 250 kVA)", n_homes=None, homes_per_kva=0.6),
        v("density_high", "Higher household density: 1.3 homes/kVA (325 homes on 250 kVA)", n_homes=None, homes_per_kva=1.3),
        v("ev_low", "Low EV penetration: 5% of homes", ev_share=0.05),
        v("ev_high", "High EV penetration: 30% of homes", ev_share=0.30),
        v("pv_low", "Low rooftop PV: 5% of homes, 3 kWp", pv_share=0.05),
        v("pv_high", "High rooftop PV: 40% of homes, 3 kWp", pv_share=0.40),
        v("enrol_25", "25% of homes with controllable devices take part", enrolment=0.25),
        v("enrol_50", "50% of homes with controllable devices take part", enrolment=0.50),
        v("diversity_resample", "Households resampled with replacement from the 84 meters, each home's load scaled "
          "by a factor in [0.85, 1.15] and shifted by up to +/-2 blocks (30 min)", assignment="resample",
          scale_bound=0.15, jitter_blocks=2),
    ]


if __name__ == "__main__":
    for s in catalogue():
        print(s.validate().save())
