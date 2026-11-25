# Historical rolling forecast evaluation

**Status:** Exploratory retrospective evaluation on the review branch. The official April 25–May 1, 2026 forecast and validated Supabase package remain separate.

## Objective and method

This evaluation measures performance on recorded demand before the official April cutoff, including both positive and zero actuals. It uses the provisional Completed and exact Order Received rule. Delivered, open-deadline and other excluded statuses contribute no qualifying demand. In the full prepared dataset, 196,013 lines contribute 637,356 units. The evaluator checks every product/day back to the canonical source aggregation and retains original SKU references unchanged.

Cutoffs are selected by **calendar and record availability** before looking at forecast errors or target quantities. Within each calendar half-year, take the earliest Sunday after the global minimum history window whose following Monday–Sunday dates all contain an account-wide source order. This avoids scoring weeks with account-wide missing days, without assuming that every account-recorded day is a verified complete export. A selected cutoff without eligible categories or sufficiently trained products is reported as excluded without substituting a more favorable week. For each usable cutoff, the approved Top 3 category rules are computed using only records dated on or before that cutoff. This spaced rolling design samples account-recorded weeks and can overrepresent periods with steadier export activity. It does not cover every possible week.

For each qualifying product and cutoff, the training prefix expands from the first recorded sighting to the cutoff. Moving Average, Exponential Smoothing and Linear Regression use the same seven-day horizon and existing model kernels. The original nested parameter tuning, adjusted MAPE first, RMSE second and deterministic tie rule are confined to validation folds inside that prefix. The outer actuals are joined only after predictions are made. The diagnostic zero-demand benchmark has no role in model selection.

Two populations are reported separately:

- **Mapped cohort:** the final 480 product identities verified against the September 2026 stock export, filtered at each earlier cutoff by category and usable historical length. Membership is retrospective and does not imply a contemporaneous listing, supplier stock balance or approved SKU mapping.
- **Stock-independent sample:** up to 48 eligible historical product keys at each cutoff, selected by ascending SHA-256 of the available product key before looking at target sales. This uses no stock mapping. It is a deterministic comparison sample, with overlap possible, so results are not pooled with the mapped cohort or presented as a census.

The target coverage rule operates on *all* recorded source orders, including statuses excluded from sales, to avoid favoring weeks with positive qualifying demand. The archive has records in 72 calendar months and 160 dates without account-wide rows. Inside the bounded training calendar, dates without rows are treated as no recorded sales under an assumed complete export. The records do not independently establish each day's export completeness. Final statuses may have become known after the historical cutoff; this design blocks future **creation dates** in training, but cannot eliminate status-timing leakage. The historical snapshot also lacks contemporaneous inventory and listing evidence.

Errors are reported separately for all observations, positive actuals and zero actuals. Product-week errors use seven-day sums, with adjusted MAPE dividing by the greater of one unit and the recorded seven-day total. The accompanying daily metrics use daily actuals and the same floor. Positive/zero counts are defined by the actual at the stated grain. Forecast bias is prediction minus actual; negative means underforecast. The method selected inside each prefix is evaluated separately from comparing the fixed candidates on the outer test set.

## Reconciliation and regression scope

The earlier 693,257 input checks were over the intermediate candidate `sku_dataset`, before the minimum training-plus-holdout gate. The later 693,241 count covered the 480 products that reached the model. The two excluded short series contain 8 and 8 days, contributing the 16-row difference. This is a difference in reporting scope, not lost demand or a change to an input file.

The earlier **128**-test run emphasized the ETL/status update and included SQLite retry, shared-state, stock-upload and bundled-baseline coverage. The subsequent **93**-test run used a different suite focused on the zero-forecast/calendar change, including forecast display, inventory remediation and full baseline forecast-to-risk integration. These are passing counts from different selected modules, not totals from comparable full-suite runs. The combined regression run passed **156 tests** (one existing malformed-date fixture warning). It covered the union of those suites and the new rolling checks. The four rolling-specific tests also passed when rerun against the final evaluator.

## Reproduction and protection

