# Stage 11E — engineering assumptions register

**Status:** IMPLEMENTED — REVIEW CONDITIONS ADDRESSED — READY FOR PROJECT-OWNER ACCEPTANCE

**REPRESENTATIVE SYNTHETIC DISTRIBUTION NETWORK — NOT AN ACTUAL TPDDL NETWORK OR FIELD-VALIDATED UTILITY MODEL**

Every value below is SYNTHETIC_ASSUMED engineering design, not utility asset data. Ratings are never inferred from energy use or voltage from names.

| ID | Parameter | Value | Unit | Low / base / high | Reason | Method | Sensitivity |
|---|---|---|---|---|---|---|---|
| A11E-01 | SS-1 11 kV primary busbar | — | - | — | the hierarchy requires a busbar between the substation transformer and the feeders; none is configured | zero-impedance node with no rating of its own; the SS-1 transformer limit applies upstream | none (no limit) |
| A11E-02 | residential LV customer buses DT-01-LV / DT-02-LV / DT-03-LV | — | - | — | aggregate service-connection bus below each DT so that household load and rooftop PV attach to a bus | topology object only; the DT rating applies; per-phase limits not modelled | none |
| A11E-03 | IND-1 consumer substation IND-1-SS | — | - | — | IND-1 is configured only as an 11 kV HT consumer connection (IND-1-HT); its internal supply is not modelled, so it had no downstream transformer | one consumer-owned substation behind the existing HT connection (IND-1-HT kept, not duplicated) | topology only |
| A11E-04 | IND-1 step-down transformer IND-1-TX1 rating | 1,250 | kVA | 1,000/1,250/1,600 | no rating in the repository; one transformer chosen because the model has one aggregated LV process bus and no separately supplied process groups | sized against the modelled maximum connected demand of the configured process groups (critical 420 + pumps 110 + compressors 170 + motors 200 + auxiliary 80 = 980 kW, /0.9 pf = 1,089 kVA) rounded to the next standard size; NOT inferred from energy use. Low case 1,000 kVA equals the HT contract capacity | IND-1-TX1 loading; does not change PF-3/SS-1 flows |
| A11E-05 | facility main LV buses (IND-1-LV, COM-1-LV, HOS-1-LV, WTR-1-LV, DEP-1-LV, BESS-1-LV) | — | - | — | loads and DER need a bus below their transformer | zero-impedance node, no rating | none |
| A11E-06 | HOS-1 essential (ESS) and non-essential (NES) buses | — | - | — | the hospital model separates protected critical loads from discretionary loads; the brief requires separate buses; the generator DG-H1 serves critical load (reliability config) | critical loads, critical HVAC, DG-H1 and hypothetical BESS-H1 on ESS; discretionary HVAC, laundry, water heating on NES; both below HOS-1-LV under DT-H1 | topology only |
| A11E-07 | power factor for active-power capacity proxies | 1 | - | 1/1/1 | no reactive power in any model; city config uses 0.9 (FDR-01 uses 0.8) | rated active-power equivalent = kVA x pf; loading proxy = kW / that; pf sensitivity applies the low and high values to every city node (FDR-01 keeps 0.8) | headroom at every rated asset; reported in topology_validation.json |
| A11E-08 | thermal parameters of facility and resource transformers | — | - | — | the existing IEC 60076-7 engine (suryasetu.thermal) is parameterised for ONAN distribution transformers only | ONAN defaults of config.TransformerCfg applied to every <= 1,600 kVA 11/0.433 kV transformer; SS-1 (33/11 kV) thermal ageing NOT computed | hot-spot and ageing proxies only |
| A11E-09 | planning conditions | — | - | — | a day-ahead city LP needs one set of expected conditions | expected (forecast) draws of every sector model; Engine 2 household baselines of 2020-06-20; perfect foresight within the day; realised execution and forecast error are NOT simulated | results are planning-level upper bounds on what a controller could achieve |

Also inherited (configuration labels, SYNTHETIC / ASSUMED): every city node rating and pf; FDR-01 ratings (illustrative); all facility process, building, pump and fleet parameters; BESS-1 parameters; DG-H1 rating; TIE-12 rating and switching time.
