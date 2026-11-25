> Historical audit. Its three-status figures predate the provisional Completed/Order Received-only review branch. For the current evidence and approval status, see [implementation audit](qa_validation/IMPLEMENTATION_AUDIT.md) and [TA approval register](qa_validation/TA_APPROVAL_PENDING.md).

# System QA and Integration Task Summary — November 20, 2026

## Changes

- Added a separate, downloadable processed-sales table derived from the active Shopee transaction rows. It includes only records whose source status is exactly `Completed`, whose recorded quantity is positive, and whose order date is valid. The source files are read-only inputs; missing SKU references stay missing.
- Added Dashboard date-range and category filters; Sales Performance status filters (`All`, `With Sales`, `Zero Sales`); Forecast eligibility filtering; Inventory Risk risk-level filtering; a Restock Recommendations reset control; and Product Prioritization category filtering. Existing category, product/SKU, and status controls remain available where they already existed.
- Kept filters on display datasets. They do not recalculate forecast eligibility, change risk classifications, alter replenishment results, or recompute MCA scores and ranks.

## Source-data review

- The finalized transaction handoff contains 226,203 rows. The completed, positive-quantity, valid-date subset contains 191,127 lines and 624,139 recorded units, spanning May 24, 2020 through April 21, 2026.
- 190,446 processed sale lines have no source SKU. They remain unmapped. The repository's all-workbook SKU audit found no additional safe blank-reference fills; its reviewed current-stock mapping remains constrained to exact product-key evidence and confirmed stock dates.
- The September 9, 2026 current-stock audit covered all 1,980 rows: 65 had eligible exact catalog matches; 1,712 lacked a source SKU, 111 had missing or duplicate product keys, 90 had reused SKUs with unresolved stock pools, and two had a historical/current SKU conflict. These rows were not silently admitted to SKU forecasting or stock-risk outputs.
- Current stock remains a dated, validated snapshot compared with forecast demand; the application does not subtract cumulative historical sales from that snapshot. Return/refund evidence and returned quantities continue through their existing separately validated pipeline, avoiding a second stock deduction.
- The existing status rule was retained: `Completed` is the completed-sale status used by the approved calculations. `Cancelled`, `Order Received`, shipping, and delivery statuses are not promoted to sales by assumption.

## Verification

- Full regression suite: **556 passed**, with one existing malformed-date parsing warning.
- Focused post-review page/ETL regression: **61 passed**.
- Modified modules compile, `git diff --check` is clean, and the latest-branch Streamlit app returned HTTP 200 on `http://localhost:8501`.

No Shopee source workbook, stock source, approved calculations, forecasting thresholds, Top 3 category scope, or MCA methodology was changed.

## November 21 integration recheck

The completed-sales export and the analytics preparation used by forecasting now share the same per-line sales calculation. Both produced 624,139 units from 191,127 completed lines across 2,058 variations. Gross demand includes approved returned orders once. The September 9 stock snapshot follows the last sales date of April 24, so this dataset has no subsequent recorded sales to deduct.

Of the historical variations with completed sales, 899 meet the selected-category and calendar-span requirements for an individual sales-history estimate at the April cutoff. The stock workbook provides 67 accepted seller SKU mappings across all categories, superseding the earlier count of 65 above. Of those, 53 fall outside the selected categories. The forecast presentation table showed 14 seven-day totals from 98 backend daily rows. They total zero units. With the supplied historical refund file and documented coverage dates, risk, priority rankings and replenishment each returned 14 rows.

The six analysis pages have filter controls. The forecast eligibility table now respects the selected product and category, and the upload page labels a failed inventory match independently of sales. The local regression suite passed 556 tests with one malformed-date fixture warning. An additional seven downstream rendering and processed-sales tests passed. Public Cloud rendering and interactive verification of every filter combination remain unverified.

## Final November 21 rules and full-data audit (supersedes earlier counts)

Qualifying sales statuses are exact Completed, Delivered, and Order Received after whitespace/case normalization. All statuses containing a return/refund deadline are excluded: 19 lines / 19 units. Cancelled, Shipping and To ship are also excluded. Original source files and historical flags remain unchanged; derived sales, revenue, pricing and sales filters share the updated rule.

| Measure | Previous Completed-only / seller-SKU mapping | Final verified rules |
| --- | ---: | ---: |
| Processed sales lines | 191,127 | 196,032 |
| Processed sales units | 624,139 | 637,375 |
| Accepted stock product mappings | 67 | 1,092 |
| Forecast-eligible products | 14 | 480 |
| Risk outputs | 14 | 480 |
| MCA rankings with confirmed historical refund coverage | 14 | 462 |
| Replenishment outputs | 14 | 480 |
| Products with positive seven-day forecast | 0 | 1 |
| Products with positive recommended restock | 0 | 0 |

The identity correction explains the large eligibility increase: 1,025 unique stock matches with blank seller SKUs can use verified internal product identities, alongside 67 seller-SKU mappings. All 466 previously identified candidate variations now pass forecasting eligibility. INTERNAL:: identifies these derived keys; it does not fill or pretend to be a source seller SKU. Ambiguous, reused or invalid stock matches remain excluded. Of 2,116 historical product keys, 480 pass, 610 are outside the Top 3 categories, 1,024 have no accepted mapping, and two lack sufficient training/holdout history.

### Whole-source inspection and preservation

