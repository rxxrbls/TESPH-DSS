# Forecast period capabilities and newer-data readiness

## Existing branches and implementation

Inspected 23 current branch tips across the deployment repository and the team repository through inspection-only Git refs. This included deployment branches TESPH-Final, TESPH-DSS-JUL, final, and ui-refinement; and the team week3-integrated and week4-integrated branches. The inventory-linked app on this review branch exposes one Forecast Period option for the verified next seven days. `sku_forecast_table()` sums seven daily predictions into each product total, with a dated daily breakdown. No independently trained operational weekly or yearly option was identified in the inspected builds.

Team week4-integrated and deployment TESPH-DSS-JUL contain a category chart and a caption about monthly chart selection and the 24-complete-month category history requirement. The chart reads `category_validation_detail` and `forecast_output` from the active forecast result. The default caller returns daily SKU output and category-level validation aggregates. It is not evidence of an independent monthly production forecast. Deployment TESPH-Final also uses a single horizon label. Dashboard and Sales Performance monthly charts group **recorded sales** and returns; date grouping, including any annual descriptive aggregation, supplies no independent model prediction.

The shared forecasting backend already accepts D and M through `ForecastConfig` and the offline pipeline CLI, including in the current team snapshot. Production configuration remains daily. Lower-level period utilities accept W and Y, but the governed SKU `ForecastConfig` rejects both. The new weekly and monthly files call existing model kernels and tuning helpers in isolated QA experiments. No teammate files or branches are being merged, replaced, or activated. If the newer team build is integrated later, review the category-chart caption against the result frequency before labeling it monthly.

| Period | Available now | Technical feasibility and evidence | Approval and recommendation |
| --- | --- | --- | --- |
| Daily, next seven days | Operational forecast for eligible inventory-linked products; seven dated predictions with a single active horizon | Existing SKU histories, expanding nested validation, MA/ES/LR and MAPE/RMSE selection. Official April–May output remains intact. | Keep as the operational default. Revised status eligibility, better coverage and prospective evaluation remain open. |
| Weekly total | Existing seven-day summary generated from daily predictions | The sum equals the seven underlying predictions. The viewer also shows daily and summed totals. | Keep as a presentation subtotal. |
| Independent weekly | Offline QA only | Model fitted on Monday–Sunday units, scored against the same next seven recorded days as the daily evaluation where paired. | Provisional. TA approval required for a separate production fitting frequency and parameters. |
| Independent monthly | D/M backend and CLI support, no production dropdown option | Uses complete calendar-month bounds and a separately fitted one-month target. Test on future months with independently verified coverage before production. | Provisional. Confirm the horizon, SKU training minimum, monthly tuning windows and stock integration before considering deployment. |
| Yearly | No governed annual model or prediction option | The archive spans 72 calendar months, with incomplete outer months and at most five full calendar years after trimming. The default training regime and a meaningful independent annual holdout cannot be supported at SKU grain. Annual historical totals can be reported descriptively. | Do not add yearly prediction without much longer representative history and method approval. |

## Exploratory frequency comparisons

Weekly QA uses the same retrospective actuals, cutoffs, category gates and product identities as the prior daily evaluation. It fits to weekly aggregates using one next-week target, the same three model families and nested adjusted-MAPE/RMSE selection. Its illustrative moving-average candidates are 2, 3, 6 and 12 **weeks**; the minimum is 37 training weeks. Only paired products with enough history for both fits are scored, and actual weekly totals are checked against the seven daily recorded values. Known record gaps cannot be independently declared zero sales. The same bounded calendar assumption and status-timing limitations apply.

The paired mapped cohort covers eight cutoffs and **2,301 matched product-weeks**. Of these, **145** had positive actuals, totaling 573 units. The diagnostic zero model is identical for both fitting frequencies. Errors below are in units per product-week, with adjusted MAPE reported as a percentage.

| Model | Independent weekly MAE / aMAPE (all) | Summed daily MAE / aMAPE (all) | Independent weekly MAE / aMAPE (positive) | Summed daily MAE / aMAPE (positive) |
| --- | ---: | ---: | ---: | ---: |
| Moving Average | 0.227 / 12.91% | 0.259 / 14.87% | 2.448 / 88.96% | 2.666 / 91.83% |
| Exponential Smoothing | 0.202 / 12.03% | 0.205 / 11.65% | 2.085 / 78.39% | 2.187 / 78.27% |
| Linear Regression | 0.251 / 11.39% | 0.250 / 11.13% | 3.069 / 88.99% | 3.094 / 89.21% |
| Selected by prior validation | 0.180 / 8.83% | 0.238 / 9.60% | 2.284 / 83.07% | 3.157 / 89.98% |
| Zero-demand benchmark | 0.249 / 6.30% | 0.249 / 6.30% | 3.952 / 100.00% | 3.952 / 100.00% |

The weekly selector forecast positive demand in 80 of 145 active product-weeks, versus 59 for summed daily, and reduced positive-week underforecasting from 88.3% to 83.4%. The zero benchmark still beat both on all-period adjusted MAPE. In the separate stock-independent sample, only eight of 371 paired observations were positive. The weekly selector had slightly higher positive-week MAE than summed daily (8.913 vs 8.877 units), and both exceeded the zero benchmark's 8.625. The comparison supports further weekly evaluation with better coverage. It does not establish a general or prospective advantage.

Monthly QA uses five predetermined June/December month-end cutoffs with a following whole recorded month. It omits the first and last partial account months and verifies an observed month exists throughout the bounded monthly calendar. It fits to monthly units, uses one next-month target, the existing monthly MA candidates and existing parameter and selection helpers. It considers every historical product key within the cutoff's approved categories and with enough monthly training history, without requiring September stock mapping. An account-recorded month is evidence of some activity, not independent proof of complete daily coverage. The analysis is exploratory.

