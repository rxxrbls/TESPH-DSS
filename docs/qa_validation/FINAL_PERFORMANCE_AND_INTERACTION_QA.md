# Final performance and interaction QA

Review branch `review/actual-sales-etl-filters`, compared with `55fdd12`.

| Feature | Previous behavior | Root cause | Fix | New behavior | PASS/FAIL |
| --- | --- | --- | --- | --- | --- |
| Rolling forecast | Recomputed smoothing over overlapping prefixes | Each inner and outer origin started its smoothing recurrence again | Build one level series per candidate alpha and use the level at each training cutoff | Same rolling predictions and chosen models | PASS |
| Validation metrics | Calculated a second full metric set to obtain raw MAPE | The raw-MAPE audit used one column of the second result | Call the existing MAPE calculation with the original zero policy | Same raw and governed metrics in the output | PASS |
| Generate Forecast | Repeated the pipeline on unchanged inputs | The button bypassed the existing scoped bundle | Restore a current bundle and include the model kernel in its implementation fingerprint | Reuse a matching forecast and show progress on a cache miss | PASS |
| Historical MCA filtering | Supplemental Playwright run timed out opening the selector | The replay did not reliably find the options in the Streamlit selectbox | Focus the field and use its built-in keyboard selection in the replay | Category shows 72 preserved ranks, priority level shows 116, a SKU search returns one, and reset restores 462 | PASS |
| Stock upload and replacement | Prior run lacked a successful replacement and repeat check | The previous browser run only exercised rejection | Submit two valid scoped stock workbooks, an identical repeat, and a negative quantity fixture | Active snapshot and downstream cache track the validated upload | PASS |
| Return/refund replacement | Prior run lacked a successful replacement and repeat check | The previous browser run only exercised rejection | Submit changed and repeated evidence in a disposable database | Evidence refreshes MCA under the same stock snapshot | PASS |

## Forecast benchmark

Local wall-clock seconds from instrumented runs with existing input snapshots. Each value is a single measurement. Child timers overlap their parent timers. The earlier browser result of 482.94 seconds includes Streamlit work beyond the forecasting function.

| Stage | Real before | Real after | Synthetic before | Synthetic after |
| --- | ---: | ---: | ---: | ---: |
| Cold forecasting pipeline | 120.23 | 88.84 | 127.01 | 91.69 |
| Category eligibility | 1.15 | 1.20 | 1.41 | 1.32 |
| SKU history preparation | 4.69 | 5.44 | 4.80 | 6.58 |
| Stock mapping | 1.52 | 1.87 | 1.76 | 1.95 |
| Rolling backtest | 44.39 | 16.85 | 49.30 | 18.03 |
| Nested parameter tuning | 38.01 | 8.81 | 42.58 | 9.09 |
| Moving-average predictor inside rolling validation | 1.72 | 2.05 | 1.78 | 2.11 |
| Smoothing predictor inside rolling validation | 2.06 | Shared recurrence | 2.22 | Shared recurrence |
| Regression predictor inside rolling validation | 1.23 | 1.49 | 1.16 | 1.50 |
| SKU metric calculation | 48.12 | 37.67 | 48.55 | 37.73 |
| Final tuning and audit | 6.08 | 7.81 | 6.29 | 8.13 |
| Final forecasts across all model winners | 3.03 | 3.83 | 3.22 | 3.94 |
| Descriptive analytics | 8.23 | 10.41 | 8.44 | 9.43 |
| Combined risk, replenishment and MCA pipeline | 1.85 | 2.60 | 0.85 | 1.12 |
| SQLite bundle restoration and decoding | 13.28 | 14.71 | 19.20 | 17.05 |

The cold forecast improved by 26% for real data and 28% for synthetic data. Separate timings for final forecast aggregation and database time within the combined decision pipeline were unavailable. Database restoration still includes decoding the full validation bundle.

## Browser and cache checks

The updated Playwright runs checked an authenticated browser and compared the SQLite bundle scope and generation timestamps before and after navigation and explicit Generate Forecast against unchanged inputs.

| Action on the original demo ports | Real | Synthetic |
| --- | ---: | ---: |
| Sign in and render Dashboard in a fresh server process | 49.12 s | 36.97 s |
| Navigate from Dashboard to Sales Forecast | 4.58 s | 5.76 s |
| Click Generate Forecast with a matching bundle | 13.28 s | 15.49 s |
| Navigate from Sales Forecast to Product Priorities | 1.14 s | 3.42 s |

An earlier synthetic click took 482.94 seconds while actually recalculating. These measurements cover different work, so use the cold pipeline table for a like-for-like comparison.

The bundle is scoped to the authenticated account, active transaction dataset and validated stock snapshot. The dependency digest covers the sales-processing and forecasting code, methodology configuration, model kernels, risk and replenishment code, and return evidence with its coverage. A matched Generate Forecast action left the scoped bundle rows and timestamps intact. The original review services carried superseded imports after code edits and performed a cold start. Restarting the two identified local listeners with the same runtime directories loaded the new verified bundles.

