# TESPH-DSS — Historical prescriptive assessment implementation and verification

## A. Scope and inspection
Source: supplied final-tesph-dss GitHub ZIP, 621 files. 76 genuine LFS objects recovered from the prior complete Phase 2 archive, verified against original pointer SHA-256 and byte lengths. The original 164 CSV/XLSX paths and frontend stylesheet are preserved. Historical Sales Forecast previously generated fixed-scope sales-only forecasts, whereas the three prescriptive pages filtered existing saved outputs. New shared controls and an isolated assessment service reuse the existing forecast and prescriptive functions. No GitHub writes were performed.

## B. Implementation
The shared form selects Latest Assessment or Historical Assessment, a supported forecast cutoff, and active/saved authorized stock or demand-only. Forecast horizon follows cutoff +1 through +7 days. Existing category/search/risk/priority/recommendation filters remain display-only; inventory adds demand status and restock adds quantity status. Latest remains the existing stock-linked baseline. Historical stock matching occurs after sales-only forecasting by unique verified product_key; invalid/unmatched stock never becomes zero. The same selected historical results feed the three pages. Missing stock is explicitly unavailable. Date-aligned historical results remain review-only by design, even if stock sellability is confirmed; there are no historical ordering actions. Misaligned comparisons identify actual stock and forecast dates and export review-only results. The UI preserves the existing styles and adds the shared assessment form (on the Restock page it appears above the original interaction header). Real rendering requires local acceptance tests.

Return/refund evidence is clipped to requests through cutoff, checked against documented sales and request coverage, and later or undated refunded completions become unresolved rather than a confirmed rate. The export from Oct 15–16, 2026 is retrospective, not an event-status history; cancellation/rejection status from that later export cannot establish what was known on earlier dates. Fixed official Top 3 retrospective scope is disclosed. Historical velocity uses the existing complete-month window. No source data, methodology formulas, training or official output stores are modified. A full point-in-time historical backtest is not supported by available evidence.

## C. Actual historical results
All six genuine-data tests use stock dated 2026-09-09, unconfirmed sellability, date-misaligned. Units below are unrounded forecast values; diagnostics not purchase advice. H/M/L in the rank column are priority levels. No risk classifications for unmatched stock other than Insufficient Stock Data.

| Cutoff | Forecast dates | Eligible | Forecast units | Positive demand | Risk distribution | Ranked / excluded | High/Medium/Low | Positive diagnostic qty products | Total diagnostic qty | Cold s | Warm s | Cumulative peak RSS MiB |
|---|---|---:|---:|---:|---|---:|---|---:|---:|---:|---:|---:|
| 2025-12-31 | 2026-01-01–2026-01-07 | 915 | 0.203286760867 | 2 | No Forecast Demand: 477, Insufficient Stock Data: 436, Critical: 2 | 453 / 462 | 114/226/113 | 2 | 4 | 68.749 | 0.165 | 808.02 |
| 2026-01-31 | 2026-02-01–2026-02-07 | 915 | 0.479637521958 | 2 | No Forecast Demand: 477, Insufficient Stock Data: 436, Critical: 1, Low: 1 | 453 / 462 | 114/226/113 | 1 | 2 | 52.445 | 0.170 | 902.49 |
| 2026-02-28 | 2026-03-01–2026-03-07 | 915 | 4.39374806298 | 7 | No Forecast Demand: 472, Insufficient Stock Data: 436, Low: 4, Critical: 3 | 453 / 462 | 114/226/113 | 3 | 6 | 53.406 | 0.207 | 915.27 |
| 2026-03-31 | 2026-04-01–2026-04-07 | 915 | 0 | 0 | No Forecast Demand: 479, Insufficient Stock Data: 436 | 453 / 462 | 114/226/113 | 0 | 0 | 50.892 | 0.180 | 924.57 |
| 2026-04-24 | 2026-04-25–2026-05-01 | 916 | 0 | 0 | No Forecast Demand: 480, Insufficient Stock Data: 436 | 454 / 462 | 114/227/113 | 0 | 0 | 51.692 | 0.171 | 943.24 |
| 2022-08-03 | 2022-08-04–2022-08-10 | 678 | 646.121402781 | 111 | Insufficient Stock Data: 375, No Forecast Demand: 210, Critical: 61, Low: 32 | 286 / 392 | 72/143/71 | 61 | 669 | 29.794 | 0.169 | 943.24 |

