# SuryaSetu recovery: initial audit (engineering record, 17 Dec 2026)

## Version inventory
| Version | Where | Start command | Port | Status found |
|---|---|---|---|---|
| Final (submission) | branch `main` (pushed earlier to GitHub; Codespaces config) | `python tools/fullsite_serve.py` (Codespaces: after `bash data/fetch_data.sh`) | 8095 | works **when the public data has been downloaded**; fails without it |
| V2 platform | branch `platform/demonstrator`, `suryasetu/platform` | `python -m suryasetu.platform.app` / `run_v2.bat` | 8096 | starts without data; failed on the user's PC first because Python was missing |
| V3 product | same branch, `suryasetu/v3` + `web/v3` | `python -m suryasetu.v3` / `run_v3.bat` | 8097 | crashed at start-up on the user's PC |

Recovery point: tag `recovery/pre-consolidation-2026-12-17` and a full `git bundle` of all branches (`/home/claude/backups/`). `main` was not modified.

## Reproduction
1. Fresh clone of the branch with no `data/external` (exactly what the ZIP gives a Windows user).
2. `python tools/fullsite_serve.py` (Final, from `main`): `FileNotFoundError: data/external/MYTH-09_IEMS_CC/data/processed/meters_15min.parquet`.
3. `python -m suryasetu.platform.app` (V2): starts; health, plan, studio return 200.
4. `python -m suryasetu.v3` (V3): same `FileNotFoundError` inside `FS.ctx()` at start-up: the trace the user sent.
5. Non-UTF-8 locale (`LC_ALL=C PYTHONCOERCECLOCALE=0`, a stand-in for the Windows code page): V3 `/` and `/api/v3/sources` return 500 (`UnicodeDecodeError` from `Path.read_text()` without an encoding).

## Root causes
| # | Cause | Why Final "worked" | Affected |
|---|---|---|---|
| 1 | Public data (`data/external`, ~380 MB from four pinned GitHub repositories) is git-ignored and never inside the ZIP; nothing downloaded it on Windows (`fetch_data.sh` is bash only) | Final runs in Codespaces, whose `postCreateCommand` runs `fetch_data.sh` first | Final and V3 start-up; V2 network/real-data paths |
| 2 | 215 `read_text()` and 118 `write_text()` calls and 2 `open()` calls used the platform default encoding; on Windows that is a legacy code page, so UTF-8 files (₹, —, °) fail or garble | Linux / Codespaces default to UTF-8 | all versions on Windows |
| 3 | Python not installed; `python` resolved to the Microsoft Store alias | n/a | all launchers |
| 4 | V3 start-up required the full-site context eagerly | n/a | V3 could not even show the pages that need no network data |

"Run Batch": no batch feature existed in any version (searched all `.py`, `.js`, `.html`). The failing "batch" was the Windows batch-file launcher (`run_platform.bat`, then `run_v2.bat` / `run_v3.bat`) failing for causes 1–3. A scenario batch engine was then built as specified (section D of the brief).

## Architecture map (after repair)
- **One server** `suryasetu/v3/server.py`: Final's full-site backend routes + V2 platform routes + V3 routes, one UI (`web/v3`, evolved from Final's `web/suryasetu`). Final's own entry point and UI remain untouched for reference.
- **One calculation core**: site MILP `suryasetu/platform/scheduler.py` (V2), used by V3 facility cases, Tomorrow's Energy Plan and the batch engine; full-site joint LP and feeder engine unchanged.
- Data paths: `data/external/*` (downloaded), `results/*` (committed results), `var/` (local databases, batches, weather cache; git-ignored).
- Batch flow: UI `#sim/batch` → `POST /api/v3/batch` (validation, deterministic id, duplicate check) → job file `var/batches/<id>.json` → worker thread → `tomorrow.plan()` per scenario → validation → status update → UI polls `GET /api/v3/batch/<id>` every 1.5 s → report `GET /api/v3/batch/<id>/report`.

## Repairs
1. `data/fetch_data.ps1` (Windows twin of `fetch_data.sh`, same pinned commits); launchers download data on first run, set `PYTHONUTF8=1`, find the `py` launcher, explain how to install Python, retry slow pip downloads.
2. Every text read/write now states `encoding="utf-8"` (behaviour on Linux unchanged; all regression tests pass).
3. V3 starts without the network data, prints what is missing, returns a clear 503 for pages that need it, and the UI opens in a limited mode with download instructions; facility models fall back to the published copy of the demo-day weather.
4. Added: Tomorrow's Energy Plan (three sites) and the Run batch engine (see the handover).
