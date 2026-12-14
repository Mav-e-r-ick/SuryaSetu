"""
SuryaSetu prototype configuration.

Every number here is tagged with where it comes from:
  [DECK]   stated in SuryaSetu_YuvaYodha_2026.pptx or the YouNoodle description
  [STD]    a published standard (IEC 60076-7, MoP ToD Rules 2023)
  [ASSUME] a modelling assumption for the digital twin; change it and re-run
"""
from dataclasses import dataclass, field

BLOCKS = 96            # 15-minute blocks per day                         [DECK] "96 daily blocks"
DT_H = 0.25            # hours per block


def hhmm(block: int) -> str:
    m = int(block) * 15
    return f"{(m // 60) % 24:02d}:{m % 60:02d}"


def block_of(hh: int, mm: int = 0) -> int:
    return (hh * 60 + mm) // 15


@dataclass
class TransformerCfg:
    dt_id: str = "DT #4417"            # [DECK] slide 6
    rating_kva: float = 250.0          # [DECK] slide 9
    power_factor: float = 0.80         # [ASSUME] typical evening residential LT pf
    # IEC 60076-7 thermal parameters, ONAN distribution transformer (Table 5 of the standard)  [STD]
    theta_or: float = 55.0             # top-oil rise at rated load, K
    hgr: float = 23.0                  # hot-spot-to-top-oil gradient at rated load, K
    R: float = 5.0                     # ratio of load losses to no-load losses
    x: float = 0.8                     # oil exponent
    y: float = 1.6                     # winding exponent
    k11: float = 1.0
    k21: float = 1.0
    k22: float = 2.0
    tau_o_min: float = 180.0           # oil time constant
    tau_w_min: float = 4.0             # winding time constant
    # Economic value of insulation life (used to weight ageing in the optimiser)
    replacement_cost_rs: float = 4.0e5  # [ASSUME] DT replacement + failure/outage cost
    normal_life_h: float = 180_000.0    # [STD] ~20.5 years at V = 1


@dataclass
class TariffCfg:
    # Household ToD tariff, Electricity (Rights of Consumers) Amendment Rules 2023: [DECK][STD]
    # solar hours cheaper, peak dearer. The deck quotes households 10-20% savings.
    normal_rs_kwh: float = 6.50        # [ASSUME] domestic energy charge, Jaipur-like
    solar_discount: float = 0.20       # [STD] solar hours >= 20% cheaper
    peak_premium: float = 0.10         # [STD] peak >= 10% dearer for domestic
    solar_hours: tuple = (9, 17)       # [ASSUME] 09:00-17:00 solar window
    peak_hours: tuple = (18, 23)       # [DECK] "6-11 PM peak"
    conservative_spread_rs: float = 5.0  # [DECK] slide 9 footer, used for headline savings


@dataclass
class FleetCfg:
    homes: int = 150                   # [DECK]
    seed: int = 4417
    # appliance ownership shares, [ASSUME] calibrated so that baseline shiftable evening load
    # is ~0.3 kW/home over a 2.45 h window, the deck's slide 9 assumption [DECK]
    p_pump: float = 0.72
    p_geyser: float = 0.30
    p_inverter: float = 0.45
    p_ev: float = 0.10
    p_ac: float = 0.15
    p_rooftop: float = 0.15            # rooftop-solar homes on this DT (PM Surya Ghar)
    rooftop_kwp: float = 3.0
    base_mult: float = 0.845            # [ASSUME] calibrated so the reference hot day peaks at 92% of 250 kVA [DECK]


@dataclass
class OptimiserCfg:
    loading_soft_cap: float = 0.70     # [ASSUME] plan to 70% so that forecast error still lands under 80% (CEA 80% guidance)
    loading_hard_cap: float = 1.00     # never plan above nameplate
    w_overload_rs_per_kwh: float = 25.0  # [ASSUME] penalty per kWh above the soft cap
    w_reverse_rs_per_kwh: float = 1.0  # [ASSUME] small penalty on reverse power flow at noon
    w_ramp_rs_per_kw: float = 0.6        # [ASSUME] discourages synchronised switching (midday rebound spikes)
    w_household_bill: float = 1.0       # weight on each household's ToD bill, so shifting never targets dearer hours
    w_comfort_rs: float = 200.0        # penalty per unit of comfort slack (should be ~0 in solutions)
    w_warm_rs_per_kwh_block: float = 1.0  # real-meter ACs: price per kWh-electric per 15 min that a room sits inside its 1 K comfort band (~Rs 0.9 per K-hour), so the band is used where the DT needs it, not to save energy
    precool_floor_c: float = 23.0      # AC may pre-cool down to this
    replan_every_blocks: int = 1       # [DECK] "rolling-horizon optimiser every 15 min"


@dataclass
class BatteryCfg:                       # [DECK] "optional shared battery at the DT"
    enabled: bool = False
    kwh: float = 50.0
    kw: float = 25.0
    eta: float = 0.92
    soc0: float = 0.5


@dataclass
class Config:
    dt: TransformerCfg = field(default_factory=TransformerCfg)
    tariff: TariffCfg = field(default_factory=TariffCfg)
    fleet: FleetCfg = field(default_factory=FleetCfg)
    opt: OptimiserCfg = field(default_factory=OptimiserCfg)
    battery: BatteryCfg = field(default_factory=BatteryCfg)
    hardware_rs: float = 1.2e5          # [DECK] per transformer
    software_rs_yr: float = 12_000      # [DECK]
    days_per_year: int = 300            # [DECK]
    grid_ef_t_per_mwh: float = 0.92     # [DECK] Ember factor, upper bound