| Monthly training cutoff | Target month | Product-months scored |
| --- | --- | ---: |
| 2023-12-31 | 2024-01 | 166 |
| 2024-06-30 | 2024-07 | 285 |
| 2024-12-31 | 2025-01 | 759 |
| 2025-06-30 | 2025-07 | 837 |
| 2025-12-31 | 2026-01 | 950 |

The five monthly targets produced **2,997 product-months**, including **18 with recorded sales** and 2,979 with recorded zero. The total actual was 80 units. The 37-training-period minimum here means **37 months**, a deliberately conservative experiment using the configured number, not a TA-approved monthly minimum.

| Monthly model | Forecast units, all product-months | Positive forecasts on 18 active months | All-period MAE / aMAPE | Positive-period MAE / aMAPE |
| --- | ---: | ---: | ---: | ---: |
| Moving Average | 133.75 | 11 | 0.0623 / 4.39% | 3.880 / 81.40% |
| Exponential Smoothing | 151.64 | 12 | 0.0651 / 4.78% | 3.917 / 103.28% |
| Linear Regression | 72.15 | 0 | 0.0508 / 3.01% | 4.444 / 100.00% |
| Selected by prior validation | 24.36 | 3 | 0.0318 / 1.19% | 4.379 / 106.91% |
| Zero-demand benchmark | 0 | 0 | 0.0267 / 0.60% | 4.444 / 100.00% |

Monthly fitting produced nonzero model results, but the selected approach predicted positive demand in only three of 18 active product-months and underforecast 17. The zero benchmark had lower all-period MAE and adjusted MAPE. Moving Average performed best by adjusted MAPE on the positive segment. Raw MAPE is undefined over all months or the zero-only segment; on positive months it is the same as adjusted MAPE. There is not enough evidence here to recommend a separate monthly SKU forecast for operational use.

Monthly model predictions can validly differ from seven daily predictions because they use longer input periods, different training lengths and a different target. A monthly error is in units per product-month; a daily seven-day error is in units per product-week. The report compares them side by side to their own recorded actuals. A fair head-to-head monthly comparison would require an approved method that predicts the **same full month** from the same cutoff and information set. Multiplying the seven-day result, or adding daily forecasts fitted later in the month, changes that comparison.

## Historical UI and reproducibility

The authenticated Forecast page has an optional **Historical forecast evaluation · exploratory** expander. The local review bundle keeps category and cutoff filters, anonymous Product IDs, daily actual and forecast lines, their seven-day totals, model comparison, metrics split by actual demand and reset controls. It cannot replace or regenerate the operational results. When its local bundle is absent, the viewer shows an availability message. The pseudonymized bundle stays local; it still contains product-level commercial quantities and is not suitable for a public deployment.

From a local completed evaluation, run `python qa/prepare_historical_forecast_view.py .artifacts/historical_forecast/half-year-v1` once to create the ignored viewer bundle. Open Sales Forecast, expand the historical section and enable **Show historical results**. `qa/weekly_forecast_feasibility.py` consumes the saved daily product-week observations. `qa/monthly_forecast_feasibility.py` reads the governed prepared source. Both write new ignored subdirectories and fail if their output already exists. [Rolling evaluation results](HISTORICAL_FORECAST_EVALUATION.md).

## Newer client data and safe ingestion

The upload page accepts Shopee CSV/XLSX. Use **Append** after reviewing sources and validating the coverage and status policy. The loader keeps previous canonical rows, detects exact duplicate lines even if the file is renamed, and quarantines ambiguous identities or possible corrections for review. Conflicting updates to earlier records require reconciliation; the app does not silently swap statuses. Replace mode is destructive to the *active snapshot*, so it is inappropriate for this incremental handoff. The governed prepared CSV and validated Supabase package stay separate. A synthetic temporary-database test exercised a later dated export and a renamed retry, verified the later runtime cutoff, and verified the old baseline bytes.

**Client data request for a live operational assessment**

> Please provide Shopee Orders CSV/XLSX exports starting April 25, 2026 through the most recent complete date you can confirm, including all statuses, and list each export's selected start and end date, timezone, missing days and known empty days. Include order creation date, status and status-change timestamps where available, quantities, returned quantities, and stable product/variation and seller SKU references. Please omit buyer contact and shipping details from the shared QA copy. If exports overlap earlier dates or contain corrected orders, identify the overlap and how statuses were updated.
>
> Provide a current sellable-stock snapshot with its exact effective date/time and timezone, item and variation IDs, seller SKUs, stock quantities and treatment of reserved, inbound or unavailable units. For point-in-time evaluation, include historical dated stock and listing or mapping snapshots and status history as known at each cutoff. Where available, send observed lead times, dated stock movements and separate return/refund records with confirmed request coverage. Confirm which order statuses qualify and what later changes affect gross demand, net sales and refund evidence.

The September 9, 2026 snapshot is historical evidence and should not be assumed to describe inventory now. The first operational assessment needs aligned transaction and stock dates and a verified newest source coverage boundary. At present, the two-status policy, coverage evidence, new frequency parameters, and any operational use of weekly or monthly forecasts require TA confirmation. No remote Supabase data or deployment is modified by these exercises.

## Verification

119 focused tests passed, including the rolling evaluator, weekly pairing, monthly boundary and missing-month checks, saved forecast presentation, historical viewer filtering and reset, synthetic newer-upload idempotency, stock, MCA and current regression tests. One malformed-date warning came from the existing negative test fixture. A separate AppTest check displayed the generated real-data viewer bundle, including its seven daily values and reset controls. The 97 protected input hashes and the retained baseline package checksums matched. Private per-product evidence and local viewer files remain ignored.
