# SURYASETU — Real-World Operating Model, Engineering Assumptions and Prototype Build Handbook

**Project:** SuryaSetu  
**Hackathon:** Schneider Electric Yuva Yodha Energy Tech Hackathon 2026  
**Challenge:** 03 — Grid Reliability  
**Document version:** 1.1 (see revision history at the end)  
**Prepared:** 29 November 2026 (v1.0); revised 29 November 2026 (v1.1, after Stage 4B review)  
**Purpose:** One plain-language reference for building the prototype, understanding how an Indian distribution utility operates, keeping assumptions visible, and defending engineering decisions before a technical judging panel.

---

## 0. How to use this document

This is the project handbook. Read it before changing the architecture or adding features. Update it when a major assumption, model, source, or operating rule changes. Do not silently change a number in the code and leave this document describing the old system.

It has four jobs:

1. Explain what SuryaSetu is trying to solve in practical distribution-grid terms.
2. Explain how a DISCOM, its field teams, its metering systems, the SLDC and consumers interact in a real operating environment.
3. State the assumptions we are allowed to use in the prototype, and which assumptions must never be presented as measured facts.
4. Give the step-by-step build sequence and the explanation we will use to defend the prototype.

### Evidence labels used throughout

| Label | Meaning | How to present it to a panel |
|---|---|---|
| **REAL — HISTORICAL** | A measurement or published dataset collected in the past, with a traceable source | State the source, date range, resolution and known data limitations |
| **REAL — CURRENT / LIVE** | A live feed or current operational measurement received from an authorised system | Use only after a real connection has been tested and logged |
| **REFERENCE MODEL** | A published test feeder, equipment specification or standard model | State that it is a reference model, not a real local utility feeder |
| **SYNTHETIC / SIMULATED** | A constructed feeder, household, EV, PV system, device response or experiment | Label every resulting metric as simulated |
| **MODELLED / ESTIMATED** | A calculation or model output derived from inputs, not a direct meter observation | State its method, inputs and uncertainty |
| **ASSUMPTION** | A value chosen because project-specific evidence is not yet available | Show it in the configuration and test sensitivity to it |
| **FIELD-VALIDATED** | Tested with an authorised utility/site, real equipment or consenting participants and a defensible evaluation | Do not use this label until that work has actually happened |

**Rule:** real historical input data does not turn a synthetic feeder or modelled outcome into a real-world result.

---

# PART A — THE PRODUCT WE ARE BUILDING

## 1. SuryaSetu in one paragraph

**SuryaSetu is a grid-aware neighbourhood demand-flexibility coordination platform.** It helps a distribution utility assess whether enrolled flexible electricity use—such as EV charging and selected controllable household devices—can be shifted in time to reduce a local network constraint or avoid creating a new peak. It combines feeder and transformer information, demand and solar forecasts, participating households' requirements, and device availability. It proposes schedules, obtains the required authorisation and consumer consent, sends commands through compatible device-management systems, and checks what was actually delivered.

It is a **coordination and decision-support layer**. It is not a protection relay, not a replacement for SCADA/ADMS, not a meter-billing system, not a power exchange, and not a substitute for repairing or upgrading an undersized network.

### Product mission

**Primary mission:** improve distribution-grid reliability and operating flexibility where participating loads can help.

**Potential secondary benefits:** better use of local renewable generation, less avoidable peak demand, improved use of existing assets, and consumer savings where tariffs or incentives support them.

These are objectives to test, not guaranteed results.

## 2. The problem — precise and honest wording

Distribution networks must serve changing household and commercial demand while accommodating distributed generation such as rooftop solar and new demand such as EV charging. Flexible devices are connected to many separate consumers and transformers. A utility may have limited visibility of these devices' availability and requirements, and may not have a practical way to coordinate them against local feeder and transformer conditions.

**SuryaSetu investigates whether a feeder- and transformer-aware coordination layer can schedule participating flexible demand more usefully than unmanaged operation, tariff-only timing or fixed local rules—without violating network limits or consumer requirements.**

This is a testable product hypothesis. The current prototype does not prove that every DISCOM has this problem, that all distribution transformers are overloaded, or that sufficient flexible demand is available on every feeder.

### Do not confuse these different problems

| Problem | What it means in real operation | Can SuryaSetu solve it directly? |
|---|---|---|
| Transformer thermal overload | A transformer carries load beyond an applicable operating limit for a duration; thermal condition also depends on prior loading, ambient temperature and equipment characteristics | It may reduce flexible demand if sufficient controllable load exists. It cannot repair or replace the transformer |
| Feeder conductor overload | Current on a feeder section exceeds its operating limit | Only if the network model identifies the constrained section and the chosen load changes relieve that section. A transformer-only model cannot prove this |
| Low voltage at a consumer | Voltage at the consumer connection falls outside the applicable range | Not reliably without a validated electrical model and voltage measurements. Reducing kW somewhere else may not fix the local voltage cause |
| Phase imbalance | Loads or generation are uneven across phases | Requires phase connection data and unbalanced network analysis. Aggregate kW scheduling alone cannot prove it is corrected |
| Rooftop PV reverse flow / voltage rise | Local generation exceeds local consumption and power flows upstream; voltage and protection effects depend on the network | Potentially, if phase, voltage and line constraints are modelled and controllable demand is connected at the relevant location. Stage 4A accounting alone cannot prove voltage improvement |
| Distribution outage / protection trip | Fault, equipment failure, planned shutdown or protection operation interrupts supply | No. Protection, fault location, isolation, repair and restoration remain utility functions |
| State-wide evening power shortage | Generation, procurement, transmission or system-level supply does not meet demand at a given time | Not directly. That is not the same as an overloaded local distribution transformer |
| High electricity bill | Tariff, consumption, meter, billing or consumer behaviour issue | It may inform timing recommendations, but it does not replace billing dispute resolution or tariff regulation |

---

# PART B — HOW THE REAL DISTRIBUTION SYSTEM WORKS

## 3. The physical electricity path

A common Indian distribution arrangement can be explained as:

**Generating stations / interstate and intrastate transmission → grid substation → distribution substation (for example, 33/11 kV) → 11 kV outgoing feeder → distribution transformer (for example, 11 kV / 433 V class) → low-voltage lines → consumer service connection and meter.**

This is a useful reference arrangement, not a universal drawing of every Indian network. Actual voltage levels, transformer ratios, feeder topology, underground/overhead construction, ring-main arrangements and switching points vary by utility and location. The exact network must come from that utility's single-line diagram (SLD), GIS/network model and equipment register.

The CEA's distribution planning material recognises different substation voltage arrangements, including 33/11 kV, 33/22 kV and 22/11 kV, and provides national planning criteria. It should be used as a reference, while the selected DISCOM's approved standards and operating limits govern a real deployment.

### Simple explanation of each part

| Part | Plain-language meaning | What matters to SuryaSetu |
|---|---|---|
| Grid / receiving substation | Receives power from the transmission system and supplies a distribution area | Upstream supply conditions and feeder source |
| Distribution substation | Steps voltage down and feeds outgoing distribution circuits | Which feeder supplies which area; source capacity and switching arrangement |
| 11 kV feeder | Carries medium-voltage power through an area to many distribution transformers | Feeder route, sections, conductors, switches and total downstream demand |
| Distribution transformer (DT) | Steps medium voltage down for nearby consumers | Rating, loading, temperature/ageing indicators, connected consumers and phase allocation |
| LT network | Low-voltage conductors from DT to homes and businesses | Voltage drop, phase balance, conductor limits and service quality |
| Consumer meter | Measures the consumer's energy and, depending on meter/configuration, interval or event data | Consumption data; it does not directly control an appliance |
| Protection and switching equipment | Detects abnormal conditions and isolates faults or sections | Must remain independent of SuryaSetu's optimisation decisions |

## 4. Who does what in the Indian electricity ecosystem?

The exact organisation chart differs across states and DISCOMs. The following is a functional map, not a claim that every utility uses the same job titles or departments.

### 4.1 DISCOM / distribution licensee

The DISCOM is the organisation responsible for supplying consumers in its licensed distribution area. Its functions commonly include distribution network planning and operation, maintenance, consumer connections, metering/billing arrangements, outage response, energy accounting, power procurement and customer service. Some functions may be contracted to vendors or metering service providers.

