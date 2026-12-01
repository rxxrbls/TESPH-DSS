# TESPH-DSS — Final performance and acceptance refinement

## Release scope
Source base: the actual 638-file `TESPH_DSS_Historical_Assessment_System.zip`. This is a refinement candidate, not production certification. No GitHub writes or actual Cloud deployment performed. The original 164 CSV/XLSX files, six compressed seeds and frontend stylesheet are byte-identical to the source base. All 77 baseline integrity checks passed. No forecasting, prescriptive, ETL, stock, refund, or descriptive mathematics changed. The 943.24 MiB previous measurement was a six-cold-calculation benchmark; it is not comparable to a saved-only benchmark as a cold-memory improvement.

## Changes (6 existing source files, 2 new implementation/QA files)
| File | Reason |
|---|---|
| `utils/historical_assessment_seed.py` | Check both assessment and forecast payload checksums; catalog compatible bundled dates with bounded metadata-only LRU; strict saved-only retrieval never calls forecasting; reuse display-only forecast evidence after exact input signature verification. Common input fingerprints calculated once per catalog. |
| `utils/historical_assessment_ui.py` | One shared submitted assessment period selector: Latest, compatible Saved dates, Custom. One active compact assessment per session; no old results after failure; failed custom attempts require Apply to retry. Scope changes reset selection. Display stock/forecast evidence warning and eligibility counts. |
| `utils/display_filters.py` | Assessment-only Apply sequence and Reset cleanup; no change to other pages' filter behavior. |
| `pages/demand_forecast.py` | Compatible precomputed display forecast reuse using existing single active forecast view, fallback to independent sales-only historical cache if seed unavailable; verify seller code when exporting. |
| `pages/product_prioritization.py` | Apply verification to excluded-product export projection before hiding metadata. |
| `qa/verify_historical_assessments.py` | Regenerate seeds from committed refund evidence in isolated temp stores, not transient source frame; strict readback. |
| `qa/verify_saved_assessments.py` (new) | Read-only compatibility and saved-period parity benchmark; no computation allowed on quick dates. |
| `tests/test_saved_assessment_acceptance.py` (new) | Synthetic saved-only, corruption, compatibility, shared-controller, failed-custom retry, reference search/export regression. |

The saved period list uses the active validated stock snapshot. Use Custom Assessment for another archived snapshot or demand-only view. The custom date input is visible in the existing form and applies only to Custom Assessment. Widget drafts do not compute until form submission. Runtime cache reuse across all three prescriptive pages is existing bounded SQLite storage (24 entries); one per-session active result avoids repeat decoding on navigation. Catalog caches only 12 small signature strings, not decompressed bundles. The existing file lock and historical forecast execution lock remain. The Sales Forecast reuse is display-only, not a substitute for detailed validation evidence. A compatible initial seed read uses the full prescriptive signature; the retained sales-only forecast is keyed by owner/dataset/revision/category/cutoff/implementation/active snapshot. Failure to read optional seed evidence does not block independent forecasting.

## Actual execution evidence
Linux Python 3.13.5, pandas 2.2.3, NumPy 2.3.5, limited session shim because Streamlit/PyArrow/Altair unavailable. Dependency installation retry failed to find Streamlit>=1.64,<1.65. No browser or AppTest run succeeded. No Windows or Cloud runtime available here. All six seed payloads passed exact compatibility in this environment using genuine persisted baseline evidence. Actual Windows/Cloud compatibility cannot be inferred from these results.

| Cutoff | Eligible | Forecast rows | Units | MCA ranked | Missing stock | Retrieval seconds |
|---|---:|---:|---:|---:|---:|---:|
| 2022-08-03 | 678 | 4746 | 646.121402781 | 286 | 375 | 0.1456 |
| 2025-12-31 | 915 | 6405 | 0.203286760867 | 453 | 436 | 0.1557 |
| 2026-01-31 | 915 | 6405 | 0.479637521958 | 453 | 436 | 0.1593 |
| 2026-02-28 | 915 | 6405 | 4.39374806298 | 453 | 436 | 0.1541 |
| 2026-03-31 | 915 | 6405 | 0 | 453 | 436 | 0.1813 |
| 2026-04-24 | 916 | 6412 | 0 | 454 | 436 | 0.1646 |

