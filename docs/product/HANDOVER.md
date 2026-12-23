# SuryaSetu Home & Business — handover (19 Dec 2026)

Branch `platform/demonstrator`, local only. Nothing is pushed, deployed or merged. Rollback point: tag
`recovery/pre-product-2026-12-19` (at `c78ab9a`), with the bundle `/home/claude/recovery/pre-product-2026-12-19.bundle`.

## Run
```
SURYASETU_DATA_ROOT=<path to Surya300> python -m suryasetu.v3 --port 8097
```
Then open `http://127.0.0.1:8097/#home/today` (SuryaSetu Home) or `#biz/overview` (SuryaSetu Business). The landing
page also has entry buttons and cards. Account files are written under `var/product/accounts/`; set
`SURYASETU_PRODUCT_ROOT` to move them. "Reset demonstration account" is in Settings.

## Implemented
- **Two products on one engine:**
  - Home: Today, My Energy, My Plan, My Devices, Savings, Reports, Settings. Bottom navigation on phones.
  - Business: Overview (portfolio), Energy Performance, Tomorrow's Plan, Equipment & Flexibility,
    Recommendations, Cost & Savings, Reports, Site Settings, plus the site selector.
- **Seven-step onboarding:**
  1. account and site
  2. data (CSV upload, bill entry, smart-meter connect shown as not available)
  3. solar
  4. tariff (flat, ToD, slab or custom; fixed, demand, PF and export schemes)
  5. equipment
  6. preferences
  7. first assessment, listing what is still missing
- **Equipment intelligence:** 47 types, a 32-field schema, classes A–F, 15 states and locked essential loads.
- **Equipment editor:** a simple mode for households and an advanced mode, with validation messages.
- **Site MILP planner:** EV, EV group, pumps and tanks, appliances, geyser, AC, chiller and cold room
  (thermal model), AHU and lighting curtailment with rebound, battery, and plant packing through the Surya300
  engine. Uncertainty is handled with q10/q50/q90 and a stressed site-limit check.
- **Tomorrow's plan:** cost, saving, stressed saving, peak and moved energy; a day-at-a-glance view; recommendation
  cards (why, constraints, failure conditions, impact, inconvenience, confidence); approve, approve all safe,
  modify, keep usual, undo, pause automation and a technical view.
- **Command service:** the 11-step sequence with adapters labelled honestly, timeout, retries, expiry, fallback,
  override, emergency stop and audit.
- **Consent:** 8 permissions with purpose, retention and history.
- **Savings:** baseline counterfactual vs with SuryaSetu; shifted, avoided, self-consumption, demand, wear and
  subscription shown separately; verified savings not available; per-recommendation savings; business budget.
- **Other features:**
  - Reports: four CSV exports, print-to-PDF and product metrics.
  - A deterministic assistant that does not execute actions.
  - Loading, empty, error and permission states; status is always shown with an icon and text.

## Incomplete or not done
- No live meter, inverter, BMS, charger or OEM integration. Transport is simulated, and acknowledgements are SIMULATED.
- No login or production authentication; the account header is demonstration scoping only.
- No PDF generator; the browser's print-to-PDF is used. No email or SMS notifications.
- Custom date ranges are supported by the API (`range=custom&start&end`) but have no date picker in the UI.
- Cost centres for businesses are a preference field only; there is no allocation engine.
- Standing automation is a permission only: no rule engine applies recommendations unattended.
- Household equipment shares in "Where your electricity goes" are MODELLED from duty factors, not disaggregated.

## Limitations
- **Data and forecasts:**
  - Demonstration data is synthetic (Surya Nagar 300).
  - Tariffs in the demo accounts come from the package (ASSUMED).
  - Uploaded-data forecasts are same-weekday statistics, and solar for those sites is estimated without weather.
- **Planner:**
  - The thermal parameters are generic RC values until a customer calibrates them.
  - The demand-charge part of a saving is realised only if that day would set the month's maximum demand.
- **Financial layer:** the platform's financial (DISCOM) layer is unchanged in this release. How it is presented
  is to be discussed separately.
