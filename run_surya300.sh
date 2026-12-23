#!/usr/bin/env bash
# SuryaSetu with the Surya Nagar 300 data foundation: http://127.0.0.1:8097
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONUTF8=1
if [ -z "${SURYASETU_DATA_ROOT:-}" ] && [ -f surya300_path.txt ]; then SURYASETU_DATA_ROOT="$(head -n1 surya300_path.txt)"; fi
if [ -z "${SURYASETU_DATA_ROOT:-}" ]; then
  for d in data/surya300 ../Surya300 ../02_DATA_FOUNDATION/Surya300 ../../02_DATA_FOUNDATION/Surya300; do
    [ -f "$d/manifest.json" ] && SURYASETU_DATA_ROOT="$(cd "$d" && pwd)" && break
  done
fi
if [ -z "${SURYASETU_DATA_ROOT:-}" ] || [ ! -f "$SURYASETU_DATA_ROOT/manifest.json" ]; then
  echo "Set SURYASETU_DATA_ROOT to the Surya300 folder (it contains manifest.json and S300-28-balanced)." >&2; exit 1
fi
if [ ! -f "$SURYASETU_DATA_ROOT/S300-28-balanced/suryasetu.duckdb" ]; then
  echo "S300-28-balanced/suryasetu.duckdb is missing; reassemble it as described in database_parts/REASSEMBLE.md." >&2; exit 1
fi
export SURYASETU_DATA_ROOT
echo "$SURYASETU_DATA_ROOT" > surya300_path.txt
python3 -m pip install -q -r requirements.txt
exec python3 -m suryasetu.v3 "$@"
