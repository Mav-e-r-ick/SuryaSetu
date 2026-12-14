"""
Customer adoption, incentives and the campaign workspace (aggregate only; no personal data, rankings or social proof).

Programme design uses STP segmentation, COM-B, EAST and the 7Ps of service marketing as design checklists. They are
frameworks, not evidence: no response rate, uptake or behavioural effect is claimed for any of them. Observed
programme data (opt-in, delivery, complaints, A/B results) are NOT AVAILABLE; the workspace defines what would be
measured and how, and fills only the funnel stages the model actually produces.

Incentives follow verified delivery against a meter-based baseline. The programme budget can never exceed the net
system value:
    net system value = verified cost reduction - programme operating cost - losses - transaction costs - other costs
"SuryaSetu Flex Credits" are programme points redeemable as bill credit. They are not Carbon Credit Certificates
(CCTS), Renewable Energy Certificates, Green Credits or offsets, and are not tradable.
"""
from __future__ import annotations

SEGMENTS = [
    dict(id="HH", group="Households", loads="Water pumps, geysers, EV charging, AC pre-cooling",
         target="Homes with at least one controllable appliance and a smart meter",
         positioning="Lower bill and less evening stress on the neighbourhood transformer, with comfort kept",
         programme="Opt-in appliance scheduling with an app or SMS confirmation; override at any time"),
    dict(id="COM", group="Commercial", loads="HVAC pre-cooling, refrigeration set-point windows, pumping",
         target="Offices, retail and cold rooms with a building-management system or programmable controls",
         positioning="Lower ToD charges with documented comfort and product-temperature limits",
         programme="Day-ahead schedule recommendation; facility manager confirms; delivered-capacity payment"),
    dict(id="IND", group="Industry", loads="Auxiliaries, compressed air, batch processes, process storage",
         target="HT consumers with shiftable auxiliaries or buffer storage",
         positioning="Lower energy cost without production loss; schedule fits the shift plan",
         programme="Bilateral flexibility agreement; availability and delivery paid separately"),
    dict(id="HOS", group="Hospitals", loads="Non-clinical only: chilled water storage, laundry, water pumping",
         target="Hospitals with thermal or water storage",
         positioning="Lower cost on non-clinical services; clinical and critical loads are protected and never "
                     "scheduled", programme="Facility-engineer confirmation; critical loads hard-excluded in the model"),
]

COM_B = {
    "Households": dict(capability="Knows which appliance can move and when; one-tap instructions",
                       opportunity="Smart meter, controller or app; appliance actually available on the day",
                       motivation="Bill credit, comfort guarantee, neighbourhood reliability"),
    "Commercial": dict(capability="BMS or timer skills on site; clear set-point limits",
                       opportunity="Controls that accept a schedule; staff present at confirmation time",
                       motivation="ToD savings, delivered-capacity payment, ESG reporting of timing"),
    "Industry": dict(capability="Production planner can fit the schedule",
                     opportunity="Buffer storage, interruptible auxiliaries",
                     motivation="Energy-cost reduction, availability payment"),
    "Hospitals": dict(capability="Facility engineer identifies non-clinical storage loads",
                      opportunity="Thermal / water storage with margin",
                      motivation="Cost reduction with zero clinical risk"),
}

EAST = dict(
    easy="Default schedule pre-filled; one tap to accept or decline; automatic return to normal",
    attractive="Show the participant's own verified credit; plain bill language",
    social="Aggregate, anonymous neighbourhood totals only (e.g. kWh moved on this feeder). No rankings of "
           "individuals, no invented social proof",
    timely="Day-ahead notice with a same-day reminder; no messages at night")

SEVEN_PS = dict(
    product="Scheduling service with comfort and process limits", price="No fee; credits per verified kWh",
    place="DISCOM app, SMS, IVR, BMS integration for C&I", promotion="Bill inserts and DT-level meetings; truthful "
    "messages only", people="Trained call-centre and field staff", process="Enrol -> confirm -> deliver -> verify -> "
    "credit; cancel any time", physical_evidence="Monthly statement of verified kWh and credits")

ETHICS = [
    "Informed consent before enrolment; withdrawal at any time without penalty",
    "No penalty or charge for declining an event",
    "No manipulation: no false urgency, no guilt messaging, no fake social proof, no personal rankings",
    "CO2 statements only where the method supports them (time-specific grid intensity, labelled as an estimate)",
    "Critical and clinical loads are excluded, not just discouraged",
    "Aggregate data only on this page; no household series",
]