Historical Apr24 sales-only eligibility is 916, versus 480 official stock-linked products. 436 historical rows lack verified matching stock. 454 historical MCA rows versus 462 official reflect stricter temporal refund treatment; historical results are not a replacement baseline. Aug3 2022: 646.1214027806265 units, matches the earlier historical Sales Forecast result. All six have actual cutoff provenance; details and coverage windows are in the machine-readable results file. The six-date run verified exact nonmissing cached values and matching missingness for every table column; object null representation can differ (pd.NA versus NaN). No actual aligned historical stock snapshot was supplied; alignment and missing-stock tests use synthetic fixtures.

## D. Item code investigation
Actual prepared sales CSV: 226,203 lines, 225,370 blank source seller SKU fields and 833 nonblank. 2,116 governed product keys; 2,021 have no seller SKU in these transactions; 95 have one, 94 distinct codes (one reused across product keys). No multiple nonblank codes per product key in this audit. Stock source: 1,980 rows, 1,712 blank seller code rows. Archived literal correction audit: 112 rows across six identities; none of the six old literal forms remains in the current prepared source. This confirms the existing corrections are incorporated, not a new recovery of missing codes. Raw workbook-by-workbook re-reconciliation was not repeated. No new genuine seller SKU assigned and no original identifier changed. The prior original raw audit reported 225,372 blanks of 226,205 source lines; this is distinct from the prepared count. The new Product Reference uses a namespaced SHA-256 digest of exact governed product_key, truncated to 20 uppercase hex characters, collision-checked across 2,116 actual keys (zero collisions). It is not a seller code or analytical grouping key. It remains stable while product_key remains stable. Missing/unverified codes remain labeled as such, with searchable references; stock-only Shopee IDs are separately labeled and displayed in relevant details/exports where verified. Missing or ambiguous mappings do not create a reference from an unrelated product. No new raw data or code inference.

## E. Methodology preservation
Core forecasting, rolling-origin validation, model selection, MA/SES/LR, seven-day horizon, fixed retrospective Top 3, qualification, risk and replenishment formulas, MCA equal thirds / benefit-cost directions / constant neutral 0.5 / ranking rules, ETL, and original Phase 2 calculation optimizations are unchanged at source level. The new historical service adds stricter temporal evidence eligibility and joins verified stock after forecasting. Review the new scope and temporal evidence rules with the adviser; they are not a claim of newly approved methodology. Latest official backend run passed: 226,203 rows, 1,980 stock, 3,360 daily forecasts (480 products, zero demand), 480 risk, 480 replenishment, 462 MCA, 2,839 refund requests, 7,451 refunded units, 48 unresolved. Baseline counts and safeguards verified; a new full official row-by-row comparison against Phase 2 fingerprints was not performed in this turn. Official source files remain unchanged.

## F. Performance, caching and testing
New assessment cache uses SQLite indexed primary key and a file lock, 24 entries, scoped by owner/dataset/revision/cutoff/horizon/scope/stock snapshot ID/content/date/validation/sellability/refund evidence+coverage/forecast and prescriptive source version/assessment code and mode. Historical forecast cache remains separately bounded. Precomputed assets include six historical assessment payloads and compact display forecast evidence, matched by exact input signatures and payload hashes; only one selected assessment is decoded. The prescriptive loader uses these payloads directly; the Sales Forecast page's independent historical cache is not preseeded by them. Seed identity additionally includes historical forecast implementation and public identity logic. Exact input signatures may differ between package/dependency versions; incompatible seed is rejected and a genuine on-demand computation is performed. Existing historical forecast cache and official state remain separate. Preprocessing is explicit via QA script, not startup; future uploads cause incompatible cache misses, and new dates compute on demand rather than automatic month-end precompute after upload. Dynamic service version covers approved forecasting/prescriptive implementations and own source; future changes solely to historical forecast cache implementation require clearing the separate historical_assessments.db as well as historical forecast cache before testing new code.

Cold backend 29.79–68.75 s; warm persistent retrieval 0.165–0.207 s; A-B-A 0.124 s. Six-cutoff cumulative peak RSS 943.24 MiB (Linux); earlier single-date repeat 743.84 MiB, cold 29.579 s and warm 0.142 s. Official initialization: loading 14.166 s, connected 50.212 s, same-session 0.078 s, new session 13.762 s, peak 757 MiB. These are not Cloud or end-to-end UI timings. Official and historical tests ran concurrently; do not compare these timings directly against the older Phase 2 benchmarks. There was no previous dynamic prescriptive baseline for direct cold/warm comparison. Browser, AppTest, login, page navigation/rendering time, repeated actual UI filtering, concurrent browser memory, deployed health checks, and actual cloud headroom remain unverified. Python 3.13.5/Pandas 2.2.3/NumPy 2.3.5; Streamlit, Altair and PyArrow unavailable, pip source could not supply Streamlit. Retained existing dependency configuration. Backend harness explicitly used a minimal session shim. No clean dependency or full test suite certification.

