"""WP11 tariff versions for a TPC-D home (LT I (B) Residential) and an HT industry (HT I), FY2025-26.

Transcription is checked against the order PDF (MERC Case No. 210 of 2024, Annexure 6; PDF page i = order page 296+i)
and each version reproduces a bill computed by hand from the order's clauses to the paisa. The order has no worked
rupee bill for these categories either.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from suryasetu.tariff import engine as E
from suryasetu.tariff import model as M

ROOT = Path(__file__).resolve().parents[1]
ORDER_PDF = ROOT / "data" / "tariffs" / "orders" / "TPC-D_MYT_Case210of2024.pdf"
RES_ID, IND_ID = "MH_TPC-D_LT-I-B-Residential_FY2025-26", "MH_TPC-D_HT-I-Industry_FY2025-26"


@pytest.fixture(scope="module")
def res():
    return M.load(RES_ID + ".json")


@pytest.fixture(scope="module")
def ind():
    return M.load(IND_ID + ".json")


def month(year, mo, hourly, days=None, kvah=False):
    n = (days or pd.Period(f"{year}-{mo:02d}").days_in_month) * 96
    ts = pd.date_range(f"{year}-{mo:02d}-01", periods=n, freq="15min")
    q = np.asarray(hourly, float)[ts.hour] * 0.25
    d = dict(ts=ts, import_kwh=q * (0.96 if kvah else 1.0))
    if kvah:
        d["import_kvah"] = q
    return pd.DataFrame(d)


# ---------------------------------------------------------------------------------------------- provenance
def test_versions_are_official_and_referenced(res, ind):
    reg = {r["assumption_id"] for r in csv.DictReader(open(ROOT / "data/catalogue/ASSUMPTIONS_REGISTER.csv", encoding="utf-8"))}
    for tv in (res, ind):
        assert tv.provenance == "REAL_PUBLIC" and tv.source.order_no == "Case No. 210 of 2024"
        assert tv.source.url.startswith("https://") and tv.energy.ref and all(w.ref for w in tv.tod)
        assert (tv.valid_from, tv.valid_to) == ("2025-04-01", "2026-03-31")
        assert not set(tv.assumptions) - reg
    assert res.fixed.ref and res.demand is None
    assert ind.demand.ref and ind.contract.ref and ind.load_factor.ref and ind.bulk_rebate.ref


@pytest.mark.skipif(not ORDER_PDF.exists(), reason="order PDF not fetched (tools/fetch_tariff_orders.py)")
def test_transcription_matches_order_pdf(res, ind):
    assert hashlib.sha256(ORDER_PDF.read_bytes()).hexdigest() == res.source.sha256 == ind.source.sha256
    pdfplumber = pytest.importorskip("pdfplumber")
    with pdfplumber.open(ORDER_PDF) as pdf:
        rows = [[c for c in r if c] for t in pdf.pages[4].extract_tables()[:1] for r in t]          # p.300, FY 2025-26
        assert rows[-4:] == [["0-100 units", "90", "2.00", "2.76"], ["100-300 units", "135", "5.20", "2.76"],
                             ["301-500 units", "135", "10.79", "2.76"], ["Above 500 units", "160", "11.79", "2.76"]]
        tod = [[c for c in r if c] for t in pdf.pages[5].extract_tables() for r in t]              # p.301
        solar = next(r for r in tod if r and r[0].startswith("Solar"))
        assert solar[1] == "09:00 hrs to\n17:00 hrs" and solar[3] == "- Rs.\n0.50/kWh\n(Rebate)"
        assert all(r[3] == "0%" for r in tod if r and r[0] in ("-", "Peak\nHours"))
        text5 = pdf.pages[5].extract_text()
        assert "A Fixed Charge of Rs.\n160 per month will be levied on Residential consumers availing 3-phase supply" in text5
        assert "Additional Fixed Charge of Rs.250 per 10 kW load or part thereof above 10 kW load" in text5
        ht = [[c for c in r if c] for t in pdf.pages[20].extract_tables()[:1] for r in t]          # p.316, FY 2025-26
        assert ["HT", "Rs. 400 per kVA", "6.11", "0.78"] in ht
        tod = [[c for c in r if c] for t in pdf.pages[21].extract_tables() for r in t]             # p.317
        assert ["-", "00:00 hrs to\n06:00 hrs", "6", "-10%", "-15%", "-20%"] in tod
        assert next(r for r in tod if r and r[0].startswith("Peak"))[3] == "+20%"
        bulk = pdf.pages[34].extract_text()                                                         # p.330
        for s in ("(> 1 Lakh units to 1 MU) per month: 2%", "(> 1 MU to 5 MU) per month: 1.5%", "(> 5 MU) per month: 1%",
                  "Energy Charge component including"):
            assert s in bulk
    assert res.energy.slabs == ((100, 2.0), (300, 5.2), (500, 10.79), (None, 11.79)) and res.energy.wheeling_inr == 2.76
    assert [(w.start_h, w.end_h, w.inr_per_unit) for w in res.tod if w.inr_per_unit] == [(9, 17, -0.5)]
    assert (res.fixed.inr_month, res.fixed.extra_inr_per_block, res.fixed.extra_block_kw) == (160, 250, 10)
    assert ind.energy.rate_inr == 6.11 and ind.energy.wheeling_inr == 0.78 and ind.demand.rate_inr_month == 400
    assert [w.pct for w in ind.tod] == [-10.0, 0.0, -15.0, -25.0, 20.0]
    assert ind.bulk_rebate.tiers == ((100000, 0.0), (1000000, 2.0), (5000000, 1.5), (None, 1.0))


# ---------------------------------------------------------------------------------------------- reference bills
def test_reference_bill_home_july_to_the_paisa(res):
    """3-phase home, 12 kW sanctioned, 0.75 kW all day for July 2025 (31 days) = 558 kWh, 186 kWh in 09:00-17:00."""
    b = E.bill(month(2025, 7, [0.75] * 24), res, options=dict(sanctioned_kw=12))
    assert b.kwh == pytest.approx(558)
    # p.300 slabs, telescopic (A-TAR-10): 100 x 2.00 + 200 x 5.20 + 200 x 10.79 + 58 x 11.79
    assert round(b.amount("energy"), 2) == 4081.82
    # p.301 solar-hours rebate Rs 0.50 per kWh on 0.75 x 8 h x 31 days
    assert round(b.amount("tod"), 2) == -93.00
    assert round(b.amount("wheeling"), 2) == 1540.08                     # 558 x 2.76
    # p.301 note a: Rs 160 (3-phase) + Rs 250 for the 2 kW above 10 kW ("or part thereof")
    assert round(b.amount("fixed"), 2) == 410.00
    assert b.amount("prompt_payment") == 0 and b.amount("variable_adj") == 0
    assert {l.code for l in b.lines if l.provenance == "NOT_IN_ORDER"} == {"tax:ED", "tax:TOSE"}
    assert round(b.total_inr, 2) == 5938.90


def test_home_fixed_charge_needs_the_sanctioned_load(res):
    b = E.bill(month(2025, 7, [0.75] * 24), res)
    assert b.amount("fixed") == 160 and "not applied" in b.line("fixed").note
    assert E.bill(month(2025, 7, [0.75] * 24), res, options=dict(sanctioned_kw=25)).amount("fixed") == 160 + 2 * 250


def test_home_part_month_prorates_slabs_and_fixed(res):
    b = E.bill(month(2025, 7, [0.75] * 24, days=15), res, options=dict(sanctioned_kw=12))
    f = 15 / 31
    q = 0.75 * 24 * 15
    assert b.amount("energy") == pytest.approx(E.slab_charge(q / f, res.energy.slabs) * f)
    assert b.amount("fixed") == pytest.approx(410 * f)


def test_home_slot_prices_carry_the_flat_rebate(res):
    p = E.slot_prices(res, dt.date(2025, 7, 1))["price_per_kwh"]
    assert p[0] == pytest.approx(2.00 + 2.76) and p[40] == pytest.approx(2.00 - 0.50 + 2.76) and p[70] == pytest.approx(4.76)
    assert (p < 4.76 - 1e-9).sum() == 32                                   # 09:00-17:00 only


def test_reference_bill_industry_october_to_the_paisa(ind):
    """HT industry, October 2025 (solar hours -25 %), contract 13,000 kVA. kVA: 00-09 10,000 | 09-17 8,000 | 17-24 12,000."""
    hourly = [10000] * 9 + [8000] * 8 + [12000] * 7
    b = E.bill(month(2025, 10, hourly, kvah=True), ind, contract_demand=13000, contract_unit="kVA")
    kvah = (9 * 10000 + 8 * 8000 + 7 * 12000) * 31
    assert kvah == 7378000 and b.kvah == pytest.approx(kvah)
    assert round(b.amount("energy"), 2) == 45079580.00                     # p.316: 7,378,000 x 6.11
    tod = 6 * 10000 * 31 * 6.11 * -0.10 + 8 * 8000 * 31 * 6.11 * -0.25 + 7 * 12000 * 31 * 6.11 * 0.20   # p.317
    assert round(tod, 2) == -984932.00 and round(b.amount("tod"), 2) == -984932.00
    assert round(b.amount("wheeling"), 2) == 5754840.00                    # 7,378,000 x 0.78
    # pp.333-334: MD 12,000 kVA (17:00-22:00, inside 06:00-22:00) > 75 % of 13,000 -> billing demand 12,000 x Rs 400
    assert b.billing_demand == pytest.approx(12000) and round(b.amount("demand"), 2) == 4800000.00
    assert b.amount("contract_excess") == 0
    # pp.331-332 LF = 7,378,000 / (13,000 x 744) = 76.3 %: incentive needs payment within 7 days (not assumed)
    assert b.load_factor_pct == pytest.approx(kvah / (13000 * 744) * 100) and b.amount("load_factor") == 0
    # p.330 bulk rebate (A-TAR-13): nothing on the first lakh, 2 % to 1 MU, 1.5 % to 5 MU, 1 % above, on energy + ToD
    per_unit = (45079580.00 - 984932.00) / kvah
    rebate = per_unit * (900000 * 0.02 + 4000000 * 0.015 + 2378000 * 0.01)
    assert round(rebate, 2) == 608288.60 and round(b.amount("bulk_rebate"), 2) == -608288.60
    assert round(b.total_inr, 2) == round(45079580.00 - 984932.00 + 5754840.00 + 4800000.00 - 608288.60, 2) == 54041199.40


def test_bulk_rebate_below_one_lakh_is_zero(ind):
    b = E.bill(month(2025, 10, [100] * 24, kvah=True), ind, contract_demand=150, contract_unit="kVA")
    assert b.kvah < 100000 and b.amount("bulk_rebate") == 0


def test_one_window_sets_one_kind_of_adjustment():
    with pytest.raises(M.TariffModelError):
        M.TariffVersion(id="x", state="", discom="", category="", fy="", valid_from="2025-04-01", valid_to="2026-03-31",
                        tod=(M.TodWindow(0, 6, pct=-10.0, inr_per_unit=-0.5),))
