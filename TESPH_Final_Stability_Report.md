# TESPH-DSS — Final stability and analytical acceptance report

## Release status
Candidate for controlled local acceptance, not production-certified. Based on the uploaded `Streamlit-Community-Cloud-tesph-complete.zip`. No repository writes. All 643 original files retained. 76 LFS pointers restored with the original SHA-256 and byte sizes using the earlier complete Historical Acceptance archive; 164 CSV/XLSX source and evidence files unchanged, 77 integrity checks passed. Original frontend stylesheet and six bundled precomputed assessments are unchanged. The original upload itself is retained separately.

## Root causes and changes
These are reproducible source-level problems, not a definitive explanation of all Cloud failures; no current Cloud logs or process termination evidence were supplied. Ordinary display filtering should not retrain models. Existing forecast and prescriptive computation paths and approval rules were retained. The improvements are targeted at navigation, data preparation for display, report serialization, and presentation.

| File | Change |
|---|---|
| pages/demand_forecast.py | Share applied assessment dates; use saved-only retrieval on navigation, explicit calculation when unavailable, distinguish historical official-date cutoff from Latest, preserve small positive values and full-precision demand export, cached public CSV. |
| pages/product_prioritization.py | Content-aware bounded CSV cache. |
| pages/replenishment_recommendations.py | Actual restock quantity column, detail evidence and formula substitution, explicit fallback assumptions, precise nonzero demand, unavailable status, aligned display group/counts and export, reuse captured datasets. |
| pages/sales_product_analytics.py | Replace unsafe fragment-only reruns with app-scope rerun; avoid invoking a dialog twice during one full run. May incur a full rerun during dialog interactions. |
| pages/stock_out_risk.py | Limit table to 50 rows/page, retain full filtered summary and export, preserve small positive quantities, scope display cache by owner and dependency revision, cache CSV. |
| utils/display_filters.py | Apply shared date overrides before widget creation and propagate reset intent. |
| utils/filter_identity.py | Cache small analytical-frame search labels, include mapping verification fields in digest. |
| utils/historical_assessment_ui.py | Consume and publish shared assessment dates; saved-only navigation and explicit approval of uncomputed historical assessment; stop stale display; eligibility and evidence notes. |
| utils/assessment_navigation.py (new) | Scoped, session-local shared applied date events. |
| utils/restock_explain.py (new) | Formatting, display status and saved calculation evidence; no recomputation of decisions. |
| utils/display_export.py (new) | One exact-content report per page, at most four reports of at most 1 MiB each; no full dataframes retained; owner/dataset isolation. |
| tests/test_final_performance_refinement.py (new) | Targeted regression cases for new helpers and navigation. |
| qa/verify_final_performance.py (new) | Independent saved-evidence mathematical checks and 100-operation backend stress benchmark. |

No forecasting, risk, replenishment or MCA mathematical implementation file was modified. The Restock business-facing status grouping is a presentation correction, not a new priority formula; original analytical action/priority remains available. Existing finalized design is preserved except the necessary table column, pagination, details, context/warnings and explanatory labels. Browser visual fidelity is unverified.

## Accuracy and evidence
19 official predictive/prescriptive fingerprints match exactly before and after, including schema, data types, indexes and all values. 14 descriptive fingerprints match the previous Phase 2 acceptance reference. Official outputs: 226,203 transaction lines, 1,980 stock rows, 480 stock-linked forecast-eligible products, 3,360 daily forecast rows, zero demand, 480 risk and restock records, 462 MCA rankings; 140,910 validation records, 6,240 parameter-search records. The full fingerprints are in the evidence file. No analytical value changes. All original mathematical modules byte-identical. This is not an independent derivation of every forecasting parameter or a complete raw workbook reconciliation.

Actual Top 3 sales-window check through April 24, 2026: last 7 days ordered 59 units, qualifying 0; last 30 ordered 63, qualifying 0; last 90 ordered 103, qualifying 28. The existing qualification and forecasting rules explain the observed zero-demand result; completeness of actual sales coverage remains unconfirmed. Zero does not predict permanent absence of future sales or prove stock availability.

Independent arithmetic on 2,699 known-stock saved historical rows: daily demand = seven-day demand/7; safety stock = ceil(daily demand × configured buffer days); target stock = ceil(daily demand × (lead time + review days)) + safety stock; quantity = max(0, ceil(target − recorded stock)). Risk uses actual recorded stock and DOI = stock/daily demand for positive demand; zero-demand and missing stock remain distinct. Compared actual saved actions and priorities with approved action/priority functions. Checked all 2,552 ranked historical MCA rows against independent min-max benefit/cost normalization, constant criterion 0.5, equal one-third weighting and total score (tolerance 1e-12). 2,555 missing-stock records retain unavailable quantities. No historical operational candidates. Actual example August 3, 2022: demand 0.1885493028879263, stock 0, daily 0.026935614698275184, lead time 7 (fallback), review 7, buffer 1; safety 1, target 2, replenishment 2, Critical. Original integer UI could hide the positive demand; corrected display does not change the calculation. This is a diagnostic comparison, not an order.