Focused run 58 passed, one blocked AppTest failed solely at import of missing Streamlit; additional display/identity/inventory tests 27 passed. Synthetic tests include aligned zero stock, missing stock, demand-only, refund cutoff validity, simultaneous cache requests, owner/revision/stock invalidation and literal reference preservation. Existing tests were not modified. Genuine benchmark validated six periods, A-B-A reuse and exact cached nonmissing values. Full browser acceptance and actual uploaded data replacement integration still required. Precomputed cache recheck: first five dates matched persisted refund evidence; the earlier date initially mismatched, so it was recomputed and regenerated. Final recheck status below.

Final persisted-evidence seed recheck: all six passed.

Precomputed retrieval measurements from actual initial seed verification (seconds): 2025-12-31: 0.145, 2026-01-31: 0.145, 2026-02-28: 0.152, 2026-03-31: 0.155, 2026-04-24: 0.188, 2022-08-03: 0.138.

## G/H. Changed and added files

Modified existing files (10):
- `utils/filter_identity.py`
- `utils/release_presentation.py`
- `utils/display_filters.py`
- `utils/analytics_display.py`
- `utils/filter_backend.py`
- `pages/product_prioritization.py`
- `pages/demand_forecast.py`
- `pages/replenishment_recommendations.py`
- `pages/stock_out_risk.py`
- `pages/sales_product_analytics.py`

New implementation, QA and precomputed files:
- `utils/historical_assessment.py`
- `utils/historical_assessment_seed.py`
- `utils/historical_assessment_ui.py`
- `utils/historical_snapshot_view.py`
- `utils/product_reference.py`
- `qa/verify_historical_assessments.py`
- `tests/test_historical_assessment.py`
- `precomputed_assessments/2022-08-03.json.gz`
- `precomputed_assessments/2025-12-31.json.gz`
- `precomputed_assessments/2026-01-31.json.gz`
- `precomputed_assessments/2026-02-28.json.gz`
- `precomputed_assessments/2026-03-31.json.gz`
- `precomputed_assessments/2026-04-24.json.gz`

The report, raw verification evidence, results JSON and release manifest are also included. Full ZIP contains restored genuine data; patch contains no original datasets, credentials, runtime DBs or .git files. Keep repository and deployment private because the artifacts contain client business information.

## I. Deployment and acceptance (Windows PowerShell)
Extract the complete ZIP to a NEW folder. Open its project root (contains app.py). Use Python 3.13, preferably the same working environment as the prior release. If creating a disposable environment:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe baseline_integrity.py --all-lfs
.\.venv\Scripts\python.exe -m pytest -q tests/test_historical_assessment.py tests/test_final_updated_display.py tests/test_audit_filter_integrity.py
# Configure .streamlit/secrets.toml privately using the example; do not overwrite working credentials.
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Log in and wait for initialization. Confirm official counts and date warnings. Select Historical Assessment, cutoff 2026-02-28, stock 2026-09-09; Apply Filters. Confirm forecast dates March 1–7, 4.393748 expected units, 3 positive diagnostic restock products, 6 diagnostic units, 453 ranked. Navigate to each prescriptive page and confirm matching cutoff/stock/forecast context. Test March31 zero, Aug3 2022 positive, A-B-A and reset Latest. Test category/product/risk/quantity/priority filters, pagination/detail/CSV, Product Reference search and unverified item code display; confirm exported quantities unavailable for missing stock, and no purchase plan action. Select demand-only; risk/replenishment unavailable but forecast shown; MCA excludes unsupported criteria. Test valid aligned stock and new uploads using a disposable synthetic copy only; never overwrite genuine evidence for a demo. Measure actual browser timing and memory in Task Manager, and test two concurrent sessions. Precompute the bundled baseline again if needed in the isolated QA environment (all six dates, no official writes):

```powershell
.\.venv\Scripts\python.exe qa/verify_historical_assessments.py --write-precomputed
```

