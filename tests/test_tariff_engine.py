"""WP1 tariff engine: transcription against the official order, a hand-computed reference bill, ToD / MD / kVAh
arithmetic, property tests, and proof that the older bill helpers still return exactly what they returned before.

The TPC-D order (MERC Case No. 210 of 2024, Annexure 6) contains no worked rupee bill for HT II or LT II, so the
reference bill below is computed by hand from the order's clauses (each step cites the page) and must be reproduced to
the paisa.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from suryasetu.tariff import engine as E
from suryasetu.tariff import model as M

ROOT = Path(__file__).resolve().parents[1]
ORDER_PDF = ROOT / "data" / "tariffs" / "orders" / "TPC-D_MYT_Case210of2024.pdf"
HT_ID, LT_ID = "MH_TPC-D_HT-II-Commercial_FY2025-26", "MH_TPC-D_LT-II-C-Commercial_FY2025-26"


@pytest.fixture(scope="module")
def ht():
    return M.load(HT_ID + ".json")


@pytest.fixture(scope="module")
def lt():
    return M.load(LT_ID + ".json")


def month_profile(year, month, hourly_kva, spike=None):
    """kVAh per 15 min for a month; hourly_kva: 24 values (kVA held through the hour). spike: (day, hh:mm, kva, n)."""
    ts = pd.date_range(f"{year}-{month:02d}-01", periods=pd.Period(f"{year}-{month:02d}").days_in_month * 96, freq="15min")
    kva = np.asarray(hourly_kva, float)[ts.hour]
    if spike:
        d, hm, val, n = spike
        i = np.where(ts == pd.Timestamp(f"{year}-{month:02d}-{d:02d} {hm}"))[0][0]
        kva[i:i + n] = val
    kvah = kva * 0.25
    return pd.DataFrame(dict(ts=ts, import_kwh=kvah * 0.98, import_kvah=kvah))


MALL = [200] * 6 + [400] * 3 + [1000] * 8 + [1200] * 5 + [300] * 2


# ---------------------------------------------------------------------------------------------- provenance
def test_versions_are_official_and_referenced(ht, lt):
    reg = {r["assumption_id"] for r in csv.DictReader(open(ROOT / "data/catalogue/ASSUMPTIONS_REGISTER.csv", encoding="utf-8"))}
    for tv in (ht, lt):
        assert tv.provenance == "REAL_PUBLIC"
        assert tv.source.order_no == "Case No. 210 of 2024" and tv.source.url.startswith("https://")
        assert tv.energy.ref and tv.demand.ref and tv.contract.ref and all(w.ref for w in tv.tod)
        assert (tv.valid_from, tv.valid_to) == ("2025-04-01", "2026-03-31")
        missing = set(tv.assumptions) - reg
        assert not missing, f"assumptions not in the register: {missing}"


@pytest.mark.skipif(not ORDER_PDF.exists(), reason="order PDF not fetched (tools/fetch_tariff_orders.py)")
def test_transcription_matches_order_pdf(ht, lt):
    assert hashlib.sha256(ORDER_PDF.read_bytes()).hexdigest() == ht.source.sha256
    pdfplumber = pytest.importorskip("pdfplumber")
    with pdfplumber.open(ORDER_PDF) as pdf:
        ht_rows = [r for t in pdf.pages[23].extract_tables() for r in t][:4]   # p.319: first table = FY 2025-26
        ht_row = next(r for r in ht_rows if r[0] == "HT")
        vals = [c for c in ht_row if c]
        assert vals == ["HT", "Rs. 300 per kVA", "6.23", "0.78"]
        lt_rows = [[c for c in r if c] for t in pdf.pages[7].extract_tables() for r in t]
        assert ["(C) > 50 kW", "Rs. 300 per kVA", "5.79", "2.65"] in lt_rows
        tod = [[c for c in r if c] for t in pdf.pages[24].extract_tables() for r in t]
        assert ["-", "00:00 hrs to\n06:00 hrs", "6", "-10%", "-15%", "-20%"] in tod
        solar = next(r for r in tod if r and r[0].startswith("Solar"))
        assert solar[3].startswith("-15% (April to\nSeptember)") and "-25% (October" in solar[3]
        assert next(r for r in tod if r and r[0].startswith("Peak"))[3] == "+20%"
    assert ht.energy.rate_inr == 6.23 and ht.energy.wheeling_inr == 0.78 and ht.demand.rate_inr_month == 300
    assert lt.energy.rate_inr == 5.79 and lt.energy.wheeling_inr == 2.65 and lt.demand.rate_inr_month == 300
    assert [w.pct for w in ht.tod] == [-10.0, 0.0, -15.0, -25.0, 20.0] == [w.pct for w in lt.tod]


# ---------------------------------------------------------------------------------------------- reference bill
def test_reference_bill_ht_ii_july_to_the_paisa(ht):
    """HT II mall, July 2025 (ToD Apr-Sep column), contract demand 1,400 kVA.
    Profile kVA: 00-06 200 | 06-09 400 | 09-17 1,000 | 17-22 1,200 | 22-24 300; on 15 July 18:00-18:30 1,500 kVA.
    Preceding billing demands 1,300 and 1,600 kVA."""
    iv = month_profile(2025, 7, MALL, spike=(15, "18:00", 1500, 2))
    b = E.bill(iv, ht, contract_demand=1400, contract_unit="kVA", history_billing_demand=[1300, 1600])
    # units: per day 6x200 + 3x400 + 8x1000 + 5x1200 + 2x300 = 17,000 kVAh; spike adds (1500-1200) x 0.5 h = 150
    kvah = 17000 * 31 + 150
    assert kvah == 527150 and b.kvah == pytest.approx(kvah)
    # p.319: energy 6.23 and wheeling 0.78 Rs/kVAh
    assert round(b.amount("energy"), 2) == 3284144.50                     # 527,150 x 6.23
    assert round(b.amount("wheeling"), 2) == 411177.00                    # 527,150 x 0.78
    # p.320 ToD (FY 2025-26, April-September): -10 % 00-06, 0 % 06-09, -15 % 09-17, +20 % 17-24 of 6.23
    tod = 37200 * 6.23 * -0.10 + 248000 * 6.23 * -0.15 + (6600 * 31 + 150) * 6.23 * 0.20
    assert round(tod, 2) == 186.90 and round(b.amount("tod"), 2) == 186.90
    # p.333 MD = 2 x highest kVAh in a 30-min block = 2 x 750 = 1,500 kVA (18:00-18:30, inside 06:00-22:00)
    assert b.recorded_md == pytest.approx(1500) and b.window_md == pytest.approx(1500)
    # pp.333-334 billing demand = max(1,500 ; 75 % x min(1,600, 1,400) = 1,050 ; 75 % x 1,400 = 1,050) = 1,500
    assert b.billing_demand == pytest.approx(1500)
    assert round(b.amount("demand"), 2) == 450000.00                      # 1,500 x 300
    # p.332 excess 100 kVA x 150 % x 300
    assert round(b.amount("contract_excess"), 2) == 45000.00
    # pp.331-332 LF = 527,150 / (1,400 x 744 h) = 50.6 % (< 75 %) and contract exceeded: no incentive
    assert b.load_factor_pct == pytest.approx(527150 / (1400 * 744) * 100) and b.amount("load_factor") == 0
    assert b.amount("prompt_payment") == 0 and b.amount("variable_adj") == 0
    assert {l.code for l in b.lines if l.provenance == "NOT_IN_ORDER"} == {"tax:ED", "tax:TOSE"}
    assert round(b.total_inr, 2) == 4190508.40


def test_reference_bill_ht_ii_october_solar_rebate(ht):
    iv = month_profile(2025, 10, MALL)
    b = E.bill(iv, ht, contract_demand=1400, contract_unit="kVA")
    # October: solar hours -25 %; 31 days; no spike
    tod = 6 * 200 * 31 * 6.23 * -0.10 + 8 * 1000 * 31 * 6.23 * -0.25 + (5 * 1200 + 2 * 300) * 31 * 6.23 * 0.20
    assert round(b.amount("tod"), 2) == round(tod, 2)
    assert b.billing_demand == pytest.approx(1200) and b.amount("contract_excess") == 0


def test_lt_ii_c_billing_demand_65_and_40_percent(lt):
    iv = month_profile(2025, 8, [60] * 24)
    b = E.bill(iv, lt, contract_demand=200, contract_unit="kVA")
    # p.333 LT: max(65 % x 60, 40 % x 200) = 80 kVA
    assert b.billing_demand == pytest.approx(80) and round(b.amount("demand"), 2) == 24000.00
    b2 = E.bill(month_profile(2025, 8, [180] * 24), lt, contract_demand=200, contract_unit="kVA")
    assert b2.billing_demand == pytest.approx(0.65 * 180)
    assert b.line("load_factor") is None                                  # not available to LT II


# ---------------------------------------------------------------------------------------------- arithmetic
def test_tod_windows_cover_every_slot_once_in_every_month(ht):
    for month in range(1, 13):
        ts = pd.date_range(f"2025-{month:02d}-01", periods=96, freq="15min")
        x = E._intervals(dict(ts=ts, import_kwh=np.zeros(96)))
        cover = np.zeros(96, int)
        for w in ht.tod:
            m = E._in_window(x.hours, w.start_h, w.end_h)
            if w.months:
                m &= np.isin(x.months, w.months)
            cover += m
        assert (cover == 1).all(), month


def test_tod_boundaries(ht):
    p = E.slot_prices(ht, dt.date(2025, 7, 1))["price_per_unit"]
    assert p[16 * 4 + 3] == pytest.approx(6.23 * 0.85 + 0.78)            # 16:45 solar
    assert p[17 * 4] == pytest.approx(6.23 * 1.20 + 0.78)                # 17:00 peak
    assert p[5 * 4 + 3] == pytest.approx(6.23 * 0.90 + 0.78)             # 05:45 night
    assert p[6 * 4] == pytest.approx(6.23 + 0.78)                        # 06:00 normal
    q = E.slot_prices(ht, dt.date(2025, 12, 1), pf=0.95)
    assert q["price_per_unit"][40] == pytest.approx(6.23 * 0.75 + 0.78)
    assert q["price_per_kwh"][40] == pytest.approx((6.23 * 0.75 + 0.78) / 0.95)


def test_md_integration_30_minutes_clock_and_sliding():
    u = np.zeros(96)
    u[73] = 250.0                                                        # one 15-min interval at 18:15 of 1,000 kVA
    assert E.max_demand(u, 15, 30, "clock") == pytest.approx(500)        # averaged over 18:00-18:30
    u2 = np.zeros(96)
    u2[73:75] = 250.0                                                    # 18:15-18:45 straddles two clock blocks
    assert E.max_demand(u2, 15, 30, "clock") == pytest.approx(500)
    assert E.max_demand(u2, 15, 30, "sliding") == pytest.approx(1000)
    assert E.max_demand(u2, 15, 15, "clock") == pytest.approx(1000)
    with pytest.raises(E.BillError):
        E.max_demand(u, 20, 30, "clock")


def test_clock_blocks_follow_the_first_timestamp(ht):
    ts = pd.date_range("2025-07-01 00:15", periods=8, freq="15min")       # starts mid-block
    u = np.array([0, 100, 100, 0, 0, 0, 0, 0], float)                     # 00:30-01:00 is one clock block
    x = E._intervals(dict(ts=ts, import_kwh=u))
    assert E.max_demand(u, 15, 30, "clock", start_minute=x.start_minute) == pytest.approx(400)


def test_night_peak_counts_for_excess_not_billing_demand(ht):
    iv = month_profile(2025, 7, MALL, spike=(3, "23:00", 1600, 2))
    b = E.bill(iv, ht, contract_demand=1400, contract_unit="kVA")
    assert b.window_md == pytest.approx(1200) and b.recorded_md == pytest.approx(1600)
    assert b.billing_demand == pytest.approx(1200)
    assert round(b.amount("contract_excess"), 2) == round(200 * 300 * 1.5, 2)


def test_kvah_from_kwh_needs_a_power_factor(ht):
    iv = month_profile(2025, 7, MALL).drop(columns="import_kvah")
    with pytest.raises(E.BillError):
        E.bill(iv, ht, 1400, "kVA")
    b = E.bill(iv, ht, 1400, "kVA", options=dict(pf=0.98))
    assert b.kvah == pytest.approx(b.kwh / 0.98) and any("ASSUMED" in n for n in b.notes)


def test_contract_in_kw_converted_at_order_pf(ht):
    b = E.bill(month_profile(2025, 7, MALL), ht, contract_demand=1120, contract_unit="kW")
    assert b.contract_demand == pytest.approx(1400)                       # p.333: kW / 0.80


def test_history_floor_uses_preceding_eleven_months_capped(ht):
    iv = month_profile(2025, 7, [100] * 24)
    b = E.bill(iv, ht, 1000, "kVA", history_billing_demand=[2000] + [500] * 11)   # the 2,000 is 12 months back
    assert b.billing_demand == pytest.approx(750)                         # 75 % of contract (history max 500 -> 375)
    b = E.bill(iv, ht, 1000, "kVA", history_billing_demand=[900, 1200])
    assert b.billing_demand == pytest.approx(750)                         # min(1,200, 1,000) x 75 %


def test_load_factor_incentive_conditions(ht):
    iv = month_profile(2025, 7, [900] * 24)                               # LF = 900 / 1,000 = 90 %
    no = E.bill(iv, ht, 1000, "kVA")
    assert no.amount("load_factor") == 0 and "7 days" in no.line("load_factor").note
    yes = E.bill(iv, ht, 1000, "kVA", options=dict(pays_within_7_days=True))
    pct = 10 * 0.75 + 5 * 1.0                                             # 12.5 % (cap 15 %)
    assert yes.amount("load_factor") == pytest.approx(-(yes.amount("energy") + yes.amount("tod")) * pct / 100)
    assert yes.amount("prompt_payment") < 0


def test_validity_and_month_rules(ht):
    with pytest.raises(E.BillError):
        E.bill(month_profile(2025, 3, MALL), ht, 1400, "kVA")             # before 1 April 2025
    two = pd.concat([month_profile(2025, 7, MALL), month_profile(2025, 8, MALL)], ignore_index=True)
    with pytest.raises(E.BillError):
        E.bill(two, ht, 1400, "kVA")
    bills = E.bill_months(two, [ht], 1400, "kVA", history_billing_demand=[1300])
    assert [b.period_start for b in bills] == ["2025-07-01", "2025-08-01"]
    gap = month_profile(2025, 7, MALL).drop(index=[100])
    with pytest.raises(E.BillError):
        E.bill(gap, ht, 1400, "kVA")                                      # missing intervals are never filled


def test_part_month_is_pro_rated_and_flagged(ht):
    iv = month_profile(2025, 7, MALL).iloc[:96 * 3]
    b = E.bill(iv, ht, 1400, "kVA")
    assert round(b.amount("demand"), 2) == round(1200 * 300 * 3 / 31, 2) and any("pro-rated" in n for n in b.notes)


# ---------------------------------------------------------------------------------------------- properties
hyp = pytest.importorskip("hypothesis")
from hypothesis import given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402


@settings(max_examples=60, deadline=None)
@given(st.lists(st.floats(0, 2000), min_size=24, max_size=24), st.floats(100, 3000))
def test_bill_non_negative(hourly, cd):
    tv = M.load(HT_ID + ".json")
    b = E.bill(month_profile(2025, 6, hourly), tv, cd, "kVA", options=dict(pays_within_7_days=True))
    assert b.total_inr >= -1e-6


@settings(max_examples=60, deadline=None)
@given(st.lists(st.floats(0, 1500), min_size=24, max_size=24), st.integers(0, 30 * 96 - 1), st.floats(0.01, 300),
       st.sampled_from([HT_ID, LT_ID]), st.sampled_from([6, 11]))
def test_bill_monotone_in_energy(hourly, i, extra, tid, month):
    """Adding energy to any interval never lowers the bill (prompt-payment and LF rebates not claimed)."""
    tv = M.load(tid + ".json")
    iv = month_profile(2025, month, hourly)
    b0 = E.bill(iv, tv, 1500, "kVA").total_inr
    iv2 = iv.copy()
    iv2.loc[i, ["import_kwh", "import_kvah"]] += [extra * 0.98, extra]
    assert E.bill(iv2, tv, 1500, "kVA").total_inr >= b0 - 1e-6


# ---------------------------------------------------------------------------------------------- one engine
FIX = json.loads((ROOT / "tests/fixtures/legacy_bill_cases.json").read_text(encoding="utf-8"))


def _close(a, b):
    if isinstance(a, dict):
        assert a.keys() == b.keys()
        for k in a:
            _close(a[k], b[k])
    elif isinstance(a, list):
        assert len(a) == len(b)
        for x, y in zip(a, b):
            _close(x, y)
    elif isinstance(a, float):
        assert a == pytest.approx(b, rel=1e-9, abs=1e-9)
    else:
        assert a == b


def test_product_tariff_bill_unchanged():
    from suryasetu.product import tariff as TF
    for c in FIX["product"]:
        r = TF.bill(c["tariff"], np.array(c["load"]), np.array(c["pv"]), None if c["net"] is None else np.array(c["net"]))
        _close(c["out"], r)


def test_platform_settlement_unchanged():
    from suryasetu.platform import balance as BAL
    for c in FIX["platform_day"]:
        t = BAL.tariff(c["tid"])
        try:
            r = BAL.settle_day(np.array(c["imp"]), np.array(c["exp"]), t, c["monthly_kwh"], c["connected_kw"],
                               max_demand_kva=c["md"], pv_kw=np.array(c["pv"]), load_kw=np.array(c["load"]))
        except ValueError as e:
            r = dict(error=str(e))
        _close(c["out"], r)
    for c in FIX["platform_month"]:
        _close(c["out"], BAL.monthly_bill(BAL.tariff(c["tid"]), c["import_kwh"], c["export_kwh"], c["connected_kw"], c["md"]))


def test_econ_retail_bill_unchanged():
    from suryasetu.econ import tariffs as ET
    for c in FIX["econ"]:
        rt = ET.RetailTariff("t", np.array(c["rate"]), 0.0, "", "")
        assert rt.bill(np.array(c["kw"])) == pytest.approx(c["out"], rel=1e-12)


def test_helpers_route_through_the_engine():
    """The legacy helpers must call the engine, not carry their own arithmetic."""
    for f in ("suryasetu/product/tariff.py", "suryasetu/platform/balance.py", "suryasetu/econ/tariffs.py"):
        src = (ROOT / f).read_text(encoding="utf-8")
        assert "tariff import engine" in src or "tariff.engine" in src, f