| Cutoff | Eligible | Missing stock | Expected demand | MCA ranked | Diagnostic units |
|---|---:|---:|---:|---:|---:|
| 2022-08-03 | 678 | 375 | 646.1214027806265 | 286 | 669 |
| 2025-12-31 | 915 | 436 | 0.20328676086691364 | 453 | 4 |
| 2026-01-31 | 915 | 436 | 0.4796375219576363 | 453 | 2 |
| 2026-02-28 | 915 | 436 | 4.393748062983708 | 453 | 6 |
| 2026-03-31 | 915 | 436 | 0 | 453 | 0 |
| 2026-04-24 | 916 | 436 | 0 | 454 | 0 |

All use the genuine, unconfirmed September 9, 2026 stock snapshot. The historical population is sales-derived, not identical to the 480 official stock-linked products. Fixed Top 3 retrospectively; refund evidence exported October 15–16, 2026 and not a point-in-time backtest; later/undated completions excluded from confirmed historical rates. Missing stock/refund evidence never imputed as zero. Independently recomputed February 28, 2026 from genuine transactions in temporary storage: matches saved demand, risk distribution (472 no demand, 436 missing, 4 low, 3 critical), seven positive-demand products, 453 ranks (114 high, 226 medium, 113 low), three positive quantities totaling six. All six original seeds pass compatibility in tested Linux runtime. No cache signature weakened.

## Measured benchmarks (backend only)
Linux Python 3.13.5, pandas 2.2.3, NumPy 2.3.5; minimal Streamlit session shim. One cold benchmark per version; not a statistical latency guarantee. Full browser reruns/rendering/network excluded.

| Operation | Before | After |
|---|---:|---:|
| Genuine sales load | 12.10 s | 12.89 s |
| Official forecast generation | 25.11 s | 27.10 s |
| Connected analytical initialization | 37.99 s | 40.04 s |
| Entire initialization benchmark | 59.51 s | 62.64 s |
| New session restore | 8.93 s | 9.29 s |
| Warm session reuse | 0.068 s | 0.054 s |
| Initialization peak RSS | 744 MiB | 745 MiB |
| 30 saved period switches median | 0.234 s | 0.226 s |
| 30 saved period switches maximum | 0.297 s | 0.288 s |
| Saved workload peak RSS | 746 MiB | 746 MiB |
| 100 display operations median | 21.55 ms | 8.04 ms |
| 100 display operations maximum | 54.23 ms | 55.14 ms |
| Compact saved table workload RSS | 148 MiB | 148 MiB |

The display stress workload covers category/product filtering, page slicing, report serialization on compact historical risk/restock/MCA frames. RSS remained 148 MiB at ten measurement points per version. It is not a full application memory stress test. 60 active-view reuses passed, no model runs during saved switching. Recomputed February 28 cold 47.47s, warm 0.178s and repeat 0.146s; peak 839.34 MiB. This is one cold historical cutoff, not comparable directly to the earlier six-cold-assessment peak 943.24 MiB. No demonstrated cold-init or whole-process peak improvement. Real browser latency, multiple authenticated browser sessions and Cloud headroom are not measured. Do not report the backend metrics as browser performance.

## Regression coverage
Focused run: 119 passed, 3 failed exclusively because `streamlit.testing` unavailable, 8 pandas warnings; 31.32s. All original tests retained. Separate final targeted rerun: 13 passed in 1.37s, overlapping the earlier suite. These are not additive totals. Blocked AppTest names are in evidence. All 246 Python files parsed. Actual Streamlit login, widgets, details, page navigation, browser downloads, same-session/shared UI behavior and deployment are not verified. The scoped event and display logic were tested in simulation, not a real browser. The existing regression tests cover representative dataset replacement, refund revisions, invalid uploads and missing data. No new real later client export was supplied. Full production suite not executed. Dependency install retry failed to find Streamlit 1.64.x in available package source; requirements unchanged, actual Windows/Cloud compatibility unverified. Do not change version restrictions merely to pass cache checks.

