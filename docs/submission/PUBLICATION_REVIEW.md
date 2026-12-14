# GitHub and data publication review

> **Update, 14 December 2026.** The CEEW dataset (Harvard Dataverse doi:10.7910/DVN/GOCHJH, version 2) was checked
> directly: its licence is **CC0 1.0 (public domain)**, with no restricted files and anonymised meter identifiers. The
> household-data restriction below therefore no longer applies; single-household views stay withheld in public-safe
> mode as a privacy courtesy. The remaining restriction is the third-party IEX compilation. The public repository
> `Mav-e-r-ick/suryasetu` was published as a curated snapshot without history: the two 15-minute IEX curves
> (`results/p_demo.json` `price`, `results/p_data.json` `iex.snapshot.mcp`) are replaced there by their hourly means
> (each hour's mean repeated over its four intervals), internal file paths were removed from three review documents,
> and no other content differs from this working copy.

**Scope:** every tracked file on `feature/suryasetu-product-experience` at `394f44d`, plus the uncommitted Stage 14 and
submission files. Reviewed 8 December 2026. **No push has been made.** The local repository has no remote configured.

## 1. Headline finding

**The repository history must not be published as it stands.** The baseline commit `c47fc52` (27 November 2026)
already contains three kinds of data that the project's own rules restrict:
- a single recorded household's 15-minute meter series and bills;
- a 96-interval IEX price curve;
- an IEX market snapshot.

Removing the files in a new commit would not remove them from history. History must not be rewritten. Two acceptable
routes therefore remain:

| Route | What it means | Recommendation |
|---|---|---|
| A. Keep this repository private | Share it with judges by invitation only. State the data restrictions in the README. | Acceptable for the hackathon |
| B. Publish a curated public snapshot | A new public repository whose first commit is built from an allowlist. It must exclude or regenerate the restricted files listed in §3. The full private history stays private. | Required for any open-source publication |

Neither route is taken in this task. The choice belongs to the team.

## 2. Classification of tracked content

| Class | Content |
|---|---|
| **Safe to publish** | Source code (`suryasetu/`, `web/`, `tools/`, `tests/`, `firmware/`, `dashboard/*.py`, templates); synthetic configurations (`cities/`, `feeders/`, `scenarios/`); documentation in `docs/` other than the items below; `data/fetch_data.sh`, `data/DATA_SOURCES.md`, `data/catalogue/*.csv` (registers of sources and assumptions); Chart.js (MIT, licence file included); the original pitch deck (team's own work) |
| **Publish only in aggregate** | Stage results whose series are network-level, segment-level or synthetic-sector aggregates: `results/stage11*/` (public parts), `results/stage13/`, `results/full_site_demo/` manifests, `results/stage14/transformer_evidence.json` (aggregates over 44 or 84 homes; tested to hold no 96-interval series), `results/p_data.json` city-average profiles, `results/p_annual.json`, `results/p_ev.json`, `results/p_pilot.json`, `results/submission/demo_results.json` (modelled appliances only) |
| **Requires licence review** | Everything derived from CEEW meters (licence for redistribution unverified); Grid-India archive-derived intensity; NASA-derived PV shapes (open, but attribute); screenshots of the website (they show aggregates and IEX-derived money values, not curves); `results/scenario_sweep.json`, `results/strategy_config*.json` and `results/claims.json`, which name meter identifiers; documents that quote meter identifier `BR24` (`docs/PRODUCT_WEBSITE.md`, `RESULTS.md`) |
| **Restricted** | `results/p_demo.json` `meena.*` (one recorded household's meter series, device series and bills) and `price` (96-interval IEX DAM curve); `results/relay_schedules_meena.json` (that household's appliance duty cycles); `dashboard/console.html` (a built console embedding that household's data); `results/p_data.json` `iex.snapshot.mcp` (IEX snapshot curve, no licence) |
| **Exclude from GitHub** (already git-ignored, verified not tracked) | `data/external/` (all third-party raw data); `results/lake/`; `results/dt4417_profiles.csv`; every `*_cache/` folder including `results/stage14_cache/`; `results/*/internal/` (IEX-priced and meter-derived internal series); `results/full_site_demo/runs/`; `dashboard/index.html`, `dashboard/city.html`; virtual environments and `.env` files |

## 3. Restricted files: handling for a public snapshot (route B)

| File | Action in the snapshot | Effect on the product |
|---|---|---|
| `results/p_demo.json` | Regenerate a public-safe copy: drop `meena.*` and `lake.plans`, replace `price` with hourly means | The DT #4417 Customer page shows the public-safe view (already supported by `--public-safe`) |
| `results/relay_schedules_meena.json` | Exclude | None on the website |
| `dashboard/console.html` | Exclude (rebuild locally with `dashboard/build.py`) | Earlier console only |
| `results/p_data.json` | Drop `iex.snapshot` | Claims context only |
| Documents naming `BR24` | Replace with a pseudonym | Text only |

## 4. Other checks

| Check | Result |
|---|---|
| Secrets and credentials | None found. `tools/api_demo.py` uses the placeholder tokens `demo-discom` and `demo-research` against a local demonstration API. No keys, `.env` files or private keys are tracked. |
| Large files | No tracked file exceeds 2 MB. The largest are Stage 11C result JSON files (about 1.5 MB each) and a screenshot contact sheet (1.9 MB). `.git` is 64 MB; product screenshots total 31 MB. |
| Temporary files | None tracked. `__pycache__/` and `.pytest_cache/` are ignored. |
| Run outputs | Per-run website outputs (`results/full_site_demo/runs/`) are ignored. |
| Generated household series | Stage 14 per-household tables stay in the ignored cache. A test asserts that no 96-interval series exists in the Stage 14 public output. |
| Duplicate documentation | Stage reports are kept as dated records. The new top-level set (README, overview, methodology, results, limitations, data, user guide, architecture, business case) indexes them instead of repeating them. The October README is kept as `docs/PROTOTYPE_README_OCT2026.md`. |
| Stage 14B material | `research/stage14b/` holds one public NEEM survey extract (aggregate percentages) and no downloaded datasets. Safe to publish with attribution to the NEEM dashboard. |

## 5. Data that users must obtain separately

| Data | How | Terms to check |
|---|---|---|
| CEEW meters and NASA weather | `bash data/fetch_data.sh` (clones `MYTH-09/IEMS_CC`) | CEEW Harvard Dataverse terms (doi:10.7910/DVN/GOCHJH); NASA POWER |
| IEX prices | Same script (clones `divyeshBhartiya/IEXInsiderMCP`) | The compiling repository marks it "Internal POC – Not for public distribution"; IEX terms |
| Grid-India generation mix | Same script (clones `krish-exe/Indian-Energy-Generation-Observatory`) | Grid-India report terms |
| IEX DAM snapshot | Same script | No licence file |

## 6. Clean-checkout test

See `SUBMISSION_READINESS_REPORT.md` §L for the result of running the documented process from a fresh clone.
