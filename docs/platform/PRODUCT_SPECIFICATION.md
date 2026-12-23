# Product specification: SuryaSetu platform demonstrator v1.0

## 1. Purpose

SuryaSetu is a platform that coordinates flexible electricity demand behind distribution transformers. It works for
households, commercial buildings and industrial plants, and reports to the DISCOM and, for information, the SLDC.

In this build every device action is **simulated**, every utility link is a **mock or protocol encoder**, and the
tariffs are **illustrative**. The product logic, data model, safety chain and interfaces are real and working.

## 2. Users and roles

| Role | Can | Cannot |
|---|---|---|
| Residential / commercial / industrial customer | Register sites and equipment, import meter data, see forecasts, plans and bills, decide recommendations, set standing permissions, override, emergency-stop, manage consent | See other customers; see network-wide data |
| DISCOM operator | See its network hierarchy, transformers, aggregate forecasts and strategies, request flexibility events, see pseudonymous participation and programme economics | Open a customer's site or appliance data; command devices |
| SLDC analyst | Read the aggregated informational flexibility report and event history | Anything at site level; any dispatch |
| Platform administrator | See users, connectors and integrations, the trigger catalogue and the audit log; toggle connector health; inject simulated device faults | Customer decisions |

## 3. Functional requirements (all implemented)

**Customer side**

1. **Onboarding**: site, connection, tariff, metering, existing or planned solar, battery, preferences. Values are
   labelled USER_ENTERED.
2. **Equipment register**: 19 templates. Values not entered are template defaults, labelled ESTIMATED. Critical
   equipment is registered but is never scheduled or switched.
3. **Data import**: CSV in kW, W, kWh or Wh, as interval or register readings. Eleven quality checks run, each reading
   gets a flag, and a report is shown.
4. **Dashboard**:
   - today's consumption, solar, import, export and self-consumption;
   - cost and estimated monthly bill;
   - tomorrow's P10/P50/P90 load and PV with surplus windows;
   - a production view (industry) and an operating-day view (commercial).
5. **Plan**: strategies A–E on the same forecast, physics and bill, compared on:
   - bill, import, peak and evening import;
   - self-consumption;
   - comfort outside the band;
   - whether a new peak is created.
6. **Recommendations**: each one says what to do, why and when, gives an alternative, the energy moved, the evening
   reduction, a saving re-billed for that device alone (minimum ₹0.50), a confidence grade with its reason, the impact
   on the customer and the options.
7. **Decisions**: approve once, reject, or approve with a standing permission. A permission sets a window, maximum
   runtime, validity in days, conditions and the mode (standing or assisted).
8. **Automation**: eight-step execution, one-tap override, emergency stop, a command log, and consent withdrawal that
   revokes every permission.
9. **Scenarios**: 42 scenarios (8 solar, 8 demand, 8 grid, 8 behaviour, 10 economic), each with inputs, assumptions,
   baseline, outputs, financial impact, constraints, confidence and a conclusion.
10. **Investments**: seven options, each with:
    - annual bill and saving from 12 representative days;
    - capex and subsidy (PM Surya Ghar CFA when eligible);
    - NPV, IRR and payback;
    - comfort impact;
    - a verdict and a sensitivity analysis.

**Institutional side**

11. **DISCOM**:
    - network hierarchy;
    - transformer view: loading, forecast band, planned and actual, rebound, IEC 60076-7 hot-spot and loss of life,
      triggers, failures;
    - strategy comparison with service shortfalls;
    - participation sensitivity;
    - flexibility events with an OpenADR 2.0b message;
    - pseudonymous participation;
    - programme economics (low / base / high), keeping estimates and verified results apart.
12. **SLDC**: an aggregated report by 15-minute block (theoretical, controllable, approved, delivered), confidence, an
    OpenADR report preview and the event history. Always labelled INFORMATIONAL.
13. **Admin**: users, connector health toggles, integration contracts, the trigger catalogue, the audit log and fault
    injection.

## 4. Non-functional requirements

| Requirement | Implementation |
|---|---|
| Security | PBKDF2 (200,000 iterations) for passwords. Session tokens are stored as SHA-256 hashes and expire after 8 h. Six roles. Site isolation and organisation scope. Input validation. Access denials are audited. |
| Privacy | PII in a separate table. Purpose-based consent. HMAC pseudonyms for utility views. A public-safe mode withholds single-household views. |
| Safety | Critical loads are never automated. Eight gates. Fail-safe release after retries. Emergency stop. Hardware-in-the-loop only behind three explicit switches, with no live adapter. |
| Honesty | Every number carries a data class (MEASURED, MODELLED, ESTIMATED, ASSUMED, SIMULATED, MOCK). Shifted kWh are never priced at a spread. NOT_COMPUTED where data is missing. |
| Performance | Site plan 0.1–0.8 s. 42 scenarios in about 15 s. Investments 20–40 s. Full DT demonstration about 104 s on 2 CPU cores. |
| Portability | Python 3.11+, SQLite, FastAPI, scipy HiGHS. No external services needed to run the demonstrator. |

## 5. Out of scope in v1.0

- Real device control.
- A real utility, SLDC or OEM connection.
- Multi-transformer feeder operations in the platform UI (the feeder engine exists).
- Production scheduling for industry.
- SMS, WhatsApp or IVR delivery.
- An external identity provider.
- Payments.