For SuryaSetu, the likely institutional counterpart is a DISCOM distribution planning/operations team. The person who operates a dashboard may not be the person who owns the budget or signs a technology contract. Buyer, budget owner, IT/security approver and operational user must be identified separately during customer discovery.

### 4.2 Distribution control room / operations team

Depending on the utility's level of automation, a distribution control room may monitor feeder/substation status, alarms, interruptions, switching status and network conditions through SCADA, DMS or other systems. Some networks have much better telemetry than others. A control-room screen does not automatically mean that every LT transformer, phase and household is measured live.

A distribution engineer or authorised operator must verify the network state, planned outages, maintenance work, switching configuration and operational constraints before approving a demand-response event.

### 4.3 Field staff — lineman, technician, Junior Engineer, Assistant Engineer and subdivision staff

Titles vary by DISCOM. In practical terms, field and subdivision personnel may:

- inspect feeders, poles, cables, DTs and consumer complaints;
- confirm a fault or equipment condition on site;
- carry out approved isolation, switching, repair and restoration;
- inspect transformer oil/leakage, bushings, connections, fuses and other condition indicators as applicable;
- report replacement, maintenance and load-related issues;
- verify that an operational plan is safe and feasible.

SuryaSetu must not bypass these staff or issue switching instructions to field equipment. Its schedule is not permission to open a breaker, change a feeder connection or energise equipment.

### 4.4 AMISP, HES and MDMS — the smart-meter data chain

A common Advanced Metering Infrastructure (AMI) arrangement uses:

1. **Smart meter:** records energy/measurement values and events.
2. **Communication network:** transports meter data (for example, cellular, RF mesh or PLC depending on deployment).
3. **HES — Head End System:** communicates with and manages the meter fleet.
4. **MDMS / MDMS platform:** validates, stores and processes meter data for downstream use.
5. **DISCOM legacy systems:** billing, customer information, applications, analytics and other utility systems.

A third-party AMISP may operate parts of this chain under a utility contract. Data access, latency, completeness, ownership and integration rights depend on the contract and actual implementation.

**Critical distinction:** India's 2023 Consumer Rights amendment says smart meters are to be read remotely at least once a day. That does not mean every DISCOM provides SuryaSetu with a live 15-minute stream, nor that every meter's interval data is immediately accessible to a third-party application. The CEA's January 2025 AMI interoperability guidance describes the smart meter–communications–HES–MDMS–legacy-system integration chain. SuryaSetu must integrate through authorised interfaces and data agreements.

### 4.5 SLDC — State Load Despatch Centre

The SLDC is the apex body for integrated operation of the power system within a state under the Electricity Act and the applicable Grid Code. Its functions include state-level scheduling and despatch, monitoring real-time grid operations, and oversight/control of the intra-state transmission system, subject to the applicable rules and coordination with the RLDC.

The SLDC is **not simply the control room for every local distribution transformer**. SuryaSetu's initial operational user is more likely within the DISCOM's distribution planning/operations function. Any later interface with SLDC would require an approved programme, defined product/service role, telemetry and communications arrangements, and the appropriate regulatory/operational process.

### 4.6 STU, RLDC, NLDC, CEA and SERC

| Organisation | Main role, in simple terms | SuryaSetu relevance |
|---|---|---|
| STU | State Transmission Utility; plans/co-ordinates and operates the state transmission network as assigned | Upstream network interface; not the first product buyer assumed |
| SLDC | Coordinates state power-system scheduling and real-time operation | Potential future coordination interface; not a direct household controller |
| RLDC / NLDC | Regional / national grid operation and coordination | Context for wider system operation; outside initial feeder prototype |
| CEA | Central technical authority; prepares technical regulations, planning criteria and guidance | Reference for distribution planning, standards and technical guidance |
| SERC | State Electricity Regulatory Commission; determines state-specific tariffs and regulations | State ToD periods, tariff structures, service standards and regulatory approvals matter |
| CERC | Central Electricity Regulatory Commission; central regulatory functions including inter-state matters and the Indian Electricity Grid Code | Governing code context where applicable |

## 5. How the DISCOM actually sees network conditions

SuryaSetu must be built around the data a utility could realistically have, not assume a perfect digital twin exists already.

| System / record | What it may provide | Important limitation |
|---|---|---|
| SLD and GIS/network model | Connectivity: substation, feeder, branch, DT, line, switch and consumer mapping | May be incomplete, stale or inconsistent with field configuration; must be reconciled |
| SCADA | Telemetry, status and control for equipped substations/feeder devices | Coverage differs; it does not imply visibility down to every household or DT |
| DMS / ADMS | Distribution network model, monitoring and operational applications where deployed | Requires correct network model, telemetry and integration; not universally available at the same level |
| OMS | Outage events, affected consumers, restoration workflow, crew information where deployed | It is an outage-management workflow, not a flexible-load optimisation engine |
| AMI / HES / MDMS | Meter readings, interval data where configured, meter events and quality flags | Reading frequency, access rights, missing data and latency depend on deployment and contract |
| DT / feeder meters | Aggregated demand/energy at instrumented assets | Instrumentation is not universal; data quality and time synchronisation matter |
| Billing / CIS | Consumer account, tariff category, sanctioned load and billing history | Commercial records are not a substitute for network topology or real-time operating data |
| Maintenance records / complaint system | Faults, failures, repairs, complaints and asset condition history | Often stored in different systems; labels and timestamps may be inconsistent |
| Weather service | Temperature, irradiance, cloud, wind and rainfall where available | Forecast uncertainty and spatial resolution matter |

### SuryaSetu data access principle

Never write “the DISCOM gives us real-time smart-meter data” unless a specific DISCOM, dataset, interface, time resolution and access permission have been confirmed. For the prototype, use documented historical data and simulated network data. Design adapters for future authorised SCADA, AMI and utility-system integration.

---

# PART C — HOW A REAL OPERATING EVENT WOULD WORK

## 6. Example: a utility expects a local evening peak

This is an illustrative operating workflow. It is not a claim that every Indian DISCOM currently runs automated residential demand response.

### Step 1 — The utility plans and monitors its network

The distribution planning/operations team looks at available load history, substation and feeder measurements, DT measurements where installed, outage/maintenance plans, weather and any known large new loads. The team checks the relevant feeder and transformer ratings and known network configuration.

### Step 2 — A potential local issue is identified

For example, an instrumented DT or feeder section may be expected to approach an operating limit during a particular evening window. The operator checks whether the forecast is credible, whether any planned outage or switching arrangement changes the topology, and whether the issue is actually local to that asset.

A national evening demand peak is not enough evidence that this particular DT is overloaded.

### Step 3 — SuryaSetu evaluates the available flexibility

It reads the approved network configuration and available demand data, forecasts load and PV, and estimates which enrolled devices could move their consumption. An EV is only flexible if it is plugged in early enough and its required energy can still be delivered before departure. A pump can move only if its task deadline and household needs allow it. A cooling load can move only within a user-approved comfort band and safe device limits.

### Step 4 — SuryaSetu proposes an operating plan

It shows the operator:

- which transformer/feeder condition the plan is intended to help;
- which participating devices are available;
- proposed schedule changes;
- expected effect and uncertainty;
- possible rebound peaks and impacts elsewhere;
- households that have declined or are not available;
- any constraint that cannot be solved by flexibility.

The software recommends. The authorised utility operator approves the event and its limits.

### Step 5 — Participants are notified and control is authorised

Enrolled households receive a recommendation or programme notification. They may accept, decline or override according to the programme design. Compatible EV chargers may receive a smart-charging profile through an authorised charge-point management system using a supported OCPP version. Other appliances require a compatible home energy management system or approved controller/relay. A smart meter by itself does not switch a pump, geyser or AC.

### Step 6 — Commands are sent and acknowledgements recorded

The dispatch record must distinguish:

- **proposed:** the optimiser recommends a schedule;
- **approved:** the authorised utility/programme operator permits it;
- **accepted:** the consumer accepts where required;
- **commanded:** the controller sends a command;
- **acknowledged:** the device/controller confirms receipt;
- **delivered:** measured device/network response demonstrates the effect.

