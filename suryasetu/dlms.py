"""
DLMS/COSEM (IS 15959 / IS 16444) metering for the edge gateway: reading a smart meter's 15-minute block load profile.

India's smart meters expose the "block load profile" (OBIS 1.0.99.1.0.255), a COSEM Profile Generic object whose
buffer is an array of structures, one per 15-minute block: {clock, block energy import, average voltage, ...}.
The gateway reads it with a GET request and gets a GET.response carrying the buffer, A-XDR encoded.

This module implements that data path:
  * MeterSim  - a meter that serves a real CEEW home's day as an IS 16444-style block load profile (GET.response PDU)
  * read_profile - the gateway side: decode the PDU into 15-minute readings
  * quality   - 96-block time alignment and quality checks (deck slide 7: "96-block time alignment and quality checks")

Encoding follows DLMS UA Blue Book types: array 0x01, structure 0x02, double-long-unsigned 0x06 (uint32),
octet-string 0x09, long-unsigned 0x12 (uint16), date-time as a 12-byte octet-string. The PDUs are cross-checked by
the Gurux DLMS translator in the tests. Not done here: HDLC/TCP wrapper, association (AARQ) and security suites,
and a test against a physical meter. Also simplified (red-team L1): a full day's profile (~2.3 KB) is sent in one
GET.response-normal, where a real meter would use GET-with-datablock (block transfer); capture-object and
scaler-unit attributes are not read (units are fixed: Wh and dV); the COSEM clock deviation sign (-330 for IST)
should be confirmed against IS 15959 or the meter vendor.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

import numpy as np
import pandas as pd

OBIS = {
    "clock": "0.0.1.0.0.255",
    "block_load_profile": "1.0.99.1.0.255",
    "block_energy_import_wh": "1.0.1.29.0.255",
    "average_voltage": "1.0.12.27.0.255",
}

T_ARRAY, T_STRUCT, T_U32, T_OCTET, T_U16 = 0x01, 0x02, 0x06, 0x09, 0x12
GET_RESPONSE_NORMAL = bytes([0xC4, 0x01])


def _len(n: int) -> bytes:
    """A-XDR length: one byte below 128, else 0x8N + N bytes."""
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _read_len(buf: bytes, i: int):
    n = buf[i]
    if n < 0x80:
        return n, i + 1
    k = n & 0x7F
    return int.from_bytes(buf[i + 1:i + 1 + k], "big"), i + 1 + k


def encode_datetime(ts: pd.Timestamp, deviation_min=330) -> bytes:
    """COSEM date-time: year(2) month day weekday hour min sec hundredths deviation(2, signed) clock-status.
    IST deviation is +330 min; COSEM stores deviation as minutes *behind* UTC, so -330."""
    dow = ts.dayofweek + 1
    return struct.pack(">HBBBBBBBhB", ts.year, ts.month, ts.day, dow, ts.hour, ts.minute, ts.second, 0xFF,
                       -deviation_min, 0x00)


def decode_datetime(b: bytes) -> pd.Timestamp:
    y, mo, d, _dow, h, mi, s, _hs, _dev, _st = struct.unpack(">HBBBBBBBhB", b)
    return pd.Timestamp(y, mo, d, h, mi, s)


def encode_profile(rows) -> bytes:
    """rows: iterable of (timestamp, energy_wh:int, voltage_dV:int). Returns the A-XDR encoded buffer (array)."""
    rows = list(rows)
    out = bytearray([T_ARRAY]) + _len(len(rows))
    for ts, wh, v in rows:
        dt = encode_datetime(ts)
        out += bytes([T_STRUCT, 3, T_OCTET]) + _len(len(dt)) + dt
        out += bytes([T_U32]) + struct.pack(">I", int(max(wh, 0)))
        out += bytes([T_U16]) + struct.pack(">H", int(v))
    return bytes(out)


def get_response(invoke_id: int, data: bytes) -> bytes:
    """GET.response-normal with Data (choice 0)."""
    return GET_RESPONSE_NORMAL + bytes([0xC0 | (invoke_id & 0x0F), 0x00]) + data


def decode_profile(pdu: bytes) -> list:
    if pdu[:2] != GET_RESPONSE_NORMAL or pdu[3] != 0x00:
        raise ValueError("not a GET.response-normal carrying data")
    buf, i = pdu, 4
    if buf[i] != T_ARRAY:
        raise ValueError("buffer is not an array")
    n, i = _read_len(buf, i + 1)
    rows = []
    for _ in range(n):
        assert buf[i] == T_STRUCT and buf[i + 1] == 3
        i += 2
        assert buf[i] == T_OCTET
        ln, i = _read_len(buf, i + 1)
        ts = decode_datetime(buf[i:i + ln])
        i += ln
        assert buf[i] == T_U32
        wh = struct.unpack(">I", buf[i + 1:i + 5])[0]
        i += 5
        assert buf[i] == T_U16
        v = struct.unpack(">H", buf[i + 1:i + 3])[0]
        i += 3
        rows.append((ts, wh, v))
    return rows


@dataclass
class MeterSim:
    """A smart meter serving one real home's block load profile. kw: 96 real 15-min readings (kW) for `date`.
    Missing readings (supply off or comms gap) are left out of the buffer, as a real meter would."""
    meter_id: str
    date: pd.Timestamp
    kw: np.ndarray
    voltage_v: float = 228.0
    drop_blocks: tuple = ()

    def read(self, invoke_id=1) -> bytes:
        rows = []
        for b in range(96):
            if b in self.drop_blocks or not np.isfinite(self.kw[b]):
                continue
            ts = self.date + pd.Timedelta(minutes=15 * (b + 1))           # IS 15959: block stamped at its end
            rows.append((ts, round(self.kw[b] * 250), round(self.voltage_v * 10)))   # kW x 0.25 h -> Wh
        return get_response(invoke_id, encode_profile(rows))


def read_profile(pdu: bytes, date: pd.Timestamp) -> pd.DataFrame:
    """Gateway side: decode the profile and align it to the 96 blocks of `date` (block = interval ending at the stamp)."""
    rows = decode_profile(pdu)
    df = pd.DataFrame(rows, columns=["ts", "wh", "voltage_dv"])
    df["block"] = ((df.ts - date) / pd.Timedelta(minutes=15)).round().astype(int) - 1
    df = df[(df.block >= 0) & (df.block < 96)].drop_duplicates("block").set_index("block").reindex(range(96))
    df["kw"] = df.wh / 250.0
    df["voltage_v"] = df.voltage_dv / 10.0
    return df[["kw", "voltage_v"]]


def quality(df: pd.DataFrame) -> dict:
    """96-block alignment and quality checks before the forecaster or M&V may use a day."""
    kw = df.kw
    missing = kw.isna()
    zero = (kw == 0)
    spikes = kw > 15.0                                                  # above a 63 A single-phase service
    gaps, run = 0, 0
    for m in missing:
        run = run + 1 if m else 0
        gaps = max(gaps, run)
    dead = float(kw.fillna(0).sum() * 0.25) < 0.2                    # a meter reporting nothing all day is not "usable"
    ok = missing.sum() <= 4 and gaps <= 2 and not spikes.any() and not dead
    filled = kw.interpolate(limit=2, limit_direction="both")
    return dict(blocks=96, missing=int(missing.sum()), longest_gap_blocks=int(gaps), zero_blocks=int(zero.sum()),
                spikes=int(spikes.sum()), usable_for_mv=bool(ok), filled_kw=filled.round(4).tolist())
