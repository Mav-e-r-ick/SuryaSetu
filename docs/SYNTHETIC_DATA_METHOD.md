# How the synthetic data is generated, and the proof

SuryaSetu uses two constructed datasets. This document gives the algorithm and every equation of each, with its
parameters, and then the checks that prove the stored data was produced by exactly these equations.

| Dataset | Built from | Used for |
|---|---|---|
| **Surya Nagar 300**: 300 sites, 24 transformers, 28 days | a seeded generator (`scripts/build.py` in the Surya300 package); nothing measured | coordination across many transformers, the city map, the platform screens |
| **DT #4417**: 251 homes on one 250 kVA transformer, one year | the 84 real CEEW smart meters, reused on earlier days; EVs and rooftop solar assigned | the transformer, reliability and household results |

**The proof** is `tools/verify_synthetic_data.py`. It runs three kinds of check and reports **36 of 36 passed**
(`results/synthetic_data_verification.json`):

- **A.** It regenerates the town from the seed and compares it with the stored data, value by value.
- **B.** It re-implements each equation below independently of the generator and tests it on the stored data.
- **C.** It rebuilds DT #4417 from the real meters and checks the assignment rules.

```powershell
py -3 tools/verify_synthetic_data.py --check
```

Notation: $t$ is a 15-minute interval, $h \in [0, 24)$ its hour at the interval midpoint, $i$ a site.
$\mathcal U(a,b)$ is a uniform draw, $\mathcal U\{a..b\}$ a uniform integer draw and $\mathrm{Bern}(p)$ a yes/no draw
with probability $p$. $\mathbb 1[\cdot]$ is 1 when the condition holds, else 0.

---

## Part 1. Surya Nagar 300

### 1.1 Randomness and reproducibility

All draws come from NumPy's PCG64 generator, seeded from `config.json`:

| Stream | Seed | Draws |
|---|---|---|
| site attributes | 1729 | sizes, appliances, consent, tariffs, solar adoption |
| weather | 1729 + offset + 1000 (2729 for the run) | cloud, temperature, wind, forecast errors |
| operations | 3000 + offset | demand noise, daily job availability |
| map positions | 131 | site coordinates around each transformer |

The same seeds give the same town on any machine. Check A1–A4 shows this: all 806,400 demand values and all
2,688 × 9 weather values are regenerated with a difference of exactly 0.

### 1.2 Sites and network topology (deterministic)

- **Sites:** 280 homes, 10 malls, 9 offices and 1 fertiliser plant.
- **Homes on transformers:** home $i \in \{0..279\}$ is on transformer $\lfloor i/28 \rfloor$, so there are 10
  transformers of 28 homes each.
- **Malls and offices:** each mall has its own transformer (BANK-011…020); the 9 offices share 3 campus
  transformers, three offices on each.
- **The plant:** on BANK-024, at 33 kV.
- **Feeders:** 2 feeders carry the 10 home transformers (5 each), 5 feeders carry 2 malls each, 3 feeders carry the
  office campuses, and 1 feeder is the industrial connection: 11 feeders in total.
- **Substations:** SS-001 (11 kV, home feeders), SS-002 (11 kV, commercial feeders) and SS-003 (33 kV,
  industrial), all supplied from a 132 kV grid point.

### 1.3 Site attributes

| Attribute | Home | Mall | Office | Plant |
|---|---|---|---|---|
| floor area $A_i$ (m²) | $\mathcal U(65,210)$ | $\mathcal U(14000,36000)$ | $\mathcal U(3000,9500)$ | 150,000 |
| occupants $n_i$ | $\mathcal U\{2..6\}$ | $A_i/7$ | $A_i/11$ | 480 |
| open hours | 06–23 | $\mathcal U\{9..11\}$ to $\mathcal U\{21..23\}$ | $\mathcal U\{7..9\}$ to $\mathcal U\{17..19\}$ | 24 h |
| EV charging | $\mathrm{Bern}(0.19)$ | $\mathrm{Bern}(0.9)$ | $\mathrm{Bern}(0.7)$ | — |
| AC $c_i$, geyser $g_i$, pump | $\mathrm{Bern}(0.72)$, $\mathrm{Bern}(0.62)$, $\mathrm{Bern}(0.58)$ | | | |
| consent to be scheduled | $\mathrm{Bern}(0.79)$ | $\mathrm{Bern}(0.79)$ | $\mathrm{Bern}(0.79)$ | yes |
| roof share of floor area | $\mathcal U(0.20,0.46)$ | $\mathcal U(0.12,0.21)$ | $\mathcal U(0.10,0.24)$ | 0.31 |
| has rooftop solar | $\mathrm{Bern}(0.36)$ | yes | yes | yes |
| power factor | $\mathcal U(0.92,0.99)$ | $\mathcal U(0.92,0.97)$ | $\mathcal U(0.93,0.98)$ | 0.96 |
| energy rate (₹/kWh) | $\mathcal U(5,7)$ | $\mathcal U(7,9)$ | $\mathcal U(6,8)$ | 6.2 |
| contract limit (kW) | 12 | $0.115\,A_i$ | $0.125\,A_i$ | 18,000 |
| scale factor $a_i$ | $\mathcal U(0.86,1.13)$ | | | |