Run `python qa/historical_forecast_evaluation.py --artifact-label <new-label>` in the local validated checkout. The output directory must be new. The evaluator reads the retained manifest and confirms the hashes of the 97 protected inputs and the existing baseline package before and after the run. Detailed daily rows, product-week totals, tuned parameters, selected methods, forecast signs and under/over counts stay under the ignored `.artifacts/historical_forecast/` directory. These files contain product identifiers. The published charts use only aggregate data.

To regenerate the standalone SVG plots from a completed run, use `python qa/render_historical_forecast_chart.py <aggregate-directory> <output-directory>` with Altair and the optional `vl-convert-python` renderer installed in the plotting environment.

## Results

Twelve training cutoffs met the date rule. Four had no categories that passed the approved eligibility rules. Eight distinct seven-day windows were evaluated. All eight had positive actual demand for at least one mapped product; the stock-independent sample had positive actual demand in five of the eight. There were zero-demand product-weeks within both populations.

| Training cutoff | Mapped product-weeks (positive) | Sample product-weeks (positive) |
| --- | ---: | ---: |
| 2020-07-12 | 0 (0) | 0 (0) |
| 2021-01-03 | 0 (0) | 0 (0) |
| 2021-07-04 | 0 (0) | 0 (0) |
| 2022-01-02 | 0 (0) | 0 (0) |
| 2022-07-03 | 55 (27) | 48 (5) |
| 2023-01-01 | 150 (33) | 48 (2) |
| 2023-07-02 | 336 (35) | 48 (3) |
| 2024-01-07 | 356 (46) | 48 (3) |
| 2024-07-07 | 392 (25) | 48 (1) |
| 2025-01-05 | 397 (14) | 48 (0) |
| 2025-07-20 | 399 (3) | 48 (0) |
| 2026-01-25 | 400 (1) | 48 (0) |

### September-stock mapped cohort

2,485 product-weeks: **184** positive and **2,301** recorded zero. At daily grain there were 17,395 product-days, with 352 positive and 17,043 recorded zero. Each model is evaluated on the same observations.

| Model | All MAE / RMSE / aMAPE | Positive MAE / RMSE / aMAPE | Zero MAE / RMSE / aMAPE | Bias on positive weeks | Positive forecasts on positive weeks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Moving Average | 0.288 / 1.717 / 16.36% | 2.629 / 5.789 / 95.39% | 0.100 / 0.709 / 10.04% | -0.516 units | 112 of 184 |
| Exponential Smoothing | 0.233 / 1.170 / 13.09% | 2.160 / 3.922 / 78.41% | 0.079 / 0.499 / 7.86% | -0.923 units | 129 of 184 |
| Linear Regression | 0.305 / 2.121 / 14.01% | 3.070 / 7.333 / 84.88% | 0.083 / 0.749 / 8.35% | -1.529 units | 101 of 184 |
| Selected by prior validation | 0.261 / 1.807 / 10.86% | 2.943 / 6.506 / 88.73% | 0.046 / 0.377 / 4.64% | -1.934 units | 89 of 184 |
| Zero-demand benchmark | 0.291 / 2.164 / 7.40% | 3.935 / 7.953 / 100.00% | 0.000 / 0.000 / 0.00% | -3.935 units | 0 of 184 |

### Stock-independent historical sample

384 product-weeks: **14** positive and **370** recorded zero. At daily grain there were 2,688 product-days, with 23 positive and 2,665 recorded zero. Each model is evaluated on the same observations.

| Model | All MAE / RMSE / aMAPE | Positive MAE / RMSE / aMAPE | Zero MAE / RMSE / aMAPE | Bias on positive weeks | Positive forecasts on positive weeks |
| --- | ---: | ---: | ---: | ---: | ---: |
| Moving Average | 0.273 / 2.281 / 9.11% | 6.481 / 11.668 / 149.22% | 0.038 / 0.497 / 3.81% | -0.039 units | 9 of 14 |
| Exponential Smoothing | 0.247 / 2.002 / 9.08% | 5.366 / 10.047 / 108.44% | 0.053 / 0.584 / 5.32% | -2.013 units | 10 of 14 |
| Linear Regression | 0.241 / 2.609 / 5.84% | 5.929 / 13.601 / 91.76% | 0.026 / 0.255 / 2.59% | -4.378 units | 8 of 14 |
| Selected by prior validation | 0.236 / 2.609 / 5.50% | 6.176 / 13.652 / 120.93% | 0.011 / 0.119 / 1.13% | -4.012 units | 7 of 14 |
| Zero-demand benchmark | 0.221 / 2.596 / 3.65% | 6.071 / 13.594 / 100.00% | 0.000 / 0.000 / 0.00% | -6.071 units | 0 of 14 |

