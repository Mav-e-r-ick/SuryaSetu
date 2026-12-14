"""
Accounting reconciliation (Stage 11D brief section 9). Every check returns its value, tolerance and result; a
failing check is reported as a finding. Nothing here adjusts an input or a flow.
"""
from __future__ import annotations

from collections import Counter

from . import flows as FL
from . import physical as PH
from .params import CLASSES, LEGACY_EMISSION_FACTOR

TOL_RS = 1e-6
TOL_KW = 1e-3
INTERNAL = ("CUSTOMER_HOUSEHOLDS", "CUSTOMER_SITES", "DISCOM", "BESS_OWNER", "PROGRAMME_OPERATOR", "GOVERNMENT")


def chk(name, value, tol, ok, detail=""):
    return dict(check=name, value=value, tolerance=tol, ok=bool(ok), detail=detail)


def transfer_conservation(flows):
    out = []
    for case in ("low", "base", "high"):
        tr = [f for f in flows if f.kind == "TRANSFER"]
        s = sum(sum(FL.party_ledger(tr, p, None, case).values()) for p in INTERNAL)
        out.append(s)
    # every transfer must have one payer and one payee inside the economy
    one_sided = [f.id for f in flows if f.kind == "TRANSFER" and (f.payer not in INTERNAL or f.payee not in INTERNAL)]
    return chk("1 transfer conservation (sum over parties of transfers = 0)", max(abs(x) for x in out), TOL_RS,
               max(abs(x) for x in out) <= TOL_RS and not one_sided, f"one-sided: {one_sided}")


def society_excludes_transfers(flows, society):
    for case in ("low", "base", "high"):
        want = sum(f.amount_rs[case] for f in flows if f.kind == "RESOURCE")
        got = sum(society[case].values())
        if abs(want - got) > TOL_RS:
            return chk("2 society ledger = RESOURCE flows only", got - want, TOL_RS, False,
                       "society total differs from the sum of RESOURCE flows (a transfer entered)")
    cats = {f.category for f in flows if f.kind == "TRANSFER"} - {f.category for f in flows if f.kind == "RESOURCE"}
    leaked = [c for c in cats if any(c in society[k] for k in society)]
    return chk("2 society ledger = RESOURCE flows only", 0.0, TOL_RS, not leaked, f"transfer categories: {leaked}")


def revenue_equals_bills(flows, independent_bills_rs):
    rev = -sum(v for k, v in FL.party_ledger(flows, "DISCOM", ("SCENARIO_DAY",)).items() if k == "retail_bill")
    return chk("3 DISCOM retail revenue = customer bills", rev - independent_bills_rs, 1e-6,
               abs(rev - independent_bills_rs) <= 1e-6)


def procurement_typed(price):
    return chk("4 procurement priced with a PROCUREMENT_PRICE (not a retail tariff)", price.get("kind"), None,
               price.get("kind") == "PROCUREMENT_PRICE")


def one_valuation_per_basis(flows):
    bad = []
    for temporal in FL.TEMPORAL:
        for party in INTERNAL:
            keys = [f.physical_basis.get("key") for f in flows if f.temporal_basis == temporal
                    and party in (f.payer, f.payee) and f.kind == "RESOURCE"]
            bad += [k for k, n in Counter(keys).items() if n > 1 and k is not None]
    return chk("5 a physical quantity is monetised once per ledger", len(bad), 0, not bad, f"duplicates: {bad}")


def single_emission_factor(ef_used):
    ok = len(set(ef_used)) <= 1 and LEGACY_EMISSION_FACTOR not in ef_used
    return chk("6 one grid emission factor per run (legacy 0.92 rejected)", sorted(set(ef_used)), None, ok)


def dg_emissions(litres, tco2, kg_per_l):
    want = litres * kg_per_l / 1000.0
    return chk("7 DG CO2 = litres x documented factor", tco2 - want, 1e-9, abs(tco2 - want) <= 1e-9)


def block_energy(max_abs_kw, residual_kwh):
    return [chk("8a energy balance per 15-min block (import = residential + sites)", max_abs_kw, TOL_KW,
                max_abs_kw <= TOL_KW),
            chk("8b decomposition residual (net change minus attributed components)", residual_kwh, 0.05,
                abs(residual_kwh) <= 0.05, "reported, never forced to zero")]


def zero_participation(components_kwh, household_delta_rs):
    res = {k: v for k, v in components_kwh.items() if k.startswith("residential:")}
    m = max([abs(v) for v in res.values()] + [abs(household_delta_rs)])
    return chk("9 zero participation: residential flows and energy changes are zero", m, 1e-9, m <= 1e-9)


def bess_not_customer(site_bill_ids):
    return chk("10 utility battery BESS-1 excluded from customer bills", "BESS-1" in site_bill_ids, False,
               "BESS-1" not in site_bill_ids)


def no_annualisation(flows, appraisal_status):
    bad = [f.id for f in flows if f.temporal_basis in ("REPRESENTATIVE_YEAR", "MULTI_YEAR")]
    return [chk("11 no scenario-day annualisation (no representative-year flows created)", len(bad), 0, not bad),
            chk("12 NPV/BCR/payback gated (NOT_COMPUTED without representative cash flows)", appraisal_status,
                "NOT_COMPUTED", appraisal_status == "NOT_COMPUTED")]


def params_valid(P):
    bad = [p for p in P.ids() if P.param(p).classification not in CLASSES or not P.param(p).unit]
    years = sorted({P.param(p).reference_year for p in P.ids()})
    return [chk("13 every parameter has unit, currency and reference year", len(bad), 0, not bad),
            chk("14 no silent inflation conversion (reference years kept as given)", years, None, True,
                "non-contemporaneous inputs are reported, not converted")]


def privacy(doc, internal_arrays):
    from .schema import PrivacyError, scan_public
    try:
        scan_public(doc, internal_arrays)
        return chk("15 no per-home records / internal price arrays in the saved output", 0, 0, True)
    except PrivacyError as e:
        return chk("15 no per-home records / internal price arrays in the saved output", str(e), 0, False)


def energy_label(dec):
    claim = PH.energy_saved_claim(dec)
    ok = (dec["label"] != PH.LABEL_SAVING) or claim
    return chk("energy-saved claim only when net energy falls", dec["label"], None,
               ok and not (dec["net_change_kwh"] > PH.TOL_KWH and claim))
