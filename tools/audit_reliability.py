"""
Stage 11B independent audit: recompute every scenario's reliability metrics from the raw interruption records with
plain arithmetic (no suryasetu code), and check the records against the supply masks and declared rules.
    python tools/audit_reliability.py   ->  results/stage11/audit/audit_report.json
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "results" / "stage11" / "reliability"
OUT = ROOT / "results" / "stage11" / "audit"


def hm(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def check(r):
    recs, N = r["records"], r["total_customers"]
    probs = []
    cm = ci = chi = ens = 0.0
    for x in recs:
        d = hm(x["end"]) - hm(x["start"])
        if abs(d - x["duration_min"]) > 1e-9:
            probs.append(f"{x['record_id']}: duration {x['duration_min']} != end-start {d}")
        if x["unserved_kwh"] < -1e-9:
            probs.append(f"{x['record_id']}: negative ENS")
        off = r["supply_off"].get(x["node"], [])
        if [x["start"], x["end"]] not in off:
            probs.append(f"{x['record_id']}: interval not in the node's supply-off list {off}")
        ens += x["unserved_kwh"]
        if d > 5:
            cm += x["customers"] * d
            ci += x["customers"]
            chi += x["customers"] * d / 60.0
    m = r["metrics"]
    got = dict(saidi=cm / N, saifi=ci / N, caidi=(cm / ci) if ci else None, ci=ci, chi=chi, ens=ens)
    pairs = [("saidi", "saidi_min_per_customer"), ("saifi", "saifi_per_customer"), ("ci", "customer_interruptions"),
             ("chi", "customer_hours_interrupted"), ("ens", "ens_kwh")]
    for a, b in pairs:
        if abs(got[a] - m[b]) > 1e-6:
            probs.append(f"{b}: reported {m[b]} vs recomputed {got[a]}")
    if (got["caidi"] is None) != (m["caidi_min"] is None) or (got["caidi"] and abs(got["caidi"] - m["caidi_min"]) > 1e-6):
        probs.append(f"caidi: reported {m['caidi_min']} vs recomputed {got['caidi']}")
    # every customer group under an affected node must have a record (and nobody else)
    off_nodes = set(r["supply_off"])
    want = {g["id"] for g in r["customer_groups"] if g["node"] in off_nodes}
    have = {x["customer_group"] for x in recs}
    if want != have:
        probs.append(f"records for {sorted(have)} but supply-off groups {sorted(want)}")
    # tie rule: if a tie closed, the isolation event precedes it
    ev = r["events"]
    close = [e for e in ev if e["type"] == "tie_close"]
    iso = [e for e in ev if e["type"] in ("isolation", "supply_loss")]
    if close and (not iso or close[0]["block"] <= iso[0]["block"]):
        probs.append("tie closed before the fault was isolated")
    return dict(recomputed=got, problems=probs, ok=not probs)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    rep = {}
    for f in sorted(RAW.glob("R*__*.json")):
        rep[f.stem] = check(json.loads(f.read_text(encoding="utf-8")))
    (OUT / "audit_report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    bad = {k: v["problems"] for k, v in rep.items() if not v["ok"]}
    print(f"{len(rep)} scenario runs audited; {len(rep) - len(bad)} clean" + (f"; problems: {bad}" if bad else ""))
