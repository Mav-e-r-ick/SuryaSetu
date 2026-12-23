# V2 release and handover

Release: SuryaSetu platform V2 demonstrator · 17 Dec 2026 · branch `platform/demonstrator` (local, **not pushed**).

## A. Summary
V2 turns the V1 platform demonstrator into an interactive product demo: a Demo Studio that runs a full day through
the real engines with failure injection; a richer consumer "Tomorrow" view with modify-time and no-action; a
multi-DT DISCOM view on feeder F-2 computed by the unchanged feeder engine; an MDMS adapter with a real contract in
demonstration mode; API keys and admin views; a pricing calculator that invents no prices; and 24 V2 documents with
10 diagrams. Full regression: 695 passed, 5 skipped, 0 failed.

## B. Scope delivered vs the brief
See `V2_TEST_AND_ACCEPTANCE_REPORT.md` (acceptance table) and `V2_IMPLEMENTATION_BACKLOG.md` (20 of 27 items done;
the rest need partners, approvals or data).

## C. What changed
New: `suryasetu/platform/{studio,network,ami,provenance,pricing}.py`, `web/platform/studio.{html,js}`,
`tools/platform_feeder.py`, `tools/v1_uiflow.js`, `tools/v2_uiflow.js`, `tests/test_platform_v2.py`,
`results/platform/feeder_fdr2.json`, `docs/v2/`.
Modified (platform layer only): `app.py`, `automation.py`, `balance.py`, `config/tariffs.json`, `db.py`,
`recommend.py`, `scheduler.py`, `service.py`, `web/platform/{app.js,app.css,charts.js}`, `tests/test_platform.py`
(one assertion, documented), `README.md` (V2 section).
**Not modified**: any production-engine module, any stored result outside `results/platform/`, the pitch deck, the
judge run `2bdbb2a7df23e367` inputs.

## D. How to run
`python -m suryasetu.platform.app` → `http://127.0.0.1:8096` and `/demo-studio`. Optional: `python
tools/platform_feeder.py` (≈ 4 min, needs `data/external`) regenerates the F-2 result. Tests: `python -m pytest tests
experiments -q`. Browser checks: `node tools/v2_uiflow.js` with the app running.

## E. Architecture
`V2_SYSTEM_ARCHITECTURE.md`, `V2_NETWORK_ARCHITECTURE.md`, diagrams in `docs/v2/diagrams/` (Mermaid source + PNG).

## F. Data and provenance
`V2_DATA_PROVENANCE.md` (12 classes), `V2_DATA_DICTIONARY.md`. Mode B data is SYNTHETIC; DT-01 households are modelled
from 84 real meters; household-level data stays in `var/` (git-ignored).

## G. Tests and results
695 passed, 5 skipped (13 min). 19 new tests. Playwright V1 and V2 flows: no page errors; only deliberate 422s.

## H. Demonstration
`V2_DEMONSTRATION_GUIDE.md` (ten-minute script and honest answers).

## I. Integrations
`V2_AMI_HES_MDMS_INTEGRATION.md`, `V2_DISCOM_INTEGRATION.md`, `V2_API_SPECIFICATION.md` (64 routes, 21 new). No real
utility, AMISP, SLDC or device is connected.

## J. Security, privacy and safety
`V2_CONSENT_AND_PRIVACY.md`, `V2_AUTOMATION_SAFETY.md`. API keys hashed and scoped; critical loads never automated;
every command SIMULATED.

## K. Business
`V2_CUSTOMER_SEGMENTATION.md`, `V2_CUSTOMER_JOURNEYS.md`, `V2_SALES_AND_GTM_STRATEGY.md`,
`V2_PRICING_AND_UNIT_ECONOMICS.md`, `V2_COMPETITOR_ANALYSIS.md`, `V2_ECONOMIC_VALIDATION.md`,
`V2_COMMERCIAL_PILOT_PLAN.md`.

## L. Known limitations
`V2_KNOWN_LIMITATIONS.md`.

## M. Risks
`V2_RISK_AND_BOTTLENECK_REGISTER.md`: 15 bottlenecks; P0 = data access, device control path, DISCOM economics, cyber
security, privacy compliance.

## N. Decisions waiting for the owner
1. Push branch `platform/demonstrator` to `Mav-e-r-ick/SuryaSetu`? (not done)
2. Apply the two-tier engine fix behind a flag? (not done)
3. Any external hosting or deployment? (not done)
4. Approach a DISCOM, AMISP or C&I site for the pilot in `V2_COMMERCIAL_PILOT_PLAN.md`?

## O. Checkpoints and package
Local commits by Buddharatna Hingole (via `gitc.sh`): `efe5536` (V2 engines and APIs), `6b0d634` (V2 UI, pricing,
tests), and the documentation commit that adds this file. Package: `SuryaSetu_platform_V2.zip` (`git archive` of the
branch; excludes `var/`, `data/external/` and other git-ignored files).
