# Household view: Meena (D1) and WhatsApp / IVR (D2)

Run `HH-DCC512BBBB6A`. Meena is the replay's demonstration home: a real CEEW meter (BR24, Bareilly; REAL_PUBLIC) with
synthetic devices (ac, pump; SYNTHETIC) on DT #4417. Screen: *SuryaSetu Grid → Household (Meena)*.

## Access

Demo persona `meena4417` (role `residential`, customer `CUS-DT4417-MEENA`, site `DT4417-MEENA`), created at run time in the platform
database the Business personas use (`platform/security.py`, unchanged). She sees only her own home. The DISCOM, lineman and admin
personas are refused (403); no sign-in is refused (401). Consent scopes are the platform's own (`security.CONSENT_PURPOSES`):
grid_operations, settlement, aggregated_reporting, automation, research; research is off by default.

## What she sees

| | Value | Label |
|---|---|---|
| Average gain per month, 2020 | ₹0.03 | SIMULATED_EXECUTION · ASSUMED tariff (A-DK-BT-05) · A1 run BT-DT4417-3CE7AFE74AF3 |
| Year bill, usual → with SuryaSetu → after credit | ₹34,501.48 → ₹34,531.05 → ₹34,501.06 | SIMULATED_EXECUTION |
| No-loss credit | ₹29.99 | SIMULATED_EXECUTION |
| Event day 2020-09-18 bill | ₹216.74 → ₹217.27 | SIMULATED_EXECUTION |

This is a weak result and is shown as it comes out: SuryaSetu raised her bill before the credit, and the credit brings her back to
₹0.42 a year better off. SuryaSetu acted on 87 event days in 6 months of 2020; the rest of the year is unchanged.

**Comfort rules:** AC never more than 1 °C warmer than you set it; SuryaSetu never switches your AC on; pump / geyser runs earlier, never later.

**One-tap override:** precomputed on 2020-09-18 for her ac 22:15-22:45 with the existing `simulate.Override`: her day bill
changes by ₹+0.06, the transformer's evening peak by +0.0 kW. Tapping writes an audit-log entry; nothing is switched.

## WhatsApp and IVR simulator (`suryasetu/deck/chat_sim.py`)

Content from the existing `messages.household_thread`, fed with D1's plan; Hindi and English; one state machine for both channels:
**1 = run now** (the override above), **2 = keep plan**, **3 = pause SuryaSetu for today**; any other key repeats the menu. No message
is sent and no external service is contacted.

Finding (not changed): the existing IVR script in `messages.py` orders the keys 1 = keep plan, 2 = run now, while its own docstring and
the WhatsApp text use 1 = run now, 2 = keep plan, 3 = pause. The simulator follows the documented grammar and reports the mismatch.
