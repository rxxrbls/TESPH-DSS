# TESPH-DSS — Final comprehensive restored-system audit

**Audit date:** 2026-11-26. **Release status:** genuine datasets complete; backend baseline verified; final local browser and Cloud acceptance outstanding. This is an updated candidate, not a certification of production readiness.

## 1. Executive summary and scope

The user supplied `TESPH_DSS_LFS_Restored_System.zip`, derived from repository `Charcoal25/Streamlit-Community-Cloud`, branch `tesph-final-dss`, commit `94e0ae0e8f11009c26a9218fb8f2c809e196f5eb`. The recovered package was compared to the prior audited ZIP, the recorded LFS object manifest and the original publication manifest. All 76 CSVs matched SHA-256 and exact byte size (301,746,411 bytes; 68 distinct objects); the other 517 files matched the previous candidate byte-for-byte before new changes. All 164 CSV/XLSX files are preserved. No original file was intentionally removed, no dataset was edited, no GitHub write or deployment was performed. The original 593-file restored ZIP remains untouched. The current manifest enumerates the release files and changes.

The project integrates Streamlit with immutable bundled Shopee sales data, active SQLite transaction authority, inventory validation and SKU mapping, historical forecasting and three-criterion MCA. Existing methodology, thresholds, weights, seven-day horizon, original retrospective Top 3 categories, layout and historical/current date restrictions were retained. Earlier audit reports and publication manifests are historical records; the current report replaces outdated missing-LFS status. Earlier root audit and guide are archived under `audit_reports/previous_pointer_stage_*`.

## 2. Input integrity and reconciliation

`python baseline_integrity.py --all-lfs` passed every check, including the raw stock workbook. The independently computed CSV-level counts match the reference. Source workbook bytes and other original datasets were compared to the restored archive. The fact/dimension file row counts were measured from genuine CSVs: fact_sales 226,203; dim_product 2,116; dim_order 133,586; dim_date 2,004; dim_payment 7; dim_shipping 132,334. The original historical period is May 22, 2020–April 24, 2026. The prepared status distribution includes 191,127 Completed, 30,128 Cancelled and 4,886 Order Received records, plus other shipping/received statuses; these are transaction-line counts, not completed distinct order counts. Existing sales status rules were retained; technical adviser confirmation of any provisional two-status rule is not inferred. The broad backend suite exercised ETL formats, identifiers, status rules, joins, runtime reconciliation and calculation fixtures. No fresh complete source-workbook re-ETL was used to replace any dataset. A full independent raw-workbook-to-every-cell reconciliation was not executed in this turn.

## 3. Confirmed issues and corrections

| Severity | Root cause | Correction |
|---|---|---|
| High | Refund reader made multiple SQLite SELECTs without a read transaction; concurrent replacement could mix prior coverage and new evidence. | `return_refund_store.py`: explicit single read snapshot for evidence, output, upload summary and request-review reads, with 30-second busy timeout. Concurrent WAL writer regression proves old coverage and old rows remain paired. |
| High | Structurally valid inventory with an explicitly pending stock-definition flag could be saved via backend despite lack of sellability confirmation. | `utils/inventory_store.py`: reject explicitly nonconfirmed status before writing. Existing schema-less legacy call compatibility retained; UI-generated validations carry an explicit flag. No confirmation was fabricated. |
| Medium | Pure storage modules imported the Streamlit-dependent account module only for the operational DB path. | Added `utils/runtime_paths.py`; shared identical runtime path used by account, inventory, audit, historical cache and recommendation store. This permits genuine backend inventory tests without Streamlit. Path semantics unchanged. |
| Low | Constant MCA tie explanation did not identify the actual stable SKU analysis key. | `utils/priority_explanation.py`: accurately distinguishes SKU analysis identity from verified seller Item Code. No ranking change. |
| Documentation | Prior root release notes described unresolved LFS pointers. | Current report/guide/readmes and manifest updated; historical audit evidence retained. |

Prior-stage corrections at the time of that audit (the separate automatic-baseline correction supersedes the activation workflow): exact baseline payload validation, no unverified baseline reconstruction, explicit bundled stock activation, refund bootstrap and atomic evidence protection, retry/error logging, bounded historical forecast caching, Altair declaration, CORS/XSRF protections. No redesign or analytical formula changes.