A command or an acknowledgement is not proof that the load changed.

### Step 7 — The network continues to be operated safely

The utility continues to use its normal monitoring, protection, switching, outage response and field procedures. Protection settings and protective devices remain independent. If data is stale, a controller fails, the participant overrides, or a network condition changes, the programme must fall back safely and stop or revise the event as designed.

### Step 8 — The event is evaluated

After the event, SuryaSetu compares measured outcomes with an approved baseline or holdout design. It reports what was scheduled, acknowledged and delivered; whether the local constraint improved; whether a new peak appeared; whether EV energy requirements were met; and the uncertainty of the estimate.

For the current prototype, all of this remains simulation. The Stage 1/3.5 research shows that event-selection rules matter: transformer-level baseline estimates are not appropriate for intraday-triggered or realised-peak-selected events under the current method. The accepted method is restricted to suitable day-ahead committed events in the proposed operating policy. Household randomised holdout is a future pilot candidate, not a field-validated settlement method.

### Step 9 — The utility decides whether a network investment is still needed

Demand flexibility can reduce or shift some peaks. It cannot permanently fix an undersized transformer, poor conductor, faulty joint, bad earthing, phase imbalance, protection issue or chronic voltage problem. If the constraint persists after feasible flexibility is considered, the utility may need load transfer where a valid network path exists, reconductoring, transformer augmentation, network reconfiguration or other engineering work.

---

# PART D — REALISTIC OPERATING SCENARIOS TO BUILD AND DEMONSTRATE

## 7. Scenario 1: Evening EV charging coincides with household demand

**Real-world situation:** EVs return home in the evening and charge. If several chargers start at similar times, they can create a new local peak. Whether this overloads a DT depends on actual household load, EV charging power, number of vehicles, diversity, transformer rating, power factor and time of day.

**SuryaSetu action:** estimate charger availability and each EV's required energy/departure time. Stagger charging so the network is not hit by unnecessary simultaneous demand while every EV still receives the required energy.

**What to show:** baseline loading; number of plugged-in EVs; requested energy and ready-by time; proposed charge slots; EV readiness; peak and rebound before/after.

**Do not claim:** all Indian residential DTs are overloaded by EVs. The project audit explicitly found no field evidence for a universal claim.

## 8. Scenario 2: High rooftop solar around midday

**Real-world situation:** solar output can exceed local demand, causing reverse power flow. Depending on feeder strength, line impedance, phase allocation and inverter settings, high PV can contribute to voltage rise or other power-quality concerns. PV output can also change quickly with clouds. CEA/NITI technical material identifies voltage rise, irradiance-driven variation and phase/neutral concerns as potential high-rooftop-PV issues.

**SuryaSetu action:** this is an important future use case. First identify the correct electrical constraint and phase/voltage impact using a power-flow model. Then test whether a flexible load connected at the electrically relevant location can use some of the surplus without exceeding equipment or consumer constraints.

**Current prototype limitation:** Stage 3 reports that the optimiser does not target midday reverse flow. The current model does not have voltage, phase or line power flow. It may report signed net active power, but that is not proof that local voltage has improved.

**What to build later:** PV forecasts, feeder/phase-aware power flow, local export/voltage constraints and PV/EV/pump scheduling where physically effective.

## 9. Scenario 3: A genuinely overloaded transformer because demand density is high

**Real-world situation:** an area may acquire new homes, shops, EVs or other loads while the transformer and LT network remain unchanged. The transformer may exceed its acceptable operating/loading condition for repeated periods.

**SuryaSetu action:** quantify how much of the peak is flexible and how much remains after reasonable scheduling. If a persistent overload remains, show “flexibility insufficient — reinforcement or network intervention required”.

**What to show:** hours above the configured planning/operating thresholds; peak magnitude; flexible versus inflexible demand; residual overload after scheduling; a clearly labelled reinforcement warning.

**Do not claim:** shifting load has solved a permanent capacity deficit. The Stage 3 high-density scenario showed that even the best strategy left the modelled transformer above its nameplate rating.

## 10. Scenario 4: Low participation or very little flexible load

**Real-world situation:** some homes do not enrol, some devices are not controllable, some EVs arrive too late to shift, and consumers may override a schedule.

**SuryaSetu action:** calculate available flexibility before running the optimiser. If there is too little flexibility or no statistically/operationally meaningful benefit over simple rules, recommend the simpler method or no event.

**What to show:** enrolled percentage, number of eligible devices, feasible kW/kWh, schedule feasibility and incremental benefit over static rules.

**Key product principle:** do not use an expensive optimiser when fixed rules perform just as well.

## 11. Scenario 5: Fault, outage or protection trip

**Real-world situation:** a feeder breaker trips, a cable fault occurs, a DT fails or maintenance requires isolation. The utility's protection and outage-management process takes priority.

**SuryaSetu action:** recognise an outage/invalid network state from an authorised status feed, suspend affected schedules, notify the relevant application and preserve device safety. It does not locate or clear the fault, operate the breaker, restore the feeder or override a protection relay.

**What to show:** simulated “network unavailable / event suspended” state and the audit record. Do not present this as an outage management system.

## 12. Scenario 6: Different transformers on one feeder have different conditions

**Real-world situation:** DT-A may have high evening demand, DT-B may have spare capacity, and DT-C may experience high PV export during the day.

**Very important physical rule:** households connected to DT-A remain electrically connected to DT-A. SuryaSetu cannot move their electrical connection to DT-B simply by changing a schedule. It can shift the time of a flexible load within the home/transformer's existing connection. Physical load transfer between network sections requires a real switchable network path, an authorised switching plan and utility operation; that is out of scope for the first feeder prototype.

**SuryaSetu action:** coordinate the time of enrolled demand within each transformer area while respecting local limits and the common upstream feeder/branch limits. An aggregate feeder-head limit alone is not sufficient to prove every branch is safe.

**What to show:** per-DT loading, feeder aggregate, location of flexible devices, and proof that a schedule reducing one local peak does not create another local or feeder peak.

---

# PART E — ENGINEERING ASSUMPTIONS WE WILL USE

## 13. Assumption register — initial prototype

Every assumption below must be stored in a scenario/configuration file where practical. Do not bury it in code. A panel should be able to change it and see the effect.

