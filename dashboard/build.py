"""Inject the integrated run's results into the console template.

    python dashboard/build.py   ->  dashboard/console.html (published page body) and dashboard/index.html (open locally)

Reads results/p_demo.json, p_data.json, p_annual.json, p_ev.json, claims.json, openadr_live_log.json and the OpenADR XML.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"


def opt(name):
    q = RES / name
    return json.loads(q.read_text()) if q.exists() else None


def trim(xml, keep_intervals=4):
    """Keep the XML readable on screen: first few intervals only."""
    parts = xml.split("<ei:interval>")
    if len(parts) <= keep_intervals + 1:
        return xml
    head = "<ei:interval>".join(parts[: keep_intervals + 1])
    tail = parts[-1].split("</ei:interval>", 1)[1]
    n = len(parts) - 1 - keep_intervals
    return head + f"  <!-- … {n} more 15-minute intervals … -->\n" + tail.lstrip("\n")


demo = opt("p_demo.json")
xml = dict(event=trim((RES / "openadr_distribute_event.xml").read_text()),
           report=trim((RES / "openadr_update_report.xml").read_text()))
ann = opt("p_annual.json")
ann = dict(annual=ann["annual"], monthly=ann["monthly"], meta=ann["meta"], economics=ann["economics"]) if ann else None
data = opt("p_data.json")
evh = opt("p_ev.json")
if evh:
    evh = dict(days=evh["days"], sweep=evh["sweep"], note=evh["note"])
safe = lambda o: json.dumps(o, separators=(",", ":"), default=float).replace("</", "<\\/")
tpl = (ROOT / "dashboard" / "template.html").read_text()
tpl = tpl.replace("<!--SHIFT-SECTIONS-->", "").replace("/*SHIFT-JS*/", "")
page = (tpl.replace("/*DATA*/null", safe(demo)).replace("/*XML*/null", safe(xml)).replace("/*PDATA*/null", safe(data))
        .replace("/*CLAIMS*/null", safe(opt("claims.json"))).replace("/*ANNUAL*/null", safe(ann))
        .replace("/*EVHOST*/null", safe(evh)).replace("/*OADRLIVE*/null", safe(opt("openadr_live_log.json")))
        .replace("/*PILOT*/null", safe(opt("p_pilot.json"))).replace("/*EXPLORER*/null", safe(opt("p_explorer.json")))
        .replace("/*APIDEMO*/null", safe(opt("api_demo.json"))))


def for_publication(demo, data):
    """Red-team M10: the published console carries no third-party raw series. IEX 15-min prices become hourly means
    (a derived summary; the shape stays visible), and the sample DLMS PDU (raw meter bytes) is dropped. The local
    index.html keeps everything for the team."""
    import copy
    hourly = lambda v: [round(sum(v[i - i % 4:i - i % 4 + 4]) / 4, 2) for i in range(len(v))]
    d, x = copy.deepcopy(demo), copy.deepcopy(data)
    if d and "price" in d:
        d["price"] = hourly(d["price"])
        d["meta"]["price_source"] += " · shown as hourly means"
    if d and d.get("lake"):
        d["lake"]["pdu_sample_hex"] = ""
    if x and x.get("iex", {}).get("snapshot", {}).get("mcp"):
        x["iex"]["snapshot"]["mcp"] = hourly(x["iex"]["snapshot"]["mcp"])
    return d, x


full_page = page
pd_, px_ = for_publication(demo, data)
page = page.replace(safe(demo), safe(pd_), 1).replace(safe(data), safe(px_), 1)
(ROOT / "dashboard" / "console.html").write_text(page)
page = full_page
# local copy works offline: inline Chart.js if a copy is available (npm pack chart.js@4.4.1)
local = page
cj = ROOT / "dashboard" / "vendor" / "chart.umd.js"
if cj.exists():
    tag = '<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>'
    local = page.replace(tag, "<script>" + cj.read_text().replace("</script", "<\\/script") + "</script>")
(ROOT / "dashboard" / "index.html").write_text(
    '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"></head><body>\n'
    + local + "\n</body></html>\n")
print("wrote dashboard/console.html and dashboard/index.html", len(page) // 1024, "KB")