The generator sets two things directly rather than drawing them:

- **SITE-001** gets every appliance, so the demo has one complete home.
- **Four demo sites** have consent set to yes.

### 1.4 Rooftop solar systems

For each site with solar, with a module footprint of 2.6 m² and a category cap $K$ of 9, 1,800, 650 and 15,000
modules (home, mall, office, plant):

$$N_i = \min\!\left(\left\lfloor \frac{\text{roof}_i}{2.6} \right\rfloor,\; K_{\text{cat}}\right),\qquad
P^{dc}_i = 0.5\,N_i\ \text{kWp},\qquad P^{ac}_i = P^{dc}_i/1.2,\qquad
P^{exp}_i = \{0.9, 0.6, 0.6, 0\}\,P^{ac}_i$$

Home batteries: 5 kWh in $\mathrm{Bern}(0.22)$ of the solar homes. (Check B2.)

### 1.5 Weather

Each noise series is an **AR(1) process**, with a separate draw $z_t \sim \mathcal N(0,1)$ for each series:

$$\nu_t = 0.98\,\nu_{t-1} + 0.18\,z_t,\qquad \operatorname{sd}(\nu) = \frac{0.18}{\sqrt{1-0.98^2}} \approx 0.90$$

The weather fields are built from them:

$$\begin{aligned}
\text{cloud}_t &= \operatorname{clip}(0.37 + 0.23\,\nu^{(1)}_t,\; 0.03,\; 0.97)\\
\text{cloud}^{fc}_t &= \operatorname{clip}(\text{cloud}_t + 0.18\,\nu^{(2)}_t,\; 0,\; 1)\\
T_t &= 27 + 5\sin\!\frac{2\pi(\text{doy}-85)}{365} + 5\cos\!\frac{\pi(h-15)}{12} - 3\,\text{cloud}_t + \nu^{(3)}_t\ \ ^\circ\text{C}\\
\text{wind}_t &= \max(0.3,\; 2 + \nu^{(4)}_t)\ \ \text{m/s}, \qquad T^{fc}_t = T_t + 1.5\,\nu^{(5)}_t
\end{aligned}$$

The temperature has an annual cycle peaking in late June and a daily cycle peaking at 15:00. Cloud cools the air.

The climate reference is fixed at 20.3° N, 85.8° E in `config.json`, independent of the fictional town map.

From the stored series, least squares recovers the parameters (check B3):

| Parameter | Recovered | Generator value |
|---|---|---|
| AR(1) coefficient of cloud | 0.9815 | 0.98 |
| cloud innovation s.d. | 0.0407 | $0.23 \times 0.18 = 0.0414$ |
| AR(1) coefficient of the temperature residual | 0.9868 | 0.98 |

### 1.6 Solar output per kWp

**Plane-of-array irradiance.** Clear-sky irradiance comes from pvlib's Ineichen model. It is transposed to a 20°
tilt facing south (180°) with the isotropic sky model, then attenuated by cloud:

$$G_t = G^{clear,\,POA}_t\,(1 - 0.82\,\text{cloud}_t)$$

**Cell temperature (Faiman model):**

$$T^{cell}_t = T_t + \frac{G_t}{25 + 6.84\,\text{wind}_t}$$

**Output (PVWatts model),** with temperature coefficient $\gamma = -0.0038$/°C, 12 % system losses and 96.5 %
inverter efficiency:

$$y_t = \max\!\left(0,\; \frac{G_t}{1000}\,\bigl(1 + \gamma\,(T^{cell}_t - 25)\bigr)\right) \times 0.88 \times 0.965
\quad \text{kW per kWp}$$

