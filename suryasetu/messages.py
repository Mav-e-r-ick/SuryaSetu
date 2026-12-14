"""
Household interface from the deck (slide 7): household app, WhatsApp and IVR.

Generates, from the day's plan, the messages one home receives, in Hindi and English:
  * the evening-before plan ("kal ka plan")
  * a heads-up when a device is about to run in solar hours
  * the one-tap override reply and its confirmation
  * the end-of-day saving
and an IVR script for feature phones (no smartphone needed).

Sending needs a WhatsApp Business API provider and an IVR vendor; this module produces the content
and the reply grammar (1 = run now, 2 = keep plan, 3 = pause SuryaSetu today).
"""
from __future__ import annotations

import numpy as np

from .config import hhmm

NAMES = {
    "pump": ("पानी की मोटर", "water pump"), "geyser": ("गीज़र", "geyser"),
    "inverter": ("इन्वर्टर चार्जिंग", "inverter charging"), "ev": ("ई-वाहन चार्जिंग", "EV charging"),
    "ac": ("AC प्री-कूलिंग", "AC pre-cooling"),
    "svc_pump": ("मोटर / गीज़र", "pump / geyser"), "svc_ac": ("AC प्री-कूलिंग", "AC pre-cooling"),
}


def _when(block):
    """How the message describes the slot: solar hours, or ahead of the evening peak."""
    return ("सोलर बिजली पर", "on solar-hour power") if 36 <= block < 68 else ("शाम के पीक से पहले", "ahead of the evening peak")


def runs(kw, p_max, thr=0.05):
    """Contiguous on-periods of a device schedule as (start_block, end_block)."""
    on = np.asarray(kw) > thr * p_max
    out, i = [], 0
    while i < len(on):
        if on[i]:
            j = i
            while j < len(on) and on[j]:
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


def _main_run(kw, p_max, lo=36, hi=72):
    """The longest run that starts in the daytime window, else the longest run."""
    rs = runs(kw, p_max)
    day = [r for r in rs if lo <= r[0] < hi]
    pick = max(day or rs, key=lambda r: r[1] - r[0]) if rs else None
    return pick


def household_thread(name, devices, saving_rs, rules, dt_id="DT #4417", override_at="18:45"):
    """devices: list of dicts(kind, p_max, suryasetu_kw). Returns a WhatsApp-style thread and an IVR script."""
    plan_hi, plan_en = [], []
    for d in devices:
        r = _main_run(d["suryasetu_kw"], d["p_max"])
        if not r:
            continue
        hi, en = NAMES[d.get("name_key", d["kind"])]
        plan_hi.append(f"• {hi}: {hhmm(r[0])}–{hhmm(r[1])}")
        plan_en.append(f"• {en}: {hhmm(r[0])}–{hhmm(r[1])}")
    first = devices[0]
    r0 = _main_run(first["suryasetu_kw"], first["p_max"])
    hi0, en0 = NAMES[first.get("name_key", first["kind"])]
    thread = [
        dict(t="21:00 (day before)", who="SuryaSetu", hi=f"नमस्ते {name} जी 🙏 कल का प्लान ({dt_id}):\n" + "\n".join(plan_hi) +
             f"\nआपके नियम: {', '.join(rules)}.\nबदलना हो तो 1 भेजें। प्लान ठीक है तो कुछ न करें।",
             en=f"Hello {name}. Tomorrow's plan ({dt_id}):\n" + "\n".join(plan_en) +
             f"\nYour rules: {', '.join(rules)}.\nReply 1 to change anything. No reply keeps the plan."),
    ]
    if r0:
        wh, we = _when(r0[0])
        thread.append(dict(t=hhmm(max(r0[0] - 1, 0)), who="SuryaSetu",
                           hi=f"{hi0} {hhmm(r0[0])} बजे {wh} चलेगी। अभी चलानी हो तो 1, प्लान रखना हो तो 2।",
                           en=f"Your {en0} starts at {hhmm(r0[0])} {we}. Reply 1 to run it now, 2 to keep the plan."))
    thread += [
        dict(t=override_at, who=name, hi="1", en="1"),
        dict(t=override_at, who="SuryaSetu", hi="ठीक है, अभी चालू कर रहे हैं (30 मिनट)। बाकी प्लान अपने आप बदल जाएगा, आपकी बचत पर असर नहीं।",
             en="Done, running it now for 30 minutes. The rest of the plan adjusts itself; your savings are unaffected."),
        (dict(t="23:30", who="SuryaSetu", hi=f"आज की बचत: ₹{saving_rs:.1f}. इस महीने लगभग ₹{saving_rs * 30:.0f}. धन्यवाद!",
              en=f"Today's saving: ₹{saving_rs:.1f}. About ₹{saving_rs * 30:.0f} this month. Thank you!") if saving_rs >= 0.05 else
         dict(t="23:30", who="SuryaSetu",
              hi="आज आपके बिल में कोई बदलाव नहीं। " + (f"सूर्यसेतु से जो ₹{-saving_rs:.2f} ज़्यादा लगे, वह वापस आपके खाते में जमा होंगे। " if saving_rs < -0.005 else "") + "धन्यवाद!",
              en="No change to your bill today. " + (f"The ₹{-saving_rs:.2f} SuryaSetu added is credited back to you. " if saving_rs < -0.005 else "") + "Thank you!")),
    ]
    wh0, we0 = _when(r0[0]) if r0 else _when(48)
    ivr = [
        dict(step=1, hi=f"नमस्ते, यह सूर्यसेतु है। कल आपकी {hi0} {hhmm(r0[0]) if r0 else ''} बजे {wh0} चलेगी।",
             en=f"Hello, this is SuryaSetu. Tomorrow your {en0} will run at {hhmm(r0[0]) if r0 else 'midday'} {we0}."),
        dict(step=2, hi="प्लान ठीक है तो 1 दबाएँ। अभी चलाना है तो 2 दबाएँ। आज सूर्यसेतु बंद रखना है तो 3 दबाएँ।",
             en="Press 1 to keep the plan. Press 2 to run it now. Press 3 to pause SuryaSetu for today."),
        dict(step=3, hi="धन्यवाद। आपकी पसंद दर्ज हो गई है।", en="Thank you. Your choice is recorded."),
    ]
    return dict(thread=thread, ivr=ivr, reply_grammar={"1": "run now / change", "2": "keep plan", "3": "pause today"})