| ID | Assumption for the prototype | Why it is being used | How to label it | How to improve it with real data |
|---|---|---|---|---|
| A01 | Initial reference network is one synthetic 11 kV feeder | A manageable starting arrangement for a multi-DT study | Synthetic topology | Obtain an authorised DISCOM SLD/GIS export and verify it with the utility |
| A02 | Start with three DTs; 250, 160 and 100 kVA are illustrative configuration values | Lets us test different capacities and loading conditions | Assumed ratings, not a real feeder | Replace with asset register and nameplate data |
| A03 | Feeder is initially represented as a simple radial branch structure | Keeps Stage 4A accounting understandable | Simplified topology assumption | Confirm actual radial/ring/tie arrangement from SLD and switching records |
| A04 | Original 250 kVA / 251-home DT is kept as the legacy regression scenario | Preserves comparability with Stages 1–3 | Legacy synthetic scenario | Retain only as benchmark; do not treat it as a representative Indian transformer |
| A05 | Use 84 real CEEW 2020 meter profiles as household-load inputs | Reuses existing historical source data | Real historical data | Seek a larger, more diverse and more recent authorised sample |
| A06 | The 84 meter profiles are reused/resampled to form more homes | Current data do not provide a separate meter for every synthetic home | Modelled households; not independent meters | Acquire additional household interval profiles and household metadata |
| A07 | 32.3% of source meter-days are dead or imputed, according to Stage 3 report | Missing/filled data affect load diversity and correlation | Data-quality limitation | Reprocess source data where possible; flag missing/imputed blocks and run sensitivity cases |
| A08 | 2020 household load data are used despite COVID-era behaviour | Preserves the existing working baseline | Historical data with representativeness limitation | Add non-COVID years or recent utility data; compare seasonal profiles |
| A09 | NASA POWER 2020 weather is used in the existing study | Historical weather input already exists in the project | Real historical weather | Validate location, time zone, spatial resolution and variables; add local station data if available |
| A10 | IEX 2024 day-ahead prices are joined with 2020 load profiles in existing economics | Existing experiment configuration | Real historical price data from a different year; not contemporaneous | Use matching-year prices and the applicable consumer tariff for the chosen utility |
| A11 | EV share, arrivals, departures, charging power and energy needs are scenario inputs | No measured EV sessions are currently available for the modelled homes | Simulated EV fleet | Acquire authorised charging-session data or a defensible public EV dataset |
| A12 | Rooftop PV capacity, penetration and derating are scenario inputs | No actual inverter/PV generation data for this feeder | Modelled PV | Use authorised system registry/inverter data and validate against measured generation |
| A13 | AC, pump and other flexible-device availability are modelled | The household meter profile does not reveal all device-level controllability | Simulated device inventory | Obtain device-level studies or consented pilot measurements |
| A14 | Enrolment and consumer response are scenario inputs | No SuryaSetu users have enrolled | Simulated participation | Pilot with opt-in consumers; record acceptance, decline, override and reasons |
| A15 | Device command acknowledgement is simulated unless connected to a real controller | No production devices are connected | Simulated command/acknowledgement | Integrate a test charger/controller in hardware-in-loop, then authorised pilot equipment |
| A16 | 15-minute intervals are used for analysis where the data/model supports them | Allows interval-level flexibility scheduling | Simulation/model resolution | Confirm actual interval data availability, meter configuration, data latency and contract rights |
| A17 | Daily remote smart-meter reading is not treated as proof of real-time 15-minute access | Regulations specify at least daily remote reading; actual HES/MDMS access varies | Operational access limitation | Obtain written interface/data specification from AMISP/DISCOM |
| A18 | Stage 3 default PF of 0.8 is retained only for compatibility with the original scenario | It is a model input already in use, not a universal distribution-system fact | Legacy assumed PF | Use measured kW and kVAr or utility-verified PF; test sensitivity |
| A19 | In simplified Stage 4A, power balance may initially be lossless | Stage 4A is a structural accounting model, not power flow | Simplifying assumption | Add line/transformer losses and power flow in an approved electrical solver |
| A20 | Transformer loading may initially use net kW and a fixed PF approximation | Allows basic scenario comparison before power-flow integration | Approximate loading proxy | Use measured three-phase kW/kVAr/current and validated equipment data |
| A21 | Nameplate percentage thresholds (e.g. 80%, 90%, 100%) are scenario screening indicators unless utility criteria specify otherwise | Useful for sensitivity and visual warnings | Project-defined thresholds | Replace with asset-specific utility planning/operating criteria and thermal limits |
| A22 | kVA loading alone is not treated as transformer temperature or remaining life | Thermal state depends on load history, ambient conditions and transformer construction | Modelling boundary | Use transformer rating/specification, temperature measurements and a validated thermal model |
| A23 | A fixed power factor does not describe phase imbalance, neutral current or voltage | Those require phase and electrical network models | Modelling boundary | Add per-phase data and unbalanced power-flow analysis |
| A24 | Feeder-head sum is not sufficient to validate every branch or line section | Local bottlenecks can exist between the feeder head and DTs | Modelling boundary | Model branches, conductor impedances, limits and switching states |
| A25 | The optimiser schedules enrolled devices; it does not change the consumer's electrical connection | Load scheduling is not physical network switching | Physical operating rule | Only utility switching under approved procedures can transfer network load |
| A26 | 15-minute smart-meter information is not a protection/control signal for fast faults | Protection operates on much faster electrical quantities through dedicated equipment | Safety rule | Keep protection and local certified controls independent; follow utility protection scheme |
| A27 | SuryaSetu is an advisory/coordination layer initially; a utility-authorised person approves events | The current prototype is not a utility-certified autonomous control system | Product governance assumption | Define formal operating authority, cybersecurity, approval and rollback processes with utility |
| A28 | Household participation is opt-in and override is available | Consumer comfort and consent are product constraints | Design principle | Test informed consent, programme terms, grievances and accessibility in pilot |
| A29 | ToD periods and tariff amounts are configurable by state/category and effective date | SERC tariff orders and consumer categories differ | Tariff configuration, not a universal constant | Load the current approved tariff order for the target DISCOM/consumer class |
| A30 | Incentives, cloud fees, equipment costs and utility savings are estimates | No buyer contract or commercial quote exists | Estimated economics | Obtain vendor quotes, utility procurement/benefit assumptions and pilot cost data |
| A31 | A synthetic feeder is not an actual named town/DISCOM feeder | No authorised feeder topology/data has been provided | Synthetic reference model | Secure utility permission and validate network records with field engineers |
| A32 | A public test feeder is a reference test case, not an Indian field feeder | Provides reproducible engineering data | Reference model | Compare it with the target utility's own feeder once available |
| A33 | Voltage rise, reverse flow, phase imbalance and line overload are not inferred from aggregate kW alone | These require network electrical calculations | Modelling boundary | Use OpenDSS or another validated distribution power-flow tool and actual line/transformer data |
| A34 | If there is insufficient flexible load, SuryaSetu may recommend simple rules or no action | Optimisation is not always necessary or beneficial | Product decision principle | Verify through real customer operation and comparative pilot |

### Important note on 11 kV, 415 V and transformer ratings

The 11 kV feeder and 11 kV-to-low-voltage DT arrangement is a reasonable illustrative reference for the prototype, but the target utility's actual nominal voltages, transformer ratios and network arrangement must be verified. The CEA distribution planning criteria and technical standards are the references for planning and equipment context; they do not mean that every feeder is identical.

### Important note on loading percentages

Do not tell a panel that 80% is a statutory warning threshold or 100% is always the exact operating trip point. In this project, percentages are initially model-screening indicators based on configured rating. Actual allowable loading depends on the equipment, ambient temperature, loading history, duration, utility criteria and applicable standards. Protection settings are not the same as a dashboard warning threshold.

---

# PART F — HOW THE PROTOTYPE WILL BE BUILT, STEP BY STEP

## 14. Current project state — what is already built

Updated in v1.1 from the accepted Stage 1 – Stage 4B reports and the Stage 4B review decision. The v1.0 table is kept below as a historical record. Recheck the repository before relying on any item after subsequent code changes.

| Stage | What exists | Status (v1.1) |
|---|---|---|
| Stage 0 | Repository preserved under Git; audited baseline | **Completed** |
| Stage 1 | Aligned-interval M&V research implementation, event-day and holdout methods, dispatch ledger, regression tests | **Accepted for simulation**; limitations remain |
| Stage 2 | Four-strategy comparison: unmanaged, tariff-only diverse timers, guarded static rules, SuryaSetu | **Accepted** simulation comparison |
| Stage 3 | Explicit scenario configuration; transformer loading calculated from inputs | **Accepted** simulation sensitivity study |
| Stage 3.5 | Heavy-day / event-selection M&V investigation | **Accepted** research; production M&V calculation unchanged |
| M&V operating policy | Day-ahead eligibility restriction, event records, revised claim row (`docs/MV_OPERATING_POLICY.md`) | **Accepted and implemented** |
| Stage 4A | Three-transformer synthetic feeder data model, configuration schema, lossless accounting | **Accepted** |
| Stage 4B | Shared multi-transformer LP; independent vs coordinated SuryaSetu; five-strategy feeder comparison; stress scenarios | **Accepted with limitations** (see 14.2) |
| Stage 4C | Forecasting investigation for feeder-wide coordination | **Approved; next development stage** |
| Electrical power flow | Voltage, phase, line flow, losses, unbalance | Not implemented (OpenDSS not authorised) |
| Connected application | Live shared scenario state, interactive household and utility surfaces | Not implemented as a connected app; console is static/file-backed |
| Real control | Live charger/relay/utility control | Not connected; protocol/message modules only |
| Field pilot | Real feeder, consenting customers, real devices, utility approval | Not conducted |

### 14.1 Stage record — Git commits and tags

Repository: `suryasetu_c03`, branch `main`, no remote. All results below are SYNTHETIC / SIMULATED.