There is no separate Apply Filters control on Product Priorities. The browser applied each selection directly. The category export matched all 72 members of the selected category from persisted decision data. Each exported SKU, rank, and full-precision score matched its original entry. The priority filter preserved all 116 ranks and scores in its subset. SKU search returned one matching entry. Pagination moved from rank 1 to rank 7 and back. Reset restored the complete 462-row export. The analytical bundle remained unchanged.

The synthetic readiness export contained 482 records with MCA eligibility false. Historical refund coverage ends before the synthetic forecast period. The browser displayed the resulting readiness explanation.

## Replacement uploads

Browser writes used an isolated SQLite copy on port 8503 with the preserved orders as a read-only fallback. The fixtures used eight verified stock variations and a test-only edit of one refund outcome.

- **Stock.** The first upload created an active eight-row snapshot under the original transaction dataset and persisted a matching decision bundle. A second upload added exactly 17 units to one of the eight mapped variations. Risk and restock each reflected the same 17-unit change on that variation, and all seven other balances matched. Repeating the file created a new snapshot with the same eight rows and units. A negative stock quantity was rejected and the preceding snapshot and decision bundle remained active.
- **Return/refund.** A replacement kept all 3,705 evidence lines and reduced the assessment’s counted refunded units from 7,451 to 7,450. Its audit recorded 2,133 counted, 1,523 not counted and 49 unresolved lines. The intentionally unresolved fixture outcome changed one of the eight variations from ranked to unavailable. A new dependency version refreshed MCA under the same stock snapshot. Repeating the evidence kept the payload and counts and recorded a new audit run.
- **Coverage, rejection, and navigation.** The form disabled validation without a file and after the browser committed a request start date later than the assessment start. The backend independently rejected inverted dates and incompatible coverage. A malformed CSV showed a missing-schema error and retained the evidence, audit rows, and bundle timestamps. Inventory Risk, Restock Recommendations, and Product Priorities rendered successfully against the replacement inputs.

## Automated verification

The full pytest suite passed 589 tests, with one date-parsing warning from an intentionally malformed input. The expanded smoothing-prefix comparison also passed in a focused rerun.

## Numerical and data integrity

The original calculations reproduced the archived bundles. The new calculations matched all 13 audited forecast frames for each dataset, including the product/day output, product and category aggregates, backtest observations, metrics, eligibility, and winning methods. The risk, replenishment, and MCA frames also matched. Numeric comparisons used relative tolerance `1e-10` and absolute tolerance `1e-12`. An additional test compared every smoothing holdout against independently tuned training prefixes with exact equality.

| Check | Real historical | Synthetic demonstration |
| --- | ---: | ---: |
| Forecast-eligible products | 480 | 482 |
| Daily forecast rows | 3,360 | 3,374 |
| Forecast units | 0 | 0.4133430001 |
| Forecast window in 2026 | Apr 25–May 1 | Sep 10–16 |
| Historical qualifying sales | 196,013 lines, 637,356 units | Same historical prefix |
| Simulated gap | — | 218 lines, 488 units |

Only exact `Completed` and `Order Received` qualify under this review branch’s sales policy. The evidence store remains separate. All 97 protected hashes and eight preserved QA exports matched the baseline manifest. Keep credentials, SQLite copies, fixture workbooks, and evidence screenshots inside ignored local artifacts.

## Local defense workflow

Use the existing checkout and Python environment. Open `http://127.0.0.1:8501` for historical data and `http://127.0.0.1:8502` for the isolated synthetic demonstration. Sign in using the disposable local account file already in `.artifacts/frontend_qa/site-qa-20261122`.

On the historical site, use Dashboard, Sales Forecast and its exploratory historical evaluation, Inventory Risk, Restock Recommendations, and Product Priorities. On the synthetic site, use **Dashboard → Show simulated gap**, then Sales Forecast for the September horizon and Product Priorities for the missing-evidence explanation.

Updated local screenshots are under `.artifacts/frontend_qa/site-qa-20261122/screenshots`. Use `real-optimized-dashboard.png` and `synthetic-optimized-dashboard-gap.png` for source totals, `real-optimized-forecast.png` and `synthetic-optimized-forecast.png` for forecast reuse, and `real-optimized-priority-category.png` and `synthetic-optimized-priorities.png` for MCA. Screenshots can show client product information and belong in the ignored folder.

If the original ports are free and the existing services need restarting, run one PowerShell terminal per mode from the repository. To refresh a missing bundle in advance, run the corresponding launcher line with `--warm-only` appended and wait for it to finish before launching the listener.

```powershell
$demo = Get-Content .artifacts/frontend_qa/site-qa-20261122/local-login.json -Raw | ConvertFrom-Json
$env:TESPH_AUTH_USERNAME = $demo.username
$env:TESPH_AUTH_PASSWORD = $demo.password
& '..\..\..\.venv\Scripts\python.exe' -m qa.launch_streamlit_review real --run site-qa-20261122 --port 8501
# In the second shell, set the credentials as above and use the synthetic mode.
& '..\..\..\.venv\Scripts\python.exe' -m qa.launch_streamlit_review synthetic --run site-qa-20261122 --port 8502
```
