"""C3 · A sample "ADMS/DERMS client" for the SuryaSetu DER-group API (generic; no vendor product is implied).

    py -3 -m suryasetu.deck.derms_client           # in-process against the API; writes docs/deck/der_openapi.json

It signs in as the DISCOM persona, lists the flexibility groups, reads one group's hourly availability, requests a
simulated dispatch and polls its status. Pass base_url to talk to a running server instead
(http://127.0.0.1:8097 when `python -m suryasetu.v3` is up); only 127.0.0.1 is addressed.
"""
from __future__ import annotations

import json

from . import common as C


class DermsClient:
    def __init__(self, base_url: str | None = None, http=None):
        if base_url and not base_url.startswith(("http://127.0.0.1", "http://localhost")):
            raise ValueError("local servers only in this build")
        if http is None:
            if base_url:
                import httpx
                http = httpx.Client(base_url=base_url, timeout=30)
            else:
                from fastapi import FastAPI
                from fastapi.testclient import TestClient
                from .api import router
                app = FastAPI()
                app.include_router(router)
                http = TestClient(app)
        self.http, self.token = http, None

    def _h(self):
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def login(self, username: str = "discom4417"):
        r = self.http.post("/api/deck/login", json=dict(username=username))
        r.raise_for_status()
        self.token = r.json()["token"]
        return self

    def groups(self):
        return self.http.get("/api/deck/der/groups", headers=self._h()).json()

    def group(self, gid: str):
        return self.http.get(f"/api/deck/der/groups/{gid}", headers=self._h()).json()

    def dispatch(self, gid: str, start_hour: int, end_hour: int, kw: float):
        return self.http.post(f"/api/deck/der/groups/{gid}/dispatch", headers=self._h(),
                              json=dict(start_hour=start_hour, end_hour=end_hour, kw=kw)).json()

    def status(self, did: str):
        return self.http.get(f"/api/deck/der/dispatches/{did}", headers=self._h()).json()

    def spec(self):
        return self.http.get("/api/deck/der/openapi.json").json()


def demo(base_url: str | None = None) -> dict:
    c = DermsClient(base_url).login()
    gs = c.groups()
    g = c.group("DT4417-HOMES")
    kw = max(g["available_kw_p10"][19:22])
    d = c.dispatch("DT4417-HOMES", 19, 22, round(kw, 1))
    spec = c.spec()
    C.jdump(C.DOCS / "der_openapi.json", spec)
    return dict(groups=[x["id"] for x in gs["groups"]], footnote=gs["footnote"], group=g["id"], requested_kw=round(kw, 1),
                dispatch=d, status=c.status(d["id"])["status"], spec_paths=sorted(spec["paths"]))


if __name__ == "__main__":
    print(json.dumps(demo(), indent=1, default=str))
