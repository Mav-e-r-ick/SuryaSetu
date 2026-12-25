"""
The original Yuva Yodha 2026 submission (docs/original_pitch/SuryaSetu_YuvaYodha_2026.pptx), kept as a HISTORICAL
hypothesis, and its reconciliation with the two current evidence layers.

- Every original figure below carries its slide number and a verbatim quote; `verify()` checks each quote against the
  text and chart values extracted from the unmodified deck (sha256 recorded). Nothing in the deck is edited.
- Derived business-case values (e.g. 110.25 kWh/day) are recomputed from the deck's own stated assumptions and shown
  as "derived from slide 9 assumptions"; this checks the deck's arithmetic, it does not validate the claim.
- The claims matrix compares the hypothesis with the recorded DT #4417 replay and a full-site backend run. The evidence
  status of each row follows the documented rules in STATUS_RULES; a similar number never makes a claim VERIFIED.
"""
from __future__ import annotations

import hashlib
import re
import zipfile
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DECK = ROOT / "docs" / "original_pitch" / "SuryaSetu_YuvaYodha_2026.pptx"
LABEL = "ORIGINAL SUBMITTED BUSINESS-CASE HYPOTHESIS — NOT A VALIDATED COMMERCIAL RESULT"
NATIONAL_LABEL = "Conditional national-scale pitch estimate — not demonstrated deployment"
CONTEXT_LABEL = "HISTORICAL PITCH CONTEXT — as submitted with its source notes; not re-verified for this website"

STATUS = ["VERIFIED WITHIN MODEL", "PARTIALLY SUPPORTED", "CONDITIONAL", "DIFFERENT FROM ORIGINAL", "NOT VERIFIED",
          "NOT COMPUTED"]
EVIDENCE_TYPES = ["Theoretical", "Simulated", "Recorded replay", "Measured", "Independently audited", "Field validated"]
STATUS_RULES = {
    "VERIFIED WITHIN MODEL": "the current model reproduces the claimed quantity under the claim's own conditions "
                             "(still simulation evidence, never field evidence)",
    "PARTIALLY SUPPORTED": "the mechanism or part of the claim is shown in simulation or replay, but not its full scope",
    "CONDITIONAL": "true only if stated external conditions hold; not testable in this repository",
    "DIFFERENT FROM ORIGINAL": "the current evidence measures the same quantity and finds a materially different value "
                               "(or the opposite sign)",
    "NOT VERIFIED": "no current evidence tests the claim",
    "NOT COMPUTED": "the quantity would need inputs this repository does not have (e.g. a representative year)"}


@lru_cache(maxsize=1)
def deck_text():
    """All slide text and chart values of the unmodified deck, per slide number."""
    out = {}
    with zipfile.ZipFile(DECK) as z:
        names = z.namelist()
        for n in names:
            m = re.match(r"ppt/slides/slide(\d+)\.xml$", n)
            if m:
                k = int(m.group(1))
                xml = z.read(n).decode("utf8")
                txt = " ".join(re.findall(r"<a:t>([^<]*)</a:t>", xml))
                rel = f"ppt/slides/_rels/slide{k}.xml.rels"
                if rel in names:
                    for c in re.findall(r'Target="\.\./charts/(chart\d+\.xml)"', z.read(rel).decode("utf8")):
                        txt += " " + " ".join(re.findall(r"<c:v>([^<]*)</c:v>", z.read(f"ppt/charts/{c}").decode("utf8")))
                out[k] = txt.replace("&amp;", "&")
    return out


def deck_sha256():
    return hashlib.sha256(DECK.read_bytes()).hexdigest()


