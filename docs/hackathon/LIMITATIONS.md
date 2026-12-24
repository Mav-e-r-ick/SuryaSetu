# Limitations

What this build does **not** show, in the order a reviewer is likely to ask.

## The site

- **The mall is synthetic.** SITE-281 is a Surya300 mall whose load comes from the WP4 model, calibrated to the package's own synthetic load. No real mall was measured, so the saving says nothing about a real mall.
- **Several building parameters are ASSUMED,** among them occupancy profile, solar aperture, rated COP 5.4 (not checked against ECBC 2017) and comfort band. They are registered as A-MALL-01 … 15.
- **One zone per mall.** A real mall has many zones and AHUs, tenant-controlled spaces and a chilled-water plant with staging rules. The model has none of these.

## The backtest

- **Planner and outcome share one model.** Execution is simulated: the planner and the "truth" use the same mall model. Only load noise and forecast error separate plan and outcome, so a real building would surprise the plan more than this one does.
- **The weather forecast is reconstructed.** It is the actual NASA POWER weather plus a daily error (A-BT-03), not an archived forecast.
- **The baseline is a twin.** In a pilot the baseline is reconstructed from the meter, so M&V on a real site would be noisier.
- **The usual controller starts cold at opening.** With a 1 h early start, the simulated true saving falls from ₹6.93 lakh to ₹3.57 lakh. Part of the headline saving comes from that choice of baseline.
- **Some months fail verification.** 7 of 12 are NOT VERIFIED (their range includes zero), and four months show a higher billing demand than the baseline (PEAK UP). Both are reported, not hidden.
- **Bills leave lines out.** They exclude the fuel adjustment charge, electricity duty and tax on sale, which are published separately from the order.
- **No diesel and no outages are simulated,** so there is no diesel saving and no diesel CO₂ line.
- **IEX prices end in September 2025,** so the DISCOM procurement view covers 184 days. Its licence is recorded as proof-of-concept use only.

## Devices

- **Simulators, not equipment.** "Verified" on a command means the device holds and reports the schedule it was sent (read-back). It does not mean a meter saw the load change.
- **No BACnet/IP.** The building controller is reached over Modbus TCP only.
- **One charge point stands for the whole EV fleet,** and the site's usual charging is its default profile.
- **No link security.** The Modbus TCP link has no authentication (the protocol has none), and OCPP runs without a Security Profile. A deployment would need TLS and authentication on both, and a controls contractor to set the timeouts (A-DEV-03).
- **The demo clock is fast.** One simulated 15-minute slot passes every 2 s (A-DEV-05).
- **No real hardware: WP8 was not done.** It needs the owner's go-ahead.

## Platform and security

- **Demo personas have no password.** Password sign-in exists (PBKDF2) but is not shown in the demo.
- **The server is not hardened.** There is no rate limiting and no TLS, and it listens on localhost only.
- **Mall data is local.** The Business database is a local SQLite file, and each demo launch starts a fresh one.

## Claims this build does not make

- **No national, state or DISCOM-wide scale-up.**
- **No "saved" for shifted energy.**
- **No CO₂ on shifted kWh.**
- **No statement that a real mall would save this amount.**
