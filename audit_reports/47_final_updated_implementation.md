# TESPH-DSS — Final update implementation and validation report

**Release status:** Source update candidate; exact data assembly and live acceptance pending.  
**Working baseline:** User-supplied `Streamlit-Community-Cloud-tesph-approved.zip`, corresponding to the previously verified `tesph-approved` publication (reported commit `a5bcf4c62afcc32a0b3e8c71f3c673eee75da2bd`). No GitHub writes, merges, deployments or changes to the user's local clone were made.  
**Date:** 26 November 2026.

## 1. Executive assessment

The source changes in this delivery address the six analytical pages and shared presentation/filter utilities. The original numerical pipelines, formulas, approved-category selection, seven-day forecast horizon, stock/recommendation eligibility, three-criterion MCA scoring, and raw source workbooks were not changed. These claims refer to preserved implemented code, not independent certification of Technical Adviser approval.

The uploaded GitHub source ZIP contained 579 tracked paths, including 76 CSV files that were Git LFS pointer text rather than their actual contents. Two previously supplied audit CSVs matched the exact expected SHA-256 and byte lengths and were restored. The other 74 paths (66 distinct LFS objects) remain pointer-only in the downloadable source candidate. The user's earlier terminal results demonstrate that a separate, fully hydrated local clone exists; its files are not accessible to this execution environment. The accompanying assembly utility verifies and inserts those exact payloads from that clone. Do not run or deploy the source candidate as if it were a fully hydrated system.

## 2. Root causes and actual implemented corrections

| Area | Root cause / evidence | Source correction |
|---|---|---|
| Dashboard recommendations | Existing dashboard selected only rows passing `current_decision_rows`. Sales cutoff 24 Apr 2026, forecast 25 Apr–1 May, stock 9 Sep 2026. Historical rows were intentionally suppressed by the current-purchasing guard. | Keep current gate unchanged. Select persisted, finite nonnegative recommendation quantities with valid date evidence. If there are no current rows, show clearly labeled eligible historical rows. Date range selects saved forecast origin; category selects matching rows. Zero-quantity rows stay Monitor, not Urgent. Invalid or missing date evidence does not unlock the fallback. |
| Dashboard and Sales Performance | Existing filters largely existed but were implemented in UI helpers, which impeded independent backend testing. Product selection labels exposed internal keys. | Extract date/category/search/sales-status selection into a pure shared filter module. Keep inclusive date range and exact product-key selection. Use the existing analytics pipeline and historical movement population; filter selections do not change approved calculations. |
| Sales summary | UI labeled `Gross Demand` as all ordered units and return-rate denominator as all ordered units; code uses qualifying sales quantity. | Correct labels and tooltips to describe qualifying sales units, returns on qualifying lines, and distinct cancelled orders. No formula or data was changed. Return/refund export is still distinct from the historical sales-export return measure. |
| Forecast | Several warning blocks repeated context; product table was excessively long; SKU display exposed internal identities. | Add a single compact Before you restock card, keeping date, coverage and zero-forecast limitations visible; remove normal-page technical validation/evaluation UI per request while retaining backend evidence and historical functions. Add bounded vertical scrolling with sticky header, preserve all matching rows, filter saved forecast dates only, keep the full seven-day decision horizon unchanged. No forecast quantities were forced positive. |
| Inventory Risk | Historical stock and forecasts were displayed with repeated warning blocks and current-stock wording. | Compact guidance above filters, recorded-stock wording, filtered table and export retain date metadata and existing risk classifications. |
| Restock Recommendations | Date context and preliminary messages duplicated; export button was beneath KPIs; details exposed private keys. | Compact guidance, export slot in responsive heading populated from the actual filtered frame, preserved historical export safeguards and dates, short historical context in dialog, verified display labels and variant information. |
| Product Priorities | Independent explanation selector could disagree with main filters; private analysis identifiers exposed. | Remove duplicate selector. Use one filtered record for score and reasons; for multiple matches, require main Select Product choice rather than imply a particular record. Display saved weighted contributions (Unavailable if absent) and original rank; do not recompute MCA. |
| Shared UI | Default filter-button contrast insufficient; exact-product picker lacked reference layout. | Shared outlined icon card, Select Product label, dark-gold buttons with white text and focus outline, responsive columns. Visual fidelity not browser-verified. |
| Product identity | Genuine seller codes often absent; internal identifiers serve necessary grouping/mapping functions. | Keep keys intact, mask them in the revised analytical display/export routes; prefer literal available seller codes, mark missing or explicitly unverified codes, enrich variants only through unique accepted product-key links. No new mappings inferred. Distinct records stay distinct even if labels have no verified distinguishing attributes. |

