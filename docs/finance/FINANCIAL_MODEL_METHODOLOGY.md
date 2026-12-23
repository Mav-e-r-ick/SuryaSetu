# SuryaSetu financial model: methodology, assumptions and audit (18 Dec 2026)

- **Engine:** `suryasetu/s300/finance.py`.
- **API:** `/api/s300/finance/*`.
- **User interface:** Economics workspace (`web/v3/finance.js`).
- **Tests:** `tests/test_s300_finance.py` and `tools/finance_journeys.js`.
- **Generated figures:** `docs/competition/ECONOMICS.md`.

Everything here is a model of a **hypothetical** 300-site network with **simulated** delivery and **assumed** prices. **Nothing is financially validated.**

## 1. Audit of the previous calculation (before any change)

The previous economics came from the Surya300 package method in `engine.Model.economics`. Each line below is computed per site and per party over the 28-day replay, in three cases: low ×0.75, base ×1, high ×1.25.

**Consumers (each site):**
- **Energy bill saving:** bill(unmanaged) − bill(coordinated). The bill is import × ToD tariff − export × ₹3.
- **Demand-charge saving:** (unmanaged max kW − coordinated max kW) × ₹/kW-month × 28/30. The demand-charge rates are: homes ₹0, malls ₹220, offices ₹190, plant ₹300. This saving is **not** scaled by the case multiplier, unlike the energy saving.
- **Incentive received:** ₹0.5 per moved kWh.
- **Platform fee paid:** ₹/site-day, charged to **all 300 sites**, including the 67 that are not enrolled.
- **Wear:** ₹1/kWh for the plant, ₹0.15/kWh otherwise.
- **Hardware capital:** home ₹2,200, mall ₹1,80,000, office ₹95,000, plant ₹8,00,000, for all 300 sites.

**Aggregator:**
- Fees received.
- Opex ₹650/day.
- Capital ₹6,00,000.

**DISCOM:**
- **Benefit:** avoided procurement = Σ(unmanaged − coordinated site power) × ₹8 in tariff peak slots or ₹3 otherwise.
- **Lost revenue:** the consumers' energy and demand savings.
- **Costs:** incentives, opex ₹220/day, capital ₹4,00,000.

**SLDC:**
- **Benefit:** moved kWh × ₹0.25, an "illustrative balancing value" with no supporting data.
- **Costs:** opex ₹120/day, capital ₹2,50,000.

**Base-case DISCOM ledger.** All five items were reproduced exactly from the engine, to the rupee:

| Item | ₹ / 28 days |
|---|---|
| Avoided procurement | +2,11,151 |
| Revenue passed to consumers | −1,74,274 |
| Demand-charge revenue impact | −54,373 |
| Incentives | −22,056 |
| Opex | −6,160 |
| **DISCOM net** | **−45,711** |

**Whole-system figure.** The old report gave ₹22,80,239/yr (NPV ₹33.2 lakh). This was the sum of the four party nets.
- **Transfers did cancel exactly**: energy, demand, incentives and fees. Consumer bill savings were therefore **not** double counted.
- The total was avoided procurement ₹2,11,151 + the **unsupported** SLDC value ₹11,028 − wear ₹19,537 − opex ₹27,720 = ₹1,74,922 per 28 days.
- The NPV also charged hardware to non-enrolled sites.

**Other issues found:**
- **Conditional extrapolation:** 28-day results were annualised without being labelled as conditional.
- **Unsupported benefit:** the ₹0.25/kWh SLDC balancing value had no evidence.
- **Incentive as default:** the ₹0.5/kWh incentive was built into the base case.
- **Separation of items:** no separation of transfers from real items and no evidence classes.

## 2. Design principles

1. **Consumer incentive defaults to ₹0.** It can be changed on the Assumptions page, and is then flagged as changed.
2. **Four separate accounts:** consumers, aggregator, DISCOM and SLDC.
3. **Consolidated whole-system account.** Built from REAL items only. Transfers are checked to cancel to below ₹10⁻⁶ on unrounded values, and the check is shown in the user interface.
4. **Every line is labelled.** Each carries value, unit (₹ per 28 days), method, source, evidence class and type (TRANSFER or REAL).
5. **Evidence classes:**
   - VERIFIED: none in this demonstration.
   - CALCULATED: from model inputs.
   - ASSUMED: illustrative input.
   - NOT SUPPORTED: forced to zero.
