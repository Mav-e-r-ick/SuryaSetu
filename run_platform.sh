#!/usr/bin/env bash
# SuryaSetu platform demonstrator: http://127.0.0.1:8096 (demo environment, simulated control)
set -e
cd "$(dirname "$0")"
python3 -m pip install -q -r requirements.txt
if [ -d data/external ] && [ ! -f results/platform/demo_summary.json ]; then
  python3 -m suryasetu.platform.demo
fi
python3 -m suryasetu.platform.app
