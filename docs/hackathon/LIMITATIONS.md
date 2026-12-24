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

## The home and the plant (WP11)

- **Both are synthetic.** SITE-035 (home) and SITE-300 (fertiliser plant) are Surya300 sites. Their load is the package's one-year volume set, with days drawn by season and day type (A-BT-15). That load was generated on the package's own synthetic weather, so it does not respond to the real NASA POWER weather used by the M&V model.
- **Only one job is planned at each site.** The home's EV charge and the plant's 2-hour packing run are the package's only eligible flexible loads. Every device the package locks stays in the base load (A-BT-17). SITE-035 has no solar and no battery. That choice avoids the export rule (A-TAR-04) and the package's unmodelled battery baseline.
- **The home's saving is small.** It comes only from the ₹0.50/kWh solar-hours rebate on about 6.6 kWh of charging per job day, about 1 % of the bill. The usual charge falls in the order's unsurcharged 17:00–24:00 window, so there is no peak penalty to avoid.
- **Whole-meter M&V cannot verify the home.** The home's daily meter-model error (CV(RMSE) about 20 %) is far larger than the effect. The whole-meter range comes out below zero and excludes the simulated truth. The Savings screen raises this warning from data a pilot also has, and shows the device-meter route next to it.
- **The plant's whole-meter ranges are too narrow.** Only 4 of 12 monthly placebo ranges contain zero, where honest 80 % ranges give about 10. The simulated truth falls outside the verified range. The warning is shown, not hidden.
- **The device-meter verification (IPMVP Option B) is not independent evidence here.** In the simulation the rest of the load is identical in both twins, so Option B recovers the simulated truth by construction. It shows the method a pilot would use on the charger's own meter or the packing line's sub-meter (A-BT-19). A pilot must test its key assumption: that nothing else at the site changes when the job moves.
- **The packing line has no device protocol.** An approved run becomes an audited operator instruction. SuryaSetu sends no command to it.
- **The plant's shift cost is reported, not netted.** The package's ₹1.0/kWh cost of moving the packing run is shown next to the bill saving, not inside it.
- **Bulk-consumption rebate is applied conservatively.** The first lakh kVAh earns none, and the basis includes ToD (A-TAR-13). Digital-payment and e-bill discounts are not claimed (A-TAR-14).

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
- **No statement that a real mall, home or plant would save this amount.**