6. **Unsupported benefits are zero:**
   - avoided capacity procurement (the ₹8 peak price already carries the peak value, so counting it again would double count);
   - loss reduction;
   - network deferral (no bank above the 80 % margin);
   - deviation and balancing savings;
   - the SLDC balancing value.
7. **Procurement saving is counted once**, as the DISCOM's REAL avoided energy purchase. Extra daytime energy appears as a negative purchase in the same sum.
8. **Annualisation is conditional:** ×365/28, labelled CONDITIONAL. It is not a validated annual forecast.

## 3. DISCOM net benefit

DISCOM net = the supportable avoided costs, less the revenue lost and the costs of running the programme.

| Side | Items |
|---|---|
| Benefits | Avoided energy procurement (CALCULATED); capacity, loss, deferral and deviation (NOT SUPPORTED, ₹0) |
| Less: revenue lost | Lost retail energy revenue; lost demand-charge revenue |
| Less: transfers paid out | Incentives; contracted service payments; platform licence |
| Less: real costs | Programme opex. Capital is handled in the cash flow and as capital recovery. |

## 4. Scenarios

| Scenario | What it is | Status |
|---|---|---|
| **P** | Package method (₹0.5/kWh incentive, SLDC illustration, fees and hardware at all sites). Reproduced exactly for every case and party. | SUPERSEDED, kept for before-and-after comparison |
| **A** | Existing ToD tariff, ₹0 incentive (default) | CALCULATED |
| **B** | Flat energy tariff, revenue-neutral per site at the unmanaged baseline (Σ import × ToD ÷ Σ import), demand charges kept | CONDITIONAL TARIFF SENSITIVITY |
| **C** | Contracted flexibility service. The DISCOM pays the aggregator per settlement period: availability (₹/kW-month × contracted kW) + delivered window kWh (capped at contracted kW × window hours × days) × ₹/kWh − shortfall × penalty, floored at zero. The aggregator passes a configurable share (default 0) to customers. The retail tariff basis is flat by default and can be set to ToD. | PROPOSED, not an existing tariff or regulation |
| **D** | Custom tariff | USER INPUT |

**Scenario C defaults:**
- **Contracted kW:** CALCULATED as the 10th percentile of the daily mean reduction in the 17:00–22:00 window.
- **Delivered payment:** ₹2.5/kWh, ASSUMED as half the assumed ₹5 purchase spread.
- **Penalty:** ₹2.5/kWh.
- **Settlement:** weekly.

**Scenario D inputs:**
- time-block retail tariffs per category;
- DISCOM purchase cost per block;
- demand charge;
- fixed charge (it is in both bills and cancels in the saving);
- export compensation.

Its defaults are illustrative values, not a tariff order.

**Scenario B against the brief.** B computes **+₹1,42,817**. The brief's arithmetic (₹2,11,151 − ₹54,373 − ₹6,160 = ₹1,50,618) assumes a zero energy-revenue effect. Under a revenue-neutral flat tariff, consumers still pay less: coordinated operation changes their net imported energy, through exports and battery behaviour. That residual is −₹7,801 and is kept. This is tested.

**Behavioural caveat for B and C.** Both reuse the physical shift simulated under the ToD tariff. Under a flat tariff, homes lose their bill reason to shift. Participation would then rest on C&I demand-charge savings or on a customer share of the contract. **This is not modelled behaviourally; it is assumed.**

## 5. Cash flow and returns

| Quantity | Definition |
|---|---|
| Five-year NPV | −capital + Σₜ₌₁…₅ annual/(1+r)ᵗ, with r = 10 % (package) |
| IRR | Only when capital > 0, annual > 0 and annual × years > capital. Otherwise none, with the reason shown. |
| Payback | capital ÷ annual, only when both are positive |
| Capital recovery | capital × CRF(r, 5) |

## 6. Break-even and sensitivity

**Break-even.** Every value is found by re-evaluating the engine:
- **Spread:** bisection on the peak purchase cost, with the off-peak cost held.
- **Delivered flexibility:** bisection on a linear scaling of this run's shift.
- **Maximum licence, opex and incentive:** the DISCOM net before that item.

**Sweeps:**
- peak purchase cost;
- peak coincidence;
- delivered flexibility;
- tariff structure;
- demand-charge treatment;
- licence;
- opex;
- capital;
- subscription fees;
- incentive.

