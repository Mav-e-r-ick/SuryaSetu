"""
Integration architecture: one contract per connector type, and labelled adapters behind it.

Nothing here talks to a real utility system, OEM cloud or physical device. Each adapter states what it is:
  PROTOCOL ENCODER   builds / parses the real message format (DLMS/COSEM A-XDR, OCPP 1.6J JSON, OpenADR 2.0b XML)
                     using the repository's existing modules; no device or server on the other end
  MOCK               same input / output contract as the intended integration, synthetic responses
  REAL DATA FILE     reads a real public dataset from disk (NASA POWER weather, CEEW meters)

Every adapter reports health (status, last success, error) so the platform can fall back: a meter that stops
reporting -> estimated profile (flagged ESTIMATED, confidence low); an unreachable controller -> recommendation-only;
no weather feed -> persistence of yesterday's weather; OpenADR VTN unreachable -> event refused and reported.
"""
from __future__ import annotations

import datetime as dt
import json
import time

import numpy as np
import pandas as pd

CONTRACTS = {
    "dlms_meter": dict(direction="read", payload="96 x (clock, import kWh, export kWh, voltage) per day",
                       standard="IS 15959 / IS 16444 (DLMS/COSEM block load profile, OBIS 1.0.99.1.0.255)",
                       fallback="estimated profile from the meter's own history, flagged ESTIMATED"),
    "inverter_api": dict(direction="read/write", payload="AC power, daily yield, status; battery mode where supported",
                         standard="vendor REST or SunSpec Modbus models (to be confirmed per OEM)",
                         fallback="PV treated as the irradiance model; no inverter commands"),
    "bms": dict(direction="read/write", payload="zone temperatures, setpoints, equipment status",
                standard="BACnet/IP or Modbus TCP via the building's BMS", fallback="recommendation-only"),
    "ocpp_charger": dict(direction="write", payload="SetChargingProfile.req (TxDefaultProfile, absolute schedule, W)",
                         standard="OCPP 1.6J smart charging", fallback="charger default (charge on plug-in)"),
    "relay": dict(direction="write", payload="on/off window per 15-min block; one-tap override reply",
                  standard="MQTT to the ESP32 relay firmware (firmware/relay_esp32)", fallback="local safe rules"),
    "modbus": dict(direction="read/write", payload="holding / input registers per the device map",
                   standard="Modbus RTU/TCP", fallback="recommendation-only"),
    "openadr": dict(direction="read/write", payload="oadrDistributeEvent, oadrUpdateReport, oadrRegisterReport",
                    standard="OpenADR 2.0b (VEN role)", fallback="event declined, reason reported"),
    "weather": dict(direction="read", payload="hourly GHI and temperature", standard="NASA POWER (archive)",
                    fallback="persistence of yesterday's weather"),
    "csv_upload": dict(direction="read", payload="timestamp,value (kW or kWh, register or interval)",
                       standard="CSV / Excel upload", fallback="reject file with the quality report"),
    "manual": dict(direction="read", payload="typed readings / bills", standard="web form", fallback="none"),
}


class Adapter:
    kind = "base"
    label = "MOCK"

    def __init__(self):
        self.status, self.last_ok, self.error = "online", None, None

    def _ok(self):
        self.status, self.last_ok, self.error = "online", time.time(), None

    def _fail(self, e):
        self.status, self.error = "error", str(e)

    def health(self) -> dict:
        return dict(kind=self.kind, label=self.label, status=self.status, last_ok=self.last_ok, error=self.error,
                    contract=CONTRACTS.get(self.kind), fallback=CONTRACTS.get(self.kind, {}).get("fallback"))


class DLMSMeterAdapter(Adapter):
    """PROTOCOL ENCODER: serves a day as an IS 16444-style block load profile (GET.response PDU) and decodes it."""
    kind, label = "dlms_meter", "PROTOCOL ENCODER (simulated meter)"

    def read_day(self, meter_id: str, date, kw, drop_blocks=()) -> dict:
        from ..dlms import MeterSim, quality, read_profile
        try:
            m = MeterSim(meter_id, pd.Timestamp(date), np.asarray(kw, float), drop_blocks=tuple(drop_blocks))
            pdu = m.read()
            df = read_profile(pdu, pd.Timestamp(date))
            self._ok()
            return dict(pdu_bytes=len(pdu), pdu_hex_head=pdu[:24].hex(), readings=len(df), quality=quality(df))
        except Exception as e:                       # malformed PDU, missing data
            self._fail(e)
            return dict(error=str(e), fallback=CONTRACTS[self.kind]["fallback"])