| Stage | Key commits | Tag |
|---|---|---|
| 0 Baseline | `c47fc52` (prototype as audited 27 Nov 2026) | — |
| 1 M&V | `d18aa0b`, `ac2a6c4` | `stage1-mv-accepted` → `ac2a6c4` |
| 2 Strategies | `e97f8e8`, `affac44`, `27d9bb0`, `e8cf90b`, `58db721` | `stage2-strategies-accepted` → `58db721` |
| 3 Scenarios | `42b42c8`, `0b81e46`, `245ecb7`, `a744a7c` | `stage3-scenarios-accepted` → `a744a7c` |
| 3.5 Heavy-day M&V | `ca3f3a6`, `d2a1d96`, `145d787` | `stage35-mv-accepted` → `145d787` |
| M&V operating policy | `135eafb` | (accepted with Stage 4A review) |
| 4A Feeder model | `1cd4be4`, `aa82660` | `stage4a-feeder-for-review` → `aa82660` (accepted) |
| 4B Feeder optimisation | `5ceffe0`, `5c78243`, `9e47049`, `1ac17dd`, `66cb510`, `99d9870`, `68370b8`, `12968d7`, `a0a7ded`, `8727dc9` | `stage4b-feeder-opt-for-review`, `stage4b-feeder-opt-accepted` → `8727dc9` |

Later commits (the handbook revision, the experimental objective study and Stage 4C) are listed in their own reports.

### 14.2 Accepted Stage 4A/4B model and its known limitations

**The three-transformer synthetic feeder (Stage 4A).**
- Feeder FDR-01 is a synthetic 11 kV radial feeder.
- It has three DTs (DT-01, DT-02, DT-03; 510 kVA in total) on branches BR-01 and BR-02, with BR-03 a lateral off BR-02.
- Each home and device belongs to exactly one DT.
- Accounting is active-power and lossless (A19), with kVA = kW / 0.8 (A18).
- It is a REFERENCE MODEL, **not** a utility feeder. The household load inputs are the real CEEW meters, resampled.

**The five-strategy comparison (Stage 4B).** All five strategies run on identical loads, PV, EV sessions and participation:
- unmanaged;
- tariff-only diverse timers;
- guarded static rules;
- **independent SuryaSetu**: one LP per DT, each seeing only its own limits;
- **coordinated SuryaSetu**: one shared LP over all DTs with per-DT, branch and feeder-head limits.

The optimiser objective is unchanged. Coordinated scheduling re-times devices within their own DT; it never moves a household to another transformer or uses another DT's spare capacity. When limits cannot be met, the optimiser:
- holds household service first;
- minimises total violation (kWh);
- reports the plan as `relaxed`, naming the binding constraint.

**Deployed forecasting vs perfect-foresight diagnostics.**
- Every Stage 4B strategy result uses the **persistence forecast**, which is the forecast actually available at decision time.
- A separate **perfect-foresight run** gives the planner the actual loads, PV, metered AC/pump use and EV sessions. It is an **upper-bound diagnostic only**. It is not deployable, and it must never be presented as a SuryaSetu result.

**Accepted Stage 4B finding.**
- With persistence forecasting, coordination improves on independent scheduling only slightly: head overload energy −1.5 % to −6 %.
- With perfect foresight, the improvement is much larger: for example, at the 0.65× head limit independent scheduling leaves 6.5 h over the limit and coordinated leaves effectively none.
- The forecast is therefore the identified bottleneck, and it is the subject of Stage 4C.
- Where transformer limits bind, coordination gives no benefit.
- Simple guarded rules are sufficient in the moderate-stress cases.

**Known limitations and unresolved technical issues (as of v1.1).**
1. No electrical power flow: no voltage, current, losses, phase imbalance, reactive power, thermal or protection results. kVA is derived from kW at an assumed pf of 0.8.
2. Synthetic topology, ratings and branch capacities. There are no utility DT ratio/impedance, phase/neutral, participant or feeder-source records (Stage 4A data gaps).
3. Small sample: six stress days and four ordinary days per scenario. Residual kVA figures are not reinforcement sizing.
4. Persistence forecasting limits coordination (Stage 4C).
5. The L1 (total-energy) fallback can raise the **worst** overload and the hours above the limit while lowering total violation energy (s4b_head_insufficient: +2.5 kW). An experimental minimax objective is being studied; production is unchanged until it is reviewed.
6. Some realised overloads remain even with perfect foresight (DT-01/DT-02 in the high-density scenario; the 0.55× head limit). Flexibility alone is insufficient there, and reinforcement or another engineering intervention may be needed.
7. Coordinated solve time is 14–96 s per day on three DTs (up to 8 s per re-plan). Scaling to many DTs is untested.
8. The 0.65× and 0.55× head-limit stress scenarios were added after a trial run (disclosed in the Stage 4B report).
9. EVs and PV are modelled. EV readiness of 100 % is a model result, not observed behaviour.
10. The approval chain and communications are not modelled (A15). Centralised coordination assumes authority to re-time devices on every DT.
11. M&V eligibility (day-ahead restriction) is validated in simulation only.

### 14.3 Historical status table (v1.0, superseded — kept unchanged)

| Stage | What exists | Current evidence status |
|---|---|---|
| Stage 0 | Repository preserved under Git; initial baseline | Completed |
| Stage 1 | Aligned-interval M&V research implementation, event-day and holdout methods, dispatch ledger, regression tests | Accepted for simulation; limitations remain |
| Stage 2 | Four strategy comparison: unmanaged, tariff-only variants, guarded static and SuryaSetu | Completed simulation comparison |
| Stage 3 | Explicit scenario configuration and transformer loading calculated from inputs | Accepted simulation sensitivity study |
| Stage 3.5 | Heavy-day/event-selection M&V investigation | Research complete; no change to production M&V method |
| Stage 4A | Multi-transformer feeder data model and accounting | Approved to begin; not yet complete |
| Stage 4B | Feeder-wide coordinated scheduling | Not yet built/approved as implementation |
| Electrical power flow | Voltage, phase, line flow, losses, unbalance | Not implemented |
| Connected application | Live shared scenario state, interactive household and utility surfaces | Not implemented as a connected app; current console is static/file-backed per audit |
| Real control | Live charger/relay/utility control | Not connected; protocol/message modules only |
| Field pilot | Real feeder, consenting customers, real devices, utility approval | Not conducted |

### Current prototype evidence — explain it accurately

- The household load input uses 84 real CEEW 2020 meters. The current single-transformer scenario forms 251 modelled homes by reusing/resampling the 84 meter profiles. These are not 251 independently measured households.
- NASA POWER 2020 weather and IEX 2024 day-ahead prices are real historical inputs in the Stage 3 report.
- EVs, rooftop PV systems, device behaviour, controller acknowledgements and the transformer/network are modelled or simulated.
- The modelled transformer is one synthetic 250 kVA asset, not a measured DT from a named utility.
- The comparison and M&V findings are simulated because the no-control counterfactual is known only inside the model.
- OCPP, OpenADR and DLMS modules generate protocol messages, but there is no live charger, utility or meter connection.

## 15. Build sequence from here

### Step 0 — Freeze and protect the project

**Purpose:** preserve everything already built before adding the feeder model.

Build actions:
1. Confirm the current Git branch, tags, working tree and most recent accepted commits.
2. Create a clean, reproducible baseline before a new stage.
3. Keep raw data, generated results and code changes separately identified.
4. Check secrets, credentials and ignored data; never commit real credentials or restricted datasets.
5. Store the scenario configuration and software environment with every experiment.

Done when:
- a clean baseline can be checked out;
- the existing test suite passes;
- existing Stage 1–3 results can be reproduced;
- no prior experiment output is silently overwritten.

### Step 1 — M&V policy and evidence labels

**Status (v1.1):** completed. The operating policy is accepted and implemented (`docs/MV_OPERATING_POLICY.md`, `suryasetu/mv_policy.py`). Transformer-level M&V is eligible only for events committed day-ahead from a documented forecast. Intraday-triggered and realised-peak events are not certified. Same-day adjustments are not used for settlement. Household holdout remains a proposed pilot method. All results are SIMULATED.

**Purpose:** prevent the application from claiming a grid benefit that cannot be measured.

