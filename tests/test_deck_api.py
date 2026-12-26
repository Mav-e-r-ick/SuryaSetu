"""The deck router: open views, role checks, and the C3 DER-group API with its own OpenAPI document."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from suryasetu.deck import common as C


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    mp.setenv("SURYASETU_BUSINESS_DB", str(tmp_path_factory.mktemp("deck") / "b.db"))
    from suryasetu.deck.api import router
    app = FastAPI()
    app.include_router(router)
    yield TestClient(app)
    mp.undo()


def tok(c, u):
    return {"Authorization": "Bearer " + c.post("/api/deck/login", json={"username": u}).json()["token"]}


def test_status_and_unknown_persona(client):
    s = client.get("/api/deck/status").json()
    assert set(s["labels"]) == set(C.LABELS)
    assert client.post("/api/deck/login", json={"username": "admin"}).status_code == 403


def test_roles(client):
    if C.latest("HH") is None:
        pytest.skip("D1 run not computed")
    m, d = tok(client, "meena4417"), tok(client, "discom4417")
    assert client.get("/api/deck/household", headers=m).status_code == 200
    assert client.get("/api/deck/household", headers=d).status_code == 403
    assert client.get("/api/deck/household").status_code == 401
    assert client.get("/api/deck/discom/business-case", headers=m).status_code == 403
    assert client.get("/api/deck/der/groups", headers=m).status_code == 403


def test_der_api_and_spec(client):
    if C.latest("BT-DT4417") is None:
        pytest.skip("A1 run not computed")
    d = tok(client, "discom4417")
    g = client.get("/api/deck/der/groups", headers=d).json()
    assert "no partnership is implied" in g["footnote"]
    r = client.post("/api/deck/der/groups/DT4417-HOMES/dispatch", headers=d, json=dict(start_hour=19, end_hour=22, kw=1e6)).json()
    assert r["status"] in ("PARTIAL", "REJECTED") and "nothing was dispatched" in r["label"]
    assert client.get(f"/api/deck/der/dispatches/{r['id']}", headers=d).json()["id"] == r["id"]
    spec = client.get("/api/deck/der/openapi.json").json()
    assert all(p.startswith("/api/deck/der/") for p in spec["paths"]) and len(spec["paths"]) == 4


def test_derms_client_in_process(client):
    if C.latest("BT-DT4417") is None:
        pytest.skip("A1 run not computed")
    from suryasetu.deck.derms_client import DermsClient
    c = DermsClient(http=client).login()
    assert "DT4417-HOMES" in [x["id"] for x in c.groups()["groups"]]
    with pytest.raises(ValueError):
        DermsClient("http://example.com")


def test_server_hook_mounts_the_deck():
    from suryasetu.v3.server import app
    c = TestClient(app)                                       # no lifespan: only the routes are exercised
    assert c.get("/api/deck/status").status_code == 200
    assert c.get("/api/deck/der/groups").status_code == 401


def test_no_status_words_in_deck_ui_and_docs():
    import re
    from pathlib import Path
    files = [C.ROOT / "web" / "v3" / "deck_grid.js", *sorted(C.DOCS.glob("*.md"))]
    for f in files:
        t = Path(f).read_text(encoding="utf-8")
        for w in C.FORBIDDEN:
            hits = [m.start() for m in re.finditer(rf"\b{w}\b", t)]
            bad = [h for h in hits if not t[max(0, h - 4):h].upper().endswith("NOT ")]
            assert not bad, f"{f.name}: '{w}' used as a status word"