**Site output,** with inverter clipping:

$$PV_{i,t} = \min\!\left(y_t\,P^{dc}_i,\; P^{ac}_i\right)$$

Check B2 recomputes $y_t$ from the stored irradiance, temperature and wind without pvlib: the largest difference is
$1.1\times10^{-16}$.

### 1.7 Demand

Two bell-shaped daily bumps and a cooling term:

$$M(h) = e^{-((h-7.5)/1.7)^2},\qquad E(h) = e^{-((h-20)/2.4)^2},\qquad
C_t = \operatorname{clip}\!\left(\frac{T_t-20}{15}, 0, 1\right)$$

The noise is a second AR(1) process, independent for each site: $\varepsilon_{i,t} = 0.97\,\varepsilon_{i,t-1} +
0.23\,z_{i,t}$. It enters as a multiplier $m_{i,t} = \operatorname{clip}(1 + 0.09\,\varepsilon_{i,t},\; 0.68,\; 1.35)$.

**Home** (kW), with $W_t$ = 1 on weekends:

$$F_{i,t} = a_i\Big[0.12 + 0.027\,n_i + 0.18\,M + 0.34\,E + 0.65\,g_i\,M
+ c_i\,C_t\,\big(0.22 + 0.8\,E + 0.32\,\mathbb 1[h<6] + 0.28\,W_t\big)\Big]\,m_{i,t}$$

**Mall or office** (kW):

$$F_{i,t} = A_i\Big[0.009 + o_{i,t}\,(0.020 + 0.031\,C_t) + 0.008\,\mathbb 1[\text{mall}]\Big]\,m_{i,t}$$

The occupancy $o_{i,t}$ is 0 outside open hours. Inside them:
- **Offices:** 0.91 on weekdays, 0.13 on weekends and holidays.
- **Malls:** 0.77 on weekdays, 1 on weekends and holidays.
- **Holidays:** 26 January, 17 March and 15 August.

**Plant**, a constant process load (steady-state ammonia–urea model):

$$F_t = \underbrace{51 \times 83}_{\text{ammonia, t/h} \times \text{kWh/t}} + \underbrace{90 \times 70}_{\text{urea}} + 800_{\text{utilities}} + 300_{\text{packing}} = 11{,}633\ \text{kW}$$

**Flexible job.** Each site has one movable job of power $s_i$ (kW) and length $D_i$ intervals:

| Site | Job | Power $s_i$ | Length |
|---|---|---|---|
| home with EV | EV charging | 3.3 kW | 2 h |
| home without EV, with pump | water pump | 0.6 kW | 1 h |
| other homes | washer | 0.45 kW | 1 h |
| mall with EV | EV chargers | $7.2\lfloor A_i/3000 \rfloor$ | 2 h |
| mall without EV | service water | 12 kW | 2 h |
| office | water treatment | $4\lfloor A_i/1500 \rfloor$ | 1 h |
| plant | packing | 400 kW | 2 h |

The job usually starts at $\sigma_i$: $\mathcal U\{18..20\}$ h for homes, 18 h for malls, 16 h for offices.
It runs on a given day with probability 0.76 for homes and 0.96 for other sites.

The site's load is the fixed demand plus the job:

$$L_{i,t} = F_{i,t} + s_i\,\mathbb 1\big[\sigma_i \le h < \sigma_i + D_i/4\big]\,\mathbb 1[\text{job runs that day}]$$

Check B4 confirms the result on the stored data:
- The average home profile peaks at **07:30** and **19:45**.
- The plant base load is **11,633 kW**.
- All **300 profiles are distinct**.

### 1.8 Day-ahead forecast

The forecast model is chosen by chronological testing. The generator first simulates 35 earlier days and splits
them: 21 days to fit, 7 to choose a method, 7 held out.

For each category (home, mall, office, plant) it compares five methods on the category's mean load:
- persistence;
- the same day last week;
- the mean of the last 7 days;
- linear regression;
- gradient boosting (HistGradientBoosting, 60 iterations).

The two learned methods use six features: interval of day, $\sin$ and $\cos$ of the daily phase, forecast cloud,
weekday and weekend flag. The winner has the lowest mean absolute error on the selection week. A site's forecast is
the category forecast times the site's historical share, and never below its scheduled job:
$\hat q_{i,t} = \max(b_{i,t}, \cdot)$.