## 3. Filter implementation matrix

| Page | Implemented filtering path | Verification performed |
|---|---|---|
| Dashboard | Date and category → descriptive analytics; saved recommendation origin and category → eligible current or labeled historical list | Pure date/category and historical-fallback tests passed; browser interaction pending |
| Sales Performance | Inclusive date, category, literal product/variation/item-code search, With Sales / Zero Sales by exact product key; dependent exact selection; existing movement/KPI logic | Combined pure fixture tests passed; real-data and browser testing pending |
| Sales Forecast | Approved-category scope, product/variant/code search, exact selection, saved cutoff and date-range restriction; saved daily values summed only for display | Forecast-period and invalid-series regressions passed; browser pending. Normal-page eligibility UI removed as requested; exclusion records remain in backend/technical evidence, not in demand totals. |
| Inventory Risk | Saved stock date, approved category, literal search, raw risk level and exact identity; filtered counts/table/export | Shared pure selection and classification invariants passed; live page pending |
| Restock Recommendations | Saved stock date, category, recommendation grouping, search and exact identity; counts, detail selection, paginated table and export from same frame | Shared pure selection and date safeguards passed; live export/dialog/header pending |
| Product Priorities | Saved assessment period, category, priority, search and exact identity; preserve original rank and score; explanation uses one filtered row | Pure exact-key, rank-preservation and scoring regressions passed; live explanation pending |

Apply/Reset and dependent selection are wired to the existing Streamlit state and form callbacks. The main Select Product widget is a single exact-record selector with an All matching products option; a filtered result can contain multiple records. Updated AppTest expectations are included, but the live widget lifecycle and CSS were not executed. No custom historical date is used to silently retrain the operational forecast. The requested forecast eligibility status selector is not added to the normal page because its separate validation/eligibility section was explicitly requested removed; backend eligibility remains intact.

## 4. Actual item-code and data audit

The original stock workbook was read using the project's existing read-only inventory loader. This loader already safely ignores malformed worksheet-view metadata in memory; the workbook bytes were not changed.

| Audit measure | Observed value |
|---|---:|
| Source stock rows | 1,980 |
| Blank seller item codes (stock column `SKU`) | 1,712 |
| Nonblank seller item-code rows | 268 |
| Distinct nonblank seller item codes | 222 |
| Rows belonging to reused nonblank codes | 90 |
| Blank parent codes | 1,977 |
| Nonblank parent codes | 3 |
| Historical product keys in restored eligibility CSV | 2,116 |
| Historical keys without recorded source SKU in that audit | 2,021 |
| Historical keys with one recorded source SKU | 95 |
| Mapped historical keys in restored audit | 1,092 |
| Forecast-eligible product keys in restored audit | 480 |
| Eligible keys without historical source SKU | 466 |
| Eligible keys with one historical source SKU | 14 |

These counts are source/audit facts, not a claim that every nonblank stock code has a verified product mapping. Reused codes must not be collapsed. No missing code was invented. The source field `SKU` remains intact in business data; presentation uses Item Code. For an explicit review/conflict/unmatched flag the display/export helper marks an available code as not verified. The full per-product reconciliation, including count of internal mapped identities in the active prepared dataset, is blocked until actual processed, stock and refund CSVs are supplied. Existing validated mapping outputs and rules remain unchanged. A full normal-UI identity leak scan must still be performed in a live browser; technical/internal QA scripts and source-data fields retain internal terminology intentionally.

## 5. Modified files and preserved assets

Modified pages: `pages/dashboard.py`, `pages/sales_product_analytics.py`, `pages/demand_forecast.py`, `pages/stock_out_risk.py`, `pages/replenishment_recommendations.py`, `pages/product_prioritization.py`, `pages/data_upload.py`, `pages/help_user_guide.py`.

Modified shared helpers: `utils/display_filters.py`, `utils/filter_identity.py`, `utils/search_suggestions.py`, `utils/analytics_display.py`, `utils/inventory_audit_view.py`, `utils/product_history_forecast.py`, `utils/product_history_view.py`, `utils/priority_explanation.py`.

New helpers: `utils/filter_backend.py`, `utils/release_presentation.py`, `utils/restock_guidance.py`. New pure regression test: `tests/test_final_updated_display.py`.

