"""
Per-transformer unit economics for DT #4417, driven by the year replay on real data (run_prototype.py).

Every input is tagged: [REPLAY] from the year replay, [PRICE] a public retail/listing price,
[ASSUME] a planning assumption to be replaced by pilot data, [REG] a regulatory figure (verify).
"""
from __future__ import annotations

KIT = {
    "ev_controller_rs": 1_000,        # [PRICE] Wipro 16A Wi-Fi smart plug with metering, Rs 899 retail (Smartprix) + GST margin
    "ac_controller_rs": 1_200,        # [ASSUME] Wi-Fi IR AC controller, retail Rs 1,000-1,500
    "pump_relay_rs": 900,             # [ASSUME] Wi-Fi/LoRa smart relay with contactor for a pump or geyser
    "edge_gateway_rs": 6_000,         # [ASSUME] lean DT edge gateway: 4G router + single-board computer running the
                                      #   local fallback rules (was a Rs 15,000 BOM estimate for a dedicated box)
    "install_rs_per_device": 100,     # [ASSUME] self-install for plug-in devices (EV smart plug, IR AC controller):
                                      #   WhatsApp video guide + courier and enrolment; a visit only on request (was Rs 400)
    "install_rs_visit": 400,          # [ASSUME] electrician visit, kept for hard-wired pump / geyser relays
    "enrol_owned_rs": 0,              # [ASSUME] case "devices already owned": the home's own connected device (an EV
                                      #   charger with OCPP or app control, a Wi-Fi AC, an existing smart plug or relay)
                                      #   is linked in the app with consent; no hardware, courier or visit
}
OPEX = {
    "cloud_support_rs_yr": 12_000,    # [DECK] software/ops per DT per year
    "ev_incentive_rs_month": 75,      # [ASSUME] paid to each enrolled EV owner (on top of any ToD saving)
    "ac_incentive_rs_month": 50,      # [ASSUME] paid to each enrolled AC home
}
VALUE = {
    "dt_upgrade_capex_rs": 3_50_000,  # [PRICE] 250 kVA oil-cooled DT listed Rs 2.53-3.60 lakh (IndiaMART) + works
    "deferral_rate": 0.10,            # [ASSUME] annual value of deferring that capex (cost of capital)
    "dfpo_rs_per_kw_yr": 2_000,       # [REG] MERC draft: Rs 0.20 crore/MW incentive/penalty; RERC final rules set no Rs/MW. Upside only
}
PRICING = {
    "saas_rs_per_dt_month": 3_000,    # [ASSUME] proposed price to the DISCOM
    "fee_after_kit_payback": True,    # [ASSUME] proposed term: SuryaSetu's share of the verified saving starts only once
                                      #   the DISCOM has recovered the kit, so its payback is the before-fee figure
}


def kit_cost(n_ev: int, n_ac: int, n_pump: int, owned: bool = False) -> dict:
    """One-off purchase for one transformer. owned=False: the homes' loads need connecting, so the DISCOM buys the
    connection devices from a vendor (to SuryaSetu's specification) as well as the data gateway.
    owned=True: the homes already have connected devices, so only the transformer's data gateway is bought.
    Incentives to enrolled homes are paid in both cases."""
    devices = n_ev + n_ac + n_pump
    if owned:
        capex = KIT["edge_gateway_rs"] + devices * KIT["enrol_owned_rs"]
    else:
        capex = (n_ev * KIT["ev_controller_rs"] + n_ac * KIT["ac_controller_rs"] + n_pump * KIT["pump_relay_rs"]
                 + KIT["edge_gateway_rs"] + (n_ev + n_ac) * KIT["install_rs_per_device"] + n_pump * KIT["install_rs_visit"])
    incent = 12 * (n_ev * OPEX["ev_incentive_rs_month"] + n_ac * OPEX["ac_incentive_rs_month"])
    return dict(devices=devices, n_ev=n_ev, n_ac=n_ac, n_pump=n_pump, capex_rs=capex, incentives_rs_yr=incent,
                devices_owned=owned)


