# Known limitations (Surya300 integration)

## Data and claims

- **Nothing in the data is real.**
  - Surya Nagar 300 is entirely hypothetical: identities, coordinates, consent, tariffs, asset values and conditions are assumptions.
  - No measured, anonymised-source or verified-delivery data exist, so verified flexibility is "not available" on every screen.
  - Delivery, overrides, inspections and the plant's packing schedule are simulated.
  - No DISCOM, SLDC, GRID-INDIA, meter, device or plant system is connected, and nothing is controlled.
- **The time window is historical.**
  - The interval data cover 2–29 March 2026 (28 days).
  - Replay dates are labelled as historical demonstration replay and are never called tomorrow's forecast.
  - Day-ahead plans for future dates are planning scenarios, not field-validated forecasts.
  - Weather for those plans comes from the Open-Meteo forecast at the package's climate reference point when the computer is online. Otherwise the plan is a labelled scenario built from the package's simulated March cloud distribution, with March temperatures, even for a December date.
  - In the build workspace Open-Meteo was not reachable, so only the offline scenario path was exercised.
- **Forecasting evidence is weak.**
  - Bands are uncalibrated (demand ±22 %, PV −40 %/+35 %).
  - Household coverage is about 54 %.
  - The plant's zero error is mechanical.
  - The day-ahead demand for a future date uses a rolling baseline (7-day mean, same-weekday mean or persistence by category). The package's trained gradient-boosting model is not refit in the app.

## Engine

- **Not a global optimum.** Scheduling is discrete greedy site scheduling with network checks after aggregation. Demand charges enter realised economics but not the ranking objective.
- **Network modelling is approximate.**
  - Losses use the package proxy.
  - There are no fault-level, impedance, protection, harmonics, unbalance or LV voltage studies.
  - The thermal figure is an assumed screen.
- **Same method as the stored results.** Live runs use the package's method on the stored inputs. A new stress case changes forecasts and actuals the way `scripts/batch.py` does; it does not regenerate weather or profiles.
- **Plant model.** The ammonia–urea model is a steady-state utility and inventory model. It moves only the 400 kW, two-hour packing job, and gives no process-control or safety guidance.
- **Offices** take part in the portfolio, the aggregation and the office account with their one eligible job. There is no detailed office operating model (no chiller or HVAC dispatch).

## Product

- **Explorer layout.**
  - The Explorer draws the fictional plane with radial distance on a square-root scale, so that the 300 sites are legible. The exact package coordinates are shown per site.
  - Parent links are schematic, not cable routes.
- **Batch.**
  - Live batches run one at a time, in the server process. A server restart loses running jobs, but completed ones are saved in `var/s300/batches`.
  - The annual set (`S300-365-balanced`) is only scanned as a volume and performance check. It is never the operational dataset, and it is not a continuous annual validation.
- **Run storage.** Runs are recomputed on demand (about 2 s). Only the last three runs are kept in memory.
- **Untested on Windows.** The Windows launcher `run_surya300.bat` was written for Windows `cmd`, but this build environment is Linux. It could not be run on Windows here; the equivalent `run_surya300.sh` and `python -m suryasetu.v3` were tested.
- **Financial values.** All values are assumed INR scenarios.
  - Incentives and fees are transfers.
  - The SLDC value (0.25 ₹/kWh) is illustrative and may overlap avoided procurement.
  - The DISCOM programme result is negative in the base case (−₹45,711 for 28 days), and the product shows it as such.
- The 7-day development build (`SURYASETU_S300_RUN=S300-7-balanced`) works and reproduces its stored run, but some screen labels still say "28 days".
- The "Effect of the last change" panel shows the most recent change in this browser session, so it can appear on a page other than the one where the change was made.