**Participation × availability.** Twelve **engine runs** with deterministic opt-out and unavailability subsets, each evaluated under A, B and C.

## 7. Go-to-market models

1. **C&I subscription** (malls, offices, the plant) on their existing ToD and demand tariff.
   - Customer value: their bill savings.
   - Customer costs: subscription (package fee), optional premium and maintenance, wear, and implementation (package site hardware).
   - Also reported: customer payback and NPV.
   - **Note:** the customer's saving is DISCOM revenue lost under the ToD tariff.
2. **DISCOM platform contract.** The licence (₹2,40,000/yr, ASSUMED) is a DISCOM **expense**.
   - For A, B and C the page lists the positive items that justify it. In every case this is only the CALCULATED avoided energy purchase.
   - It also reports the maximum affordable licence.
3. **Aggregator flexibility service.**
   - Revenue: subscriptions + contract payment (+ licence when modelled).
   - Costs: customer payments (default ₹0), opex.
   - Also reported: capital, NPV, IRR and payback.

## 8. Results (default run S300R-reference; generated in `docs/competition/ECONOMICS.md`)

**DISCOM result, ₹ per 28 days:**

| Arrangement | DISCOM net |
|---|---|
| Package method (before) | −₹45,711 |
| A | −₹23,656 |
| B | +₹1,42,817 |
| C | +₹75,158 |
| D (illustrative defaults) | +₹20,896 |

**Consolidated real value** (scenario A): ₹1,63,895 per 28 days, ₹21.36 lakh/yr conditional, capital ₹46.25 lakh, five-year NPV ₹34.74 lakh.
- A, B and C give the same value, because only transfers differ between them.
- The 28-day real value turns negative below a peak purchase cost of about ₹4.12/kWh, or when delivery falls below about 0.15× this run.
- The five-year NPV, which includes all hardware, needs a peak purchase cost of at least about ₹6.33/kWh with the off-peak cost held at ₹3. Both figures come from bisection on the engine.

## 9. Answers required by the brief

1. **Why was the original DISCOM model negative?** Under the ToD tariff, almost all of the avoided purchase (₹2.11 lakh) was handed back to consumers as lower bills (₹1.74 lakh energy + ₹0.54 lakh demand charges). The incentive (₹0.22 lakh) and opex then made it negative.
2. **What changes when incentives become zero?** The DISCOM improves to −₹23,656 per 28 days, still negative. Consumers keep ₹1.80 lakh. Zero incentives alone do not make the DISCOM case work.
3. **What arrangements can legitimately make it positive?**
   - A tariff in which a time shift does not pass the whole purchase saving to the consumer (B: flat, or a redesigned D).
   - A contracted service where the DISCOM pays less than the purchase cost it avoids (C).
   - Both need regulatory or contractual approval.
4. **Which positive scenario is calculated, assumed or validated?** B and C are CALCULATED on ASSUMED tariffs and costs and SIMULATED delivery. C is PROPOSED. **None is validated.**
5. **Is consolidated value positive after eliminating transfers?** Yes in the base case (NPV ₹34.7 lakh on enrolled-site hardware). It depends on the assumed purchase spread: the five-year NPV turns negative if the peak purchase cost falls below about ₹6.33/kWh. It also depends on delivery.
6. **Which customer should SuryaSetu sell to first?** Shopping malls on C&I subscriptions. They earn about ₹1.93 lakh/yr bill savings per mall against a ₹16,425 subscription and ₹1.8 lakh implementation, a payback of about 1.05 years. They need no DISCOM budget. Offices do not pay back within five years at these assumptions.
7. **What evidence is needed first?**
   - Metered delivery against a randomised holdout.
   - The DISCOM's actual block-wise purchase costs.
   - The applicable tariff order and any DSM or flexibility regulation.
   - A signed flexibility contract term sheet.
   - Real hardware and integration quotations.
   - Observed participation and override rates.
   - Behavioural evidence that sites shift under the chosen tariff.

## 10. Limitations

- **Data:** the network is hypothetical, the data synthetic and the delivery simulated.
- **Annualisation:** 28 days ×365/28, conditional.
- **Prices and costs:** prices, tariffs, fees, wear and capital are package or user assumptions.
- **Behaviour under B and C:** these keep the ToD-run behaviour (see §4).
- **Delivery scaling:** linear on this run's shift.
- **Contract settlement:** uses simulated window kWh, not metered baselines.
