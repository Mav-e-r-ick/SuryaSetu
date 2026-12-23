"""Stage 11D Delhi context pack: provenance, access status, labelling rules, weather/traffic classification,
non-contemporaneous alignment, and the mutation checks for false labels."""
import copy
import json
from pathlib import Path

import pytest

from suryasetu.econ import city_context as CC

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "stage11d" / "context"


@pytest.fixture(scope="module")
def reg():
    return CC.load_register()


def test_register_fields_classes_and_access(reg):
    assert len(reg) >= 15
    for r in reg.values():
        assert set(CC.FIELDS) <= set(r)
        assert r["access_status"] in CC.ACCESS and r["data_classification"] in CC.CLASSES


def test_local_datasets_checksummed(reg):
    for sid, r in reg.items():
        if r["access_status"] in ("LOCAL_COPY_VERIFIED", "EXISTING_PROJECT_DATA_ONLY") and r["local_path"] \
                and r["checksum"]:
            v = CC.verify_local(r)
            assert all(x["checksum_ok"] for x in v), sid


def test_smart_meter_access_status(reg):
    s = CC.smart_meter_status(reg)
    assert s["status"] == "EXISTING PROJECT DATA ONLY"
    assert s["delhi_route"] == "ACCESS CONTROLLED - APPROVAL REQUIRED"
    assert s["status"] in CC.SMART_METER_STATUS
    assert reg["DCX-SM-01"]["redistribution_allowed"] == "NO"


def test_weather_resolution_and_classification(reg):
    assert reg["DCX-WX-06"]["data_classification"] == "MODELLED FROM REAL INPUTS"
    assert reg["DCX-WX-01"]["data_classification"] == "REAL - OFFICIAL STATISTICS"
    assert reg["DCX-WX-05"]["access_status"] == "NOT_DOWNLOADED_NETWORK_BLOCKED"
    w = CC.weather_context()
    assert "interpolat" in w["simulation_weather"]["alignment"] and "no new observations" in \
        w["simulation_weather"]["alignment"]
    assert w["coverage"]["delhi_hourly_observations"] is False


def test_traffic_observed_vs_estimated(reg):
    assert reg["DCX-TR-01"]["data_classification"] == "REAL - MEASURED"
    assert reg["DCX-TR-02"]["data_classification"] == "MODELLED FROM REAL INPUTS"
    city = json.loads((ROOT / "cities" / "reference_city.json").read_text(encoding="utf-8"))
    m = CC.mobility_context(city)
    assert m["overlap_with_charging_windows"]["observed_hours_cover_charging"] is False
    assert "No vehicle count is converted to kWh" in m["finding"]


def test_non_contemporaneous_alignment(reg):
    rows = {r["source"]: r for r in CC.alignment_table(reg)}
    assert rows["DCX-TR-01"]["overlap"] is False and "context only" in rows["DCX-TR-01"]["alignment_quality"]
    assert rows["DCX-EL-01"]["overlap"] is False
    assert rows["DCX-SM-02"]["overlap"] is True and rows["DCX-SM-02"]["alignment_quality"] == \
        "same date, different geography"


def test_context_pack_outputs():
    p = json.loads((OUT / "delhi_context.json").read_text(encoding="utf-8"))
    assert p["phrase"] == "Delhi-contextualised synthetic city simulation"
    assert "not a validated digital twin" in p["disclaimer"]
    for f in ("delhi_data_alignment.json", "delhi_source_coverage.json"):
        assert (OUT / f).exists()


# ------------------------------------------------------------------ mutation checks (false labels)
def test_mutation_mathura_bareilly_labelled_delhi(reg):
    with pytest.raises(CC.ContextError):
        CC.label_dataset(reg, "DCX-SM-02", "Delhi smart-meter data")
    assert "Uttar Pradesh" in CC.label_dataset(reg, "DCX-SM-02", "Uttar Pradesh comparison")


def test_mutation_estimated_traffic_as_measured(reg):
    bad = copy.deepcopy(reg["DCX-TR-02"])
    bad["data_classification"] = "REAL - MEASURED"
    with pytest.raises(CC.ContextError):
        CC.validate_record(bad)


def test_mutation_synthetic_topology_as_tpddl():
    with pytest.raises(CC.ContextError):
        CC.topology_label("FDR-01 is TPDDL's Rohini feeder")
    assert CC.topology_label("synthetic feeder FDR-01 (not TPDDL assets)")
    city = json.loads((ROOT / "cities" / "reference_city.json").read_text(encoding="utf-8"))
    names = " ".join(str(n.get("id", "")) + str(n.get("name", "")) for n in city["nodes"])
    assert "tpddl" not in names.lower()


def test_mutation_verified_claim_without_checksum(reg):
    bad = copy.deepcopy(reg["DCX-EL-01"])
    bad["checksum"] = ""
    with pytest.raises(CC.ContextError):
        CC.validate_record(bad)
