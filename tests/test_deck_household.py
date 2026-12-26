"""D1: Meena's view: own home only under the WP9 roles; consent scopes; the override is simulated and audited."""
import pytest

from suryasetu.deck import common as C


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("SURYASETU_BUSINESS_DB", str(tmp_path / "b.db"))
    from suryasetu.s300 import business_actions as BA
    return BA.db()


def _tok(d, name):
    from suryasetu.platform import security as SEC
    return SEC.demo_login(d, name)


def test_own_home_only(db):
    if C.latest("HH") is None:
        pytest.skip("D1 run not computed")
    from suryasetu.deck import household as H
    from suryasetu.platform import security as SEC
    H.ensure_persona(db)
    v = H.view(_tok(db, H.PERSONA))
    assert v["site"] == H.SITE and v["money"]["label"].startswith("SIMULATED_EXECUTION")
    for other in ("admin", "mall281"):
        with pytest.raises(SEC.AccessDenied):
            H.view(_tok(db, other))
    with pytest.raises(SEC.AccessDenied):
        H.view(None)


def test_consent_and_override(db):
    if C.latest("HH") is None:
        pytest.skip("D1 run not computed")
    from suryasetu.deck import household as H
    H.ensure_persona(db)
    t = _tok(db, H.PERSONA)
    assert set(H.consents(db)) == set(H.SCOPES)
    assert H.set_consent("research", True, H.PERSONA)["research"]["granted"] is True
    r = H.override(t)
    assert r["ok"] and "nothing was switched" in r["label"]
    assert db.one("SELECT COUNT(*) AS n FROM audit_log WHERE action = 'automation:override'")["n"] >= 1