All daily forecast sums by SKU match each corresponding risk table exactly. All Product References in four historical decision tables match the governed product-key reference, and display forecasts use the same mapping. 2,116 distinct governed keys, zero reference collisions. Search, exact choices and CSV projection checked for every date/table; full browser display not tested. Missing stock remains unavailable, not zero, and all historical operational flags remain false. Positive and zero demand preserved. The official latest population is stock-linked (480), historical population is sales-derived and may contain unmatched stock. There is no assumed historical stock balance.

Catalog discovery: 0.1363 s. Thirty repeated period selections (with stock-identifier enrichment), median 0.2084 s, maximum 0.2554 s; 60 active view reuses maximum 0.00000451 s (dictionary retrieval only). No forecasting executed in saved benchmark. Peak process RSS 746 MiB; end RSS 570 MiB. Same process baseline transaction load and six full saved table checks included. This is not a browser navigation measurement or a proof that uncached peak memory is lower. Cold new dates may still take substantial time; earlier cold benchmark remains the only consecutive cold measurement. No changes to cold analytical computation were necessary for this refinement. Actual concurrent browser memory and Cloud resource headroom remain unverified.

Backend reference-filter and filtered CSV benchmark (30 iterations per table, February 28 genuine saved tables):
| Table | Median filtering | Max filtering | Median CSV projection |
|---|---:|---:|---:|
| risk_results | 0.01682 s | 0.02063 s | 0.00487 s |
| recommendation_results | 0.01717 s | 0.02131 s | 0.00569 s |
| mca_results | 0.00981 s | 0.01131 s | 0.00580 s |

Official initialization re-executed from genuine datasets in disposable stores: 226,203 transactions, 1,980 stock, 3,360 daily forecasts, 480 risk and replenishment rows, 462 MCA rows, 2,839 refund requests, 7,451 counted units, 48 unresolved lines. All **19/19** official forecast and prescriptive frame hashes match final Phase 2 logs; **14/14** descriptive hashes also match. Official benchmark total 69.65s, peak RSS 751 MiB. Same numerical fingerprint procedure as earlier verification includes frame values, columns, dtypes and index names. Current results and prior comparison fingerprints are included in evidence. Not a full production runtime certificate.

Focused regression: 81 passed, 2 deselected (the real priority and dashboard AppTest cases), 2 warnings (existing pandas future warnings). Suite includes historical assessments, new saved-controller tests, approved filter behavior, Phase 2 numeric regression, inventory replacement, persistence, concurrency/isolation, transaction lifecycle including genuine reupload and synthetic later-period upload, and automatic baseline safeguards. The two inherited persistence tests were included. Actual browser authentication, real navigation, actual user-facing timings, UI uploads and simultaneous real sessions were not executed. Tests are not a full suite. Synthetic tests are not actual October client-data verification.

## Runtime compatibility and safe preprocessing
The bundled signatures intentionally include content fingerprints, dtypes, exact implementation bytes and coverage. A Windows checkout with CRLF conversion or a different pandas/NumPy/loader representation can fail the exact check. Do not weaken signatures, simply relabel a period, or copy an incompatible seed. No promise of universal portability. Use a private clean copy and matching target Python/package versions; preserve exact source line endings (prefer an extracted complete ZIP or Git checkout without conversion). The catalog only presents compatible bundled periods and will never automatically compute on a saved-period failure. Custom assessment remains available after an explicit Apply. The verification script is for the genuine bundled baseline, not arbitrary newly uploaded datasets.