# ------------------------------------------------------------------------------------------- original figures
BUSINESS = [  # key, label, value, unit, slide, verbatim quote in the deck
    ("transformer", "Transformer", 250, "kVA", 9, "250 kVA transformer"),
    ("homes", "Homes", 150, "", 9, "150 homes"),
    ("shiftable_kw_home", "Shiftable load per home", 0.3, "kW", 9, "0.3 kW shiftable evening load per home"),
    ("window_h", "Shifting window", 2.45, "h", 9, "2.45 h window"),
    ("days", "Operating days", 300, "/year", 9, "300 days/yr"),
    ("spread", "Price spread", 5, "₹/kWh", 9, "₹5/kWh spread"),
    ("hardware", "Hardware", 120000, "₹", 9, "₹1.2 lakh hardware"),
    ("software", "Software", 12000, "₹/year", 9, "₹12k/yr software"),
    ("energy_day_printed", "Energy used in solar hours (as printed)", 110, "kWh/day", 9, "+110 kWh/day"),
    ("savings_printed", "DISCOM savings (as printed)", 165000, "₹/year", 9, "₹1.65 lakh/yr"),
    ("payback_printed", "Payback (as printed)", 9, "months", 9, "~9 months"),
    ("peak_before", "Evening peak before", 180, "kW", 9, "Before After 180 135"),
    ("peak_after", "Evening peak after", 135, "kW", 9, "Before After 180 135"),
    ("peak_cut_printed", "Evening peak (as printed)", -25, "%", 9, "−25%"),
]
NATIONAL = [
    ("transformers", "Transformers", 100000, "", 9, "AT 1 LAKH TRANSFORMERS"),
    ("flex_gw", "Evening flexibility", 4.5, "GW", 9, "4.5 GW"),
    ("shift_twh", "Energy moved into solar hours", 3.3, "TWh/year", 9, "3.3 TWh/yr"),
    ("value_cr", "Gross value (DISCOM power-purchase savings)", 1650, "₹ crore/year", 9, "₹1,650 cr/yr"),
    ("co2_mt", "CO₂ avoided, upper bound", 3, "Mt/year", 9, "~3 Mt CO₂"),
    ("ef", "Emission factor used", 0.92, "t/MWh", 9, "0.92 t/MWh"),
]
CONTEXT = [
    ("₹1.85 per unit at 8 AM on 3 May 2026; solar offered ~6× what the grid could absorb", 2, "₹1.85", "3 May 2026",
     "Business Standard (3 Jun 2026) citing Grid-India / IEX data"),
    ("4.2 GW short at 10:39 PM on 25 Apr 2026", 2, "4.2 GW", "25 Apr 2026", "Business Standard (3 Jun 2026) citing Grid-India / IEX data"),
    ("2.3 TWh of solar curtailed, May–Dec 2025, with ₹575–690 cr paid in compensation", 2, "2.3 TWh", "May–Dec 2025",
     "Ember via Argus Media (2026)"),
    ("Midday-to-evening IEX DAM price spread 3× wider in six years (June 2019 → June 2025)", 3, "3×", "2019 → 2025",
     "Ember, “The age of storage” (2025)"),
    ("750 GW clean capacity by 2035, up from ~300 GW today", 3, "750 GW", "outlook to 2035", "Sumant Sinha, ReNew (FO568)"),
    ("Electricity demand 1.8 → 3.6 trillion kWh a year by 2035", 3, "1.8 → 3.6 trillion kWh", "outlook to 2035",
     "Energetica India (Aug 2026); Business Standard (Jun 2026)"),
    ("411 GWh battery storage needed by 2031-32, vs ~6 GW installed today", 3, "411 GWh", "2031-32", "deck slide 3 sources"),
    ("50 lakh rooftop-solar homes feeding local transformers (Aug 2026)", 3, "50 lakh", "Aug 2026", "deck slide 3 sources"),
    ("1.3 M transformer failures a year: stress is local", 4, "1.3 M", "as presented", "Mercom India / CEA (Nov 2025)"),
    ("5.28 crore smart meters installed: the data exists", 4, "5.28 cr", "31 Dec 2025", "PIB, RDSS smart-meter progress"),
    ("27.9 GW new coal proposals in 2025; 107 GW coal in pre-construction", 4, "27.9 GW", "2025",
     "Global Energy Monitor, Boom and Bust Coal 2026"),
]


def derived_business_case():
    v = {k: val for k, _, val, *_ in BUSINESS}
    flex = v["homes"] * v["shiftable_kw_home"]
    day = flex * v["window_h"]
    yr = day * v["days"]
    gross = yr * v["spread"]
    net = gross - v["software"]
    return dict(theoretical_flex_kw=flex, energy_kwh_day=day, energy_kwh_year=yr, gross_rs_year=gross,
                net_rs_year=net, payback_months=v["hardware"] / net * 12,
                gross_rs_day=day * v["spread"], peak_cut_pct=(v["peak_after"] - v["peak_before"]) / v["peak_before"] * 100,
                note="Recomputed from the slide 9 footnote assumptions: arithmetic check only, not validation.")


