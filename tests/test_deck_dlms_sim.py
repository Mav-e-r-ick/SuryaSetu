"""C1: DLMS/COSEM simulator -> MDMS ingest, statuses and reconciliation."""
import numpy as np
import pandas as pd

from suryasetu.deck import common as C, dlms_sim as M


def test_clean_day_is_valid_and_reconciles():
    kw = np.full(96, 0.4)
    r = M.ingest("M1", pd.Timestamp("2020-09-15"), kw)
    assert r["status"] == "VALID" and r["max_block_diff_wh"] <= 0.5 and r["kwh_lost_in_transit"] == 0


def test_dropped_blocks_and_dead_meter():
    kw = np.full(96, 0.4)
    assert M.ingest("M1", pd.Timestamp("2020-09-15"), kw, drop=(10,))["status"] == "ESTIMATED"
    dead = M.ingest("M1", pd.Timestamp("2020-09-15"), np.zeros(96))
    assert dead["status"] == "REJECTED" and "dead meter" in dead["reason"]
    assert M.ingest("M1", pd.Timestamp("2020-09-15"), np.full(96, np.nan))["status"] == "NO_RESPONSE"


def test_saved_run_uses_the_profile_obis():
    f = C.latest("MDMS")
    if f is not None:
        st = C.jload(f / "statement.json")
        assert st["obis"]["profile"] == "1.0.99.1.0.255" and sum(st["status"].values()) == st["meter_days"]
