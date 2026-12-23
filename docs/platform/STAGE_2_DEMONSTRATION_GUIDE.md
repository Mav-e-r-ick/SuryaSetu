# Stage 2 demonstration guide

The demonstration runs in a **labelled demo environment**:

- personas are fictional;
- 150 households are modelled from 84 real meters;
- control is simulated;
- integrations are mock adapters;
- tariffs are illustrative.

Say this in the first minute.

## Before the session

```
python -m suryasetu.platform.demo     # regenerates results/platform/demo_summary.json (~2 min; needs data/external)
python -m suryasetu.platform.app      # http://127.0.0.1:8096
```

Or run `run_platform.bat` / `run_platform.sh`. To start clean, delete `var/platform.db`; the app rebuilds it in about
1 second. Check that `GET /api/health` returns `{"ok": true, ...}`.

## The 22-step DT-01 sequence (what `demo.py` does, and where to show it)

| # | Step | Where it shows |
|---|---|---|
| 1 | Register DT-01 (160 kVA, 0.8 pf, 80 % threshold) on Feeder F-1 | DISCOM → Network |
| 2 | Load 14 days of 15-minute history for 150 modelled homes; quality check (home 7: 70 % complete) | DISCOM → Report (M&V) |
| 3 | Register 151 flexible devices: 63 ACs, 66 pumps, 22 EVs; 22 PV homes | DISCOM → Transformer |
| 4 | Model rooftop PV (3 kWp each) from real NASA POWER irradiance | Transformer → solar chart |
| 5 | Weather: yesterday's weather as tomorrow's forecast (no future information) | Transformer → forecast note |
| 6 | DT forecast P10/P50/P90 (LightGBM, 56 days) | Transformer → demand forecast |
| 7 | Solar surplus windows | Customer Overview |
| 8 | Peak risk: P50 80 % / P90 86 % of rating | Transformer KPIs |
| 9 | Trigger GRD-1 (loading above threshold) | Transformer → triggers |
| 10 | Flexibility tiers: 151 theoretical → 135 controllable | Transformer → funnel |
| 11 | Planning run on 135 offered devices | — |
| 12 | 69 recommendations: 47 covered by standing permissions, 11 approved once, 11 rejected | Transformer / Participation |
| 13 | Consent: home 10 withdraws (BEH-5 revokes its rules) | Triggers 00:30 |
| 14 | Simulated execution: 87 executed, 1 failed (pump, EQP-6), 16 blocked at compatibility | Transformer → what went wrong |
| 15 | Injected actual day: 35 % solar dip 12–15 h (SOL-3), evening surge in 30 homes (DEM-3), comms outage for 15 homes 18–21 h (GRD-4), 4 overrides (BEH-2) | Transformer → triggers |
| 16 | Measured response (twin counterfactual) and per-home bills | Report → consumers |
| 17 | Import / export and settlement under UP-IL-RES (net metering) | Report |
| 18 | Aggregation to DT-01: peak 109.1 → 105.3 kW, intervals above the threshold 7 → 2, no new peak | Transformer |
| 19 | Updated forecast and IEC 60076-7 hot-spot 91.6 → 88.5 °C | Transformer KPIs |
| 20 | DISCOM report, and SLDC informational report (delivery ratio 0.60) | DISCOM → Report; SLDC |
| 21 | Baselines: strategies A–E and participation at 25 / 50 / 100 % | DISCOM → Strategies |
| 22 | Financial and emissions impact (procurement −₹47/day; programme NPV negative; −0.35 kg CO₂) | DISCOM → Report |

## Judge demonstration script (12 minutes)

**0:00–1:00 · Frame.** The login page and its banner. "Everything you see is labelled: MEASURED, MODELLED, ASSUMED,
SIMULATED, MOCK."

**1:00–4:00 · Household (meena).**

1. Overview: today's balance, then tomorrow's P10/P50/P90 forecast and the surplus window.
2. Plan → *Generate*. Read the strategy table: A ₹148 → E ₹116. Comfort outside the band: A 14 K·h → E 0. No new
   peak.
3. Approve the pump with a standing permission. Point out the boundary form: window, runtime, validity.
4. *Run (simulated)*. Read the eight steps aloud: recommendation → approval → prepare → permission → compatibility →
   execute → verify → notify.
5. Automation: one-tap override, then the emergency stop.

**4:00–5:30 · Failure handling.**

1. Admin → Simulated faults: inject `no_ack` on Meena's pump.
2. Back as Meena, run the pump: 3 attempts, then fail-safe release.
3. Admin → Connectors: set the AC controller offline. The command is blocked at compatibility.

**5:30–7:00 · Commercial and industrial.**

1. Orchid: on the clinic's Equipment page, the critical loads are marked "never controlled". The clinic plan keeps
   comfort.
2. Ganga: production card (kWh and ₹ per tonne). Plan: peak 369 → 169 kW under a hard contract demand; the cold room never leaves its food-safety band.

**7:00–10:00 · DISCOM.**

1. Transformer: three loading curves against the threshold and rating.
2. "What went wrong" panel and the trigger log.
3. Strategies: B (tariff-only) creates a new peak and leaves 11 kWh of EV charging undelivered, which is why
   coordination matters.
4. Events: request 19:00–23:00 for 5 kW. Answer: accepted (simulated), with the OpenADR message shown.
5. Report: estimates vs verified results. Programme NPV is **negative**. Explain why: operating cost versus energy
   value on one DT.

**10:00–11:00 · SLDC.** The INFORMATIONAL banner, the block table and the 0.60 delivery ratio.

**11:00–12:00 · Close.** Open `KNOWN_LIMITATIONS.md`: no real devices, no utility link, illustrative tariffs. Name the
next step: C&I pilot data, and one DISCOM DF/DSM cell for M&V.

## Likely questions and the honest answers

- **"Are these 150 real customers?"** No. They are 84 real meters, with 66 reused, plus modelled devices.
- **"Did anything get switched?"** No. Execution is simulated, and HIL is refused without three explicit switches;
  no adapter exists.
- **"Is the DT saving worth it?"** Not on energy value alone on one DT. See `ECONOMIC_MODEL.md` §4.
- **"Why is the forecast good at the DT but not per home?"** Errors average out: household WAPE is about 56 %, DT about
  16.5 %. The ridge model lost to baselines, and we report it.