This script is designed to use the bundled baseline in temporary stores, not to precompute arbitrary uploaded datasets. Run on a clean disposable copy with no active runtime evidence. It uses a session shim only when Streamlit is missing; Linux RSS unavailable on Windows in this script. Future uploaded data computes on demand. Do not interpret package existence as deployment readiness.

After local approval, apply the targeted patch to a fresh separate Git worktree based on the actual remote branch. The supplied ZIP is the source base; if the remote has changed, review differences before copying. Example commands (change patch path to actual extracted patch folder):

```powershell
$repo = "$HOME\Downloads\TESPH-Recovery\TESPH-Original"
git -C $repo fetch origin final-tesph-dss
$dst = "$HOME\Downloads\TESPH-Recovery\TESPH-Historical-Publish"
git -C $repo worktree add -b tesph-historical-review $dst origin/final-tesph-dss
git -C $dst lfs pull
git -C $dst lfs fsck
$patch = "$HOME\Downloads\TESPH_DSS_Historical_Assessment_Patch"
# Copy only explicit patch entries; do not mirror or delete files.
Get-ChildItem $patch -Recurse -File | ForEach-Object {
  $rel = $_.FullName.Substring($patch.Length).TrimStart('\')
  $target = Join-Path $dst $rel
  New-Item -ItemType Directory -Force (Split-Path $target) | Out-Null
  Copy-Item $_.FullName $target -Force
}
Set-Location $dst
python baseline_integrity.py --all-lfs
git status --short
git diff --stat
# Stage only reviewed patch paths; no blanket git add .
Get-ChildItem $patch -Recurse -File | ForEach-Object {
  $rel = $_.FullName.Substring($patch.Length).TrimStart('\')
  git add -- $rel
}
git diff --cached --stat
git lfs status
git commit -m "Add historical prescriptive assessment and verified product references"
```

No push has been made. When authorized after approval, push review branch `git push -u origin tesph-historical-review` and deploy it privately with app.py/Python 3.13; verify logs and UI. Update final-tesph-dss only after review, verifying remote has not diverged: `git fetch origin final-tesph-dss`, `git merge-base --is-ancestor origin/final-tesph-dss HEAD`, and ONLY if successful, authorized normal fast-forward push `git push origin HEAD:refs/heads/final-tesph-dss`. Never force push. Preserve original branch fallback and local copies. Cloud runtime SQLite is not durable permanent backup; keep original datasets and authorized updates separately. 

## J. Manuscript and defense revisions (copy-ready, adviser review required)
**System features / scope:** TESPH-DSS supports retrospective seven-day historical demand assessments in the Inventory Risk, Restock Recommendations, and Product Priorities modules using a shared selected cutoff and validated evidence. Users can compare historical forecast demand against available recorded stock, while date-misaligned results are explicitly identified as diagnostic comparisons, not purchasing recommendations.

**Methodology / data provenance:** Historical forecasts are trained using transactions through the selected cutoff within the fixed official top three categories. Stock is joined afterward through verified product identities. Historical sales velocity follows the established complete-month window. MCA uses the original three equal-weight criteria; temporally invalid or incomplete refund evidence excludes affected products from scoring. Later-export evidence is retrospective rather than information verified as known at the cutoff.

**Data limitations:** The baseline sales coverage ends April 24, 2026, while the available stock snapshot is dated September 9, 2026 and sellability remains unconfirmed. Consequently, historical stock comparisons cannot establish actual earlier shortages. Missing seller SKUs remain unavailable; stable Product References support identification without replacing original codes. Return/refund coverage ends April 24, 2026; later export dates do not extend that coverage.

**Testing/results:** Genuine historical comparisons reproduced zero and positive demand across six cutoffs while preserving the official zero-demand baseline. The earlier August 3, 2022 comparison produced 646.12 expected units and 669 diagnostic replenishment units. The February 28, 2026 comparison produced 4.39 expected units and six diagnostic replenishment units. These quantities are not purchase recommendations. Backend cache retrieval was below one second in the tested environment; browser and Cloud performance require separate verification.

**Defense slide changes:** Update key features (historical assessment and product references), scope/limitations (stock/date mismatch and retrospective refund coverage), methodology flow (sales-only forecast then verified stock mapping), test results (six periods including zero demand), and demo sequence (Latest → Feb28 → March31 → Aug3 → Latest). Do not claim real historical physical stock, confirmed operational recommendations, perfect frontend fidelity, or deployment certification.
