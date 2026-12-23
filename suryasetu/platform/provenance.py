"""V2 data-provenance classes. Every stored or displayed value maps to exactly one class.

The V1 labels (MEASURED, ESTIMATED, MODELLED, ASSUMED, SIMULATED, MOCK, USER_ENTERED) remain in storage for
backwards compatibility; `classify` maps them, with the context, to the V2 class shown in the interface.
"""
from __future__ import annotations

CLASSES = {
    "REAL_MEASURED": "Interval data from a real meter or device (e.g. the 84 CEEW 2020 smart meters, or a customer's "
                     "own uploaded meter export)",
    "REAL_PUBLIC_AGGREGATE": "Published aggregate statistics (IEX DAM hourly means, CEA emission factors)",
    "REAL_WEATHER": "Historical weather observations / reanalysis (NASA POWER)",
    "WEATHER_FORECAST": "Weather used as a forecast (here: persistence of yesterday's observed weather)",
    "MODELLED_PHYSICAL": "Physics model output (PV from irradiance, thermal RC models, IEC 60076-7, MILP schedules)",
    "MODELLED_STATISTICAL": "Statistical forecast (demand baselines, LightGBM quantiles)",
    "SCALED_REAL": "Real data re-used or scaled (150 homes built from 84 meters; the 150-home average history)",
    "SYNTHETIC": "Generated for the demonstration (C&I equipment histories, injected surprises, demo MDMS file)",
    "ASSUMED": "Parameter without a measured source (illustrative tariffs, costs, incentives, behaviour script)",
    "SIMULATED": "Outcome of a simulated process (device execution, delivery, M&V 'actual' day)",
    "MOCK": "Integration adapter with the real contract but no live endpoint",
    "REPORTED": "Taken from a published secondary or DISCOM source and not verified against the primary order",
}

_LEGACY = {"MEASURED": "REAL_MEASURED", "MODELLED": "MODELLED_PHYSICAL", "ASSUMED": "ASSUMED",
           "SIMULATED": "SIMULATED", "MOCK": "MOCK", "USER_ENTERED": "ASSUMED", "REPORTED": "REPORTED"}


def classify(legacy: str, context: str = "") -> str:
    """Map a V1 label plus context to a V2 class."""
    c = (context or "").lower()
    if legacy == "ESTIMATED":
        return "SCALED_REAL" if "average" in c or "scaled" in c else "SYNTHETIC" if "modelled" in c else "ASSUMED"
    if legacy == "MODELLED" and ("forecast" in c or "statistical" in c):
        return "MODELLED_STATISTICAL"
    if legacy == "MEASURED" and "weather" in c:
        return "REAL_WEATHER"
    return _LEGACY.get(legacy, legacy if legacy in CLASSES else "ASSUMED")


def catalogue() -> dict:
    return dict(classes=CLASSES, legacy_map=_LEGACY,
                rule="Never display a simulated or synthetic value as live electricity data; never substitute "
                     "synthetic readings for missing real data without flagging them.")
