# Starting SuryaSetu with Surya Nagar 300 (Windows first)

## What you need

1. **The SuryaSetu folder**, the repository or the release ZIP unpacked. For example:
   `C:\Users\you\Downloads\Energy Dataset\Suryasetu Master\SuryaSetu_Surya300`.
2. **The Surya300 data folder.** It is the folder that contains `manifest.json` and `S300-28-balanced\suryasetu.duckdb`. For example:
   `C:\Users\you\Downloads\Energy Dataset\Suryasetu Master\02_DATA_FOUNDATION\Surya300`.
   - The launcher never writes into this folder.
   - If `S300-28-balanced` holds only `database_parts\`, reassemble the database first as described in `database_parts\REASSEMBLE.md`.
3. **Python 3.11 or 3.12** from python.org, with "Add python.exe to PATH" ticked.

## Start (Windows)

1. Double-click **`run_surya300.bat`** in the SuryaSetu folder.
   - It finds the Surya300 folder automatically when it is in one of these places:
     - `data\surya300` inside the SuryaSetu folder;
     - `..\Surya300`;
     - `..\02_DATA_FOUNDATION\Surya300`;
     - `..\..\02_DATA_FOUNDATION\Surya300`;
     - `%USERPROFILE%\Downloads\Energy Dataset\Suryasetu Master\02_DATA_FOUNDATION\Surya300`.
   - Otherwise it asks you to paste the path. It remembers the path in `surya300_path.txt`, which is not committed.
2. The first run installs the Python packages, including `duckdb>=2.0.1`; the database was written by DuckDB 2.0.1. This takes a few minutes.
3. The browser opens **http://127.0.0.1:8097**. The product opens on the network **"Surya Nagar 300 (hypothetical, 300 sites)"**.

You can also set the path yourself before starting:

```bat
set SURYASETU_DATA_ROOT=C:\Users\you\Downloads\Energy Dataset\Suryasetu Master\02_DATA_FOUNDATION\Surya300
python -m suryasetu.v3
```

`SURYASETU_DATA_ROOT` accepts an absolute path, or a path relative to the current folder or the repository.

## Start (macOS / Linux)

```bash
export SURYASETU_DATA_ROOT=/path/to/Surya300
./run_surya300.sh            # or: python3 -m suryasetu.v3
```

## Options

| Variable | Default | Meaning |
|---|---|---|
| `SURYASETU_DATA_ROOT` | auto-detected | Surya300 folder |
| `SURYASETU_PROVIDER` | `surya300` | Network the product opens on. Set it to `legacy` to open on the earlier networks |
| `SURYASETU_S300_RUN` | `S300-28-balanced` | `S300-7-balanced` selects the 7-day development build (if present) |

## The earlier networks

The Final full-site network, the V3.2 SS-A network and the cement case are still in the product. Choose them in the header's **Network** selector. They need the public data:

- run `data\fetch_data.ps1` once; or
- start with `run_v3.bat`, which downloads it.

Surya Nagar 300 does not need the public data. The other launchers are unchanged:

| Launcher | Port |
|---|---|
| `run_v3.bat` | 8097 |
| `run_v2.bat` / `run_platform.bat` | 8096 |
| `python tools/fullsite_serve.py` | 8095 |

## Checking that it works

Go to **Verification & Evidence › Data source & validation**. It should show:

- the data path;
- "verified" for the manifest checksums;
- 806,400 meter rows;
- "identical" for the engine reproduction check.

If the package is missing, the header chip says **"Surya300 data unavailable"** with the reason, and no other numbers are shown in its place.
