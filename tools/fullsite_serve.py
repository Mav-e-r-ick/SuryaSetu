"""
Launch the SuryaSetu product website (operations, flexibility planner, verification and evidence).

    python tools/fullsite_serve.py [--port 8095] [--public-safe]
    then open http://127.0.0.1:8095          (the earlier five-step page stays at /legacy)

--public-safe withholds single-household series and bills (Meena: one real CEEW meter; licence unverified).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8095)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--public-safe", action="store_true", help="withhold single-household series and bills")
    a = ap.parse_args()
    import uvicorn
    from suryasetu.experiments.fullsite import server
    server._state["public_safe"] = a.public_safe
    server.ctx()                       # build the model once before serving (~5 s)
    print(f"SuryaSetu: http://{a.host}:{a.port}" + ("  [public-safe]" if a.public_safe else "  [local view]"))
    uvicorn.run(server.app, host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
