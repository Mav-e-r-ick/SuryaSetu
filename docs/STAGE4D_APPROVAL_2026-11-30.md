# Stage 4D approval record (30 November 2026)

The project team approved Stage 4D on 30 November 2026, using the **reduced, approximately 14-CPU-hour experiment set** of `docs/STAGE4D_AUDIT_AND_PLAN.md` (preserved unchanged, sha256 `789b9bc6…e222`). The conditions are recorded here as given.

1. Save the audit and approved plan in `docs/`, preserving the original audit and stage reports.
2. As-of data layer behind a feature flag, **OFF by default**. The default path must preserve accepted Stage 4B results bit-identically. The corrected path is enabled explicitly for Stage 4D experiments.
3. Test all four data-integrity issues and all seven leakage tests. Treat copy-home contamination separately from future-data leakage. Exclude synthetic copies from independent household forecast-accuracy claims, and use **grouped validation by original meter**.
4. Compare home-specific AC forecasts with percentile baselines (grouped validation on the original AC meters). Keep the expected aggregate AC load separate from conservative household-level flexibility estimates.
5. Comfort-band caps of 2, 4 and 8 K·h/day **per controlled zone**, and the **+10 % matched-persistence** comparison. Report the mean, 95th percentile and maximum. Document zero-baseline cases. These thresholds are experimental and are not to be presented as universal comfort standards.
6. Port household overrides and non-acknowledgement into the feeder simulation. Test planner hard constraints, execution-time safety nets and the service-first objective as **separate experimental arms**.
7. **Network limits are feasibility gates.** Never force an EV or appliance schedule that violates a network constraint, and report infeasible cases explicitly.
8. Include representative feeder scenarios, weather sensitivity, and the L1-versus-lexicographic fallback comparison. Freeze the manifest, test dates, seeds and comparison methods before the long runs.
9. Make the approved README and docstring corrections, and add a dated Stage 4C correction addendum without rewriting the Stage 4C report.
10. Preserve accepted Stage 2–4B results, Stage 4C historical results, production behaviour and Git history. Promote nothing experimental.
11. No OpenDSS, new packages, external APIs, frontend or hardware work. Commit no raw external data, derived household-level data, caches or restricted files.

Deliverable: one Stage 4D report with results, failed tests, limitations, scenario-level comparisons, and an accept / revise / reject recommendation for each experimental change. Stop for review before any production change.
