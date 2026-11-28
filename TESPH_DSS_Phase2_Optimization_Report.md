# TESPH-DSS — Phase 2 optimization and acceptance report

**Disposition: controlled acceptance-testing candidate; not production-certified.**

Base: `TESPH_DSS_Forecast_Optimized_Candidate.zip` (Phase 1, 615 files). The published `tesph-ready-dss` branch was not changed. The complete candidate is a separate package. The patch applies to Phase 1, not directly to the original GitHub branch.

## Root cause and changes

A cProfile run of Phase 1 against the complete genuine baseline recorded 124.55 s instrumented duration. Cumulative SKU forecasting was 74.59 s, SKU metric computation 29.90 s, rolling-origin backtesting 18.23 s, nested tuning 11.28 s, final tuning 6.78 s, and transaction preparation 18.47 s across the whole pipeline. These are nested timings, not additive. Duplicate validation metrics were computed in per-SKU model selection and then again for reporting. Historical and official paths now reuse these metrics. Recursive moving-average calculations across origins are vectorized, and final recursive MA stores only its required tail. Full validation windows and parameter searches remain intact. Intermediate source tables select the required columns. Descriptive movement and sales velocity share the same calculated average. The final projection retains cancellation reasons; an intermediate comparison exposed their omission and the final version corrects it, with a regression test.

The explicit audit-history persistence failure resulted from dropping histories at save time. Persistence now honors explicitly provided full histories; ordinary UI forecasting still uses retain_history=False. Refund invalidation was formerly short-circuited by a file-stat-based cache. The new fingerprint reads committed evidence and coverage together and hashes record contents, schema and coverage. Tests cover quantity changes, request status, coverage changes, identical reupload, and rollback. The two original failing tests were not changed. This invalidates the old dependency version and can cause one expected initial recomputation after deployment.

The raw runtime cache is bounded to one resource, returns independent session views (copy-on-write for compatible pandas, deep copies otherwise), and avoids the serialized shared cache copy. The authority token includes source database, WAL and baseline file identity; a changed authority clears old derived session data and reloads. Forecast fragments check active sales and stock revisions before rendering, and use a full-app rerun for stale authority. This is single-process backend protection, not distributed transaction isolation or real simultaneous-browser certification. A failed authority reload hides incompatible prior results. A parser-normalization experiment had exact values and dtypes but increased whole-run peak RSS; it was rejected and the Phase 1 ETL parser retained.

## Performance and parity

The first successful optimized run measured 26.31 s official forecasting, 38.66 s connected initialization and 771 MiB whole-process peak. A final repeat after restoring the cancellation column is shown below. Runs are individual measurements, not averages; other benchmark work shared the host. RSS is the process high-water mark, rounded to whole MiB, including isolated fresh session restore. The harness uses a minimal session shim and does not measure actual UI cache serialization or rendering.

| Metric | Phase 1 reference | Phase 2 final repeat |
|---|---:|---:|
| Sales load (s) | 13.658 | 13.132 |
| Official forecasting (s) | 44.930 | 27.170 |
| Connected initialization (s) | 57.790 | 40.649 |
| Same-session reuse (s) | 0.003 | 0.059 |
| New session restoration (s) | 9.034 | 9.158 |
| Total measured run (s) | 80.652 | 63.445 |
| Peak process RSS (MiB) | 867.000 | 767.000 |


Phase 1 previously reported historical cold 48.026 s and peak 742.38 MiB. Phase 2 historical benchmark (same Aug 3, 2022 cutoff, final forecasting code; before cancellation-column-only correction): 26.379 s cold, 0.000447 s active hit, 0.095592 s persistent hit, 741.36 MiB process peak; 30 display-only filter calls median 0.007803 s, max 0.012365 s. Active DataFrame footprint 4,713,987 bytes; disk-restored 4,758,847 bytes. Exactly 4,746 daily forecast rows, 646.1214027806265 units, five forecast tables matched reference values exactly; all 197,568 detailed validation rows matched after persistence (dtype equality relaxed only on SQLite restore). Earlier Phase 2 intermediate historical run measured 24.443 s; the final relevant benchmark is 26.379 s. No browser or network timings. Official initial results: 226,203 sales, 1,980 stock, 3,360 forecasts (all zero), 480 risk and replenishment rows, 462 MCA ranks, 2,839 refund requests, 7,451 counted units and 48 unresolved lines. All 19 compared forecast and decision output tables have equal hashes of values/index/dtypes/columns. All 14 descriptive tables match exactly in a separate comparison using coverage end April 24, 2026, including 21 cancellation groups. Hashes are in evidence; equality is empirical for these inputs, not a proof for all future datasets. No methodology changes, no deliberate forecast approximations or source-identifier changes.

## Regression evidence

Final corrected backend run: 147 passed, 3 AppTest cases explicitly deselected, 8 warnings (38.25 s). An additional newly added regression for cancellation reason and sales velocity passed separately (0.61 s), for 148 distinct passing cases. Syntax checked 232 Python files. Both inherited persistence failures passed. All 77 baseline integrity checks (76 LFS and one workbook) passed.