Windows PowerShell, run from the extracted project root containing app.py:
```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe baseline_integrity.py --all-lfs
.\.venv\Scripts\python.exe qa/verify_saved_assessments.py --benchmark
```
Exit code 0 means all six compatible and verified in that installed runtime; exit 2 means incompatible/missing baseline seeds, no calculation started by the checker. Other failures require inspection. Keep all real data and credentials private. To regenerate only when needed, use a disposable copy with no active runtime data and the actual target runtime/dependencies. The updated regeneration script creates isolated temporary sales, stock, refund and forecast databases and writes only checked seed files into `precomputed_assessments/`.
```powershell
.\.venv\Scripts\python.exe qa/verify_historical_assessments.py --write-precomputed
.\.venv\Scripts\python.exe qa/verify_saved_assessments.py --benchmark
```
The new regeneration path was source-checked and the committed-evidence compatibility path was executed, but full six-period regeneration was not rerun in this refinement. Compare regenerated numerical summaries to the verified baseline period results before accepting them. Regenerate on a matching Linux environment if Cloud is not compatible with the Windows-generated representation; do not run regeneration as part of production login/startup. The app must still reject incompatible payloads. Preserve exact saved evidence and log the runtime versions; user-uploaded dataset changes invalidate baseline seeds and new custom dates are computed on demand. Current dependency ranges were preserved rather than introducing unverified pins.

## Actual runtime acceptance checklist (remaining)
Use an isolated copy with private configured `.streamlit/secrets.toml` (never commit secrets), then:
```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_saved_assessment_acceptance.py tests/test_historical_assessment.py tests/test_final_updated_display.py tests/test_audit_filter_integrity.py tests/test_phase2_optimization.py tests/test_recommendation_persistence.py
.\.venv\Scripts\python.exe -m streamlit run app.py
```
1. Sign in with valid credentials, reject invalid login, verify refresh/logout and no traceback. Confirm official counts and original frontend. Use genuine baseline and verify three dataset statuses.
2. On Inventory Risk, choose Saved · 2026-02-28 without applying; no forecast should start. Apply and confirm cutoff February 28, period March 1–7, stock September 9, 2026, 915 sales-derived products, 436 missing stock, 4.393748062983708 forecast units. Check diagnostic-only warning. Navigate to Restock and Product Priorities; same context, 6 diagnostic replenishment units and 453 rankings. Choose March31 then Feb28 then Aug3; check zero and positive states. Reset to Latest; official 480/462 unchanged.
3. Exercise category, product/reference, risk/priority/recommendation/quantity filters, exact product selection, pagination, details and CSV downloads. Verify export provenance, unverified codes, references, missing stock nulls and original ranks. Sales Forecast same earlier cutoff should reuse seed without a cold computation; latest remains official.
4. Measure browser click-to-updated-render timing for 5+ repetitions per action. Use DevTools Performance recording or Playwright timestamps; start at Apply/navigation click, end only when expected new cutoff/filtered table, cards and charts are rendered and loading indicators have cleared. Record median/max separately for saved-period, ordinary filter, navigation and custom cold date. Targets: <1s ordinary filters, 1–3s saved selection, 1–2s navigation. Do not substitute backend numbers. Monitor process working set/peak via Task Manager or Cloud logs; repeat in two independent authenticated browser sessions. Confirm no new forecast log on quick periods, and one computation for same custom request. User-facing timing and resource limits remain pending.
5. In a separate disposable runtime, test later-period synthetic upload, replacement stock/refunds and failed upload rollback. Check old seeds disappear after change, latest results refresh, custom compute requires Apply, no stale dates or cross-session result leakage. Never overwrite client evidence just for demonstration.
6. Only after acceptance, publish to a separate review branch based on the supplied `final-tesph-dss` source. If branch changed since the uploaded ZIP, reconcile first. Use the cumulative patch only if the preceding historical patch has not yet been applied; use the incremental patch if already applied. Do not copy .venv, secrets, .git, or runtime SQLite. Review `git diff --stat`, `git diff --cached --stat`, `git lfs status`, `git lfs fsck`; normal commit. Do not push without authorization. Deploy privately with Python 3.13, app.py and actual secrets; confirm saved list, all acceptance scenarios and Cloud health logs before approving production. No push performed.

## Package
Complete candidate retains all original files. The previous historical manifest/report are retained as historical evidence; this release's manifest is separate and covers current files (excluding itself). The incremental patch contains only the changed/new files and this release's report, evidence and manifest. The cumulative patch contains the prior historical patch plus these changes, relative to the previously supplied 621-file final-tesph-dss GitHub ZIP. No genuine data files, credentials or runtime stores in either patch. The six existing seed files were preserved unchanged. All 241 Python source files parsed successfully. The 77 baseline checks verified genuine payloads. Full Streamlit production readiness is NOT certified.
