"""
Reliability metrics for one transformer: what households experience.

Two mechanisms turn transformer stress into outages:

1. Overload interruptions (deterministic). When the DT runs above its rating for a sustained period,
   the LT fuse / protection operates or the DISCOM sheds it for load relief. Rule [ASSUME, tunable]:
   loading >= 100% for >= 30 min  -> 60-minute interruption for every home on the DT
   loading >= 120% for one block  -> 120-minute interruption (fuse/protection trip and lineman visit)
   CEA's July 2026 advisory frames summer outages as distribution-asset overloads (see the project
   docs); this rule is the simplest version of that mechanism.

2. Failure risk (expected value). A DT failure means a long outage until replacement. We assume the
   failure hazard scales with insulation ageing (IEC 60076-7 loss of life), anchored on India's
   ~10% annual DT failure rate for a DT loaded like today's [Business Standard, Nov 2025], and a
   24-hour replacement time [ASSUME].

Reported like DISCOM indices: interruptions per home (SAIFI-like) and minutes per home (SAIDI-like).
"""
from __future__ import annotations

import numpy as np

SUSTAIN_BLOCKS = 2       # 30 minutes
RELIEF_BLOCKS = 4        # 60-minute load relief / fuse replacement
SEVERE_K = 1.20
SEVERE_BLOCKS = 8        # 120 minutes
P_FAIL_REF = 0.10        # annual failure probability at today's loading
REPLACE_H = 24.0


def overload_interruptions(net_kw, rating_kva, pf=0.8):
    """Scan a load series (any length, 15-min blocks). Returns events and interrupted blocks."""
    K = np.abs(np.asarray(net_kw)) / pf / rating_kva
    events, out_blocks, run, i = [], 0, 0, 0
    n = len(K)
    while i < n:
        if K[i] >= SEVERE_K:
            events.append(dict(block=i, kind="trip", minutes=SEVERE_BLOCKS * 15))
            out_blocks += SEVERE_BLOCKS
            i += SEVERE_BLOCKS
            run = 0
            continue
        run = run + 1 if K[i] >= 1.0 else 0
        if run >= SUSTAIN_BLOCKS:
            events.append(dict(block=i, kind="load relief", minutes=RELIEF_BLOCKS * 15))
            out_blocks += RELIEF_BLOCKS
            i += RELIEF_BLOCKS
            run = 0
            continue
        i += 1
    return dict(events=events, interruptions=len(events), minutes=out_blocks * 15)


def failure_minutes(lol_h, lol_ref_h):
    """Expected outage minutes per home per year from DT failure, hazard proportional to ageing."""
    p = P_FAIL_REF * (lol_h / max(lol_ref_h, 1e-9))
    return float(min(p, 1.0) * REPLACE_H * 60)


def summarise(base_kw, ss_kw, rating_kva, lol_base_h, lol_ss_h, pf=0.8, scale_to_year=1.0):
    b = overload_interruptions(base_kw, rating_kva, pf)
    s = overload_interruptions(ss_kw, rating_kva, pf)
    fb, fs = failure_minutes(lol_base_h, lol_base_h), failure_minutes(lol_ss_h, lol_base_h)
    return dict(
        overload_interruptions_base=b["interruptions"] * scale_to_year,
        overload_interruptions_ss=s["interruptions"] * scale_to_year,
        overload_minutes_base=b["minutes"] * scale_to_year,
        overload_minutes_ss=s["minutes"] * scale_to_year,
        failure_minutes_base=fb, failure_minutes_ss=fs,
        saidi_base=b["minutes"] * scale_to_year + fb, saidi_ss=s["minutes"] * scale_to_year + fs,
        rules=dict(sustain_min=SUSTAIN_BLOCKS * 15, relief_min=RELIEF_BLOCKS * 15, severe_pct=SEVERE_K * 100,
                   severe_min=SEVERE_BLOCKS * 15, p_fail_ref=P_FAIL_REF, replace_h=REPLACE_H),
    )