def derived_national(bc):
    n = {k: val for k, _, val, *_ in NATIONAL}
    twh = n["transformers"] * bc["energy_kwh_year"] / 1e9
    return dict(flex_gw=n["transformers"] * bc["theoretical_flex_kw"] / 1e6, shift_twh=twh,
                value_cr=n["transformers"] * bc["gross_rs_year"] / 1e7, co2_mt=twh * n["ef"],
                note="Linear scaling of the slide 9 per-transformer case; arithmetic check only.")


def verify():
    t = deck_text()
    rows = []
    for group, items in (("business", BUSINESS), ("national", NATIONAL)):
        for k, label, val, unit, slide, quote in items:
            rows.append(dict(group=group, key=k, slide=slide, quote=quote, found=_norm(quote) in _norm(t.get(slide, ""))))
    for text, slide, quote, *_ in CONTEXT:
        rows.append(dict(group="context", key=text[:24], slide=slide, quote=quote, found=_norm(quote) in _norm(t.get(slide, ""))))
    return rows


def _norm(s):
    return re.sub(r"\s+", " ", s.replace(" ", " ")).strip()


# ------------------------------------------------------------------------------------------- claims matrix
def claims(bc, nat, dt, fs, pilot, spread):
    """dt / fs: impact views (impact.dt4417 / impact.fullsite); pilot: recorded pilot totals; spread: IEX summary."""
    de, dn, fe, fn = dt["energy"], dt["network"], fs["energy"], fs["network"]
    dpk, fpk = dn["peaks"], fn["peaks"]
    pk = lambda p: f"evening {p['evening']['change_pct']:+.1f} %, whole day {p['whole_day']['change_pct']:+.1f} %"
    R = []

    def row(claim, assumption, dtv, fsv, status, etype, why):
        assert status in STATUS
        R.append(dict(claim=claim, assumption=assumption, dt4417=dtv, fullsite=fsv, status=status, evidence_type=etype,
                      explanation=why))
    row("45 kW theoretical flexibility per transformer", "150 homes × 0.3 kW",
        f"evening peak cut {-dpk['evening']['change_kw']:.1f} kW (251 homes); offered upper bound up to "
        f"{dt['flex_offered_evening_max_kw']:.0f} kW", f"site evening peak cut {-fpk['evening']['change_kw']:.0f} kW (408 homes + 5 facilities + BESS)",
        "DIFFERENT FROM ORIGINAL", "Simulated / Recorded replay",
        f"Theoretical availability is not dispatchable reduction: the replay's realised evening cut is "
        f"{-dpk['evening']['change_kw'] / bc['theoretical_flex_kw'] * 100:.0f} % of {bc['theoretical_flex_kw']:.0f} kW.")
    row("110.25 kWh/day moved into solar hours", "45 kW × 2.45 h",
        f"{de['evening_removed_kwh']:.0f} kWh removed (17–24), {de['daytime_added_kwh']:.0f} kWh added (09–17), net {de['net_change_kwh']:+.1f} kWh",
        f"residential {fe['by_segment']['residential']['shifted_kwh']:.0f} kWh; whole site {fe['shifted_kwh']:.0f} kWh",
        "DIFFERENT FROM ORIGINAL", "Recorded replay",
        f"The replay moves {de['evening_removed_kwh'] / bc['energy_kwh_day'] * 100:.0f} % of the claimed daily energy out of the "
        "evening, and the plan adds net consumption.")
    row("≈25 % lower evening peak per transformer", "180 → 135 kW", pk(dpk), "SS-1 " + pk(fpk),
        "DIFFERENT FROM ORIGINAL", "Simulated / Recorded replay",
        "Both layers find single-digit evening reductions; on the full-site network the whole-day peak rises.")
    row("₹5/kWh evening–solar price spread", "conservative; ₹7.5 observed June 2025 (deck chart)",
        f"this day's IEX evening–midday spread ₹{spread['day_spread']:.2f}/kWh (hourly means)",
        f"annual mean spread {', '.join(f'{y}: ₹{v:.2f}' for y, v in spread['annual'].items())}",
        "PARTIALLY SUPPORTED", "Measured (market data)",
        "Real IEX data show spreads of ₹5 or more on some days; the annual mean spread is "
        + ("below ₹5 in every year shown." if max(spread["annual"].values()) < 5 else "₹5 or more in at least one year."))
    row("₹1.65 lakh/yr gross value per transformer", f"110.25 kWh × ₹5 × 300 days = ₹{bc['gross_rs_day']:.0f}/day",
        f"₹{dt['economics']['procurement']['gross_reduction']:.0f}/day modelled procurement-cost reduction (one day)",
        f"₹{fs['economics']['procurement']['gross_reduction']:.0f}/day for the whole site (one day)",
        "DIFFERENT FROM ORIGINAL", "Recorded replay",
        f"On the reference day the transformer-level value is {dt['economics']['procurement']['gross_reduction'] / bc['gross_rs_day'] * 100:.0f} % "
        "of the pitch's implied daily value; no annual figure is computed from one day.")
    row("~9-month payback", f"₹1.2 lakh hardware ÷ ₹{bc['net_rs_year']:,.0f}/yr", "NOT COMPUTED",
        "NOT COMPUTED (annual, NPV and payback are not computed)", "NOT COMPUTED", "Theoretical",
        "A payback needs a representative year and full programme costs; neither exists here.")
    row("4.5 GW national evening flexibility", "1 lakh transformers × 45 kW", "not tested", "not tested",
        "CONDITIONAL", "Theoretical", "Linear scaling of the theoretical per-transformer figure; no national model exists.")
    row("3.3 TWh/yr moved into solar hours", "1 lakh × 33,075 kWh", "not tested", "not tested", "NOT VERIFIED", "Theoretical",
        "No multi-day or national evidence.")
    row("₹1,650 crore/yr gross national value", "3.3 TWh × ₹5", "not tested", "not tested", "NOT VERIFIED", "Theoretical",
        "No national model; the per-transformer value is already different on the reference day.")
    dtc, fsa = dt["carbon"]["time_specific"]["change_kg"], fs["carbon"]["average"]["change_kg"]
    fst = fs["carbon"]["time_specific"]
    fst_txt = f"; time-specific estimate {fst['change_kg']:+.1f} kg/day" if isinstance(fst, dict) else ""
    signs = {dtc > 0, fsa > 0} | ({fst["change_kg"] > 0} if isinstance(fst, dict) else set())
    row("~3 Mt CO₂/yr avoided (upper bound)", f"3.3 TWh × 0.92 t/MWh (≈{bc['energy_kwh_day'] * 0.92:.0f} kg/day per transformer)",
        f"time-specific estimate {dtc:+.1f} kg CO₂/day",
        f"average-factor estimate {fsa:+.1f} kg CO₂/day{fst_txt}",
        "DIFFERENT FROM ORIGINAL", "Simulated",
        "The original claim counted all shifted energy as avoided emissions. Shifting is not avoiding: the current "
        "estimates are small and " + ("depend on the method (average factor vs time-specific intensity) and can be an "
                                      "increase" if len(signs) > 1 else ("an increase" if True in signs else "a decrease"))
        + "; marginal emissions are not computed.")
    row("10-transformer pilot, ~1,500 homes, target ≥ 20 % peak cut", "slide 9 / slide 10",
        f"simulated cluster: {pilot['dts']} DTs, {pilot['homes']:,} homes; overloaded {pilot['overloaded_without']} → {pilot['overloaded_with']} on its worst day",
        "not applicable (one synthetic network)", "PARTIALLY SUPPORTED", "Simulated",
        "A pilot cluster was simulated on real meters; no field pilot has taken place.")
    row("1 lakh transformer scale-up in 36 months", "slide 10 roadmap", "not tested", "not tested", "NOT VERIFIED", "Theoretical",
        "A roadmap target, not an experimental result.")
    return R


