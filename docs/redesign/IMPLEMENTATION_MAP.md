# Product redesign: audit and implementation map (18 Dec 2026, 14:50 IST)

## Repository state checked before any edit

- **Code.** Branch `platform/demonstrator`, HEAD `fca11d2`, clean tree. `main` is at `7dfc77f`, untouched.
- **Recovery points.**
  - Existing tags `recovery/pre-surya300-2026-12-18`, `recovery/pre-v3.2-2026-12-17` and `recovery/pre-consolidation-2026-12-17` are kept.
  - New tag `recovery/pre-redesign-2026-12-18` at `fca11d2`, plus a git bundle `suryasetu_pre_redesign.bundle` outside the tree.
- **Data.** The Surya300 database SHA-256 `fac23dc4…` equals the value in the manifest, so the package is unmodified.

## Implementation map

| Existing capability | Existing location | Reuse or modify | Risk |
|---|---|---|---|
| Surya300 read-only provider, integrity, status | `suryasetu/s300/provider.py` | Reuse unchanged | None |
| Scenario engine (package method, reproduces stored run and 36 batch rows) | `suryasetu/s300/engine.py` | Extend: per-site-day **decisions** (approve, modify, reject) and forecast-**uncertainty** inputs. Default inputs stay identical | Equivalence must stay exact; tests guard it |
| Run identity, active run, every view | `suryasetu/s300/service.py` | Reuse. Add a larger cache so comparisons do not evict the active run | Memory (≈80 MB per cached run) |
| Day-ahead plan (replay against future scenario) | `suryasetu/s300/dayahead.py` | Reuse inside each facility's "Tomorrow" tab | None |
| Stored against live batch | `suryasetu/s300/batch.py` | Reuse unchanged | None |
| `/api/s300/*` | `suryasetu/s300/api.py` | Extend: recommendations, decisions, assistant, impact, supply-mix scenario, integrations, directory, demo reset; **role scoping** (consumer, discom, sldc) | Back-compatible: no role means the planner view used by existing tests |
| Site journeys (home, mall, plant), transformer VB, feeder, DISCOM, SLDC, Explorer, portfolio, batch, stakeholder accounts, evidence | `web/v3/s300.js` | Reuse as components. Pages are regrouped into Consumer, DISCOM and SLDC portals. Charts are kept | Element-ID clashes between pages (already isolated by `solo()`) |
| Legacy networks (Final, V3.2, cement) and the network selector | `core.js`, `v3.js`, `v32.js`, … | Unchanged; the selector keeps working | Navigation must switch cleanly |
| Recommendation and approval | Platform V2 (`suryasetu/platform/recommend.py`, SQLite) on the *legacy* platform only | **Missing for Surya300**: build a lifecycle wired into the engine | Core new work |
| Protocol encoders (DLMS/COSEM, OCPP 1.6J, OpenADR 2.0b), Modbus mock, AMI/MDMS demo | `suryasetu/dlms.py`, `ocpp.py`, `openadr.py`, `platform/integrations.py`, `platform/ami.py` | Reuse in the Integration Centre. Run real encode/decode round trips on Surya300 data | Status must not overstate (no device or server attached) |
| Roles and consent model | `suryasetu/platform/security.py` (legacy platform) | Mirror its scope rules in the Surya300 API | No login in the local demonstrator (stated) |

## Broken, incomplete or decorative items found

1. **No landing page.** The product opened straight into a monitoring dashboard.
2. **No Surya300 approval workflow.** Consumers could only opt out, mark equipment unavailable or override a day, and there were no recommendation statuses.
3. **No Office experience.** Offices shared the mall page with a note.
4. **No assistant.**
5. **No Integration Centre for Surya300.** The legacy `ev/integration` page describes the earlier network.
6. **The SLDC view lacked a supply or generation context** and any scenario comparison.
7. **No role enforcement on `/api/s300`.** SLDC aggregation was correct by construction but not enforced.
8. **The "Effect of the last change" panel** could appear on unrelated pages (known limitation in the previous handover).
9. **Wording.** In the Surya300 navigation, "Tomorrow's Energy Plan" was a separate page. It now lives inside each facility.
