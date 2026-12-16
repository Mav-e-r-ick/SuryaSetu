# SuryaSetu — mentor briefing

How to use this file: read section 1 (two minutes). Follow section 3 while you show the website. Keep section 6 open for
questions.

---

## 1. SuryaSetu in one minute

**The problem.** India has extra solar power at midday and a shortage in the evening, so evening electricity is
expensive. Residential transformers and feeders carry their heaviest load in the evening and late at night, when ACs,
water pumps and EV chargers all run together. DISCOMs then pay more for power, and local equipment runs near or above
its limit.

**The idea.** Some equipment does not need to run at a fixed time:
- a water pump can fill its tank earlier;
- an AC can pre-cool the room a little;
- an EV can charge any time before it leaves.

If enough of this is moved into solar hours, the network is relieved and the DISCOM buys cheaper power.

**What we built.** Software that does four things:
1. **identifies** the flexible equipment;
2. **recommends** a better time to each customer;
3. **coordinates** everyone's accepted schedules in one optimisation that respects every network limit;
4. **measures** what changes: network loading, cost, customer reward and CO₂.

**What it is, honestly.** A working **simulation and decision-support prototype**. Household electricity use comes from
**real recorded smart-meter data** (84 homes in Uttar Pradesh, 2020). The city network, the appliances and customer
participation are **modelled**. It is **not** a real city, not a real DISCOM network and not connected to real equipment.

---

## 2. What exists today

| Part | Status |
|---|---|
| Website with 7 areas: Operations, Simulation Studio, Planner, Impact, Renewable & market, Customer & plan, Evidence | Working, tested (613 automated tests pass) |
| Synthetic city: 1 substation, 3 feeders, 408 homes, hospital, factory, commercial building, water pumping station, EV bus depot, 600 kWh battery | Modelled |
| Optimiser that re-plans the whole city when a customer says yes or no | Working, live |
| Customer app, DISCOM view, feasibility check (10 hard rules) | Working |
| Market view: day-ahead (DAM), green day-ahead (G-DAM), real-time market (RTM) | Modelled with real IEX prices |
| Carbon estimate (two methods) | Modelled |
| Code on GitHub: github.com/Mav-e-r-ick/SuryaSetu | Public |
| Demo video with captions | Done (voice-over to be added later) |
| Live public website | Ready to put online once your Hugging Face account exists |

---

## 3. Live demonstration, step by step (about 10 minutes)

**Before the meeting**
- **If the website is online:** open the Hugging Face link.
- **Otherwise, run it on your laptop.** In a terminal opened in the project folder:
  `python tools/fullsite_serve.py --public-safe`, then open http://127.0.0.1:8095.
- Check that the page opens 10 minutes before the meeting.

| Step | Click | What you say |
|---|---|---|
| 1 | **Simulation Studio → City & Grid Explorer** | "This is a representative city we built. It is not a real city map." |
| 2 | **Single-line network** button | "Power flows from the grid to the substation SS-1, then to the feeders, then to the residential feeder FDR-01, then to three transformers." |
| 3 | Click **DT-02** on the map | "DT-02 serves 128 homes. All 408 homes hang on one feeder, FDR-01. That feeder is overloaded late in the evening: 93 kWh above its limit." |
| 4 | **Customer & plan → Customer app → Start Stage 13 plan** | "Now we run the plan that puts network safety first. It assumes 88 % of eligible homes join. That number is an assumption, not a survey." |
| 5 | **Equipment** tab | "This is Meena, a modelled household on DT-02. These are her appliances, their power and their allowed time windows." |
| 6 | **Advice** tab → water pump card | "Her pump normally runs partly in the evening. SuryaSetu suggests 13:00–14:00, when power is cheaper and solar is high." |
| 7 | Press **Accept** on the pump | "Her decision goes back to the optimiser, which re-plans the whole city." (wait about 5–10 s) |
| 8 | Read the run ID at the top | "New run `2bdbb2a7df23e367`, FEASIBLE. Every page now shows this same run." |
| 9 | **Feasibility & plan** | "All 10 safety checks pass, and the feeder overload goes from 93 kWh to 0." |
| 10 | Scroll to **Energy accounting** | "1,610 kWh are moved in time; 808 kWh leave the evening. Total energy goes **up** by 1.7 kWh. We shift energy; we do not save it." |
| 11 | **Renewable & market → B** | "The DISCOM buys about ₹4,000–4,600 less power per day for this city. These are two different measures and we never add them." |
| 12 | **Customer app → Rewards** tab | "Customers are paid only for energy that is actually moved and verified: ₹2 per kWh. Meena earns ₹0.92 for her pump." |
| 13 | **Impact & performance → Carbon** | "Two methods, two answers: +1.2 kg CO₂ with the national average factor, −147 kg with the time-of-day grid mix. We show both." |
| 14 | **Customer & plan → DISCOM view**, then change the scenario to **R25**, then **ACCEPT_FAIL** | "If only a quarter of people actually do it, the overload comes back (65.6 kWh). If everyone says yes but nobody does it, the overload is back to 93 kWh, and the DISCOM pays extra in the real-time market." |
| 15 | **Impact & performance → Original pitch vs evidence** | "This compares our pitch numbers with what the evidence shows." |

**Closing line:** "The software works and shows the trade-offs honestly. The next step is a pilot with a DISCOM to
measure real participation and real transformer load."

---

## 4. Money: the numbers to know

### 4a. City simulation (one day, synthetic city, run `2bdbb2a7df23e367`)

