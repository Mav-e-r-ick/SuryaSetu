# Known limitations (V2)

The V1 list (`docs/platform/KNOWN_LIMITATIONS.md`) still applies. V2-specific:

## Data
- Mode A (real MDMS) not configured; mode B rows are SYNTHETIC.
- Weather "forecast" is persistence of 2020 observations, not a numerical weather prediction.
- UP tariffs are REPORTED from a FY2023-24 PVVNL notice and press reports that the FY2025-26 and FY2026-27 tariffs
  were unchanged; the primary orders were not checked. C&I energy and demand rates are ASSUMED.
- CEA CO₂ baseline v22.0 values were not retrieved; v21 is used.
- MDMS latency shows ~57,000 h because the demonstration file is dated 2020.

## Models
- Feeder F-2: one day, three DTs, active power only, illustrative tight head; households repeated from the same 84
  meters.
- Risk score weights are a project convention, not a standard.
- DISCOM / SLDC studio controls choose among stored runs; they do not re-run the engines.
- Studio "actual" day = forecast day plus injected surprises (SIMULATED).
- Planned and measured studio savings differ by construction (see economic validation).

## Product
- No organisation/user management UI (seeded users only); no password reset; no MFA.
- No real device control, no HIL mode.
- Reports are Markdown only (no PDF/Excel).
- Single-host SQLite; no backup, monitoring or horizontal scaling.
- Pricing calculator has no discounting, expansion revenue or segment-specific defaults (by design: no invented prices).
- Feeder test allows a ±1 interval tolerance on the over-limit count because the stored series is rounded to 3 dp.

## Process
- Two-tier engine fix not applied (needs owner approval).
- Nothing pushed or deployed.