Build actions:
1. Keep the accepted Stage 1 method unchanged unless a new method is separately tested and approved.
2. Apply the reviewed operating restriction: transformer-baseline event estimates are eligible only for events committed day-ahead under the tested selection conditions.
3. Record event-selection method, event commit time, forecast data vintage, event hours and baseline version.
4. Keep household randomised holdout as a pilot candidate requiring field validation.
5. Display estimates, measured values, simulated truth and confidence intervals separately.

Done when:
- every M&V result identifies the method and eligibility;
- unsupported event types are flagged, not silently certified;
- all figures show REAL / SIMULATED / ESTIMATED provenance.

### Step 2 — Preserve and expose four strategy baselines

**Purpose:** show whether SuryaSetu adds value over simpler alternatives.

The four principal strategies are:
1. Unmanaged operation.
2. Tariff-only diverse timers.
3. Fixed/guarded local rules.
4. SuryaSetu forecast-aware optimisation.

Build actions:
- use identical loads, PV, EV arrivals, EV energy requirements, participation and evaluation periods;
- enforce the same EV readiness requirement;
- report peak reduction and the evening-window reduction separately;
- report new peaks outside the evening, rebound and solar-hour energy separately;
- report the incremental advantage of SuryaSetu over each comparator;
- identify scenarios where simple rules are equally good or better.

Done when:
- comparisons are reproducible with saved configuration and fixed seeds;
- no strategy obtains a better peak by leaving EVs short;
- the panel can see why and when SuryaSetu adds value.

### Step 3 — Explicit scenario inputs

**Purpose:** make network stress emerge from real scenario assumptions rather than a target loading percentage.

Build actions:
- keep homes per kVA / household count explicit;
- configure transformer rating, PF, household diversity, EV share, PV share and enrolment;
- record source meter count and repeated/resampled home count;
- sweep one factor at a time, then test combinations where computation allows;
- retain the original DT scenario as a regression benchmark.

Done when:
- loading changes because scenario inputs change;
- target-loading values are rejected;
- every result records its scenario configuration and provenance.

### Step 3.5 — Heavy-day M&V investigation

**Purpose:** understand when the baseline works and when event-selection bias makes it unreliable.

Completed as a research investigation. Findings:
- realised extreme days have load not explained by the weather-only baseline;
- day-ahead forecast-selected event days were much better behaved in the simulated experiment than intraday or realised-peak selection;
- same-day pre-event adjustment can be contaminated by the programme's own load shifting;
- household randomised holdout is promising in simulation but was tested narrowly and needs real household meter data.

Do not describe this as field validation. Use the reviewed restriction until a new method is approved.

### Step 4A — Feeder topology and data model (completed and accepted — v1.1; was "current authorised build stage" in v1.0)

**Purpose:** represent multiple transformers connected to the same feeder and track which homes and devices belong to which asset.

Build actions:
1. Create `Feeder` with unique ID, nominal voltage, source, declared topology and feeder-head capacity input.
2. Create `Branch` with unique ID, parent feeder/branch, connectivity and configurable simplified capacity data.
3. Create `Transformer` with unique ID, rating, ratio, impedance/nameplate fields where known, PF assumption and assigned branch.
4. Create `Phase` records for transformer/branch/consumer connections (A/B/C and neutral where relevant to the chosen representation).
5. Create `Household` records linked to one service point/transformer/phase.
6. Create `Device` records linked to a household: EV charger, PV inverter, pump, AC or other supported device.
7. Create `Participant` records for consent/enrolment, preferences, availability and override state.
8. Create time-series records with timestamps, units, source and quality flag.
9. Add explicit import/export sign conventions.
10. Produce an auditable feeder configuration file, not a hard-coded diagram.

Stage 4A simplification:
- begin with a clearly documented radial feeder structure;
- use simplified active-power accounting and stated PF/loading approximations;
- calculate each DT and feeder aggregate separately;
- treat losses as zero only in the initial simplified accounting model and label this assumption;
- do not calculate voltage or phase imbalance from aggregate kW;
- do not call this an electrical power-flow model.

Done when:
- at least three DTs are connected through documented branches to one feeder;
- every household/device belongs to a valid parent object;
- the same feeder configuration creates the same results with the same seed;
- transformer and feeder totals reconcile under the declared lossless accounting assumption;
- no disconnected or duplicate IDs are allowed;
- the original single-DT scenario still passes regression tests.

### Step 4B — Feeder-wide flexibility coordination (completed; accepted with limitations — v1.1; was "future approval gate" in v1.0)

**Purpose:** test whether one coordinated schedule across DTs and the feeder is better than optimising each DT independently.

Build actions:
- aggregate local demand and PV at each DT;
- maintain separate local DT constraints;
- maintain feeder-head and branch constraints where configured;
- preserve household/device deadlines and consent;
- coordinate schedules across the full feeder horizon;
- compare the four strategies on exactly the same network and participants;
- identify when no amount of flexibility can solve the remaining constraint.

Physical rule: scheduling loads in different transformer areas does not move a consumer's connection between transformers. Any actual load transfer through network switching is a separate utility switching operation and is out of scope unless explicitly modelled and authorised.

Done when:
- a schedule cannot satisfy feeder total while violating an individual DT or branch limit;
- one DT's improvement does not hide a new violation on another DT;
- the optimiser can say “no feasible schedule” and explain why;
- benefits are measured against the four comparators.

**Outcome (v1.1).** All four "Done when" criteria were met in simulation. "Four comparators" was implemented as five strategies, because SuryaSetu was split into independent and coordinated architectures. See `docs/STAGE4B_VALIDATION_REPORT.md` and section 14.2.

### Step 4C — Forecasting investigation for feeder-wide coordination (approved — next development stage)

**Purpose:** test the Stage 4B hypothesis that persistence forecasting limits feeder-wide coordination, because the optimiser often does not anticipate an approaching shared constraint. This stage brings forward the forecasting part of Step 6, but only for the existing synthetic feeder; it adds no external data integration.

Build actions:
- forecast household/base load, transformer load, feeder-head demand, rooftop PV and (where data supports it) EV availability and energy;
- compare persistence, a calendar/weather regression, any existing ML forecaster (tested before replacing anything) and a feeder-aware model using the 4A/4B hierarchy;
- use chronological train/validation/test periods and keep the information boundary at decision time: no future load, PV or EV sessions in any ordinary forecast;
- report forecast error and uncertainty by location, horizon and load condition; label modelled EV/PV inputs, and make no claim about real EV behaviour;
- run the Stage 4B strategies with each forecast and report constraint-detection precision/recall, lead time, overload energy, worst overload, EV readiness, solve time and incremental benefit over independent scheduling;
- keep perfect foresight only as a labelled upper bound.

Done when:
- every forecast is evaluated on a time-based holdout with no leakage;
- operational value is measured with the forecast available at decision time;
- the report states honestly whether better forecasting gives coordination a real operational advantage;
- no new packages or external APIs are used without approval.

### Step 5 — Electrical power-flow model (future approval gate)

**Purpose:** move from kW/kVA accounting to engineering analysis of voltage, current and power flow.

Evaluate OpenDSS or another suitable distribution power-flow engine. Validate the model against a documented reference feeder before using results to claim voltage or phase improvements.

Required model inputs include:
- line/transformer impedance and ratings;
- phase topology and phase connection;
- node/consumer connection;
- load and PV kW/kVAr or suitable models;
- inverter power factor/control settings where relevant;
- source voltage and transformer connection details;
- switch/sectionaliser states where represented.

Potential outputs:
- bus voltage by phase;
- branch current/loading;
- transformer kVA and phase loading;
- reverse power flow;
- losses;
- voltage deviation and phase unbalance indicators.

Do not say that a model demonstrates safe operation until the parameters, solver and validation cases are documented. A public IEEE feeder is a benchmark/reference model, not an Indian utility feeder.

### Step 6 — Forecasting and data integration (future approval gate)

Use external data where it adds value and where access is documented:
- weather and solar radiation: NASA POWER / Open-Meteo;
- PV production: pvlib or PVWatts, with location and system assumptions;
- load forecasting: benchmark the existing models against simple baselines;
- utility data: only authorised SCADA/AMI/MDMS/GIS interfaces;
- EV charging: real charger data only through an authorised partner, otherwise clearly labelled simulation.

Forecasts must be evaluated using time-based holdouts. Avoid leakage from future data. Show error and uncertainty, not just one line.

