# TESPH-DSS | Sales Forecast optimization — engineering handoff

**Candidate only.** Source: `tesph-ready-dss`, commit `58656ef242f90141ccfeb2a53e5f8ba7a73fe37f`, supplied GitHub archive. No remote edits or deployment performed. All 76 LFS payloads restored from the earlier verified archive, matching original pointer SHA-256 and byte size. All 164 original CSV/XLSX files byte-identical to the restored original. The uploaded ZIP alone contained pointer files, not the full dataset. Do not deploy a pointer-only ZIP.

## Diagnosis and implementation

- Original `pages/demand_forecast.py` lines 1944 and 1982 called `st.rerun(scope="fragment")` from code also executed during full-app reruns. Streamlit disallows fragment-scoped reruns during full-app execution. New code uses full-app reruns only for cutoff transitions/recovery, leaves ordinary display interactions in the fragment, and applies pending widget updates before creation. Range widgets receive the correct two-date default and bounded inputs. Reset clears historical selection; applied dates are validated. Actual browser behavior still needs verification.
- Original `utils/historical_forecast_cache.py` lines 407–408 cached six full results via `st.cache_data`. Full detailed validation tables were returned to UI and deserialized on historical retrieval. New active session holds one display projection; SQLite stores complete evidence separately from the compact projection; full validation can be explicitly retrieved with `display_only=False`. Six saved rows per scoped input and 24 overall are retained (row-count bounds, not a tested byte quota). A new cache version excludes incompatible old rows without rewriting their content. Owner, dataset revision, inventory snapshot, category scope, historical cutoff and methodology implementation are part of the key. Process-local lock rechecks persistent storage before computing; a simulated two-session test demonstrates one computation for the same key. This is not a distributed lock. Old incompatible cache entries may remain on disk until pruning.
- `pages/demand_forecast.py`: ordinary category/item-code/date filters use forecast rows, not the model pipeline; charts use cached preceding-seven-day transaction projection, product prices use only relevant columns, historical variation labels are limited to the cutoff, compact page cache limited to two entries. Added 50-row pagination; exports and KPIs still use the entire filtered set. Cutoff requests use a revision computed once per authoritative DataFrame identity. Errors are handled with safe messages; explicit Apply can retry a failed selection. Streamlit handles in-flight execution; duplicate expensive requests in one process reuse persisted historical output where compatible. No claim of verified button disabling or simultaneous real browser sessions.
- `sku_forecasting.py` / `forecasting_pipeline.py`: optional `retain_history=False` frees large intermediate history outputs after use; default full API remains available. Stock-linked UI path uses the smaller result, with owner-scoped cache and shared forecast lock. `analytics_calculations.py` bounds prepared-data cache to one entry; may increase recomputation after different scopes. `utils/recommendation_store.py` adds non-executable compressed IEEE float serialization for native float32/64, with legacy JSON decoding, preserving exact forecast values and identifier strings. `utils/state.py` clears historical view/revision on successful active-session input invalidation. Cross-session transaction authority refresh remains a separate limitation; existing active sessions may need reload/relogin after an upload in another session.
- `requirements.txt`: Streamlit constrained to 1.64.x (user's working local minor version); PyArrow constraint revised from >=14,<25 to >=25,<26 (includes user's 25.0.1). Other existing compatible ranges retained. These are candidate bounds, not a tested exact lock. Python 3.13 must be selected in Community Cloud advanced settings. Do not claim clean environment compatibility until installation and `pip check` succeed. A full local pip freeze was deliberately not copied.
- Cloud health-check EOF proves connection termination only. Actual OOM, process eviction, infrastructure failure, or rerun exception cannot be distinguished without process/Cloud logs. Cloud-reported forecast time 75.16s and peak 2,031 MiB are user-provided observations, not comparable to this Linux backend benchmark.

## Measured performance

Environment: Python 3.13.5, pandas 2.2.3, NumPy 2.3.5, OpenPyXL 3.1.5; Streamlit, Altair, PyArrow unavailable. Installation attempt for Streamlit 1.64.0, PyArrow 25.0.1 and Altair 6.3.0 failed because packages were unavailable from the environment's pip source. Tests use the genuine analytical backend and minimal session/cache shim, not a simulated browser or Cloud resource profile. One run each; timing variability and concurrent test CPU contention are possible. No claim of statistically robust throughput.

