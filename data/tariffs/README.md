# Tariff versions

This folder holds one JSON file per tariff category and validity period: `<state>_<discom>_<category>_<fy>.json`. Each file is loaded as a `suryasetu.tariff.model.TariffVersion` and billed by `suryasetu.tariff.engine.bill`. That engine is the one used by the optimiser, the backtest, the UI and the older product and platform bill helpers.

| File | Source | Validity |
|---|---|---|
| `MH_TPC-D_HT-II-Commercial_FY2025-26.json` | MERC Case No. 210 of 2024 (28 Mar 2025), Annexure 6, pp.319–320, 329–334 | 1 Apr 2025 – 31 Mar 2026 |
| `MH_TPC-D_LT-II-C-Commercial_FY2025-26.json` | MERC Case No. 210 of 2024 (28 Mar 2025), Annexure 6, pp.303–305, 329–334 | 1 Apr 2025 – 31 Mar 2026 |

## Rules

- **Rates come from an official order.** Every rate is transcribed from the official order, and the page or table it came from is in the field's `ref`.
- **The source PDF is checked.** The PDF's URL, order number and sha256 are in `source`.
- **Interpretations are recorded.** Where the order is silent, the reading used is listed in `assumptions` and registered in `data/catalogue/ASSUMPTIONS_REGISTER.csv` (`A-TAR-*`).
- **The transcription is tested.** `tests/test_tariff_engine.py::test_transcription_matches_order_pdf` re-reads the rate and ToD tables from the PDF and compares them with these files.
- **PDFs are kept out of git.** `orders/SOURCES.csv` lists them. To download them and verify their checksums, run `python tools/fetch_tariff_orders.py`.
- **Charges that are not in the order are shown, not computed:**
  - Electricity Duty and Tax on Sale of Electricity appear as `NOT_IN_ORDER` lines (amount 0), because the State Government levies them.
  - The monthly FAC / ZPPCA appears as a flagged line until a monthly rate is supplied.

## Not transcribed yet

The MSEDCL FY2025-26 tariff is not transcribed yet. Its MYT order was stayed (2 Apr 2025), and a review order (Case No. 75 of 2025) set tariffs from 1 Jul 2025. A later review order has been reported. Its validity periods must be confirmed before it is encoded.