The local profiling script qa/profile_all_client_data.py read every row of all 84 order workbooks (226,205 rows), current stock (1,980 rows), and the available full refund handoff (3,705 lines / 2,839 requests), plus the prepared outputs. It profiles 385 fields across the source and derived tables, including populated/null/blank/zero counts, distinct counts, status distributions, date ranges and numeric summaries. Identifying values and buyer details are omitted from reports.

Removing two exact duplicate order rows reconciles the 226,203 ETL rows. All 60 common order fields match after documented formatting normalization. All 34 common refund fields were compared: one Product Name cell differs only by surrounding whitespace. All 87 hashed input files remained unchanged. The 72 original monthly refund workbooks are described in the handoff manifest but not supplied individually, except the empty May 2020 workbook; original monthly bytes cannot be independently verified. Every available source-preserving handoff row and field was inspected.

Stock has 1,712 blank seller-SKU rows and 1,044 zero-stock rows. The crosswalk has 1,092 accepted candidates, 834 unmatched rows and 54 review rows. Source stock totals and large quantities were preserved, not adjusted to produce preferred recommendations.

All 4,886 exact Order Received lines have Request Approved in the source refund-status column. They contribute 13,217 gross sales units under the user's explicit rule. Request Approved does not establish a final refund outcome. Separate refund evidence yields 2,134 counted lines, 1,523 cancelled/rejected lines not counted, and 48 unresolved lines. Eighteen forecast products have unavailable MCA criteria; these are not assigned fabricated zero refund rates.

### Calculation and UI integration

Independent reconciliation passed for every one of the 480 risk demand totals, target-stock levels, safety-stock quantities and recommended quantities, and all 462 weighted MCA scores. Backend daily forecasts aggregate to 480 presentation rows. The full regression suite passed 558 tests; the subsequent authenticated-baseline/refund wiring checks passed 42 targeted tests.

The authenticated bundled-baseline path now generates forecasts from the supplied stock workbook and connects the already documented, TA-accepted historical refund coverage. Uploaded datasets do not inherit that baseline coverage or stock fallback, and existing refund evidence is not overwritten. Restock can generate the required outputs when opened directly; Generate Forecast also refreshes connected baseline inputs without requiring a redundant stock upload.

Zero remains a valid result. The forecast window is April 25-May 1, 2026, while the stock snapshot is September 9, 2026. The single positive forecast is covered by stock, so all recommended restock quantities are zero. These are historical validation outputs; aligned newer sales and stock are needed for current purchasing. No TA forecasting algorithm, eligibility threshold, Top 3 restriction, replenishment formula or MCA weighting was changed.

### PDF requirement coverage

- Separate processed-sales table, exact status rules, valid dates/quantities, source preservation: implemented and reconciled against full orders.
- Verified SKU/product matching and connected orders, stock and refunds: implemented with explicit identity provenance and review exclusions.
- Stock deductions: no cumulative historical subtraction from a later snapshot; no post-snapshot sales exist in the supplied history.
- Dashboard, Sales Performance, Forecast, Inventory Risk, Restock and Product Priorities filters/reset controls: implemented; regression rendering tests cover the pages. Filters preserve underlying approved calculation/ranking scope.
- Approved methodology and honest zero/unavailable results: preserved.
- Public Streamlit deployment: requires verification of the owner's Cloud app configuration and actual app URL; a GitHub push alone does not prove live deployment.

Detailed aggregate reports are generated locally under .artifacts/client_data_audit: field_profile.csv, status_counts.json, summary.json, source_etl_field_comparison.csv and refund_field_comparison.csv. These reports and private screenshots are not committed.

## November 22 SQLite actual-sales integration

Each new runtime snapshot publishes `actual_sales_lines` with one row per qualifying prepared transaction. The `processed_sales` view joins the recorded quantity and sales date to the original order and product fields without copying them. The Upload & Manage Data page reads this projection when its dataset and sales-rule version match. Baseline-only and older runtime snapshots use the same calculation in memory. The next normal snapshot publication adds the SQLite relations.

Sales classification is defined in `sales_processing.py`. The existing inclusion rule requires an exact Completed, Delivered or Order Received status after trimming and case normalization, a valid order date, and a finite positive quantity. The ETL report counts accepted, excluded and unresolved lines. Unknown statuses stay unresolved pending confirmation. Upload validation and reconciliation reject invalid source records or quarantine ambiguous corrections before the sales projection. Blank seller SKUs stay blank in the sales table and remain eligible for separately verified inventory matching.

The baseline has 196,032 included lines (637,375 gross units), 30,152 lines excluded by non-sale status and 19 excluded by an open return/refund deadline. These add up to all 226,203 prepared rows. The analytical preparation reproduced the actual-sales quantity on every line. The existing return/refund method remains separate, including 223 returned units recorded in qualifying order-line demand. There are no sales after the September 9 stock snapshot in this data. Automatically adjusting future stock snapshots would require confirmed timing and stock-coverage rules.

### Final authenticated browser acceptance

All six analysis pages rendered in the local authenticated app. The Sales Forecast caption showed 480 inventory-linked products. Downloaded Inventory Risk (480 rows), Restock Plan (480 rows), and MCA Rankings (462 rows) matched the independently audited backend outputs by product identity and numeric values: current stock, forecast demand, target stock, recommended units, MCA criteria, weighted scores and priority ranks. No browser render exception was detected. First-load forecasting takes several minutes for the expanded catalog; subsequent navigation uses the session results. Public Cloud rendering remains unverified pending the actual app URL and account configuration.
