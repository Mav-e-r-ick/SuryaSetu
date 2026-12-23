"""
PPT-BCE-01 data audit: which price and renewable datasets exist locally, their markets, coverage, timestamp
conventions, missing/duplicate blocks, licence and checksum. Inaccessible sources are recorded as NOT_ACCESSED.

    python tools/rf_data_audit.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from suryasetu.experiments.renewable_flexibility import market_data as MD        # noqa: E402
from suryasetu.experiments.renewable_flexibility import renewable_profiles as RP  # noqa: E402

OUT = ROOT / "results" / "renewable_flexibility_experiment"
ACCESS = ("ACCESSED_AND_VERIFIED", "READ_ONLINE_ONLY", "NOT_ACCESSED")


def audit():
    M, h = MD.load_markets()
    g, gcov, gh = RP.load()
    rows = []
    for m, s in M.items():
        rows.append(dict(source_id=f"RF-IEX-{m}", publisher="Indian Energy Exchange (third-party GitHub copy)",
                         dataset="IEX_Market_Data.csv (MCP, MCV, buy/sell bids)", market=m, label=s.label,
                         date_range=f"{s.coverage['first']}..{s.coverage['last']}", timezone="IST (no offset in file)",
                         timestamp_convention="block start", resolution="15 min", currency="INR",
                         price_units="INR/kWh", volume_units="GW (block average)",
                         licence="repository MIT licence covers code only; IEX data terms apply -> INTERNAL ONLY (Q2)",
                         access_status="ACCESSED_AND_VERIFIED", checksum=h, local_path=str(MD.IEX_CSV.relative_to(ROOT)),
                         preprocessing="pivot to day x 96; days with any missing block excluded",
                         completeness=s.coverage, classification="REAL - MEASURED (market records)",
                         redistribution="NO (no raw curves in public outputs)"))
    rows.append(dict(source_id="RF-GRID-15MIN", publisher="Grid-India PSP (third-party copy: krish-exe observatory)",
                     dataset="grid_15min.parquet (all-India generation by source, demand)", market="n/a",
                     date_range=f"{gcov['first']}..{gcov['last']}", timezone="IST", timestamp_convention="block start",
                     resolution="15 min", currency="-", price_units="-", volume_units="MW",
                     licence="no licence file in the copy -> internal analysis, aggregates only",
                     access_status="ACCESSED_AND_VERIFIED", checksum=gh, local_path=str(RP.GRID.relative_to(ROOT)),
                     preprocessing="zero-frequency placeholder rows dropped", completeness=gcov,
                     classification="REAL - OFFICIAL STATISTICS (third-party copy)", redistribution="NO"))
    rows += [
        dict(source_id="RF-CERC-MMC-2023-24", publisher="CERC", dataset="Market Monitoring Annual Report 2023-24 "
             "(Section 5, time-of-day variation; Table 11(b))", market="DAM/G-DAM/RTM (all exchanges)",
             date_range="FY2023-24", url="https://cercind.gov.in/2024/market_monitoring/Annual%20Report%202023-24.pdf",
             access_status="READ_ONLINE_ONLY", classification="REAL - OFFICIAL STATISTICS",
             licence="public regulatory report",
             extracted="qualitative: G-DAM volume rises in solar hours, prices low; high prices at morning and evening "
                       "peaks in DAM and RTM; Table 11(b) IEX averages read as DAM 5.16, G-DAM 5.06, RTM 4.98 INR/kWh "
                       "(extraction uncertain)", limitations="figures only for block-wise profiles; numbers not read"),
        dict(source_id="RF-CERC-MMC-2024-25", publisher="CERC", dataset="Market Monitoring Annual Report 2024-25 Ch II",
             market="DAM/RTM", date_range="FY2024-25", access_status="READ_ONLINE_ONLY",
             classification="REAL - OFFICIAL STATISTICS", extracted="IEX DAM 4.25 INR/kWh (P0 basis)"),
        dict(source_id="RF-2020-PRICES", publisher="IEX", dataset="DAM/G-DAM/RTM prices for 2020 (contemporaneous "
             "with the load day)", market="all", access_status="NOT_ACCESSED",
             limitations="not in the local copy (starts 2023-01-01); G-DAM began Oct 2021; no 2020 price case is run"),
        dict(source_id="RF-GRID-2023-25", publisher="Grid-India", dataset="15-min generation mix overlapping the IEX "
             "period (2023-2025)", market="n/a", access_status="NOT_ACCESSED",
             limitations="local copy starts 2025-10-13 (no overlap with the IEX price period)"),
        dict(source_id="RF-SLDC-SOLAR", publisher="Delhi SLDC / DERC", dataset="notified solar hours for the TPDDL "
             "retail ToD", market="retail", access_status="NOT_ACCESSED",
             limitations="no notified Delhi solar-hour window found; DERC FY2020-21 ToD defines off-peak 04-10 and peak "
                         "14-17 & 22-01 (May-Sep) for >=10 kW consumers only")]
    for r in rows:
        if r["access_status"] not in ACCESS:
            raise ValueError(r)
    return dict(sources=rows, alignment=dict(
        load="2020-06-20 (Engine 2, Saturday)", prices="2023-01-01..2025-10-01 (non-contemporaneous replay)",
        renewables="2025-10-13..2026-10-12 (non-contemporaneous; no overlap with prices)",
        rule="no join by row number; prices replayed by calendar date / matched season and day type; both reference "
             "years recorded in every output"))


def main():
    rep = audit()
    (OUT / "data_audit").mkdir(parents=True, exist_ok=True)
    (OUT / "data_audit" / "data_audit.json").write_text(json.dumps(rep, indent=1, sort_keys=True, default=str), encoding="utf-8")
    print(json.dumps({r["source_id"]: r["access_status"] for r in rep["sources"]}))
    return rep


if __name__ == "__main__":
    main()
