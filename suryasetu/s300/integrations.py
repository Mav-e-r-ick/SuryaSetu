"""
Integration Centre for the Surya Nagar 300 demonstrator. Honest statuses only:

  CONNECTED · LOCAL DATASET        the Surya300 package, read-only on this computer
  SANDBOX ROUND TRIP               a real protocol encoder/decoder from this repository run now on Surya300 data;
                                   no device, head-end, central system or VTN is attached
  MOCK                             same contract, synthetic response
  EXTERNAL FEED (check)            an HTTP feed used only when this computer is online (day-ahead weather)
  DESIGN ONLY                      interface specified, not implemented
Nothing here sends a command to equipment. No utility, SLDC or vendor system is connected.
"""
from __future__ import annotations

import datetime as dt
import time

import numpy as np

from . import dayahead as DA
from . import provider as PR
from . import service as SV

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def _now():
    return dt.datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")


def centre(date: str = "2026-03-26") -> dict:
    from ..platform.integrations import DLMSMeterAdapter, ModbusMock, OCPPAdapter, OpenADRAdapter, InverterMock
    P = PR.get()
    run = SV.active()
    M = run.model
    k = M.dates.index(date)
    rows = slice(k * 96, (k + 1) * 96)
    out = []

    def add(**x):
        x.setdefault("control", "No physical control: read or encode only")
        out.append(x)

    st = P.status()
    add(id="surya300", group="Data foundation", system="Surya300 data package (DuckDB / Parquet)", protocol="DuckDB SQL, Parquet",
        consumes="—", produces="site, network, interval, scenario and finance tables", direction="read only",
        status="CONNECTED · LOCAL DATASET", last_update=_now(),
        evidence=f"{st['meter_rows']:,} meter rows · manifest integrity {st['integrity'].get('state')} · read-only connection")
    # AMI: DLMS/COSEM block load profile round trip on a Surya300 meter day
    j = M.pos["SITE-001"]
    t0 = time.time()
    a = DLMSMeterAdapter().read_day(M.S.meter_id.iloc[j], date, M.A["load"][rows, j])
    add(id="ami_dlms", group="AMI smart metering", system="Smart meter → HES → MDMS (block load profile)",
        protocol="DLMS/COSEM (IS 15959 / IS 16444), OBIS 1.0.99.1.0.255", consumes="—",
        produces="15-minute import/export blocks with quality flags", direction="meter → SuryaSetu (read)",
        status="SANDBOX ROUND TRIP" if "error" not in a else "ERROR", last_update=_now(),
        evidence=(f"{M.S.meter_id.iloc[j]} {date}: {a.get('readings')} blocks encoded ({a.get('pdu_bytes')} bytes A-XDR) and decoded; "
                  f"quality check: {a.get('quality', {}).get('blocks')} blocks, {a.get('quality', {}).get('missing')} missing, "
                  f"in {time.time() - t0:.2f} s. No meter, HES or MDMS attached."
                  if "error" not in a else a["error"]))
    add(id="mdms", group="AMI smart metering", system="DISCOM MDMS export (authorised)", protocol="IEC 61968-9 / CIM-style REST or SFTP batch",
        consumes="—", produces="validated interval data (VEE status)", direction="MDMS → SuryaSetu (read)", status="DESIGN ONLY",
        last_update=None, evidence="Contract defined in suryasetu/platform/ami.py (demonstration mode uses local files on the earlier "
                                   "platform). Surya Nagar 300 uses the dataset instead.")
    # OCPP: SetChargingProfile for an EV whose job is scheduled in the active run
    ev = [i for i in range(M.N) if "EV" in str(M.job_name[i]) and run.sched["done"][k, i]]
    if ev:
        i = ev[0]
        h = int(run.sched["hour"][k, i]) if run.sched["hour"][k, i] >= 0 else int(M.baseline_hour[i])
        msg = OCPPAdapter().set_profile(f"CP-{M.sid[i]}", h * 4, [float(M.shift[i])] * int(M.duty[i]), date)
        ev_txt = f"SetChargingProfile for {M.sid[i]} ({M.shift[i]:g} kW from {h:02d}:00, scheduled in run {run.run_id}) built: " \
                 f"{len(msg['ocpp_message'][3]['csChargingProfiles']['chargingSchedule']['chargingSchedulePeriod'])} periods. Not sent."
    else:
        ev_txt = "No EV job scheduled on this date in the active run; encoder idle."
    add(id="ocpp", group="EV charging", system="EV chargers (charge point management system)", protocol="OCPP 1.6J SetChargingProfile (TxDefaultProfile)",
        consumes="session state, meter values", produces="charging power limits per period", direction="SuryaSetu → CPMS (would write)",
        status="SANDBOX ROUND TRIP", last_update=_now(), evidence=ev_txt)
    # OpenADR event from the bank's simulated delivered flexibility
    bi = run.node_ids.index("BANK-001")
    kw = run.node["delivered_kw"][rows, bi]
    xml = OpenADRAdapter().event("BANK-001", date, 68, [float(x) for x in kw[68:88]])
    add(id="openadr", group="Demand response", system="DISCOM / SLDC demand-response server (VTN)", protocol="OpenADR 2.0b (oadrDistributeEvent / oadrUpdateReport)",
        consumes="DR events", produces="opt-in, telemetry reports", direction="VTN ↔ SuryaSetu VEN", status="SANDBOX ROUND TRIP", last_update=_now(),
        evidence=f"Event payload for BANK-001 17:00–22:00 built from run {run.run_id} ({len(xml):,} characters XML). No VTN attached.")
    add(id="bms", group="Commercial buildings", system="Mall / office building management system", protocol="BACnet/IP, Modbus TCP",
        consumes="chiller, AHU, EV charger states", produces="setpoint or schedule requests (after approval)", direction="bidirectional (planned)",
        status="DESIGN ONLY", last_update=None, evidence="Malls and offices expose one eligible job each in the model; HVAC is locked.")
    mb = ModbusMock().read(1, 30001)
    add(id="modbus", group="Industrial plant", system="Packing line PLC (SITE-300)", protocol="Modbus TCP (holding/input registers)",
        consumes="line status, power", produces="schedule request for the packing block only", direction="bidirectional (planned)",
        status="MOCK", last_update=_now(), evidence=f"Register map mock answered {mb.get('name')} (value {mb.get('value')}, source MOCK). Critical process systems are out of scope.")
    add(id="opcua", group="Industrial plant", system="Plant historian / DCS (ammonia, urea, utilities)", protocol="OPC UA (read only)",
        consumes="production, inventory, energy tags", produces="—", direction="plant → SuryaSetu (read)", status="DESIGN ONLY",
        last_update=None, evidence="Production and inventory come from the package's process model.")
    inv = InverterMock().read(float(M.S.dc_kwp.iloc[j]), float(run.site["gen"][rows, j].max()))
    add(id="inverter", group="Solar and storage", system="PV / storage inverter cloud API", protocol="Vendor REST / SunSpec Modbus",
        consumes="AC power, state of charge", produces="—", direction="read", status="MOCK", last_update=_now(),
        evidence=f"Mock returned {inv['ac_power_w']} W for SITE-001 (source MOCK).")
    add(id="gis_scada", group="DISCOM systems", system="DISCOM GIS, SCADA and ADMS", protocol="IEC 61968/61970 CIM, IEC 60870-5-104",
        consumes="network model, feeder and transformer measurements", produces="flexibility availability per node", direction="bidirectional (planned)",
        status="DESIGN ONLY", last_update=None, evidence="Network model and loading come from the Surya300 package (hypothetical).")
    add(id="sldc", group="System operator", system="Authorised SLDC data and telemetry pathway", protocol="Aggregated API / ICCP (IEC 60870-6), per SLDC approval",
        consumes="system demand and ramp signals", produces="aggregated flexibility by portfolio and time block", direction="bidirectional (planned)",
        status="DESIGN ONLY", last_update=None, evidence="No SLDC or GRID-INDIA connection; SuryaSetu has no authority to dispatch generation.")
    w = DA.fetch_forecast(*P.config.get("climate", [20.3, 85.8]), dt.datetime.now(IST).date() + dt.timedelta(days=1), timeout=4)
    add(id="weather", group="External data", system="Day-ahead weather forecast", protocol="Open-Meteo forecast API (HTTPS JSON)",
        consumes="—", produces="cloud cover, temperature, irradiance", direction="read", status="EXTERNAL FEED · REACHABLE" if w else "EXTERNAL FEED · UNREACHABLE",
        last_update=_now() if w else None, evidence="Used by day-ahead scenarios; when unreachable the plan says it is a scenario, not a forecast.")
    counts = {}
    for x in out:
        counts[x["status"]] = counts.get(x["status"], 0) + 1
    return dict(run_id=run.run_id, date=date, checked=_now(), interfaces=out, counts=counts,
                legend={"CONNECTED · LOCAL DATASET": "reads a local dataset on this computer",
                        "SANDBOX ROUND TRIP": "real encoder/decoder run now; no device or server attached",
                        "MOCK": "same contract, synthetic response", "DESIGN ONLY": "specified, not implemented",
                        "EXTERNAL FEED · REACHABLE": "online feed answered", "EXTERNAL FEED · UNREACHABLE": "feed not reachable from this computer"},
                note="No interface is genuinely connected to a utility, SLDC, vendor or device. Nothing sends a command to equipment.")