MESSAGES = [
    dict(type="A", theme="Financial", text="Running your pump between 11:00 and 14:00 tomorrow is expected to lower "
                                           "your bill. You will receive credit only for verified kWh moved."),
    dict(type="B", theme="Renewable", text="Your pump was scheduled during a period with higher renewable availability."),
    dict(type="C", theme="Neighbourhood reliability", text="Moving evening use helps keep your local transformer "
                                                            "within its limit between 18:00 and 23:00."),
    dict(type="D", theme="Convenience", text="Tap once to accept tomorrow's schedule. You can change it at any time."),
]
NOT_ALLOWED = ["'You are polluting the planet'", "'Your neighbours are doing better than you'",
               "'Earn carbon credits'", "'Offset your emissions'", "Any CO2 figure without a stated method"]

AB_TESTS = [
    dict(id="AB1", compare="Bill message (A) vs environment message (B)", unit="household, randomised",
         primary="verified kWh per notified household"),
    dict(id="AB2", compare="Individual vs community framing", unit="DT cluster, randomised",
         primary="opt-in rate; verified kWh"),
    dict(id="AB3", compare="Day-ahead vs just-in-time notification", unit="household", primary="event acceptance; "
         "delivery given acceptance"),
    dict(id="AB4", compare="One-tap vs detailed instructions", unit="household", primary="acceptance; complaints"),
    dict(id="AB5", compare="Reward levels (configured)", unit="household", primary="cost per verified kWh; net value"),
]
AB_METRICS = ["message delivery", "opt-in", "confirmation", "actual delivery", "verified kW", "verified kWh",
              "opt-out", "repeat participation", "complaints", "comfort reports", "cost per verified kWh",
              "net value"]
AB_STATUS = "NOT AVAILABLE — no field programme has run; results will appear only from real trials"

FUNNEL = ["Eligible", "Informed", "Interested", "Opted in", "Event notified", "Event accepted", "Equipment available",
          "Schedule recommended", "Delivery verified", "Reward calculated", "Repeat participation"]

INCENTIVE_DEFAULT = dict(
    delivery_reward_rs_per_verified_kwh=2.0,     # verified event reward (ASSUMED SCENARIO; user-configurable)
    availability_rs_per_kw_day=0.0,              # C&I availability payment, kept separate from delivery
    repeat_bonus_pct=0.0,                        # bonus on delivery reward for repeat participants
    shared_savings_pct=0.0,                      # share of remaining net value returned to customers
    transaction_rs_per_verified_kwh=0.30,        # M&V, settlement, payment processing
    other_costs_rs_day=0.0,
    max_customer_share_of_net_value=0.60,        # budget cap as share of net system value
)
INCENTIVE_LABEL = ("ASSUMED SCENARIO parameters (configurable). Benchmark for context only: TPDDL behavioural DR paid "
                   "about Rs 5 per kWh (REAL — INDUSTRY BENCHMARK, not re-verified).")


def incentive_params(params=None):
    p = dict(INCENTIVE_DEFAULT)
    for k, v in (params or {}).items():
        if k not in p:
            raise ValueError(f"unknown incentive parameter '{k}'")
        v = float(v)
        if v < 0 or (k.endswith("pct") and v > 100) or (k == "max_customer_share_of_net_value" and v > 1):
            raise ValueError(f"{k} out of range")
        p[k] = v
    return p


