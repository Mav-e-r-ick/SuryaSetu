# Known limitations

## Data

1. **150 households are modelled, not real.** They are built from 84 real CEEW meters (Mathura 38, Bareilly 46, 2020);
   66 meters are reused by cycle assignment. Devices (63 ACs, 66 pumps, 22 EVs, 22 PV homes) are modelled on top of the
   metered load. They are never "150 real customers".
2. **The demo day is in 2020.** "Tomorrow" is 19 Jun 2020, a real heatwave day. Prices are IEX DAM 2025 hourly means
   applied to 2020 load: a cross-year proxy.
3. **Meena's history is the 150-home average** (an aggregate, ESTIMATED). Commercial and industrial histories are
   MODELLED from registered equipment and real temperature.
4. **There is no measured PV.** PV truth is the PV model on actual irradiance.
5. **Tariffs are illustrative** (`config/tariffs.json`, ASSUMED). They must be replaced with the applicable SERC tariff
   order.

## Models

6. **The household ridge forecaster lost to naive baselines.** The product uses validation-selected baselines for
   households; the LightGBM forecaster is used only at DT level.
7. **Part of the engine's DT relief uses the AC comfort band.** ACs run up to 1–1.5 K above the household's own
   setting, inside the band each household allows (about 2.4 K·h per AC on the demo day). The baseline runs ACs at
   their setting. This is disclosed, not hidden; see `MODEL_VALIDATION_REPORT.md` §4.
8. **The DT peak is at midnight.** On this heatwave day it is night cooling load (00:15), not the classic 19:00
   evening peak. Evening-shift claims must be read with that in mind.
9. **Investment appraisal uses one site profile all year** (12 representative weather days, no seasonal load model).
   ECO-B / ECO-S are quick quarterly estimates on the demo day's base load with the device plan held fixed. They can
   differ from the 12-day appraisal (at Ganga Foods the battery is worth ₹1.1 lakh/y in ECO-B but ₹27,000/y in the
   appraisal). Both say it is not justified.
10. **Voltage is not modelled.** GRD-V is NOT_COMPUTED. No network impedance data exists.
11. **No islanding.** During an outage, grid-tied PV and batteries are assumed to stop.
12. **The two-tier network fix from the reliability experiment is not applied** (it awaits approval).

## Product

13. **All device control is SIMULATED.** HIL is refused unless explicitly enabled, and no HIL adapter exists. No real
    command has ever been sent.
14. **Integrations are MOCK or PROTOCOL ENCODER.** No DISCOM, SLDC, OEM, MDM or BMS has been connected.
15. **Standing permissions cannot express overnight windows** (for example 22:00–06:00 across midnight). A whole-day
    window works but is broader than needed.
16. **One DT in the platform UI.** The feeder-level engine (Stages 4A/4B) exists but is not wired into the DISCOM views.
17. **Industry is production-aware for reporting only** (kWh and ₹ per tonne). There is no production scheduling.
18. **Notifications are in-app records only.** There is no SMS, WhatsApp or IVR delivery, although `messages.py`
    encodes the formats.
19. **Security is demonstrator-grade.** There is no TLS, rate limiting, MFA, OIDC or PII encryption at rest, and no
    penetration test has been done (see `SECURITY_AND_PRIVACY.md`).
20. **Behaviour is scripted.** Approval, rejection, override and failure are deterministic rules (`demo.SCRIPT`) so the
    run is reproducible. They are not predictions of behaviour.

## Economics

21. **The DISCOM programme NPV is negative** in all three cases on one DT (−₹1.7 to −₹5.9 lakh over 5 years). Operating
    cost dominates.
22. **A household battery is not financially justified** under the assumed costs.
23. **Willingness to pay is unvalidated** for every customer type.