### Step 7 — Shared backend and operational application (future approval gate)

Only after network and optimisation logic are stable:
- expose the engine through documented API endpoints;
- persist feeder, scenarios, participants, schedules, acknowledgements and M&V in a database;
- connect utility dashboard and household portal to the same backend;
- display provenance, timestamp and quality for every key metric;
- record user actions, operator approval, consumer acceptance and overrides;
- provide safe fallback for stale data or disconnected devices.

The current static console is useful for the hackathon prototype but must not be described as a live connected application until it actually calls the backend and updates shared state.

### Step 8 — Hardware-in-loop and real pilot (future approval gate)

Before any field control:
1. Identify a utility/site partner and an authorised operational sponsor.
2. Obtain an approved feeder/DT model and data-sharing agreement.
3. Agree cybersecurity, data retention, privacy, access controls and audit logging.
4. Conduct a site safety and device compatibility review.
5. Use a test charger/controller first; verify protocol version and command lifecycle.
6. Recruit consenting participants and document programme terms.
7. Define the event selection, M&V method and independent review before the trial.
8. Establish opt-out, override, emergency-stop and rollback procedures.
9. Keep protection and the utility's normal control room/field procedures independent.
10. Run a limited controlled pilot and publish results, including unsuccessful events and limitations.

A software-only simulation is a prototype. A hardware-in-loop test is not automatically a field pilot. A pilot is not automatically proof of commercial viability.

---

# PART G — WHAT SURYASETU IS ALLOWED TO CONTROL

## 16. Measurement, recommendation and control are different things

| Layer | Example | Current status |
|---|---|---|
| Measure | Smart meter reports household interval consumption | Historical data in prototype; no live utility meter feed |
| Estimate | Forecast predicts that a DT may approach a configured limit | Simulated/modelled |
| Decide | Optimiser proposes shifting an eligible EV charge | Prototype simulation |
| Approve | Authorised utility/programme operator approves an event | Not connected to a real approval workflow |
| Command | OCPP charger profile or controller command is sent | Protocol/message demonstration only; no real charger connected |
| Acknowledge | Device/controller acknowledges command receipt | Simulated in current study |
| Deliver | Meter/device measurement confirms actual load change | Simulated; no field evidence |
| Protect | Relay/breaker trips to clear electrical fault | Always remains the independent protection system; SuryaSetu does not replace it |

### Control rules

- A smart meter measures; it is not an appliance switch.
- A charger controller or home energy management system executes an authorised device schedule.
- A relay/controller must be suitable for the appliance and installation; do not remotely switch a safety-critical or unsuitable load.
- Consumer permission and device requirements must be respected.
- The device must be able to return to safe local operation if communications fail.
- 15-minute readings are for monitoring/planning/scheduling at an appropriate horizon, not for fault protection.
- SuryaSetu must never change protection settings or issue feeder breaker switching commands.

---

# PART H — HOW TO DEFEND THE PROTOTYPE TO THE PANEL

## 17. A plain-language explanation of how it works

“An electricity distribution feeder supplies many transformers, and each transformer supplies a group of consumers. Some consumer loads, especially EV charging and selected appliances, can be moved in time if the user agrees and their requirements are still met. SuryaSetu uses the feeder and transformer model to see where demand is expected, estimates which enrolled devices are flexible, compares possible schedules, and recommends a schedule that respects local and shared network limits. It then tracks whether the recommendation was accepted, commanded, acknowledged and actually delivered. The purpose is not to replace the DISCOM's protection or control systems. It is to make flexible demand easier to coordinate and verify.”

## 18. Questions the panel may ask — and defensible answers

### Q1. Does a DISCOM really operate the way your architecture shows?

**Answer:** The architecture represents the main functions, not one universal org chart. A DISCOM operates its distribution network through planning, operations/control-room and field-maintenance/customer-service functions. Its actual SCADA/DMS/OMS coverage, AMI integration and approval process vary. We have modelled a utility workflow and will need a target DISCOM to validate the exact handoffs.

### Q2. Is the SLDC the buyer or operator of SuryaSetu?

**Answer:** Not in our initial product assumption. The SLDC has state-level grid scheduling and real-time system-operation responsibilities under the applicable Grid Code. SuryaSetu initially addresses distribution-feeder coordination for a DISCOM distribution planning/operations team. A later SLDC interface would need a defined programme and approval.

### Q3. Can you get 15-minute smart-meter data from every home?

**Answer:** We cannot assume that. The consumer rules require smart meters to be remotely read at least daily, while actual interval-data availability and access depend on the AMI deployment, HES/MDMS interface, contract and data-sharing permission. We use 15-minute intervals in the simulation and will confirm the actual data cadence with a pilot utility.

### Q4. Are the 251 homes real?

**Answer:** No. The load profiles originate from 84 real 2020 CEEW smart meters. The model builds a larger household population by reusing/resampling those meter profiles. The resulting 251 households are modelled, not 251 independently metered homes. This is a limitation and we record the number of source meters and repeats in provenance.

### Q5. Is the 250 kVA transformer real?

**Answer:** It is a synthetic transformer scenario. Its rating and loading are model inputs, not a live utility asset. Stage 3 removed the rule that selected the number of households to target a loading percentage. We now calculate loading from the scenario's demand and configured rating.

### Q6. Have you demonstrated an actual overloaded Indian transformer?

**Answer:** No. We have demonstrated modelled loading scenarios using historical household consumption inputs and assumed device/network parameters. We need authorised transformer measurements and an asset configuration to validate actual overload conditions.

### Q7. Why not just use a cheaper timer?

**Answer:** We compare tariff-only scheduling and fixed rules. The current simulation shows that simple staggered rules capture much of the benefit. SuryaSetu's incremental benefit is scenario-dependent and is larger in some higher-EV/stress scenarios, but not meaningful at low enrolment or low EV share. We should not claim that optimisation is always better. The product must identify when the simple solution is sufficient and when feeder-aware coordination adds value.

### Q8. Can SuryaSetu move load from one transformer to another?

**Answer:** Not by scheduling alone. A household remains connected to its physical transformer. SuryaSetu can change the time of eligible demand within that connection and coordinate the total schedule across the feeder. Physical load transfer requires a real switchable network path and an authorised utility switching operation, which is outside our initial prototype.

### Q9. Does it solve solar voltage rise?

**Answer:** Not yet. The present feeder accounting model can represent PV and signed active-power flow, but voltage rise and phase imbalance require the actual network impedance, phase allocation and an unbalanced power-flow solver. We will not claim that benefit until that model is implemented and validated.

### Q10. What happens if the transformer remains overloaded after scheduling?

**Answer:** The application reports the residual constraint and indicates that flexibility is insufficient. The utility may need reinforcement, load transfer, network reconfiguration or another engineering intervention. Demand response is not a substitute for capacity investment where the constraint is structural.

### Q11. Can the system switch a household's pump or AC using the smart meter?

**Answer:** No. A smart meter supplies measurement data. A compatible and authorised charger/controller/home-energy system must execute an appliance schedule. The current prototype simulates the command/acknowledgement path; it is not connected to real appliances.

### Q12. What happens if communication fails or a user overrides?

**Answer:** The device remains subject to its local safe controls; SuryaSetu records the failure or override and recalculates or cancels the schedule. We distinguish commanded, acknowledged and delivered flexibility. A recommendation is not counted as delivered response.

### Q13. How do you measure the real reduction?

**Answer:** In simulation, the no-control counterfactual is known. In the real world it is not. Our current research supports a transformer event-day baseline only for suitable day-ahead event selection under its tested conditions. Heavy-day and intraday selection can create bias. Household randomised holdout is a candidate for a controlled pilot, but it is not field-validated yet.

### Q14. Does the software replace SCADA, DMS or ADMS?

**Answer:** No. It is designed as a coordination layer that may integrate with existing utility systems through authorised interfaces. It does not replace network protection, outage management, switching or core distribution operations.

### Q15. What if the DISCOM does not have a complete GIS or real-time data?

**Answer:** That is an implementation constraint we must assess during a pilot. We would start with the validated topology and measurements the utility can provide, display missing/stale data, and limit the functions accordingly. We will not invent a network state when data is missing.