**Bands** are fixed multiples, stated as **uncalibrated**: $P10 = 0.78\,P50$ and $P90 = 1.22\,P50$ for demand;
$0.60\times$ and $\min(1.35\times, P^{ac})$ for solar (check B6). The package's own review reports that the home
demand band covers only about 54 % of outcomes. It is too narrow, and SuryaSetu treats it that way.

### 1.9 Prices, scheduling and storage

**Price.** $p_{i,t} = r_i + 3\cdot\mathbb 1[17 \le h < 22] - 1\cdot\mathbb 1[10 \le h < 16]$ ₹/kWh, with export
credited at ₹3 (check B5).

**Choosing a start hour.** For each start hour $H \in \{10,…,14\}$, the job is moved to $H$ only if it fits under
the contract limit in every interval of the day, with the forecast stressed by participation factor $f = 0.70$:

$$\text{limit}_i - \Big(\hat q_{i,t}\,(1 + 0.22\,(1-f)) - \widehat{PV}_{i,t}\,f + \text{job}_{i,t}(H)\Big) \ge 0 \quad \forall t$$

The chosen $H$ maximises the avoided bill minus the added bill minus wear (₹0.15/kWh, ₹1 at the plant).

**Who takes part.** A job is booked if its gain is positive, the site consents, and it is not held back by a
rotation, $(37d + 13i) \bmod 100 \ge 100f$, which books about 70 % of eligible jobs. About 2.4 % of booked jobs are
overridden by their owner, by the rule $(17d + 7i + 3) \bmod 41 = 0$.

**Conservation.** A moved job is removed at its usual time and added back at $H$ on the same day. So the daily
energy of every site is unchanged, and **shifted energy is not saved energy** (check B8: largest difference
$1.3\times10^{-9}$ kWh).

**Home battery.** Before 17:00 it charges only from solar surplus; from 17:00 it discharges only to cover a
deficit. The C-rate is 0.5 and the efficiency 95 % each way:

$$\text{SoC}_t = \text{SoC}_{t-1} + 0.25\,\big(0.95\,\text{ch}_t - \text{dis}_t/0.95\big),\qquad
0 \le \text{SoC} \le B_i$$

Grid power is $\max(-P^{exp}_i,\; L - PV + \text{ch} - \text{dis})$, and any excess solar is curtailed (check B7).

### 1.10 Network: aggregation, losses and transformer sizing

**Reactive power** of each site, from its power factor:

$$Q_{i,t} = L_{i,t}\tan(\arccos \text{pf}_i)$$

**Aggregation.** At every level $\ell$ (transformer, feeder, substation, grid point), the power of a node is the sum
of the nodes below it plus a loss proxy $\lambda_\ell$ of 1.5 %, 1 %, 0.5 % and 0.3 %:

$$P_{n,t} = \sum_{k \in n} P_{k,t} + \lambda_\ell \Big|\sum_{k\in n} P_{k,t}\Big|,\qquad
Q_{n,t} = \sum_{k\in n} Q_{k,t},\qquad S_{n,t} = \sqrt{P_{n,t}^2 + Q_{n,t}^2}$$

**Sizing.** Each transformer is sized from its larger peak, with or without coordination: 15 % growth, a 10 %
allowance for starting and harmonics (5 % below 11 kV), and 92 % usable capacity:

$$S^{req}_n = \frac{1.15 \times 1.10 \times \max_t S_{n,t}}{0.92}$$

The unit is the next size up in the standard series 25, 40, 63, 100, 160 … 100,000 kVA. Two units are used where a
bank's peak exceeds 1,100 kVA, and BANK-024 and the grid point have one standby unit. Feeders take the next
standard current rating $\ge S^{req}/(\sqrt3\,V)$.

The generator asserts that $S_{n,t}$ never exceeds the firm rating. Check B9–B10 rebuilds all of this from the site
data: kvar, kW with losses and kVA all match exactly, and **24 of 24 transformer sizes** match. The highest loading is
**0.717**.

---

## Part 2. DT #4417 from the 84 real meters (`suryasetu/realdt.py`)

### 2.1 The real data

The input is 84 CEEW smart meters (Mathura 38, Bareilly 46), with 15-minute readings for 2020.

**Dead meter-days.** A meter-day with less than 0.2 kWh in total means the meter did not report, not that the home
used nothing. Each such day is replaced by the same meter's nearest earlier reporting day within 14 days, or else
the nearest later one. **32.3 % of meter-days are dead**, which is a limitation of the public dataset.