Updated UI test expectations: `tests/test_dashboard_export_audit.py`, `tests/test_display_filters.py`, `tests/test_downstream_page_rendering.py`, `tests/test_product_history_forecast.py`, `tests/test_product_prioritization_integration.py`, `tests/test_three_criterion_mca.py`. These changes address intentionally renamed labels/removed widgets; live execution remains pending. Older historical QA scripts and reports are retained as original archival evidence; some still expect earlier UI labels or obsolete datasets and are not current acceptance proof.

Two exact original CSV payloads restored: `audit_reports/43_monthly_historical_coverage.csv`, `audit_reports/44_forecast_eligibility_report.csv`. Of 579 original paths, 555 are byte-identical to the provided source ZIP; 22 source/test files are intentionally changed; 2 exact original LFS payloads are restored. All 85 raw Excel workbooks are byte-identical to the uploaded ZIP. No original path was removed. Numerical computation modules, authentication, ETL, active inventory matching, runtime database, refund ingestion, and dependencies were not rewritten. The original publication manifests remain as baseline provenance; the new release-update manifest records the changed source and exact data requirements.

## 6. Actual validation and test results

| Check | Observed result |
|---|---|
| Python source compilation | Passed for all candidate Python files (syntax only) |
| Focused regression run | 39 passed in 1.21 s (subset of the wider run) |
| Selected wider backend run | 234 passed, 6 deselected, 6 warnings, 9.40 s |
| Earlier wider run before narrowing | 146 passed, 5 failed: four imports of unavailable Streamlit, one default-stock load against a pointer CSV |
| Full pytest collection | 495 tests collected, 20 collection errors caused by unavailable Streamlit |
| Full execution attempt | Did not finish; time-limited run showed failures before termination; no all-suite pass claimed |
| Actual original stock workbook | Parsed successfully using existing loader, 1,980 rows; aggregate audit above |
| Original data reconciliation | 74 required CSV payloads absent; full pipeline reproduction blocked |
| Assembly utility | Controlled fixture success and altered-payload rejection passed; real user's clone not mounted here |
| Browser / live Streamlit | Not run: Streamlit and PyArrow absent, installation of required Streamlit range unavailable in this environment |
| GitHub publication | No remote changes requested or performed for this update |

The 234 tests use existing controlled fixtures and new isolated fixtures, not replacement production business data. Passing backend tests does not demonstrate genuine-data forecast performance or complete UI functionality. The six excluded selected cases concern the missing stock CSV, Streamlit state or live frontend. Raw logs and commands are supplied alongside this report in the source candidate. No synthetic fixture was added to production data.

## 7. Required exact-data assembly and local acceptance

Use the downloaded candidate and `assemble_tesph_updated.py` with the verified local clone already at `C:\TESPH-Publish\TESPH-Verified-Clone`. The script verifies all candidate file hashes and each missing original LFS payload's SHA-256 and length, builds a separate ZIP, and verifies the resulting archive again. It refuses missing, changed or pointer-only clone payloads and never writes to the clone. The output will be `TESPH_DSS_Final_Updated.zip`. Do not use a GitHub Download ZIP in place of the verified clone unless all LFS data has been independently hydrated and verified.

After assembling and extracting to a new test directory, install `requirements-dev.txt`, configure authorized local credentials and an isolated database, run `python -m pip check`, `python -m pytest -q`, and `python -m streamlit run app.py`. Verify all six pages, individual/combined filters, reset, exact variation selection, tooltip hover and keyboard interaction, responsive layout, table scrolling, actual exports, recommendation details, authentication, and sales/stock/refund upload/replacement/refresh with authorized data. Keep old live deployment unchanged until acceptance. Do not commit credentials or runtime databases.

## 8. Unresolved limitations and readiness

**Current purchasing recommendations cannot be established by the historical inputs.** Sales end 24 April 2026, and stock was recorded 9 September 2026. The historical forecast spans 25 April–1 May 2026; earlier verified analysis found zero forecast demand for the 480 eligible connected product records, and forecast reliability was unavailable because the validation evidence lacked positive demand. The new Dashboard may display saved historical monitoring rows; it must not fabricate positive quantities. For current decision support, obtain complete sales through a verified contemporaneous stock snapshot, confirm sales-status interpretation, coverage, actual sellable stock and applicable supplier data. A genuine stock count is not established merely by a platform listing quantity. Retrospective MCA rankings are not current purchasing urgency; missing refund evidence or unresolved identity cannot be treated as zero.

**Readiness:** Updated source and targeted backend validation are delivered. Full exact dataset assembly is possible using the user's verified clone but not completed here. Live browser acceptance, full-suite execution, upload/refresh tests with genuine data, and confirmation of Technical Adviser methodology approval are still required. The requested fully tested deployment-ready release cannot be certified in this environment.