### Q16. Who pays?

**Answer:** Our initial buyer hypothesis is a DISCOM or distribution utility, with operations/planning teams as users and enrolled households/EV owners as participants. The budget owner, procurement path and willingness to pay are not yet validated. We need utility discovery and a pilot to establish them.

## 19. Words we should use — and words to avoid

| Prefer | Avoid unless proven |
|---|---|
| “synthetic feeder model” | “real Indian feeder digital twin” |
| “simulated 15-minute profiles” | “live smart-meter telemetry” |
| “modelled EV fleet” | “connected EV fleet” |
| “forecasted constraint indicator” | “confirmed transformer overload” |
| “estimated flexibility” | “dispatchable MW” |
| “proposed schedule” | “automatic utility dispatch” |
| “command generated” | “device controlled” |
| “simulated delivered response” | “verified field savings” |
| “potential local PV absorption” | “solar curtailment eliminated” |
| “candidate M&V method” | “DISCOM settlement-certified M&V” |
| “may reduce peak under these assumptions” | “guaranteed 25% peak reduction” |
| “integration target” | “partnered with Schneider / DISCOM” |

---

# PART I — SOURCES AND TECHNICAL REFERENCES

## 20. Official and technical sources

These sources support the real-world operating context. They do not validate SuryaSetu's own simulated performance.

1. **Central Electricity Authority (CEA), Electricity Distribution Network Planning Criteria, released January 2024.** National planning reference for distribution networks. Use alongside the target utility's own approved planning and operating criteria.  
   https://cea.nic.in/notification/electricity-distribution-network-planning-criteria-cea/?lang=en

2. **CEA, Distribution Planning and Technology Division.** Lists distribution planning work and official guidance, including distribution transformer O&M, AMI interoperability, distribution infrastructure and network planning criteria.  
   https://www.cea.nic.in/divisionPage/528?lang=en

3. **CEA, Guidelines for Standardization and Interoperability in AMI Systems for End-to-End Communication between Smart Meter, HES and MDM, January 2025.** Reference for meter, communications, HES, MDMS and downstream utility integration.  
   https://www.cea.nic.in/api/dashboardReports/view-pdf/en/5a933a04-b0ef-428f-80e0-0d6e7f41ebcb

4. **Ministry of Power, Electricity (Rights of Consumers) Amendment Rules, 2023.** Includes the requirement that smart meters be remotely read at least once a day and establishes the national framework for ToD tariff, with solar/peak periods specified through the relevant state framework.  
   https://www.pib.gov.in/Pressreleaseshare.aspx?PRID=1934673&lang=2&reg=48  
   Gazette notification: https://www.goaelectricity.gov.in/Regulations/Rights%20of%20Consumers%20%28Amendment%203%29%202023.pdf

5. **Ministry of Power, Implementation of Time of Day Electricity Tariff System, 2 August 2023.** Explains the ToD framework and the role of the State Commission in specifying the relevant periods.  
   https://www.pib.gov.in/PressReleasePage.aspx?PRID=1945236&lang=2&reg=48

6. **Central Electricity Regulatory Commission, Indian Electricity Grid Code Regulations, 2023 (current regulations register).** Use for the current central Grid Code and amendments; state-specific grid/distribution codes must also be checked for a deployment.  
   https://cercind.gov.in/current_reg.html

7. **NITI Aayog / ISGF, Energy Storage System Roadmap for India 2019–2032, section on high rooftop PV penetration.** Identifies potential distribution-network effects including voltage rise, solar variability and phase/neutral issues. This is technical context, not proof that a particular feeder has these conditions.  
   https://niti.gov.in/sites/default/files/2019-10/ISGF-Report-on-Energy-Storage-System-%28ESS%29-Roadmap-for-India-2019-2032.pdf

8. **CEA, Guidelines and Best Practices for O&M of Distribution Transformers.** Reference for field maintenance and asset-health context.  
   CEA Distribution Planning and Technology page: https://www.cea.nic.in/divisionPage/528?lang=en

## 21. Project-specific evidence files to keep with this handbook

The repository should retain and update these documents:

- `docs/STAGE1_MV_REPORT.md` — accepted simulated M&V methods, validation and limitations.
- `docs/STAGE2_STRATEGY_REPORT.md` — four-strategy comparison and economics assumptions.
- `docs/STAGE3_SCENARIO_REPORT.md` — scenario configuration and transformer-loading sensitivity.
- `docs/STAGE35_MV_HEAVY_REPORT.md` — heavy-day/event-selection investigation.
- `docs/REPORTING_UPDATE_PROPOSAL.md` — proposed corrections to old public-facing claims; apply only through a reviewed change.
- `docs/ARCHITECTURE_DECISIONS.md` and future Stage 4 reports — architecture and build decisions.
- `docs/MV_OPERATING_POLICY.md` — accepted M&V operating policy (v1.1).
- `docs/STAGE4A_FEEDER_ARCHITECTURE.md`, `docs/STAGE4A_VALIDATION_REPORT.md`, `docs/FEEDER_DATA_MODEL.md`, `docs/FEEDER_CONFIGURATION.md` — Stage 4A (v1.1).
- `docs/STAGE4B_FEEDER_OPTIMISATION_ARCHITECTURE.md`, `docs/STAGE4B_VALIDATION_REPORT.md` — Stage 4B (v1.1).

When reporting a result, cite the experiment configuration and results file as well as the relevant stage report.

---

# PART J — FINAL PROJECT RULES

## 22. Non-negotiable engineering rules

1. Never present simulated households, transformers, EVs or PV systems as measured field assets.
2. Never present the repeated 84 CEEW meters as 251 independent measured households.
3. Never imply that daily remote meter reading guarantees live 15-minute data access.
4. Never equate national evening scarcity with a local DT overload.
5. Never equate solar curtailment with distribution-level reverse flow without evidence.
6. Never claim voltage, phase or line improvements from aggregate kW/kVA accounting.
7. Never use a schedule command as proof of delivered response.
8. Never use same-day pre-event adjustment for settlement under the documented contamination risk.
9. Never let SuryaSetu bypass DISCOM operators, consumer consent, protection or field safety procedures.
10. Never assume a DISCOM's topology, data availability, software systems, tariffs or approval chain. Confirm them with the selected utility.
11. Always compare against unmanaged, tariff-only and simple-rule alternatives.
12. Always show when a simple rule is sufficient and when no flexible solution exists.
13. Always preserve an auditable Git history, scenario configurations, data provenance and experiment outputs.
14. Every new stage must have written acceptance criteria and a report before moving to the next stage.
15. If results weaken the product case, report them. Do not tune assumptions solely to create a better headline.

## 23. The one-sentence project defence

**“SuryaSetu is a proposed feeder-aware coordination layer for a distribution utility: it uses network and demand information to schedule consenting flexible loads, checks each transformer and shared feeder constraints, and measures delivered response. Our current prototype demonstrates this through historical household load inputs and explicitly modelled network/device scenarios; real feeder access, device integration and field validation are the next steps, not claims we have already achieved.”**

## 24. The question every future feature must answer

Before adding any model, API, dashboard or device integration, ask:

**Which real DISCOM decision or consumer action does this feature support, what data would that person actually have, who has authority to act, what physical constraint does the feature represent, and how will we verify that it worked?**

If we cannot answer those questions, the feature is not yet ready to become part of the core prototype.

---

**Document status:** Working source of truth for SuryaSetu's real-world operating assumptions and prototype build sequence. Update by versioning; do not silently replace earlier assumptions or results.

---

## Revision history

| Version | Date | Change |
|---|---|---|
| 1.0 | 29 Nov 2026 | Initial handbook, supplied by the project team. |
| 1.1 | 29 Nov 2026 | After the Stage 4B review: section 14 status table updated, with the v1.0 table kept as 14.3; added 14.1 (commits and tags), 14.2 (accepted feeder model, five-strategy comparison, deployed vs perfect-foresight forecasting, known limitations); Step 1 status recorded; Steps 4A/4B marked completed, with their original labels quoted; Step 4C added as the next approved stage; evidence-file list extended. **The problem definition (Parts A–B), the assumption register (Part E), the control rules (Part G) and the project rules (Part J) are unchanged.** |