def budget(scenario, programme_rs_day, enrolled_kw, params=None, losses_rs=0.0, bess_only_rs=0.0,
           network_change_kwh=0.0):
    """Budget for one non-delivery scenario row (ledger.non_delivery). Value counts verified delivery only."""
    p = incentive_params(params)
    er = scenario["evening_reduction_kwh"]
    delivered, verified = max(er["delivered"], 0.0), max(er["verified"], 0.0)
    # value attributable to customers: scenario benefit minus what BESS-1 alone delivers (zero customer response)
    benefit = scenario["procurement"]["benefit_vs_baseline_rs"] - bess_only_rs
    vshare = min(1.0, verified / delivered) if delivered > 1e-9 else 0.0
    verified_value = benefit * vshare
    transaction = p["transaction_rs_per_verified_kwh"] * verified
    net_value = verified_value - programme_rs_day - losses_rs - transaction - p["other_costs_rs_day"]
    cap = max(0.0, net_value * p["max_customer_share_of_net_value"])
    delivery_pay = verified * p["delivery_reward_rs_per_verified_kwh"] * (1 + p["repeat_bonus_pct"] / 100.0)
    availability_pay = enrolled_kw * p["availability_rs_per_kw_day"]
    shared = max(0.0, net_value - delivery_pay - availability_pay) * p["shared_savings_pct"] / 100.0
    requested = delivery_pay + availability_pay + shared
    paid = min(requested, cap)
    scale = paid / requested if requested > 1e-9 else 1.0
    kw = verified / 5.0
    return dict(
        params=p, label=INCENTIVE_LABEL, scenario=scenario["code"],
        verified_kwh=verified, delivered_kwh=delivered, unverified_kwh=delivered - verified, verified_kw_avg=kw,
        modelled_cost_reduction_rs=benefit, bess_only_rs=bess_only_rs, verified_value_rs=verified_value,
        attribution="customer-attributable value = scenario market-position benefit - benefit with zero customer "
                    "response (BESS-1 only); BESS value is never paid to customers",
        costs=dict(programme_operating_rs=programme_rs_day, losses_rs=losses_rs, transaction_rs=transaction,
                   other_rs=p["other_costs_rs_day"]),
        net_system_value_rs=net_value, budget_cap_rs=cap,
        payments=dict(delivery_rs=delivery_pay * scale, availability_rs=availability_pay * scale,
                      shared_savings_rs=shared * scale, requested_rs=requested, paid_rs=paid,
                      pro_rata_factor=scale),
        cost_per_verified_kwh_rs=(paid / verified) if verified > 1e-9 else None,
        cost_per_verified_kw_rs=(paid / kw) if kw > 1e-9 else None,
        net_remaining_benefit_rs=net_value - paid,
        rule="Budget never exceeds the net system value; with no verified delivery nothing is paid.",
        value_scope="Net system value here is the net MARKET-POSITION value: network costs are NOT COMPUTED.",
        losses_note="Losses (BESS round-trip, network) are inside the market position; no separate loss cost is "
                    "deducted" if losses_rs == 0 else "explicit loss cost deducted",
        network_flag=(f"Network overload worse than unmanaged by {network_change_kwh:.1f} kWh in this scenario; "
                      "its cost is NOT COMPUTED, so the net value overstates system value.")
        if network_change_kwh > 0.05 else None,
        evidence="MODELLED on a synthetic day; 'verified' means meter-verifiable in the scenario, not field-verified",
        points="SuryaSetu Flex Credits are programme points (bill credit). They are not CCC, REC, Green Credits or "
               "offsets and are not tradable.")


def funnel(engine_out, scenario):
    """Only stages the model produces carry numbers; the rest are NOT AVAILABLE (field data)."""
    res = engine_out["segments"]["residential"]["participation"] if isinstance(
        engine_out["segments"].get("residential"), dict) else {}
    elig, enrolled = res.get("eligible_homes"), res.get("enrolled_homes")
    er = scenario["evening_reduction_kwh"]
    conf = er["confirmed"] / er["recommended"] if er["recommended"] > 1e-9 else None
    ver = er["verified"] / er["recommended"] if er["recommended"] > 1e-9 else None
    vals = {"Eligible": (elig, "homes with a controllable appliance (synthetic city)", "SYNTHETIC / ASSUMED"),
            "Opted in": (enrolled, "homes enrolled by the participation setting", "ASSUMED SCENARIO"),
            "Event accepted": (conf, "share of recommended evening reduction confirmed (scenario)", "ASSUMED SCENARIO"),
            "Schedule recommended": (1.0, "optimised schedule issued for every enrolled device", "MODELLED"),
            "Delivery verified": (ver, "share of recommended evening reduction delivered and verified (scenario)",
                                  "ASSUMED SCENARIO")}
    return [dict(stage=s, value=vals[s][0], meaning=vals[s][1], label=vals[s][2]) if s in vals
            else dict(stage=s, value=None, meaning="needs field programme data", label="NOT AVAILABLE") for s in FUNNEL]


def content():
    return dict(segments=SEGMENTS, com_b=COM_B, east=EAST, seven_ps=SEVEN_PS, ethics=ETHICS, messages=MESSAGES,
                not_allowed=NOT_ALLOWED, ab_tests=AB_TESTS, ab_metrics=AB_METRICS, ab_status=AB_STATUS, funnel=FUNNEL,
                incentive_default=INCENTIVE_DEFAULT, incentive_label=INCENTIVE_LABEL,
                carbon_method=dict(
                    allowed="Time-specific estimate from the Grid-India 15-min generation mix (average, NOT marginal) "
                            "and the CEA average factor, both labelled as estimates",
                    not_allowed="Marginal / avoided-emission claims, offsets, tradable credits, G-DAM purchases "
                                "counted as avoided emissions"))
