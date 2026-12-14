# Stage 11E — limitations

**Status:** IMPLEMENTED — REVIEW CONDITIONS ADDRESSED — READY FOR PROJECT-OWNER ACCEPTANCE

**REPRESENTATIVE SYNTHETIC DISTRIBUTION NETWORK — NOT AN ACTUAL TPDDL NETWORK OR FIELD-VALIDATED UTILITY MODEL**

1. **Synthetic network.** Every rating, pf and topology link comes from the SYNTHETIC City PoC / Engine 2 configuration
   or the Stage 11E assumptions register (busbar, IND-1 consumer substation and transformer, all buses). No TPDDL
   asset data; no field validation.
2. **Active power only.** Capacity is a kW proxy (kVA × assumed pf). No AC power flow, voltage, reactive power,
   losses, impedance, phase balance, short-circuit or protection coordination.
3. **One reference day.** Load 2020-06-20 (Engine 2; 84 CEEW UP meters repeated; NASA POWER weather). No representative
   year; annual results, NPV, BCR and payback NOT_COMPUTED.
4. **Planning-level optimisation.** Expected conditions with perfect foresight within the day (A11E-09). Engine 2's
   realised receding-horizon execution and forecast error are not reproduced by the city LP; the 'existing local
   rules' residential case is Engine 2's own realised run and is therefore not strictly comparable.
5. **Prices.** IEX DAM/G-DAM/RTM 2023-25 replayed against a 2020 load (non-contemporaneous). IEX curves internal;
   only aggregates published. G-DAM is a green reference, not DISCOM cost. Exchange prices are marginal prices for a
   small share of DISCOM purchases.
6. **Facility models** are aggregated operating models with ASSUMED parameters: industrial flexibility depends on the
   configured tanks, receiver, shift window and quota; no chemical-process digital twin.
7. **Participation and comfort.** Every controllable household device is enrolled (Engine 2 scenario, ASSUMED); no
   consent or override model in Stage 11E. Residential flexibility uses the AC 1 K borrow band (≈ 6.6 K·h per AC on the
   reference day in the complete-city case); this comfort cost is reported, not valued.
8. **PV** output is fixed; curtailment not modelled; shifting does not increase renewable generation.
9. **BESS** costs from the Stage 11D registry (ASSUMED); facility programme costs NOT_COMPUTED.
10. **Thermal ageing**: IEC 60076-7 with ONAN defaults for every 11/0.433 kV transformer (A11E-08); SS-1 not computed.
11. **Emissions**: CEA average factor only; marginal emissions not computed.
12. **Reliability**: topology-level outage scope and tie-transfer capacity checks only; Stage 11B results not re-run.
13. **National scaling**: conditional illustration of the residential component only; the industry-weighted city is
    not representative of the national distribution system.
14. Not a validated commercial deployment; no live integration; no control of real equipment. Stages 11B–11E are not
    formally accepted.
15. **Restoration (review F01 MAJOR, F02).** **The full-city economic schedule is not automatically restoration-feasible.**
    It is feasible under normal-operation limits but can reduce emergency hospital transfer capability: under S6 the TIE-12 transfer of DT-H1 exceeds the 360 kW tie in 6 blocks (10:00, 10:15, 11:15, 12:45,
    13:00, 13:15; 26.8 kWh) and the healthy PF-1 limit (990 kW) in 4 blocks (12:30–13:15; max 159.7 kW, 129.6 kWh)
    while BESS-1 charges at 250 kW; under S8 the tie is exceeded in 8 blocks (49.6 kWh), PF-1 stays within limit
    (980.5 kW). No Stage 11E resilience or restoration claim is justified from the optimised schedule. Prerequisite for
    any pilot or resilience claim (NOT_IMPLEMENTED): a pre-outage transferable-load reserve protecting TIE-12, healthy
    PF-1 headroom, critical load and margin, or demonstrated post-fault recourse within the switching delay. A
    hospital-only constraint is insufficient. Stage 11E's check is a whole-day envelope on expected schedules; Stage
    11B's GridModel checks the outage window; neither validates switching or restoration.
16. **Verification scope (F03–F05).** `accounting.verify` does not assert network limits (its network item is
    recorded as passed and only reports overloads). `CityNetwork.validate()` does not detect: residential loads
    bypassing their DT; homes connected directly to the busbar; rooftop PV bypassing its DT; a facility load under
    another facility's transformer; BESS-1 bypassing BESS-1-TX; removal of a facility tag; an incorrect feeder
    attachment; a configured pf mismatch; a removed transformer rating (9 of 13 planted topology faults undetected in
    the independent review). Three code mutants passed all 53 Stage 11E tests: reverse-flow limit checking ignored;
    tie transfer ignoring healthy-feeder and SS-1 limits; rooftop PV leaves dropped from aggregation. The built
    network passed the independent reconstruction, so the results stand; the missing checks are future work.
17. **Zero-margin assets (F09).** In S6 FDR-01 (265.2/265.2 kW, 24 blocks ≥ 99.9 %) and IND-1-HT (900/900 kW,
    38 blocks ≥ 99.9 %) have zero modelled operating margin (15-minute average proxy, perfect foresight).
18. **PV objective (F10).** The renewable-aware stage minimises PV export inside a 0.1 % cost slack without a cost
    tie-break, so it can give up value without a PV gain; non-blocking, results unchanged.
19. **Historical test scope (F12).** `test_23_historical_outputs_unchanged` diffs only the listed result directories
    against `829e96b` in the working tree; it is not a complete commit-level integrity proof (the independent git
    comparison verified integrity separately).
20. **Facility store losslessness (F13).** S6 +52.71 kWh = household AC decay 27.20 + pump losses 0.88 + BESS losses
    24.63; facility thermal and tank stores are lossless by model construction (not evidence about real facilities).
21. **Household EVs (F14).** Cyclic same-day energy within availability windows; no physical SoC or departure-time
    state; 19 of 61 household EVs have two availability windows.
22. **Evidence labels (F16).** `EXISTING_CONFIGURED` means configured in the synthetic project repository, not
    field-measured; facility load parameters are ASSUMED even where the asset's topology is configured.
23. **Commercial perspectives (F06/F07).** The reviewed `commercial_results.json` double-counted battery capital in
    its net line; corrected perspectives are in `results/stage11e_corrected/`. All net figures are upper bounds
    (facility programme costs NOT_COMPUTED); none is profit.
24. **Coordination value (F08).** The ₹443/day congestion value is convention-dependent (network-blind
    convention ≈ −₹430/day); the robust result is that independent schedules are not jointly network-feasible.