### Interpretation and comparison with the official forecast

Raw MAPE is **undefined** for every full set and zero-actual segment because each contains zero actuals. In the positive segments it is defined, and equals adjusted MAPE here because recorded quantities are whole units and the denominator floor is one. The calculations pool the evaluated rows directly; they do not average per-product percentages.

| Mapped model | Positive / zero forecasts (all 2,485 product-weeks) | Underforecast rate on positive weeks |
| --- | ---: | ---: |
| Moving Average | 239 / 2,246 | 73.37% |
| Exponential Smoothing | 283 / 2,202 | 75.54% |
| Linear Regression | 325 / 2,160 | 81.52% |
| Selected by prior validation | 201 / 2,284 | 85.87% |
| Zero-demand benchmark | 0 / 2,485 | 100.00% |

For the mapped cohort, Exponential Smoothing was the best fixed model on **positive product-weeks** under adjusted MAPE then RMSE. It predicted positive demand for 129 of the 184 positive weeks and had a mean absolute error of 2.160 units per product-week. Linear Regression and Moving Average also improved on the zero benchmark's positive-week MAE of 3.935 units. Exponential Smoothing also had the lowest weekly adjusted MAPE among the fixed models over **all** mapped weeks. Results depend on the grain: at daily resolution, Linear Regression had the lowest pooled adjusted MAPE among the three fixed models across all mapped days (3.75%), while Exponential Smoothing led on positive days (77.93%). These outer comparisons are diagnostic and never feed the model selector.

Selection inside the training prefixes chose Exponential Smoothing 1,429 times, Linear Regression 889 times, and Moving Average 167 times in the mapped cohort. Those selections produced 201 positive forecasts across all 2,485 product-weeks, including 89 positive forecasts when actual demand was positive. They underforecast 158 of the 184 positive weeks and averaged 1.934 units below actual demand in that segment. In total the selected models forecast about 475 units against 724 observed. They beat the zero benchmark on mapped positive-week MAE and RMSE and on all-week MAE and RMSE. The zero benchmark still had lower all-week adjusted MAPE (7.40% vs 10.86%), reflecting 2,301 zero-actual weeks. In the smaller stock-independent sample, the selected approach did not beat the zero benchmark on positive-week MAE, RMSE, or adjusted MAPE. The sample's 14 positive weeks are too few for a broad conclusion.

![Seven-day forecast errors across all and positive-actual product-weeks](figures/historical_forecast_error.svg)

![Mean bias during mapped positive-demand product-weeks](figures/historical_forecast_bias.svg)

The results support limited retrospective demand signal, especially from Exponential Smoothing in the mapped sample, and show substantial underforecasting when demand occurs. They do not demonstrate prospective accuracy or justify operational risk and replenishment quantities. The official April 25–May 1 window still has 480 eligible products, zero forecast units, zero positive restock recommendations and 462 MCA rankings. Unlike these earlier evaluation periods, the official window has no supplied target actuals and its earlier validation observations were all zero for the selected models. No official data, risk, restock, MCA or Supabase outputs were recalculated by this evaluator.

The historical Forecast page expander uses a local pseudonymized derivative of this run and shows daily errors and both MAPE conventions. Independent weekly and monthly comparisons, teammate branch findings, and the exact newer-data request are in [forecast period capabilities](FORECAST_PERIOD_CAPABILITIES.md).

## Decisions for the TA

- Confirm the two-status policy and obtain dated status evidence if the defense requires prospective or point-in-time accuracy.
- Confirm the archive's selected date intervals and whether an account-recorded target week is sufficient for exploratory evidence. Agree on a predeclared validation calendar before stronger conclusions.
- Confirm whether the 480 retrospectively mapped cohort and the stock-independent sample are acceptable for the historical demand-model question. Real-time operational evaluation requires historical listing/stock snapshots and aligned, current inputs.
- Decide whether the observed error and benchmark performance warrant a separately approved intermittent-demand comparison. No new official model is introduced here.