## 4. Genuine baseline analytical regression

| Measurement | Expected | Measured |
|---|---:|---:|
| Transaction records | 226,203 | 226,203 |
| Distinct orders (all statuses) | 133,586 | 133,586 |
| Product/variation identities | 2,116 | 2,116 |
| Descriptive categories | 20 | 20 |
| Structurally valid stock rows | 1,980 | 1,980 |
| Distinct refund requests | 2,839 | 2,839 |
| Counted refunded units | 7,451 | 7,451 |
| Eligible forecast products | 480 | 480 |
| Daily forecast rows | 3,360 | 3,360 |
| Inventory Risk | 480 | 480 |
| Restock Recommendations | 480 | 480 |
| MCA ranks | 462 | 462 |

All 12 count references matched. Independent `qa/final_acceptance_analysis.py` calculated original input-based results without using packaged scores. It reconstructed 693,241 eligible SKU-days from transactions and checked every day's demand, every eligible forecast series against direct method calculations, seven-day period, selected rolling holdout dates and no holdout beyond cutoff. Scope: Kitchenware, Toys, Electronics & Accessories. Selected methods: Exponential Smoothing 432, Linear Regression 42, Moving Average 6. Forecast period April 25–May 1, 2026. All 480 SKU seven-day sums were zero. Last qualifying positive demand was March 15; eligible demand last 7/30/90 days was 0/0/28 units. All selected holdout observations were zero (46,970 observations; 480 zero metric pairs), so low error is not evidence of general future predictive reliability. Negative linear extrapolations were clipped according to existing methodology. No demand or model selection was forced.

Stock crosswalk: 1,092 candidates, 832 unmatched, 56 review required. Stock quantities up to 200,000 exist in genuine source; structural validity does not establish physical sellability. In an explicitly simulated confirmation for testing only, 480 risk rows were No Forecast Demand, and 480 restock rows No Immediate Restock / Monitor Demand. Total recommended quantity zero. September 9 stock and April 24 forecast origin are not contemporaneous: all risk/restock/MCA results were historical comparisons; zero operational rows. Never interpret this as a current purchasing instruction.

MCA: 462 ranked (116 High, 231 Medium, 115 Low), 18 not ranked in the 480 forecast scope. Constant forecast criterion normalization 0.5, contribution 1/6. Actual scores equal sum of three weighted criterion contributions; rank and score remain unchanged in an exact-product filter. Original equal-third benefit/cost criteria retained. Backend normalization, ranking, refund and date-alignment unit fixtures ran; this audit did not independently recompute every individual normalization/rate outside the existing pipeline beyond the assertions above. No ranking or weights changed. Independent evidence: `audit_reports/final_restored_acceptance_analysis.json`. The original historical validation CSVs are preserved as records, not substituted for fresh calculations.

## 5. Clean-runtime initialization and manual replacements

An isolated actual backend audit with temporary databases loaded the genuine prepared sales authority, read validated refund evidence and saved it transactionally, checked persisted evidence and duplicate-bootstrap protection, validated stock and saved a simulated confirmed snapshot, then restored it. Results: sales 226,203; refund 2,839 requests, 7,451 counted units and **48 unresolved evidence lines**. The refund dataset is loaded, coverage established, but review status remains **Needs Review**, not unconditional Ready. Missing/unresolved evidence cannot be zero. Eighteen unranked products are not assumed to correspond one-to-one to 48 lines. Automatic refund initialization uses documented coverage and original hash; persisted data is not overwritten. At the time of this earlier test stock activation required confirmation; the new automatic-baseline release supersedes that workflow. No physical sellability confirmation has been established. Both repeated bootstrap writes were refused without replacing prior data. `audit_reports/final_restored_bootstrap_results.json` records the measurements. Real first-login and rerun behavior cannot be claimed until Streamlit is installed.

