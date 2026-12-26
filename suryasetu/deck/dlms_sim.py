"""C1 · DLMS/COSEM meter fleet and an MDMS-style ingest adapter (SIMULATED_EXECUTION, local only).

    py -3 -m suryasetu.deck.dlms_sim                 # 84 real CEEW meters, 7 days around the DT #4417 peak

Each of the 84 real CEEW smart meters is served by the existing `dlms.MeterSim` as an IS 16444-style block load
profile (OBIS 1.0.99.1.0.255, GET.response A-XDR). The ingest side decodes it with `dlms.read_profile` and runs the
existing 96-block alignment and quality checks (`dlms.quality`), all imported. On top, new here, the MDMS steps:

  * no response: a meter-day the real CEEW data has no reading for at all (meter dead or supply off all day);
  * a communication gap: blocks missing from the real data, plus SYNTHETIC dropped blocks on 3 % of meter-days
    (1-6 consecutive blocks, A-DK-MD-01), left out of the buffer as a meter would;
  * VEE status per meter-day: VALID (complete), ESTIMATED (gaps of at most 2 blocks filled by interpolation, the
    `quality` rule), REJECTED (not usable for M&V), NO_RESPONSE;
  * reconciliation: ingested kWh against the CEEW source kWh, per meter-day (the Wh rounding of the PDU only);
  * fleet outage: a day on which 90 % or more of the meters fail together is flagged as a head-end or data-platform
    outage (A-DK-MD-02), not as that many meter faults; meter faults are the failures on the other days.
"""
from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd

from . import common as C

VERSION = "deck-dlms-mdms/1"
DATES = pd.date_range("2020-09-15", "2020-09-21")
DROP_P, DROP_LEN = 0.03, (1, 7)                     # A-DK-MD-01
FLEET_OUTAGE = 0.90                                 # A-DK-MD-02: share of meters failing the same day
SEED = 4417


def meters(dates=DATES) -> pd.DataFrame:
    """The CEEW 15-minute kW of the real meters (both cities) that report in `dates`, NaN where a reading is missing."""
    from ..realdata import ceew_city
    start, end = str(dates[0].date()), str((dates[-1] + pd.Timedelta(days=1)).date())
    return pd.concat([ceew_city(c, start, end) for c in ("Mathura", "Bareilly")], axis=1)


def ingest(meter_id: str, date: pd.Timestamp, kw: np.ndarray, drop: tuple = ()) -> dict:
    """Poll one meter for one day and run it through the MDMS steps."""
    from .. import dlms as D
    if not np.isfinite(kw).any():
        return dict(meter_id=meter_id, date=str(date.date()), status="NO_RESPONSE", pdu_bytes=0, missing=96, longest_gap=96,
                    reason="no reading in the CEEW data for the whole day", kwh_source=0.0, kwh_ingested=None, kw=None)
    pdu = D.MeterSim(meter_id, date, kw, drop_blocks=tuple(drop)).read()
    df = D.read_profile(pdu, date)
    q = D.quality(df)
    reasons = [r for r, bad in (("reports almost nothing all day (dead meter)", float(df.kw.fillna(0).sum() * 0.25) < 0.2),
                                ("more than 4 blocks missing", q["missing"] > 4), ("a gap longer than 2 blocks", q["longest_gap_blocks"] > 2),
                                ("a reading above 15 kW", q["spikes"] > 0)) if bad]
    status = "REJECTED" if not q["usable_for_mv"] else ("VALID" if q["missing"] == 0 else "ESTIMATED")
    got = np.asarray(q["filled_kw"], float)
    rx = df.kw.to_numpy(float)
    both = np.isfinite(rx) & np.isfinite(kw)
    return dict(meter_id=meter_id, date=str(date.date()), status=status, pdu_bytes=len(pdu), pdu_sha=C.sha(pdu)[:16],
                missing=q["missing"], longest_gap=q["longest_gap_blocks"], spikes=q["spikes"], usable_for_mv=q["usable_for_mv"],
                synthetic_drop_blocks=len(drop), source_missing=int((~np.isfinite(kw)).sum()),
                reason="; ".join(reasons), kwh_source=float(np.nansum(kw) * 0.25), kwh_ingested=float(np.nansum(rx) * 0.25),
                kwh_lost_in_transit=float(np.nansum(np.where(np.isfinite(kw) & ~np.isfinite(rx), kw, 0.0)) * 0.25),
                max_block_diff_wh=float(np.abs(rx[both] - kw[both]).max() * 250) if both.any() else 0.0,
                kw=None if status in ("REJECTED",) else got.round(4).tolist())