def dt_economics(value_purchase_rs_yr: float, kit: dict, hours_above_100_base: float, max_loading_ss_pct: float,
                 relief_kw: float, deck_hardware_rs=1.2e5, software_rs_yr=12_000, tod_loss_rs_yr=0.0,
                 credit_rs_yr=0.0, fee_share=0.30) -> dict:
    """DISCOM view of one transformer, as one waterfall (red-team H6):

        gross purchase saving (real IEX prices) + upgrade deferral
      - ToD revenue the DISCOM gives up (households pay less on the use they shift)
      - no-loss credits paid to any home whose bill still rose
      = verified saving                      (what the M&V report certifies)
      - SuryaSetu's fee (fee_share of the verified saving)
      - incentives to enrolled households and cloud/support
      = DISCOM net per year

    Payback is shown on the kit capex both BEFORE and AFTER the fee. Deferral counts only where the uncontrolled
    DT is really overloaded (>= 2 h a year above nameplate) and SuryaSetu keeps it at or under nameplate."""
    overloaded = hours_above_100_base >= 2 and max_loading_ss_pct <= 100
    deferral = VALUE["dt_upgrade_capex_rs"] * VALUE["deferral_rate"] if overloaded else 0.0
    gross = value_purchase_rs_yr + deferral
    verified = gross - tod_loss_rs_yr - credit_rs_yr
    fee = max(verified, 0.0) * fee_share
    opex = software_rs_yr + kit["incentives_rs_yr"]
    net_before = verified - opex
    net_after = verified - fee - opex
    pb = lambda capex, net: capex / net * 12 if net > 0 else None
    return dict(
        value_purchase_rs_yr=value_purchase_rs_yr, value_deferral_rs_yr=deferral,
        value_dfpo_upside_rs_yr=relief_kw * VALUE["dfpo_rs_per_kw_yr"], value_core_rs_yr=gross,
        gross_rs_yr=gross, tod_loss_rs_yr=tod_loss_rs_yr, credit_rs_yr=credit_rs_yr, verified_saving_rs_yr=verified,
        fee_share=fee_share, fee_rs_yr=fee, kit=kit, opex_rs_yr=opex,
        discom_net_before_fee_rs_yr=net_before, discom_net_rs_yr=net_after,
        payback_months_bottom_up=pb(kit["capex_rs"], net_before),
        payback_months_after_fee=pb(kit["capex_rs"], net_after),
        payback_months_headline=pb(kit["capex_rs"], net_before if PRICING["fee_after_kit_payback"] else net_after),
        fee_after_kit_payback=PRICING["fee_after_kit_payback"],
        payback_months_deck_kit=pb(deck_hardware_rs, value_purchase_rs_yr - software_rs_yr),
        saas_rs_yr=PRICING["saas_rs_per_dt_month"] * 12,
    )


def unit_economics(run: dict, n_ev: int, n_ac: int, rating_kva: float, pf=0.8, control_ac=True):
    devices = n_ev + (n_ac if control_ac else 0)
    capex = (n_ev * KIT["ev_controller_rs"] + (n_ac * KIT["ac_controller_rs"] if control_ac else 0)
             + KIT["edge_gateway_rs"] + devices * KIT["install_rs_per_device"])
    incent = 12 * (n_ev * OPEX["ev_incentive_rs_month"] + (n_ac * OPEX["ac_incentive_rs_month"] if control_ac else 0))
    opex = OPEX["cloud_support_rs_yr"] + incent
    purchase = run["purchase_saving_rs_per_150home_dt_yr"]
    # deferral counts only where the uncontrolled DT is genuinely overloaded (>= 2 h a year above nameplate)
    overloaded = run.get("hours_above_100_base", 0) >= 2 and run["max_loading_ss_pct"] <= 100
    deferral = VALUE["dt_upgrade_capex_rs"] * VALUE["deferral_rate"] if overloaded else 0.0
    relief_kw = (run["max_loading_base_pct"] - run["max_loading_ss_pct"]) / 100 * rating_kva * pf
    dfpo = relief_kw * VALUE["dfpo_rs_per_kw_yr"]
    value_core = purchase + deferral
    saas = PRICING["saas_rs_per_dt_month"] * 12
    return dict(
        devices=devices, capex_rs=capex, opex_rs_yr=opex, incentives_rs_yr=incent,
        value_purchase_rs_yr=purchase, value_deferral_rs_yr=deferral, value_dfpo_upside_rs_yr=dfpo,
        relief_kw=relief_kw, value_core_rs_yr=value_core,
        discom_net_rs_yr=value_core - opex,
        discom_payback_months=capex / max(value_core - opex, 1) * 12 if value_core > opex else None,
        saas_rs_yr=saas, discom_net_after_saas_rs_yr=value_core - incent - saas,
        startup_gross_margin_pct=(saas - OPEX["cloud_support_rs_yr"]) / saas * 100,
    )