# ------------------------------------------------------------------------------- slide 9: one transformer -> the country
def _deck() -> dict:
    """Slide 9 as the deck states it, from the verified BUSINESS / NATIONAL tables above (quotes checked by verify())."""
    B = {k: v for k, _, v, *_ in BUSINESS}
    N = {k: v for k, _, v, *_ in NATIONAL}
    return dict(
        source="Submitted deck, slide 9 (08 · Impact & feasibility)",
        per_dt=dict(peak_before_kw=B["peak_before"], peak_after_kw=B["peak_after"], peak_cut_pct=-B["peak_cut_printed"],
                    into_solar_kwh_day=B["energy_day_printed"], discom_saving_rs_yr=B["savings_printed"],
                    payback_months=B["payback_printed"], hardware_rs=B["hardware"], software_rs_yr=B["software"]),
        national=dict(dts=N["transformers"], evening_flex_gw=N["flex_gw"], solar_twh_yr=N["shift_twh"],
                      discom_saving_cr_yr=N["value_cr"], co2_mt_yr=N["co2_mt"], co2_factor_t_mwh=N["ef"]),
        pilot=dict(dts=10, homes=1500, hardware_rs=12e5, saving_rs_yr=16.5e5),
        model=(f"{B['transformer']} kVA transformer, {B['homes']} homes, {B['shiftable_kw_home']} kW shiftable evening load per home, "
               f"{B['window_h']} h window, {B['days']} days/yr, Rs {B['spread']}/kWh spread (Rs 7.5 observed, June 2025), "
               f"Rs {B['hardware'] / 1e5:.1f} lakh hardware + Rs {B['software'] / 1e3:.0f}k/yr software"),
        context=[("4.2 GW evening shortfall on 25 April 2026", "Business Standard (cited on the slide)"),
                 ("2.3 TWh of solar curtailed in 2025", "Ember (cited on the slide)"),
                 ("RDSS smart meters: Maharashtra 83.7 lakh, Uttar Pradesh 62.5 lakh, Assam 47.3 lakh", "PIB, RDSS, Dec 2025 (cited on the slide)"),
                 ("Under 8 % of distribution-transformer meters installed", "the slide; the claims check notes CEA reports 42 % of "
                  "transformers metered, so restate it as communicating smart DT meters under RDSS")])