class OCPPAdapter(Adapter):
    kind, label = "ocpp_charger", "PROTOCOL ENCODER (no central system / charger attached)"

    def set_profile(self, charger_id: str, start_block: int, kw: list[float], date: str) -> dict:
        start = pd.Timestamp(date) + pd.Timedelta(minutes=15 * start_block)
        periods = [dict(startPeriod=int(i * 900), limit=round(float(k) * 1000, 1)) for i, k in enumerate(kw)]
        msg = [2, f"msg-{int(time.time())}", "SetChargingProfile",
               dict(connectorId=1, csChargingProfiles=dict(chargingProfileId=1, stackLevel=0,
                                                           chargingProfilePurpose="TxDefaultProfile",
                                                           chargingProfileKind="Absolute",
                                                           chargingSchedule=dict(chargingRateUnit="W",
                                                                                 startSchedule=start.isoformat(),
                                                                                 chargingSchedulePeriod=periods)))]
        self._ok()
        return dict(charger=charger_id, ocpp_message=msg)


class OpenADRAdapter(Adapter):
    kind, label = "openadr", "PROTOCOL ENCODER (no VTN attached; informational, not market qualification)"

    def event(self, resource: str, date: str, start_block: int, kw: list[float]) -> str:
        from ..openadr import distribute_event
        s = dt.datetime.fromisoformat(str(pd.Timestamp(date) + pd.Timedelta(minutes=15 * start_block)))
        self._ok()
        return distribute_event("SURYASETU-VEN-DEMO", resource, s, [float(x) for x in kw])

    def report(self, resource: str, date: str, start_block: int, kw: list[float]) -> str:
        from ..openadr import update_report
        s = dt.datetime.fromisoformat(str(pd.Timestamp(date) + pd.Timedelta(minutes=15 * start_block)))
        self._ok()
        return update_report("SURYASETU-VEN-DEMO", resource, s, [float(x) for x in kw])


class InverterMock(Adapter):
    kind, label = "inverter_api", "MOCK"

    def read(self, kwp: float, pv_kw: float) -> dict:
        self._ok()
        return dict(ac_power_w=round(pv_kw * 1000), rated_w=round(kwp * 1000), state="MPPT", source="MOCK")


class ModbusMock(Adapter):
    kind, label = "modbus", "MOCK"
    REGISTERS = {40001: "run_command", 40002: "power_limit_pct", 30001: "active_power_w", 30002: "status"}

    def read(self, unit_id: int, register: int) -> dict:
        if register not in self.REGISTERS:
            self._fail(f"illegal data address {register}")
            return dict(exception="ILLEGAL DATA ADDRESS (0x02)")
        self._ok()
        return dict(unit=unit_id, register=register, name=self.REGISTERS[register], value=0, source="MOCK")


class WeatherAdapter(Adapter):
    kind, label = "weather", "REAL DATA FILE (NASA POWER archive)"

    def day(self, city: str, date) -> dict:
        from ..realdata import weather
        try:
            w = weather(city, pd.Timestamp(date).year).loc[str(pd.Timestamp(date).date())]
            self._ok()
            return dict(ghi=w["ghi"].round(1).tolist(), temp_c=w["temp_air"].round(2).tolist())
        except Exception as e:
            self._fail(e)
            return dict(error=str(e), fallback=CONTRACTS[self.kind]["fallback"])


def registry() -> dict:
    return {k: dict(contract=v, adapter={"dlms_meter": DLMSMeterAdapter, "ocpp_charger": OCPPAdapter,
                                         "openadr": OpenADRAdapter, "inverter_api": InverterMock,
                                         "modbus": ModbusMock, "weather": WeatherAdapter}.get(k, Adapter)().health())
            for k, v in CONTRACTS.items()}