**Decomposition for control.** Each reading is split additively into AC-like load, short spikes (pumps and
geysers) and the rest. The parts sum back to the reading (check C4: largest difference $4.8\times10^{-7}$ kW,
float32 rounding). **No reading is scaled or edited.**

### 2.2 How many homes

$n$ is the largest number of homes for which the transformer's worst real 15-minute block stays below 98 % of its
rating, checked on the 40 heaviest real days:

$$n = \max\Big\{\,n : \max_{d \in \text{40 heaviest days}}\ \max_t\, \text{net}_{d,t}(n) < 0.98 \times 250\ \text{kVA} \times \text{pf} \Big\}$$

The result is **251**, found by bisection followed by a linear scan. It is stored in
`scenarios/original_dt4417.json`.

### 2.3 Assigning meters to homes

The homes are filled in rounds of a random permutation $\pi_r$ of the 84 meters (seed 4417). Home $j$ in round $r$
takes meter $\pi_r(j)$, and the last round stops at 251. Each copy gets a day shift:

$$\delta_j = \begin{cases} 0 & \text{first use of the meter}\\ -\mathcal U\{1..7\} & \text{each reuse}\end{cases}$$

On day $d$, home $j$ shows its meter's real reading on day $d + \delta_j$. (In the first week of the year the shift
goes forward instead: $d - \delta_j$.)

Check C1–C3 confirms the result:
- 84 distinct meters;
- 83 meters used three times and 1 used twice;
- every first use on its own day, and every reuse 1–7 days earlier.

### 2.4 EVs and rooftop solar (SYNTHETIC)

**EV homes:** $\operatorname{round}(0.15 \times 251) = 38$, chosen by a seeded permutation. Each EV's usual pattern:

| | e-rickshaw (25 % of EVs) | e-two-wheeler (75 %) |
|---|---|---|
| charging power | 1.2 kW | 0.6 kW |
| energy needed a day | $\mathcal U(5,7)$ kWh | $\mathcal U(1.5,2.5)$ kWh |

The vehicle arrives at $\mathcal U(18{:}00, 21{:}30)$ and leaves at 07:30. Each day the arrival varies by
$\mathcal U\{-3..3\}$ intervals (±45 minutes) and the energy by a factor $\mathcal U(0.6, 1.4)$. The planner never
sees the day's values in advance.

**Rooftop solar:** 38 homes with 3 kWp each. Output is $0.78 \times 3 \times \text{GHI}_t/1000$, where GHI is the
real NASA POWER irradiance for the two districts.

### 2.5 What this construction does not prove

Copies of one meter are the same household on different days, so they are correlated. The diversity of a real
transformer, which is how much its homes' peaks fail to coincide, may therefore differ from this model's. The
10-transformer pilot measures it on real customers.

---

## Results of the proof

`py -3 tools/verify_synthetic_data.py --check` on run S300-28-balanced:

| Group | Checks | Result |
|---|---|---|
| A. Reproduction from seed 1729: sites, solar systems, weather, 806,400 demand values | 4 | identical; largest difference 0 |
| B1. Structure: counts, 28 homes per transformer, 24 transformers, 11 feeders, area ranges, EV share | 7 | pass |
| B2. Solar: sizing rule, PVWatts and Faiman recomputed, inverter clipping | 3 | pass, difference ≤ $10^{-16}$ |
| B3. Weather noise: AR(1) coefficients and innovation s.d. recovered | 3 | 0.9815, 0.0407, 0.9868 |
| B4. Demand: morning and evening peaks, plant load, distinct profiles | 4 | 07:30, 19:45, 11,633 kW, 300 |
| B5–B8. Prices, forecast bands, battery, energy conservation | 4 | pass |
| B9–B10. Network: kvar, kW with losses, kVA, transformer sizing, firm rating | 5 | 24 of 24 sizes match |
| C. DT #4417: 251 homes from 84 meters, uses per meter, day shifts, no scaling, EV and solar counts, dead days | 6 | pass; 32.3 % dead meter-days reported |

**Taken together:**
- **A** shows the stored town is exactly the output of the seeded generator.
- **B** shows that generator follows the equations above.
- **C** shows DT #4417 uses the real meters unscaled, with the reuse rule as stated.

Nothing in either dataset is a measurement of a real customer beyond the 84 public CEEW meters.