The broader run initially attempted 150 cases: 147 passed and three AppTest imports failed because Streamlit is absent. The three tests were not modified: `test_real_priority_page_renders_saved_table_after_fresh_session`, `test_dashboard_restores_directly_across_refresh_login_and_stock_replacement`, `test_three_criterion_connected_pipeline_and_frontend`. They remain pending, not counted as passed. A full normal pytest collection attempt on Phase 2 prior to final changes collected 514 tests and reported 21 collection errors. Full suite execution was blocked by unavailable dependencies. See raw logs included in audit evidence. FutureWarnings from the existing MCA fillna code remain, relevant for Pandas 3 validation.

The tested backend includes transaction append, duplicate and concurrent upload handling, schema/atomic publication failure rollback, transaction replacement/reset, real historical reupload idempotency, synthetic later export, stock snapshot replacement, refund evidence updates and rollback, recommendation cache identity, forecast invalidation, same-process historical cache concurrency and simulated session authority changes. Real October 2026 client data was not provided. These are representative backend checks; complete later-data end-to-end browser and cross-session operational validation is outstanding. Real Streamlit cache serialization and chart/table rendering memory have not been measured. The current application uses a shared authoritative business dataset; no change was made to existing access/authorization policies.

## Dependency verification and limits

Available backend: Python 3.13.5, Pandas 2.2.3, NumPy 2.3.5, OpenPyXL 3.1.5, FileLock 3.29.0. Streamlit, PyArrow and Altair were unavailable. A fresh Python 3.13 venv install of requirements-dev.txt failed because the package source supplied no NumPy distributions. An isolated environment with preinstalled system packages also failed to obtain Streamlit 1.64.0. Requirements.txt is unchanged from Phase 1; provisional ranges, not a verified lock. Do not claim the user’s Pandas 3.0.1 / Python 3.13.3 runtime has been reproduced. No actual AppTest, browser, concurrent browser, production cloud or health-check verification. Cloud EOF cause remains uncertain, and 2,031 MiB Cloud RSS is not comparable with local shim process memory. Cloud resource headroom and persistence across container restarts are not established.

## Publication and acceptance instructions

1. Keep the published `tesph-ready-dss` branch intact. Extract complete candidate in a separate folder. Verify `python baseline_integrity.py --all-lfs` (76 LFS files plus original stock workbook). Review `phase2_manifest.json` for source hashes. Do not use a GitHub ZIP containing LFS pointers as the runnable system.
2. In a clean Python 3.13 environment, install `python -m pip install -r requirements-dev.txt`, run `python -m pip check`, then `python -m pytest -q --tb=short` with real Streamlit. Run `python qa/benchmark_phase2.py` for backend comparison (not a substitute for browser). For the Phase 1 comparison, use `python <phase2-folder>/qa/benchmark_phase2.py --root <phase1-folder>`.
3. Configure authorized secrets privately and run `python -m streamlit run app.py`. Verify login, baseline statuses, historical cutoffs A→B→A, all filters, reset, product selection, pagination, complete exports and navigation; test multiple independent sessions, stock/refund/transaction updates in disposable storage, and failed uploads. Record actual complete interaction times and process RSS across repeated runs. Never test destructive replacements against the production business authority.
4. If acceptance passes, publish to a distinct branch such as `tesph-forecast-phase2`, never overwrite main or tesph-ready-dss. Use existing LFS-aware local checkout, copy candidate, verify hashes and diff, exclude local credentials and runtime DBs. Select Python 3.13 and app.py in a private Streamlit Cloud test app. Confirm all LFS objects materialize; monitor logs, RSS and health checks under repeated historical requests and simultaneous sessions. Keep previous branch as fallback. Only promote after documented Cloud acceptance.

## Package integrity and modified files

620 files in complete archive; 11 modified, 5 added, 0 removed relative to Phase 1. The patch includes the 16 modified/added files only.

| File | Change |
|---|---|
| `TESPH_DSS_Phase2_Optimization_Report.md` | Engineering report |
| `analytics_calculations.py` | Avoid redundant projections; isolated CoW-aware prepared cache copies |
| `analytics_pipeline.py` | Required columns plus cancellation reason; reuse sales velocity |
| `audit_reports/phase2_verification_evidence.txt` | Raw test and benchmark logs |
| `category_scope.py` | Narrow complete-month input |
| `forecasting_calculations.py` | Bound recursive moving-average history |
| `pages/demand_forecast.py` | Authority checks and safe reruns |
| `phase2_manifest.json` | Current file hashes |
| `qa/benchmark_phase2.py` | Genuine-data official hash/RSS harness |
| `qa/verify_automatic_baseline.py` | Shim compatibility for resource cache |
| `sku_forecasting.py` | Single-pass metrics, vectorized MA tuning, narrower histories |
| `tests/test_phase2_optimization.py` | Numerical, persistence, authority and projection regression |
| `utils/historical_forecast_cache.py` | Reuse SKU metric tables |
| `utils/loading_cache.py` | Bounded shared runtime resource and session isolation |
| `utils/recommendation_store.py` | Committed refund evidence revision hashing |
| `utils/state.py` | Preserve explicit audit histories; refresh sales/stock authority |


The included earlier manifests are historical evidence, not the manifest for Phase 2. The current `phase2_manifest.json` excludes its own hash and lists all other packaged files. All 164 original CSV/XLSX datasets are byte-identical to Phase 1. No source dataset, prior audit artifact or test was removed. No actual credentials or runtime databases intentionally added. The archive verification is static, not deployment certification.