| Historical cutoff 2022-08-03 | Original | Candidate |
|---|---:|---:|
| Input load (s) | 11.154 | 12.774 |
| Cold forecasting / save (s) | 45.891 | 48.026 |
| Persistent retrieval (s) | 1.804 | 0.0793 |
| Active session retrieval (s) | Not separately measured | 0.000712 |
| Active DataFrame bytes | 85,532,125 | 4,713,987 |
| Historical process peak RSS (MiB) | 741.289 | 742.379 |
| SQLite file (bytes) | 4,472,832 | 4,501,504 |
| Median display-only subset (s) | Not measured | 0.00515 |
| Max display-only subset (s) | Not measured | 0.00858 |

30 repeated saved-row category/single-product and three-day period subset operations; excludes Streamlit rendering, network and full application reruns. One-time input content revision 0.258s. Active result footprint down 94.49%; persistent hit about 22.7x faster. These are component-level improvements, not a guarantee of one-second UI response. Full process peak and cold run did not improve. No baseline display-only timing was recorded. New SQLite projection trades a small disk increase for much smaller decoded data.

| Official baseline | Original | Candidate |
|---|---:|---:|
| Load transactions (s) | 12.454 | 12.264 |
| Forecast stage (s) | 39.26 | 40.75 |
| Forecast stage completion RSS (MiB) | 679 | 582 |
| Connected initialization (s) | 49.788 | 53.066 |
| Same-session reuse (s) | 0.00208 | 0.00209 |
| New-session restore (s) | 6.375 | 8.775 |
| Overall process peak RSS (MiB) | 879.281 | 894.840 |

Genuine baseline 226,203 x 76; 1,980 stock; 3,360 daily forecasts, all zero; 480 risk and replenishment rows each; 462 MCA rows; 2,839 refund requests, 7,451 counted units, 48 unresolved. Stock sellability pending client confirmation; no operational date candidates. Automatic baseline initialization and subsequent reuse passed in both versions. These checks compare counts, zero demand, refund and safety invariants, not every official MCA cell. Historical exact comparison covers five cold and persisted result frames (forecast_output, best_methods, validation_metrics, category_forecast, product_forecast) plus all 197,568 full validation_detail rows (exact values; restored dtype differences permitted), 4,746 daily records, 646.1214027806265 projected units. Same forecasting models and model selection. Tests also include positive and zero-demand scenarios and future-data leakage checks. The cold-start and overall memory target remain unmet. Peak process memory under real browser concurrency not measured.

## Test results

- 47 passed focused forecast, calculation, category, identifier, automatic baseline, dataset readiness and safeguard tests, including 3 new optimization tests.
- 5 passed / 17 deselected: selected runtime lifecycle tests (new/partial upload, later synthetic export, failed schema and invalid upload, concurrent duplicate upload).
- Recommendation persistence: 14 passed, 2 failed, 2 browser tests deselected; original reproduced the identical two failures under the same shim. `test_bundle_round_trips_chunked_forecast_history` expects an already-excluded `sku_dataset`; `test_dependency_fingerprint_tracks_return_evidence_and_coverage` sees unchanged fingerprint for a mocked evidence change. Do not delete these tests or interpret them as passing. The second merits further review in a real dependency environment before operational use. The first conflicts with prior intentional history exclusion; audit retrieval of historical validation records is separately tested.
- Full Python syntax parse: 230 files. Original CSV/XLSX files unchanged; 76 verified LFS and 77 integrity checks (including original stock workbook). No full pytest suite or browser AppTest executed, no deployment measured.

## Methodology and provenance

Preserved the mathematical forecasting functions, configuration, sales qualification and category eligibility, nested chronological rolling-origin validation, adjusted MAPE/RMSE method selection, horizon of seven days, three MCA criteria/equal weights and normalization, priority classes, inventory risk and Target Stock Level/replenishment formulas, source identities, cutoff isolation and operational safeguards. No source dataset changed. Source changes affect data movement, retention, cache identity, serialization, error handling and rendering; `sku_forecasting.py` has history-retention switches, not changed fitting/selection formulas. No hardcoded forecast results. The pre-existing `final_system_manifest.json` remains historical audit evidence; use `forecast_optimization_manifest.json` for this candidate's file hashes (manifest excludes itself). Git newline normalization may change text bytes after commit.