| Item | ₹ per day | Meaning |
|---|---|---|
| Procurement-cost reduction | 4,073 | All energy valued at the day-ahead price |
| Market-position benefit | 4,632 | With an assumed DISCOM contract portfolio. A different measure; **never add it to the line above** |
| Battery wear | −9 | Cost of using the battery |
| Programme running cost | −1,512 | App, metering, operations (assumed) |
| Customer rewards | −1,542 | ₹2 per verified kWh |
| Net after rewards | 2,867 | Upper bound |
| DISCOM view after programme, BESS and bill changes | −3,990 | Upper bound; the figure the website shows |
| Society after all yearly costs | −1,940 | Negative on this day: the reference day has a small price gap |
| Trading profit | not calculated | We do not bid in the market |

### 4b. Original pitch, per transformer (assumptions, not results)

| Item | Value |
|---|---|
| 150 homes × 0.3 kW flexible | 45 kW |
| Energy moved | 110.25 kWh/day; 33,075 kWh/year (300 days) |
| Price gap | ₹5/kWh (assumed) |
| Gross value | ₹1,65,375 per year |
| Hardware | ₹1,20,000 one time |
| Software | ₹12,000 per year |
| Payback | about 9.4 months |
| 10-transformer pilot | about 1,500 homes, ₹12 lakh hardware |
| National (1,00,000 transformers) | 4.5 GW, ₹1,654 crore/year gross, ₹1,200 crore hardware: **scenario only** |

### 4c. What the evidence says about the pitch

| Pitch | Evidence |
|---|---|
| 0.3 kW flexible per home | Real meters show about 0.08 kW; our modelled devices give 0.17 kW |
| ₹5/kWh price gap | ₹2.33 on the test day; average value ₹365/day per transformer in May–July |
| Payback 9.4 months | About 14.8 months on that average |

**The idea holds. The size is smaller than the pitch.** A pilot must measure the real numbers.

---

## 5. What we must say honestly (limits)

1. The city and network are **synthetic**. No real transformer is identified.
2. Appliances are **modelled**, not measured.
3. **88 % participation is assumed.** Below that, the feeder still overloads.
4. Results are for **one reference day**. Prices from 2025 are matched with loads from 2020.
5. There is no live connection, no real relay and no utility deployment.
6. Carbon results are **estimates**, and the two methods disagree in sign.
7. It is **not a full digital twin yet**. It is a "historical-data-driven representative simulation".

---

## 6. Likely questions and short answers

| Question | Answer |
|---|---|
| Is this a real city? | No. It is a representative city we built, using real household meter data for the load. |
| Where does the data come from? | CEEW smart meters (Mathura and Bareilly, 2020; public domain, CC0), IEX market prices (2023–25), Grid-India generation data, NASA weather, CEA emission factor. |
| What does the optimiser do? | One linear programme for the whole city over 96 fifteen-minute slots. Order: 1) no overload, 2) every service met, 3) minimum extra energy, 4) lowest cost. |
| Is it "live"? | The calculation is live: each click re-runs the optimiser in about 5–10 seconds. It is not connected to real meters or a real grid. |
| What happens when a customer says yes? | Her pump moves 0.46 kWh to the afternoon. Her bill drops about ₹0.81/day and she earns ₹0.92. The city's saving rises by ₹1.26/day. One home is small; the value comes from many homes and facilities together. |
| Why 88 %? | It is the smallest participation at which the feeder overload disappears in our model. Only ACs and EVs can reduce the late-evening load; pumps cannot. |
| Why not use the battery? | It sits on a different feeder (PF-1), not below FDR-01, so it cannot relieve that feeder. |
| What if people say yes but don't do it? | The overload comes back and the DISCOM buys extra power in the real-time market. We show this case openly. |
| Is energy saved? | No. It is shifted. Total energy rises slightly because of tank and storage losses. |
| How much money? | About ₹4,000 per day for the whole synthetic city before programme costs. After all yearly costs, the society view is −₹1,940 and the DISCOM view −₹3,990 on this day. |
| What about the 9-month payback? | That was the pitch assumption. The evidence suggests about 15 months, and only in summer. A pilot must confirm it. |
| Does it reduce CO₂? | It depends on the method: +1.2 kg (average factor) or −147 kg (time-of-day mix) per day. Neither is a marginal estimate, so we do not claim a firm number. |
| Is it a digital twin? | Not yet. There is no real transformer data or mapping. That is the next requirement. |
| Who pays the customer? | The DISCOM's programme, capped at 60 % of the net value, and only for verified kWh. |
| How would it work in reality? | Smart plugs or relays on pumps, ACs and EV chargers; smart meters to verify; an app for customers; standard protocols (OpenADR, OCPP) to the DISCOM. These parts exist only as code and messages today, not hardware. |
| What is new compared with existing demand response? | It checks every network limit before sending any request. Customers can accept or decline, and the whole city is re-planned. It shows the risk of non-delivery and keeps cost, reward and carbon measures separate. |
| What is next? | A pilot with a DISCOM on about 10 transformers to measure participation, delivery, real transformer load and a full year of prices. |
| Can I check it myself? | Yes: the public GitHub repository, the online site (once set up), the tests and the documents in `docs/`. |

---

## 7. Questions to ask your mentor

1. Should the final video focus on the problem, the product or the results?
2. Is the honest "limits" section the right tone for the judges?
3. Which DISCOM or utility contact could support a pilot?
4. Should we spend time on a real hardware demo (a smart plug on one pump), or on the business case?
