"""WP9: platform/security.py roles on the Business routes.

A commercial customer sees and acts on its own site only; the platform admin reads every business site and never
approves, modifies, grants permissions, dispatches or stops; DISCOM and SLDC roles have no Business workspace;
household sites never open through these routes; every refusal is a 401 / 403 / 404, never a 500."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("SURYASETU_PRODUCT_ROOT", tempfile.mkdtemp(prefix="ss_product_"))
os.environ.setdefault("SURYASETU_BUSINESS_DB", str(Path(tempfile.mkdtemp(prefix="ss_biz_")) / "business.db"))

from suryasetu.s300 import provider as PR  # noqa: E402

try:
    PR.get()
    _SKIP = None
except PR.DataUnavailable as e:  # pragma: no cover
    _SKIP = str(e)
pytestmark = pytest.mark.skipif(_SKIP is not None, reason=f"Surya300 package not available: {_SKIP}")

MALLS = [f"SITE-{n}" for n in range(281, 291)]
DATE = "2026-03-26"                                           # a day no other test module decides on
READS = ("bill-check", "approvals", "savings", "provenance", "devices", "audit")
API = "/api/product/business"


@pytest.fixture(scope="module")
def C():
    from fastapi.testclient import TestClient
    from suryasetu.v3.server import app
    return TestClient(app)


def tok(C, user, password=None):
    body = {"username": user} if password is None else {"username": user, "password": password}
    r = C.post(f"{API}/login", json=body)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def p(site, **kw):
    return dict(site_id=site, date=DATE, **kw)


def _writes(C, h, site, rid="rec-none"):
    """Every mutating Business route, for one site."""
    return {
        "decide": C.post(f"{API}/approvals/{rid}/decision", params=p(site), headers=h, json={"decision": "approve"}),
        "modify": C.post(f"{API}/approvals/{rid}/modify", params=p(site), headers=h, json={"start_h": 10, "end_h": 12}),
        "permission": C.post(f"{API}/permissions", params=p(site), headers=h, json={"asset_id": f"{site}-EQ01"}),
        "revoke": C.delete(f"{API}/permissions/rule-none", params=p(site), headers=h),
        "dispatch": C.post(f"{API}/dispatch", params=p(site), headers=h),
        "stop": C.post(f"{API}/stop", params=p(site), headers=h),
    }


# ------------------------------------------------------------------------------------------------ consumers
def test_consumer_sees_only_its_own_site(C):
    for site in ("SITE-281", "SITE-285", "SITE-290"):
        h = tok(C, f"mall{site[-3:]}")
        s = C.get(f"{API}/session", headers=h).json()
        assert s["sites"] == [site] and s["user"]["role"] == "commercial"
        assert C.get(f"{API}/malls", headers=h).json()["sites"] == [site]


def test_consumer_is_refused_every_other_mall(C):
    h = tok(C, "mall281")
    for path in READS + ("tomorrow", "plan", "compare"):
        r = C.get(f"{API}/{path}", params=p("SITE-282"), headers=h)
        assert r.status_code == 403, (path, r.status_code)
    for name, r in _writes(C, h, "SITE-282").items():
        assert r.status_code == 403, (name, r.status_code, r.text)
    assert C.post(f"{API}/replan", params=dict(site_id="SITE-282", from_ts=f"{DATE}T13:00"), headers=h).status_code == 403
    assert C.get(f"{API}/bill-check", params=p("SITE-281"), headers=h).status_code == 200


def test_another_sites_recommendation_is_refused_not_a_server_error(C):
    h1, h2 = tok(C, "mall281"), tok(C, "mall282")
    recs = C.get(f"{API}/approvals", params=p("SITE-281"), headers=h1).json()["recommendations"]
    rid = next(r["id"] for r in recs if r["status"] == "proposed")
    r = C.post(f"{API}/approvals/{rid}/decision", params=p("SITE-282"), headers=h2, json={"decision": "approve"})
    assert r.status_code == 403, r.text                                  # own site in the URL, foreign record in the path
    r = C.post(f"{API}/approvals/{rid}/modify", params=p("SITE-282"), headers=h2, json={"start_h": 10, "end_h": 12})
    assert r.status_code == 403, r.text
    after = {x["id"]: x["status"] for x in C.get(f"{API}/approvals", params=p("SITE-281"), headers=h1).json()["recommendations"]}
    assert after[rid] == "proposed"                                        # nothing changed on SITE-281


# ------------------------------------------------------------------------------------------------ admin
def test_admin_reads_every_business_site_and_controls_nothing(C):
    from suryasetu.s300 import business_actions as BA
    h = tok(C, "admin")
    s = C.get(f"{API}/session", headers=h).json()
    assert s["user"]["role"] == "admin" and s["sites"] == MALLS + ["SITE-300"]        # WP11: the plant, never the home
    for path in READS:
        r = C.get(f"{API}/{path}", params=p("SITE-283"), headers=h)
        assert r.status_code == 200, (path, r.status_code, r.text)
    a = C.get(f"{API}/approvals", params=p("SITE-283"), headers=h).json()
    assert a["can_decide"] is False
    rid = next(x["id"] for x in a["recommendations"] if x["status"] == "proposed")
    for name, r in _writes(C, h, "SITE-283", rid).items():
        assert r.status_code == 403, (name, r.status_code, r.text)
    denied = BA.db().query("SELECT * FROM audit_log WHERE actor = 'admin' AND outcome = 'denied'")
    assert {d["action"] for d in denied} >= {"rec:decide", "automation:simulate", "automation:override"}
    assert {x["id"]: x["status"] for x in C.get(f"{API}/approvals", params=p("SITE-283"), headers=h).json()["recommendations"]}[rid] == "proposed"


# ------------------------------------------------------------------------------------------------ other roles and no credentials
def test_institutional_roles_have_no_business_workspace(C):
    from suryasetu.platform import security as SEC
    from suryasetu.s300 import business_actions as BA
    d = BA.db()
    for name, role in (("discom.ops", "discom"), ("sldc.desk", "sldc")):
        if d.one("SELECT id FROM users WHERE username = ?", (name,)) is None:
            SEC.create_user(d, name, "correct-horse-9", role, org_id="org_platform")
        h = tok(C, name, "correct-horse-9")
        assert C.get(f"{API}/session", headers=h).status_code == 403
        assert C.get(f"{API}/bill-check", params=p("SITE-281"), headers=h).status_code == 403
        assert C.post(f"{API}/dispatch", params=p("SITE-281"), headers=h).status_code == 403


def test_password_users_get_the_same_isolation(C):
    from suryasetu.platform import security as SEC
    from suryasetu.s300 import business_actions as BA
    d = BA.db()
    if d.one("SELECT id FROM users WHERE username = ?", ("ops281",)) is None:
        SEC.create_user(d, "ops281", "pump-and-chiller-7", "commercial", customer_id="CUS-SITE-281")
    assert C.post(f"{API}/login", json={"username": "ops281", "password": "wrong-password"}).status_code == 401
    assert C.post(f"{API}/login", json={"username": "ops281"}).status_code == 403          # not a demo persona
    h = tok(C, "ops281", "pump-and-chiller-7")
    assert C.get(f"{API}/session", headers=h).json()["sites"] == ["SITE-281"]
    assert C.get(f"{API}/provenance", params=p("SITE-281"), headers=h).status_code == 200
    assert C.get(f"{API}/provenance", params=p("SITE-284"), headers=h).status_code == 403


def test_no_or_bad_credentials(C):
    assert C.get(f"{API}/session").status_code == 401
    assert C.get(f"{API}/bill-check", params=p("SITE-281")).status_code == 401
    bad = {"Authorization": "Bearer not-a-token"}
    assert C.get(f"{API}/session", headers=bad).status_code == 401
    assert C.get(f"{API}/bill-check", params=p("SITE-281"), headers=bad).status_code == 401
    assert C.post(f"{API}/dispatch", params=p("SITE-281"), headers=bad).status_code == 401
    assert C.post(f"{API}/login", json={"username": "nobody"}).status_code == 403


def test_household_sites_never_open_here(C):
    for h in (tok(C, "mall281"), tok(C, "admin"), {"X-SuryaSetu-Account": "ACC-HOME-DEMO"}, {"X-SuryaSetu-Account": "ACC-BIZ-DEMO"}):
        r = C.get(f"{API}/bill-check", params=p("SITE-001"), headers=h)
        assert r.status_code in (403, 404), (h, r.status_code)
    assert C.get(f"{API}/session", headers={"X-SuryaSetu-Account": "ACC-HOME-DEMO"}).status_code == 403


def test_a_token_is_never_widened_by_an_account_header(C):
    h = dict(tok(C, "mall281"), **{"X-SuryaSetu-Account": "ACC-BIZ-DEMO"})
    assert C.get(f"{API}/plan", params=p("SITE-282"), headers=h).status_code == 403   # the header alone could plan it
    assert C.get(f"{API}/session", headers=h).json()["sites"] == ["SITE-281"]


def test_every_business_route_is_guarded():
    """No /business route reaches data without going through _biz / _visible (or the demo login)."""
    import re
    src = (Path(__file__).resolve().parents[1] / "suryasetu" / "product" / "api.py").read_text(encoding="utf-8")
    blocks = re.split(r"\n@router\.", src)
    biz = [b for b in blocks if b.split("(", 1)[0] in ("get", "post", "delete") and '"/business' in b.split("\n", 1)[0]]
    assert len(biz) >= 20
    for b in biz:
        head = b.split("\n", 1)[0]
        if "/business/login" in head:
            continue
        if "/charts/" in head:
            assert "compare_digest(sig" in b, head                     # signed links only
            continue
        assert "_biz(request" in b or "_visible(request" in b, head