## Remaining work / acceptance gates

1. Clean Python 3.13 installation with Streamlit 1.64, pandas 3.0.1 and PyArrow 25.0.1 or another compatible resolved set; run pip check, verify AppTest and manual browser. No clean installation could be performed here. Pin exact dependencies only after compatibility verification. Other page fragments are outside the Sales Forecast fix.
2. Real local and Cloud browser test: login and data initialization; Category, search including literal leading-zero codes, date range, cutoff A/B/A, Apply, Reset, product selection, pagination, export parity, reload, rapid submissions, different accounts, failed historical request retry. Measure actual end-to-end latency, RSS and repeated-filter plateau; inspect Cloud logs for OOM and traceback. Cloud process headroom is not established. Existing cross-session active transaction snapshot refresh is not fully addressed; log out/reload sessions after a transaction upload and confirm authoritative data before interpreting results. External update behavior, parallel Cloud processes and filesystem persistence across restarts remain unverified. A process-local cache/lock is not durable across Cloud restarts.
3. On a disposable copy, verify actual October 2026 and future export uploads, valid stock replacement and refund replacement, failed upload rollback, cache invalidation, revised forecast/MCA/risk/restock outputs and historical isolation. The later export test uses synthetic records; no real October export was supplied. Do not treat the baseline historical stock as current sellable inventory.
4. Investigate both inherited persistence test failures and complete full regression suite. Do not certify production or final-defense readiness from this report alone.

## Local verification and deployment

Use a fresh extracted candidate (not the live runtime folder); verify original `tesph-ready-dss` remains as backup. On Windows PowerShell, from root containing app.py:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe baseline_integrity.py --all-lfs
.\.venv\Scripts\python.exe -m pytest -q tests/test_forecast_optimization.py tests/test_forecasting_calculations.py tests/test_product_history_forecast.py tests/test_forecast_view_audit.py tests/test_display_filters.py tests/test_recommendation_persistence.py
.\.venv\Scripts\python.exe qa/benchmark_forecast_optimization.py
.\.venv\Scripts\python.exe qa/verify_automatic_baseline.py
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Configure the existing auth secrets privately. Do not upload .venv, secrets or runtime DB files. For a deployment comparison create a new worktree/branch `tesph-forecast-optimized` from commit `58656ef242f90141ccfeb2a53e5f8ba7a73fe37f`; overlay the candidate files or the small patch after verifying the source LFS payloads. Check `git diff --stat`, `git diff --cached --name-only -- '*.csv' '*.xlsx'` (expect none), `python baseline_integrity.py --all-lfs`, `git lfs fsck`, commit and push only the new branch after approval. Do not merge main or approved branches. In Streamlit Community Cloud select repository `Charcoal25/Streamlit-Community-Cloud`, branch `tesph-forecast-optimized`, entry `app.py`, Python 3.13 in Advanced settings, authorized secrets, private app access. Check deployed LFS availability and logs. If a deployment fails, retain the original branch; do not publish speculative changes or overwrite accepted business data. A durable database service is needed for uploads that must survive Cloud filesystem resets.

References: Streamlit `st.rerun` API https://docs.streamlit.io/develop/api-reference/execution-flow/st.rerun ; deployment settings https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy ; PyArrow releases https://pypi.org/project/pyarrow/25.0.1/ .

## Complete modified and added file list
- Modified: `analytics_calculations.py`
- Modified: `forecasting_pipeline.py`
- Modified: `pages/demand_forecast.py`
- Modified: `requirements.txt`
- Modified: `sku_forecasting.py`
- Modified: `utils/display_filters.py`
- Modified: `utils/forecast_view.py`
- Modified: `utils/historical_forecast_cache.py`
- Modified: `utils/loading_cache.py`
- Modified: `utils/recommendation_store.py`
- Modified: `utils/state.py`
- Added: `utils/forecast_execution.py`
- Added: `tests/test_forecast_optimization.py`
- Added: `qa/benchmark_forecast_optimization.py`
- Added: `TESPH_DSS_Forecast_Optimization_Report.md`
- Added: `forecast_optimization_manifest.json`
- Added: `audit_reports/forecast_optimization_test_evidence.txt`
