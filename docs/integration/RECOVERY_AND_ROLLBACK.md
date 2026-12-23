# Recovery and rollback

## Recovery points

| Point | What it is |
|---|---|
| Tag `recovery/pre-surya300-2026-12-18` | Points at `fdfe56b` (V3.2), the last commit before this integration. |
| Commit `f56a669` | The integration audit only, with no code changed. |
| Git bundle `suryasetu_pre_surya300.bundle` | Kept outside the working tree, created before any code change; it holds all branches and tags. |
| Branch `main` | Untouched, at `7dfc77f`. |
| Earlier tags | `recovery/pre-consolidation-2026-12-17` and `recovery/pre-v3.2-2026-12-17`. |

Baseline measured at the recovery tag before any change: `pytest tests` gave 753 passed and 5 skipped, and `pytest experiments` gave 24 passed. In total that is **777 passed, 5 skipped, 0 failed**.

## Rollback options (least to most invasive)

1. **Switch the default network only.** No code change is needed:
   - set `SURYASETU_PROVIDER=legacy` before starting; or
   - choose an earlier network in the header selector.

   The Surya300 routes stay available but are not the default.
2. **Run without Surya300.** Unset `SURYASETU_DATA_ROOT` and remove `surya300_path.txt`. The product starts normally, and the Surya300 pages explain that the data is unavailable. No legacy file or database was changed by the integration.
3. **Return the code to V3.2.**
   ```
   git switch platform/demonstrator
   git reset --hard recovery/pre-surya300-2026-12-18   # discards the integration commits
   ```
   Or, without rewriting the branch:
   ```
   git switch -c v32-restore recovery/pre-surya300-2026-12-18
   ```
4. **Restore everything from the bundle.**
   ```
   git clone suryasetu_pre_surya300.bundle SuryaSetu_restored
   cd SuryaSetu_restored
   git switch platform/demonstrator
   ```

## What the integration does and does not touch

**Added:**

- `suryasetu/s300/` (provider, engine, service, day-ahead, batch, API);
- `web/v3/s300.js`;
- `tests/test_s300_integration.py`;
- `tools/s300_journeys.js`;
- `run_surya300.bat` / `.sh`;
- `docs/integration/`.

**Changed (small):**

- `suryasetu/v3/server.py`: one `include_router`.
- `web/v3/index.html`: grouped navigation, Run Batch area, new page sections, script tag.
- `web/v3/app.css`: group labels.
- `requirements.txt`: `duckdb>=2.0.1`.
- `.gitignore`: `surya300_path.txt`.
- `README.md`.

**Not touched:**

- the legacy engines, databases (`var/platform.db`) and datasets;
- the 84-meter Final data;
- the cement case (`suryasetu/v3/cases.py`), which stays available on the earlier network;
- the Surya300 package, which is opened read-only only.

**Runtime state:** `var/s300/` holds run records, batches and the integrity cache. It is git-ignored and safe to delete.