## Local acceptance and preprocessing
1. Keep the original ZIP and deployment as fallback. Extract this complete ZIP to a new folder. Open the directory containing app.py in VS Code. Use your working Python 3.13 interpreter, preferably a clean separate venv. In PowerShell, `py -3.13 -m venv .venv`; then use `& .\.venv\Scripts\python.exe` in place of `python` below if activation is unavailable.
2. Run `python -m pip install -r requirements-dev.txt`, `python -m pip check`, `python baseline_integrity.py --all-lfs`, `python qa/verify_saved_assessments.py --benchmark`. Expect all six compatible and no forecasting. If package availability prevents install, preserve the error and test in the previously working environment rather than blindly pinning more packages.
3. If saved periods are incompatible, make a disposable copy with genuine data, use the target runtime, run `python qa/verify_historical_assessments.py --write-precomputed` then `python qa/verify_saved_assessments.py --benchmark`. This script uses temporary storage; regenerate only with matching authority and validated evidence. Do not bypass signatures. Avoid line-ending conversions of governed source when transferring verified seeds. Review every changed precomputed file before publishing.
4. Run `python qa/verify_final_performance.py`, `python qa/benchmark_phase2.py`, `python -m pytest -q --tb=short` with real dependencies. For a reproducible before/after display benchmark, extract original utils/filter_identity.py into a separate path and pass `--original-choices PATH` to verify_final_performance.py. With no flag both sides use the current search-label helper, while serialization paths still differ. Compare benchmark fingerprint records with supplied evidence; environment representation differences should be investigated, not ignored.
5. Configure local `.streamlit/secrets.toml` privately using the supplied example or a separate copy of existing valid local secrets. Do not overwrite existing credentials. Run `python -m streamlit run app.py --server.address 127.0.0.1`.
6. Acceptance sequence: login; verify latest official 480/462 results; choose saved Feb 28 → Aug 3 → Mar 31 → Feb 28; navigate across all four analytical pages, compare cutoff and period, allow legitimate different eligible populations; test historical Apr 24 vs Latest; apply ordinary filters repeatedly, exact product, pagination, Reset, details and exports; verify missing stock and actual zero stock separately, and Restock table quantities sum to filtered known quantities. Test uncomputed custom cutoff: changing widget alone must not run computation; navigation must not auto-compute; explicitly apply. Repeat 100 interactions while recording browser elapsed time and process RSS; test simultaneous authenticated sessions and dataset replacement in disposable storage. Check logs for repeated model execution and stale values. Measure Cloud separately before certification.

## Safe GitHub publication
The supplied filename suggests branch `tesph-complete`; its current remote commit has NOT been independently checked this turn. Use your already restored repository and a new review branch rather than overwriting the deployed branch. Example PowerShell:

```powershell
$repo = "$HOME\Downloads\TESPH-Recovery\TESPH-Original"
git -C $repo fetch origin
git -C $repo ls-remote --heads origin refs/heads/tesph-complete
# Only proceed if this is the intended base and its contents match the original upload.
git -C $repo worktree add -b tesph-final-stability-review "$HOME\Downloads\TESPH-Recovery\TESPH-Stability-Review" origin/tesph-complete
cd "$HOME\Downloads\TESPH-Recovery\TESPH-Stability-Review"
git lfs pull
git lfs fsck
# Extract the targeted patch into a separate folder first; $patch points to its root.
robocopy $patch (Get-Location).Path /E /XD .git .venv /XF secrets.toml
if ($LASTEXITCODE -ge 8) { throw 'Patch copy failed' }
git status --short
git diff --check
python baseline_integrity.py --all-lfs
python qa/verify_saved_assessments.py --benchmark
```

Review the exact modified/new file list and stage only intended files. Do not use /MIR, destructive reset or force-push. No push is authorized by this task. After local acceptance and explicit authorization, commit and publish the review branch normally, create a separate private Streamlit deployment using Python 3.13 and app.py, and enter existing secrets privately. Verify actual deployed logs, saved-period compatibility and repeated interaction tests. Do not publish client data publicly. If regenerated seeds differ, update and verify them as a separately reviewed change.

## Defense readiness
Use official April 24 cutoff (April 25–May 1) first; demonstrate Feb 28 (March 1–7, 4.393748 forecast units, six diagnostic units), optionally Aug 3 2022 (Aug 4–10, 646.1214 and 669 diagnostic units) and March 31 (zero demand), then reset. Keep actual stock date September 9, 2026 and unconfirmed sellability visible. An older bundled `docs/qa_validation/FORECAST_DEFENSE_DEMO_GUIDE.md` mentions July 3, 2022 for a distinct inventory-mapped holdout demonstration; the final manuscript/presentation was not supplied or verified, so no claim that this is its final chosen cutoff and no new seed was added for it. Confirm the actual manuscript date with the team before adding an extra compatible saved period. No methodology change requiring approval was introduced. Do not describe retrospective comparisons as current purchasing advice. Backend analytical confidence is supported by the evidence; final runtime/defense acceptance depends on the local and deployed checks above.