IMPACT_FILES = ("results/p_annual.json", "results/p_pilot.json", "results/claims.json")


def _iex_june_2025() -> dict | None:
    """The slide's spread check on the IEX DAM data the prototype already holds (REAL_PUBLIC, analysis only)."""
    try:
        from ... import realdata as RD
        P = RD.iex_dam()
    except (FileNotFoundError, OSError, ImportError):
        return None
    j = P[(P.index >= "2025-06-01") & (P.index < "2025-07-01")].to_numpy(float)
    if not len(j):
        return None
    sol, eve = float(j[:, 36:64].mean()), float(j[:, 72:92].mean())
    return dict(days=int(len(j)), solar_09_16_inr=sol, evening_18_23_inr=eve, mean_spread_inr=eve - sol,
                mean_daily_max_min_inr=float((j.max(1) - j.min(1)).mean()))


def slide9() -> dict:
    """Slide 9 told by the prototype: one transformer (the DT #4417 twin, WP-era year replay on real CEEW household
    meters, real weather and IEX prices), the 10-transformer pilot, and the deck's own national scale (per-transformer
    result x 1 lakh transformers). Read from the recorded runs (run_prototype.py, claims.py); nothing is re-modelled."""
    import json
    raw = {}
    for f in IMPACT_FILES:
        p = ROOT / f
        raw[f] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    ann, pilot, claims = (raw[f] for f in IMPACT_FILES)
    if not ann:
        return dict(available=False, run_id=None, provenance=dict(note="no year replay"),
                    note="No transformer year replay recorded. Run: python run_prototype.py && python claims.py")
    A, E, meta = ann["annual"], ann["economics"], ann["meta"]
    sc, ek = A["scale_1lakh"], E["ev_only_kit"]
    run_id = "IMPACT-" + hashlib.sha256(json.dumps([meta, A], sort_keys=True, default=float).encode()).hexdigest()[:12].upper()
    import numpy as np
    mon = sorted(ann["monthly"].values(), key=lambda m: -m["base_peak"])[:4]                 # the four heaviest months
    before, after = float(np.mean([m["base_peak"] for m in mon])), float(np.mean([m["ss_peak"] for m in mon]))
    co2_dt = A["co2_mt_1lakh_grid_mix"] * 1e6 / 1e5 if A.get("co2_mt_1lakh_grid_mix") is not None else None
    status = {}
    for c in (claims or {}).get("claims", []):
        if "Slide 9" in c.get("where", ""):
            status[c["claim"]] = c["status"]
    D = _deck()
    per_dt = [
        dict(item="Evening peak cut", deck=f"{D['per_dt']['peak_before_kw']} → {D['per_dt']['peak_after_kw']} kW (−{D['per_dt']['peak_cut_pct']} %)",
             prototype=f"−{A['peak_cut_kw_mean']:.0f} kW ({A['peak_cut_pct_mean']:.0f} %) on the mean day; heaviest four months "
                       f"{before:.0f} → {after:.0f} kW; heaviest fifth of days −{A['peak_cut_kw_top20']:.0f} kW ({A['peak_cut_pct_top20']:.0f} %)",
             value=A["peak_cut_kw_mean"], unit="kW", label="SIMULATED_EXECUTION"),
        dict(item="Energy used in solar hours", deck=f"+{D['per_dt']['into_solar_kwh_day']} kWh/day",
             prototype=f"+{A['into_solar_kwh_day_mean']:.0f} kWh/day into solar hours; {A['shifted_kwh_day_mean']:.0f} kWh/day moved out of 18-23 h "
                       "(much of it to the night: EVs)", value=A["into_solar_kwh_day_mean"], unit="kWh/day", label="SIMULATED_EXECUTION"),
        dict(item="DISCOM power-purchase saving", deck=f"₹{D['per_dt']['discom_saving_rs_yr'] / 1e5:.2f} lakh/yr (₹5 spread × 300 days)",
             prototype=f"₹{A['saving_iex_rs_yr'] / 1e5:.2f} lakh/yr at real IEX 2024 prices (₹{A['saving_5spread_rs_300d'] / 1e5:.2f} lakh by the "
                       f"slide's ₹5 × 300-day method); ₹{A['discom_net_after_tod_rs_yr'] / 1e5:.2f} lakh after the households' ToD discount",
             value=A["saving_iex_rs_yr"], unit="₹/yr", label="REAL_PUBLIC prices · SIMULATED_EXECUTION"),
        dict(item="Payback", deck=f"~{D['per_dt']['payback_months']} months on ₹{D['per_dt']['hardware_rs'] / 1e5:.1f} lakh hardware",
             prototype=f"{A['payback_months_5spread_300d']:.0f} months by the slide's method; EV-first kit ₹{ek['kit']['capex_rs'] / 1e5:.2f} lakh: "
                       f"{ek['payback_months_bottom_up']:.0f} months before the SuryaSetu fee, {ek['payback_months_after_fee']:.0f} after a "
                       f"{ek['fee_share'] * 100:.0f} % fee", value=ek["payback_months_bottom_up"], unit="months", label="ASSUMED device prices"),
        dict(item="Transformer overload", deck="—",
             prototype=f"highest loading {A['max_loading_base_pct']:.0f} % → {A['max_loading_ss_pct']:.0f} % of nameplate; hours above nameplate "
                       f"{A['hours100_base_yr']:.1f} → {A['hours100_ss_yr']:.1f} per year", value=A["max_loading_ss_pct"], unit="%",
             label="SIMULATED_EXECUTION"),
        dict(item="Households", deck="—", prototype=f"₹{A['household_saving_rs_yr_total']:,.0f}/yr across {meta['homes']} homes "
             f"(about ₹{A['household_saving_rs_yr_total'] / meta['homes']:,.0f} each) from the ToD discount on the use they move",
             value=A["household_saving_rs_yr_total"], unit="₹/yr", label="SIMULATED_EXECUTION"),
    ]
    pick = lambda key: next((v for k, v in status.items() if key in k), "")
    for r, key in zip(per_dt, ("less evening peak", "110 kWh/day", "₹1.65 lakh", "Payback", "\0", "\0")):
        r["status"] = pick(key) if key != "\0" else "NEW"
    N = D["national"]["dts"]
    national = [
        dict(item="Evening peak flexibility", deck=f"{D['national']['evening_flex_gw']} GW", prototype=f"{sc['evening_flex_gw']:.1f} GW "
             f"({sc['evening_flex_gw_summer']:.1f} GW April–September)", value=sc["evening_flex_gw"], unit="GW"),
        dict(item="Energy moved into solar hours", deck=f"{D['national']['solar_twh_yr']} TWh/yr", prototype=f"{sc['solar_twh_yr']:.1f} TWh/yr "
             f"({sc['shifted_twh_yr']:.1f} TWh/yr moved out of the evening)", value=sc["solar_twh_yr"], unit="TWh/yr"),
        dict(item="DISCOM power-purchase saving", deck=f"₹{D['national']['discom_saving_cr_yr']:,} cr/yr",
             prototype=f"₹{sc['discom_saving_cr_yr_iex']:,.0f} cr/yr at real IEX 2024 prices (₹{sc['discom_saving_cr_yr_5spread']:,.0f} cr at ₹5 spread)",
             value=sc["discom_saving_cr_yr_iex"], unit="₹ cr/yr"),
        dict(item="CO₂ (hourly-intensity view, not 'avoided')", deck=f"~{D['national']['co2_mt_yr']:g} Mt/yr at {D['national']['co2_factor_t_mwh']} t/MWh on every shifted kWh",
             prototype=(f"~{A['co2_mt_1lakh_grid_mix']:.2f} Mt/yr: each moved kWh valued at the Grid-India intensity of its 15-min block "
                        "(evening ~0.74, midday ~0.53, night ~0.76 t/MWh)" if co2_dt is not None else "—"),
             value=A.get("co2_mt_1lakh_grid_mix"), unit="Mt/yr"),
    ]
    for r, key in zip(national, ("4.5 GW", "3.3 TWh", "₹1,650 cr", "3 Mt")):
        r["status"] = pick(key)
    out = dict(
        available=True, run_id=run_id,
        banner="REAL HOUSEHOLD METERS · REAL WEATHER AND PRICES · SIMULATED CONTROL",
        scale=dict(dts=N, rule=f"per-transformer year result × {N:,} transformers (the deck's scale), linear (A-IMP-01)",
                   label="ASSUMED (scale-up arithmetic)"),
        transformer=dict(id="DT #4417", rating_kva=250, homes=meta["homes"], real_meters=meta["provenance"]["real_meters"],
                         repeats=meta["provenance"]["repeats"], days=A["days"], generated=meta["generated"],
                         ev_homes=meta["provenance"]["ev_homes"], pv_homes=meta["provenance"]["pv_homes"], inputs=meta["inputs"],
                         peak_before_kw=before, peak_after_kw=after, peak_note="mean daily peak of the four heaviest months of the replay"),
        deck=D, per_dt=per_dt, national=national,
        co2=dict(per_dt_t_yr=co2_dt, national_mt_yr=A.get("co2_mt_1lakh_grid_mix"), deck_method_mt_yr=sc["co2_mt_yr_upper"],
                 label="REAL_PUBLIC intensity (Grid-India mix) on SIMULATED_EXECUTION shifts",
                 note=("A shift moves energy; it avoids none. This view values each moved kWh at the difference in grid intensity between "
                       "the block it left and the block it went to (A-IMP-02). Moving use to midday lowers it; moving EV charging to late "
                       "night can raise it. It is never called CO₂ saved; the avoided-energy CO₂ stays separate. The slide's method "
                       "(0.92 t/MWh on every shifted kWh) is withdrawn.")),
        pilot=None if not pilot else dict(deck=D["pilot"], dts=pilot["total"]["dts"], homes=pilot["total"]["homes"], evs=pilot["total"]["evs"],
                                          kit_rs=pilot["total"]["ev_kit_rs"], saving_rs_yr=pilot["total"]["saving_rs_yr"],
                                          overloaded_without=pilot["total"]["overloaded_without"], overloaded_with=pilot["total"]["overloaded_with"],
                                          note="10 more transformers (100-400 kVA, 5-30 % EV homes), 12 real days each × 365/12"),
        spread_check=_iex_june_2025(),
        context=[dict(fact=a, source=b, label="SOURCED (deck, not checked by the prototype)") for a, b in D["context"]],
        mvp=dict(twin="built: DT #4417 with real meters, real weather and real prices", relay="not done: the live relay on a real load "
                 "needs real hardware (WP8, awaiting the owner's go-ahead)"),
        claims_status=status,
        provenance=dict(meters="REAL_PUBLIC: CEEW smart meters, Mathura and Bareilly, 2020 (repeats of real meters fill the DT)",
                        weather="REAL_PUBLIC: NASA POWER", prices="REAL_PUBLIC: IEX DAM 2024 (analysis only: POC licence)",
                        evs_pv="SYNTHETIC: modelled EVs and rooftop PV", control="SIMULATED_EXECUTION",
                        scale="ASSUMED: × 1 lakh transformers (A-IMP-01)", grid_mix="REAL_PUBLIC: Grid-India 15-min mix (A-IMP-02)",
                        files=list(IMPACT_FILES), command="python run_prototype.py && python claims.py"))
    return out
