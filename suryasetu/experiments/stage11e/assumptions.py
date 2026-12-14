"""
Stage 11E engineering assumptions register. Every value the repository does not provide and the experiment needs is
listed here with its reason, method, range and evidence class. Nothing here is real utility asset data.
"""
from __future__ import annotations

REGISTER = [
    dict(id="A11E-01", parameter="SS-1 11 kV primary busbar", key=None, value=None, unit="-", low=None, base=None,
         high=None, evidence_class="SYNTHETIC_ASSUMED",
         reason="the hierarchy requires a busbar between the substation transformer and the feeders; none is "
                "configured",
         method="zero-impedance node with no rating of its own; the SS-1 transformer limit applies upstream",
         sensitivity="none (no limit)"),
    dict(id="A11E-02", parameter="residential LV customer buses DT-01-LV / DT-02-LV / DT-03-LV", key=None, value=None,
         unit="-", low=None, base=None, high=None, evidence_class="SYNTHETIC_ASSUMED",
         reason="aggregate service-connection bus below each DT so that household load and rooftop PV attach to a bus",
         method="topology object only; the DT rating applies; per-phase limits not modelled", sensitivity="none"),
    dict(id="A11E-03", parameter="IND-1 consumer substation IND-1-SS", key=None, value=None, unit="-", low=None,
         base=None, high=None, evidence_class="SYNTHETIC_ASSUMED",
         reason="IND-1 is configured only as an 11 kV HT consumer connection (IND-1-HT); its internal supply is not "
                "modelled, so it had no downstream transformer",
         method="one consumer-owned substation behind the existing HT connection (IND-1-HT kept, not duplicated)",
         sensitivity="topology only"),
    dict(id="A11E-04", parameter="IND-1 step-down transformer IND-1-TX1 rating", key="IND1_TX_KVA", value=1250.0,
         unit="kVA", low=1000.0, base=1250.0, high=1600.0, evidence_class="SYNTHETIC_ASSUMED",
         reason="no rating in the repository; one transformer chosen because the model has one aggregated LV process "
                "bus and no separately supplied process groups",
         method="sized against the modelled maximum connected demand of the configured process groups (critical 420 + "
                "pumps 110 + compressors 170 + motors 200 + auxiliary 80 = 980 kW, /0.9 pf = 1,089 kVA) rounded to the "
                "next standard size; NOT inferred from energy use. Low case 1,000 kVA equals the HT contract capacity",
         sensitivity="IND-1-TX1 loading; does not change PF-3/SS-1 flows"),
    dict(id="A11E-05", parameter="facility main LV buses (IND-1-LV, COM-1-LV, HOS-1-LV, WTR-1-LV, DEP-1-LV, "
                                  "BESS-1-LV)", key=None, value=None, unit="-", low=None, base=None, high=None,
         evidence_class="SYNTHETIC_ASSUMED", reason="loads and DER need a bus below their transformer",
         method="zero-impedance node, no rating", sensitivity="none"),
    dict(id="A11E-06", parameter="HOS-1 essential (ESS) and non-essential (NES) buses", key=None, value=None, unit="-",
         low=None, base=None, high=None, evidence_class="SYNTHETIC_ASSUMED",
         reason="the hospital model separates protected critical loads from discretionary loads; the brief requires "
                "separate buses; the generator DG-H1 serves critical load (reliability config)",
         method="critical loads, critical HVAC, DG-H1 and hypothetical BESS-H1 on ESS; discretionary HVAC, laundry, "
                "water heating on NES; both below HOS-1-LV under DT-H1", sensitivity="topology only"),
    dict(id="A11E-07", parameter="power factor for active-power capacity proxies", key="FACILITY_PF", value=0.9,
         unit="-", low=0.8, base=0.9, high=0.95, evidence_class="SYNTHETIC_ASSUMED",
         reason="no reactive power in any model; city config uses 0.9 (FDR-01 uses 0.8)",
         method="rated active-power equivalent = kVA x pf; loading proxy = kW / that; pf sensitivity applies the low "
                "and high values to every city node (FDR-01 keeps 0.8)",
         sensitivity="headroom at every rated asset; reported in topology_validation.json"),
    dict(id="A11E-08", parameter="thermal parameters of facility and resource transformers", key=None, value=None,
         unit="-", low=None, base=None, high=None, evidence_class="SYNTHETIC_ASSUMED",
         reason="the existing IEC 60076-7 engine (suryasetu.thermal) is parameterised for ONAN distribution "
                "transformers only",
         method="ONAN defaults of config.TransformerCfg applied to every <= 1,600 kVA 11/0.433 kV transformer; SS-1 "
                "(33/11 kV) thermal ageing NOT computed", sensitivity="hot-spot and ageing proxies only"),
    dict(id="A11E-09", parameter="planning conditions", key=None, value=None, unit="-", low=None, base=None, high=None,
         evidence_class="SYNTHETIC_ASSUMED",
         reason="a day-ahead city LP needs one set of expected conditions",
         method="expected (forecast) draws of every sector model; Engine 2 household baselines of 2020-06-20; perfect "
                "foresight within the day; realised execution and forecast error are NOT simulated",
         sensitivity="results are planning-level upper bounds on what a controller could achieve"),
]
_BY_KEY = {r["key"]: r for r in REGISTER if r["key"]}


def value(key, case="base"):
    r = _BY_KEY[key]
    return r[case]
