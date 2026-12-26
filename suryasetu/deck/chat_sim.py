"""D2 · WhatsApp and IVR simulator, Hindi and English, the 1 / 2 / 3 grammar, driven by Meena's D1 plan.

No external service is contacted: there is no WhatsApp Business API, no IVR vendor and no network call here. The
content comes from the existing `messages.household_thread` (imported) fed with D1's plan; this module adds the
session state machine both channels share:

    1  run now      the device the next message is about runs now for 30 minutes (the one-tap override, D1)
    2  keep plan    nothing changes
    3  pause today  SuryaSetu leaves every device of this home on its usual schedule for the rest of the day
    anything else   the menu is repeated; nothing changes

The grammar is the one `messages.py` documents (1 = run now, 2 = keep plan, 3 = pause). Its own IVR script orders
the keys differently (1 = keep plan, 2 = run now); that script is shown as written and the mismatch is reported.
"""
from __future__ import annotations

import time

import numpy as np

from . import common as C

GRAMMAR = {"1": "run_now", "2": "keep_plan", "3": "pause_today"}
REPLY = {
    "run_now": ("ठीक है, अभी {dev} चालू कर रहे हैं ({m} मिनट)। बाकी प्लान अपने आप बदल जाएगा।",
                "Done: running your {dev} now for {m} minutes. The rest of the plan adjusts itself."),
    "keep_plan": ("ठीक है, प्लान वैसा ही रहेगा।", "OK, the plan stays as it is."),
    "pause_today": ("ठीक है, आज सूर्यसेतु आपके घर में कुछ नहीं बदलेगा। कल फिर से शुरू होगा।",
                    "OK, SuryaSetu changes nothing in your home for the rest of today. It starts again tomorrow."),
    "help": ("1 = अभी चलाएँ · 2 = प्लान रखें · 3 = आज सूर्यसेतु बंद", "1 = run now · 2 = keep the plan · 3 = pause SuryaSetu today"),
}


def thread(st: dict) -> dict:
    """The existing message content for Meena's planned day (WhatsApp thread + IVR script)."""
    from ..messages import NAMES, household_thread
    devs = [dict(kind=d["kind"], name_key=d["kind"] if d["kind"] in NAMES else "svc_pump", p_max=d["p_max"],
                 suryasetu_kw=np.clip(np.asarray(d["suryasetu_kw"]) - np.asarray(d["usual_kw"]), 0, None))
            for d in st["day"]["devices"]]
    devs = [d for d in devs if d["suryasetu_kw"].sum() > 0.01] or [dict(devs[0], suryasetu_kw=np.asarray(st["day"]["devices"][0]["suryasetu_kw"]))]
    saving = st["day"]["bill_usual_inr"] - st["day"]["bill_suryasetu_inr"]
    return household_thread("Meena", devs, saving, [r["en"] for r in st["rules"]], override_at="22:15")


class Session:
    """One conversation on one channel ('whatsapp' or 'ivr'), in one language ('hi' or 'en')."""

    def __init__(self, st: dict, channel: str = "whatsapp", lang: str = "hi"):
        if channel not in ("whatsapp", "ivr") or lang not in ("hi", "en"):
            raise ValueError("channel whatsapp|ivr, lang hi|en")
        self.st, self.channel, self.lang = st, channel, lang
        self.state = "planned"
        self.log = []
        self.device = (st.get("override_effect") or {}).get("kind") or "pump"

    def _say(self, key, **kw) -> str:
        from ..messages import NAMES
        hi, en = REPLY[key]
        if "dev" in kw:
            nh, ne = NAMES.get(kw["dev"], (kw["dev"], kw["dev"]))
            kw["dev"] = nh if self.lang == "hi" else ne
        return (hi if self.lang == "hi" else en).format(**kw)

    def send(self, text: str) -> dict:
        key = GRAMMAR.get(str(text).strip())
        if key is None:
            out = dict(action=None, reply=self._say("help"))
        elif self.state == "paused" and key == "run_now":
            out = dict(action=None, reply=self._say("pause_today"))
        else:
            if key == "pause_today":
                self.state = "paused"
            elif key == "run_now":
                self.state = "override"
            out = dict(action=key, reply=self._say(key, dev=self.device, m=30),
                       effect=self.st.get("override_effect") if key == "run_now" else None)
        out.update(channel=self.channel, lang=self.lang, input=str(text), state=self.state,
                   label="SIMULATED: no message was sent; no device was switched")
        self.log.append(out)
        return out


def demo() -> dict:
    """Every channel x language x key, from the latest D1 run."""
    f = C.latest("HH")
    if f is None:
        raise FileNotFoundError("needs the D1 run (household)")
    st = C.jload(f / "statement.json")
    th = thread(st)
    runs = []
    for ch in ("whatsapp", "ivr"):
        for lang in ("hi", "en"):
            for keys in (["1"], ["2"], ["3", "1"], ["9"]):
                s = Session(st, ch, lang)
                runs.append(dict(channel=ch, lang=lang, keys=keys, replies=[s.send(k) for k in keys]))
    ivr = th.get("ivr", [])
    step2 = next((x for x in ivr if x.get("step") == 2), {})
    mismatch = "Press 1 to keep the plan" in step2.get("en", "")
    return dict(source_run=st["run_id"], grammar=GRAMMAR, thread=th, sessions=runs,
                findings=[dict(item="existing IVR script key order", consistent=not mismatch,
                               text=("messages.household_thread's IVR step 2 says 1 = keep plan, 2 = run now; the module and "
                                     "WhatsApp use 1 = run now, 2 = keep plan. The simulator uses the documented grammar; "
                                     "messages.py is left unchanged.") if mismatch else "consistent")],
                external_services_contacted=0, generated=time.strftime("%Y-%m-%d %H:%M"))