Manual ingestion backend unit tests exercised transactions (CSV/XLSX, duplicates, failed schema rollback, atomic publication), stock validation/persistence and refund evidence refresh. Existing `pages/data_upload.py` uses file bytes, temporary files, validation, replacement safeguards and server logging. Specific cloud Axios 500 transport failure was **not reproduced**: no deployed URL/logs or UI runtime available. The approximately 156 KB workbook and 1.95 MB refund file are not proof of the cause. Manual browser uploads, simultaneous browser tabs and failed UI recovery remain acceptance gates. Do not disable XSRF blindly.

## 6. Filters, exports, authentication, performance

Reviewed the shared filter implementation and existing page-level wiring; existing backend fixtures for exact identity, date range, filter combinations, forecast display, sales and historical evaluation were exercised in the broad run. Genuine rank filtering preserved global rank and score. UI-dependent test collection was blocked, so Apply/Reset widgets, all six pages, charts, dependent choices, export parity and real historical-cutoff cache reruns were not verified end-to-end. The existing cache excludes large intermediate frames and isolates historical results. No ordinary filter rewrites were made. Existing authentication reads `[auth]` or environment configuration and bootstraps only when no account exists, uses password hashing and opaque server-validated session tokens; UI/real auth, SMTP recovery and logout not run. Single-business, one authorized owner only; shared sales/refund authority not multi-tenant. Keep repository and app restricted, never include secrets or runtime DBs. Database access is locally scoped; Cloud storage is ephemeral and backup/restore is required for long-term user data. No external paid service introduced.

Measured clean backend processing on this Linux environment: sales load and dataset fingerprint **21.09 s**, refund evidence initialization **2.80 s**, stock parse/crosswalk/save/restore **0.81 s** (after sales/refund already loaded; audit-only confirmation). Broad test run 201.96 s while other audits were also running. These are not browser latency or guaranteed Cloud timings. Initial baseline work is substantially slower than desired ordinary navigation; no measured interactive page timing or peak memory profile. Existing optimizations preserved. Full real-data acceptance completed successfully, but specific cache reuse and all UI timings require local/browser checks.

## 7. Test outcomes and deployment readiness

See `TESPH_DSS_Final_Test_Results.md`. Broad initial suite: 490 passed, 9 failed, 4 skipped, 20 collection-error modules. Seven execution failures and collection errors were due to absent UI dependencies; one explanation assertion fixed and passed. The one remaining legacy empty-evidence assertion conflicts with the stricter requirement for an explicitly schema-confirmed empty snapshot, so it remains visibly failed. Focused after patches: 34 passed, 1 failed; final stock/new safeguards/priority run 7 passed. Three new tests cover concurrent evidence reads, pending stock rejection and explicit empty evidence. Full syntax and dataset/archive checks are included in manifest. Python 3.13.5 was available for backend testing; Streamlit, Altair and PyArrow installation failed due to DNS. Requirements preserved, including previous Streamlit/PyArrow bounds and explicit Altair, not certified. Clean local Python 3.11 or 3.12 is a suggested candidate, not a verified dependency lock. No browser, startup, auth or actual Cloud verification. Do not call this final production-ready until local and Cloud tests pass. Client-confirm stock, resolve relevant refund lines as appropriate, and consult TA on old test contract and existing sales-status rule. No GitHub branch changed.

## 8. Changed-file inventory

Implementation changes: `return_refund_store.py`, `utils/account_store.py`, `utils/historical_forecast_cache.py`, `utils/inventory_audit_view.py`, `utils/inventory_store.py`, `utils/priority_explanation.py`, `utils/recommendation_store.py`. Added `utils/runtime_paths.py`, `tests/test_final_restored_safeguards.py`, `qa/final_restored_bootstrap.py`, two aggregate evidence JSONs, two archived prior-stage documents and the final test summary. Updated `README.md`, `README_UPDATED_RELEASE.md`, current audit report, guide and manifest. Exact files/hashes and added/modified flags are in `final_system_manifest.json`. No original file removed. Only explicit original archive entries and specified new files are packaged; generated caches, runtime databases, temp outputs, environment and credentials excluded. No genuine dataset altered.


## Subsequent targeted correction

See `TESPH_DSS_Automatic_Baseline_Report.md` for the latest implementation and test evidence. The earlier manual baseline activation workflow is superseded. Historical stock is automatically loaded and separately flagged as unconfirmed for physical sellability.