def run(force: bool = False, progress=print) -> dict:
    inputs = dict(version=VERSION, dates=[str(d.date()) for d in DATES], drop=(DROP_P, DROP_LEN), seed=SEED)
    rid = C.run_id("MDMS", inputs)
    folder = C.RESULTS / rid
    if (folder / "statement.json").exists() and not force:
        return C.jload(folder / "statement.json")
    t = time.time()
    P = meters()
    rng = np.random.default_rng(SEED)
    recs = []
    for d in DATES:
        day = P.loc[d: d + pd.Timedelta(hours=23, minutes=45)]
        for m in P.columns:
            kw = day[m].to_numpy(float)
            drop = ()
            if np.isfinite(kw).any() and rng.random() < DROP_P:
                n = int(rng.integers(*DROP_LEN))
                s0 = int(rng.integers(0, 96 - n))
                drop = tuple(range(s0, s0 + n))
            recs.append(ingest(str(m), d, kw, drop))
    df = pd.DataFrame([{k: v for k, v in r.items() if k != "kw"} for r in recs])
    rec = df[df.kwh_ingested.notna()]
    bad = df.status.isin(["REJECTED", "NO_RESPONSE"])
    share_bad = bad.groupby(df.date).mean()
    outage = sorted(share_bad[share_bad >= FLEET_OUTAGE].index)          # A-DK-MD-02
    faults = df[bad & ~df.date.isin(outage)]
    st = dict(run_id=rid, version=VERSION, generated=time.strftime("%Y-%m-%d %H:%M"), inputs=inputs,
              banner="REAL METERS · SIMULATED DLMS/COSEM TRANSPORT · local only",
              labels=dict(readings="REAL_PUBLIC (CEEW smart meters, 2020)", transport="SIMULATED_EXECUTION (dlms.MeterSim, in process)",
                          drops="SYNTHETIC (A-DK-MD-01)", voltage="SYNTHETIC (fixed 228 V in MeterSim)"),
              obis=dict(profile="1.0.99.1.0.255", energy="1.0.1.29.0.255", voltage="1.0.12.27.0.255", clock="0.0.1.0.0.255"),
              meters=int(P.shape[1]), meter_days=int(len(df)),
              status=df.status.value_counts().to_dict(),
              by_day=df.groupby(["date", "status"]).size().unstack(fill_value=0).reset_index().to_dict(orient="records"),
              meters_of_84_reporting=int(P.shape[1]),
              reconciliation=dict(meter_days=int(len(rec)), max_block_diff_wh=float(rec.max_block_diff_wh.max()),
                                  kwh_lost_in_transit=float(rec.kwh_lost_in_transit.sum()),
                                  note="on blocks received, ingested = source within the PDU's whole-Wh rounding (<= 0.5 Wh)"),
              fleet_outage_days=[dict(date=d, meters_bad=int(bad[df.date == d].sum()), meters=int((df.date == d).sum())) for d in outage],
              meter_faults=faults[["meter_id", "date", "status", "reason", "missing", "longest_gap"]].to_dict(orient="records"),
              gaps=df[df.status.isin(["ESTIMATED", "REJECTED", "NO_RESPONSE"])][["meter_id", "date", "status", "reason", "missing", "longest_gap", "synthetic_drop_blocks"]].to_dict(orient="records"),
              pdu_bytes_mean=float(df[df.pdu_bytes > 0].pdu_bytes.mean()), seconds=round(time.time() - t, 1),
              command="py -3 -m suryasetu.deck.dlms_sim")
    folder.mkdir(parents=True, exist_ok=True)
    df.to_csv(folder / "meter_days.csv", index=False)
    C.jdump(folder / "statement.json", st)
    progress(f"[deck C1] {rid}: {st['status']}")
    return st


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--force", action="store_true")
    st = run(ap.parse_args(argv).force)
    print(f"{st['run_id']}: {st['meter_days']} meter-days, {st['status']}")


if __name__ == "__main__":
    main()
