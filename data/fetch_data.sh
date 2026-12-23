#!/usr/bin/env bash
# Fetch the public data used by the prototype into data/external/ (not committed).
# Sources and caveats: data/DATA_SOURCES.md and docs/DATA_AND_PROVENANCE.md
#
# Each repository is pinned to the exact commit the results were produced with. An upstream repository can change
# (MYTH-09/IEMS_CC later removed its NASA POWER weather files), so an unpinned clone does not reproduce the results.
set -euo pipefail
DEST="${SURYASETU_DATA:-$(cd "$(dirname "$0")/.." && pwd)/data/external}"
mkdir -p "$DEST" && cd "$DEST"
fetch () {   # fetch <owner/repo> <dir> <commit>
  if [ -d "$2/.git" ]; then echo "$2 already present (commit $(git -C "$2" rev-parse --short HEAD))"; return; fi
  mkdir -p "$2"
  git -C "$2" init -q
  git -C "$2" remote add origin "https://github.com/$1"
  git -C "$2" fetch -q --depth 1 origin "$3"
  git -C "$2" checkout -q FETCH_HEAD
  echo "$2 at $3"
}
fetch MYTH-09/IEMS_CC                       MYTH-09_IEMS_CC                       a78a0ecdc9009db9602107aa9cbe89b60ba20a77  # CEEW meters (15-min) + NASA POWER weather
fetch divyeshBhartiya/IEXInsiderMCP         iexinsider                            d1ffd7373f9044d53d475d41d8cdbe7c2ee3abc2  # IEX DAM/RTM/GDAM 15-min, 2023-2025
fetch rohaniyer27/iex-dam-market-analysis   rohaniyer27_iex-dam-market-analysis   0e0ef9f7026efdcc89ce5abfc2451c6ea8bb1960  # IEX DAM snapshot, 24 May 2026
fetch krish-exe/Indian-Energy-Generation-Observatory krish-exe_Indian-Energy-Generation-Observatory 04173582d3e9d49af4df79cd7b7839390416aaaf  # Grid-India 15-min national data + state supply
# NASA POWER hourly weather for Mumbai (WP4/WP5): the two grid cells the city straddles, from the public API (no repo).
PY="${PYTHON:-python3}"; command -v "$PY" >/dev/null || PY=python
for CELL in "Mumbai 19.076 72.878" "Mumbai-coastal 19.0 72.5"; do
  set -- $CELL
  if [ -f "nasa_power/$1_2024-01-01_2026-03-31.parquet" ]; then echo "nasa_power/$1 already present"; continue; fi
  SURYASETU_DATA="$DEST" "$PY" "$(dirname "$0")/../tools/fetch_nasa_power.py" --city "$1" --lat "$2" --lon "$3" --start 2024-01-01 --end 2026-03-31
done
echo "Data ready in $DEST"
