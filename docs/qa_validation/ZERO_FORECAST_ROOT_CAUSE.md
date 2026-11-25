# Zero-forecast root cause and verification

The 480 zero forecasts for April 25–May 1, 2026 are the reproducible model result from the recorded two-status cohort and current export-calendar assumptions. The selected predictions were already zero before the final residual tolerance. The record does not support a positive official prediction under the selected models at this cutoff. This result is evidence about the supplied retrospective series, with limited evidence about active or future demand.

## Source dates and recent demand

The prepared export spans May 22, 2020 through April 24, 2026. The latest qualifying sale anywhere in the account was April 21. The latest qualifying sale among the 480 eligible products was March 15. April 24 is the documented source endpoint and the last recorded source order date, including excluded statuses. The holdout target dates therefore end at the source boundary; the seven forecast dates have no supplied actuals. Moving the cutoff backward to the most recent sale or choosing a window that produces positive output would change the assessment.

The forecast cohort still contains 476 products with qualifying historical sales and four whose eligible history is continuously zero for this definition. The 480 final model inputs reconcile to 83,296 gross units across 693,241 product-day rows. No positive qualifying quantity was lost during matching or aggregation. The four no-sale series reflect this cohort and source definition, rather than proof those products never sold elsewhere.

| Inclusive window ending April 24 | All qualifying units | All products with sales | Eligible qualifying units | Eligible products with sales | Days with no account-wide source rows |
| --- | ---: | ---: | ---: | ---: | ---: |
| 7 days | 1 | 1 | 0 | 0 | 0 |
| 30 days | 2 | 2 | 0 | 0 | 19 |
| 90 days | 261 | 57 | 28 | 16 | 36 |
| 180 days | 369 | 77 | 65 | 26 | 80 |

All 476 products with historical sales had no qualifying sale in the last 30 days. The shortest trailing zero run was 40 days. The source breakdown below was independently read from the original workbooks. The range lists dates with source orders, rather than the workbook selection interval.

| Workbook month | All order lines | Qualifying sale lines | All qualifying units | Eligible units | Distinct days with source records |
| --- | ---: | ---: | ---: | ---: | ---: |
| January | 71 | 59 | 93 | 2 | 11 of 31 |
| February | 123 | 90 | 157 | 20 | 25 of 28 |
| March | 28 | 22 | 27 | 7 | 12 of 31 |
| April through the 24th | 86 | 2 | 2 | 0 | 11 of 24 |

In April, 84 of the 86 lines were excluded. This includes 22 cancelled, 20 shipping, 19 delivered, 19 open-deadline and four to-ship lines. The earlier three-status experiment admitted 19 Delivered units and produced a small positive forecast. The preserved pre-correction baseline already uses the requested two-status policy.

Every month between the first and last order is represented in the archive; 160 dates across that span have no account-wide rows. A zero between covered dates can represent no recorded sales. A date with no rows does not independently certify account coverage. Monthly filenames and the documented endpoint establish the working calendar, while independent evidence of selected daily coverage or store outages remains unavailable. There is no demonstrated extension beyond April 24 in the model input. The latest 7 days all have account-wide rows, yet there were no qualifying sales for the forecast cohort.

## Model and downstream diagnosis

The audit independently checked all 480 accepted histories by product key and date, unique analysis-SKU identities, three final candidate predictions per SKU, and 1,440 per-method validation metrics. The ordered sales line totals agree with the prepared daily histories. Seller references remain unchanged. Internal identifiers represent verified product/variation joins. The runnable pipeline preserved the approved Top 3 scope and the existing tuning and model-selection logic.

- **432 Exponential Smoothing winners.** The level decays during trailing zeros. Some alternative ES candidates have positive floating-point remnants; across all final tuned ES candidates, the largest positive seven-day sum was about 6.3 × 10⁻⁴⁰. None of the selected ES predictions remained positive.
- **42 Linear Regression winners.** Their final raw projections were nonpositive and the existing nonnegative demand constraint set them to zero. Eleven products had a positive regression projection among all candidates, but regression was not the selected winner for those products.
- **6 Moving Average winners.** Each used a three-day window with zero demand. All tuned moving-average candidates across the cohort forecast zero.
- The selected models had adjusted MAPE and RMSE of zero. All **46,970 selected rolling holdout observations** had zero actual demand. These are evaluated observations across overlapping origins, not distinct days. In 474 products at least two candidates tied on both selection metrics. Model choice followed the existing ranking and deterministic tie rule. These perfect scores do not establish accuracy when products sell, and the final residual cutoff did not turn any selected positive values into zeros.

Independent checks trace the daily forecasts into risk over the same seven-day horizon, verify validated stock copied from its separate snapshot, and reconcile target stock and recommended quantities. All 480 risk rows are classified No Forecast Demand. Zero forecast makes daily demand, configured safety stock, target stock and recommended quantity zero. The September 9 stock snapshot postdates the April–May forecast window. The comparison supplies historical evidence only; it cannot be used for current purchasing. Recorded refund evidence remains the existing separate MCA input.

| Measure | Preserved pre-correction two-status run | Recalculation after safeguards |
| --- | ---: | ---: |
| Prepared rows / qualifying lines / orders | 226,203 / 196,013 / 113,871 | 226,203 / 196,013 / 113,871 |
| Qualifying units | 637,356 | 637,356 |
| Eligible products / daily forecast rows | 480 / 3,360 | 480 / 3,360 |
| Eligible products with positive sales in final 30 days | 0 | 0 |
| Positive product forecasts / seven-day units | 0 / 0 | 0 / 0 |
| Selected model counts (ES / LR / MA) | Independently reproduced on baseline inputs | 432 / 42 / 6 |
| Selected adjusted MAPE / RMSE | Independently reproduced on baseline inputs | 0 / 0, on zero-demand holdouts |
| Category forecast product counts and units | Same date and cohort | Electronics & Accessories 79, Kitchenware 141, Toys 260; zero units in each |
| Risk / restock rows | 480 / 480 | 480 / 480 |
| Risk rows with no forecast demand | 480 | 480 |
| Positive restock recommendations / MCA rankings | 0 / 462 | 0 / 462 |

## Technical corrections and pending evidence

The backtest previously checked holdout date alignment while accepting a missing date earlier in training. It now validates the entire ordered calendar before tuning. The forecasting entry point also accepts an optional, explicitly confirmed calendar. If supplied, an uncovered period fails validation before the SKU history can fill it with zero. Without that evidence, the existing bounded export assumption stays in place and the Forecast page now discloses it. No coverage, orders or quantities were imputed from unknown evidence, and the math, eligible scope, cutoff and output rules remain unchanged.

The prior validated Supabase package is preserved. No replacement package is needed because the official output and downstream results are unchanged. Private files containing per-product last sale, trailing zeros and candidate diagnostics stay in ignored local artifacts. Remote Supabase is **NOT VERIFIED**.

Confirm actual export day coverage and obtain newer aligned sales/stock evidence before choosing a different cutoff or reporting operational accuracy. If retrospective sensitivity is required, predefine a repeatable rule using completed, verified periods and require a complete subsequent seven-day observed window. Include all qualifying evaluation periods, regardless of demand result. Do not compare policy choices by selecting a positive week. Consider Croston/SBA or TSB only as a separate, TA-approved comparison on verified intermittent-demand periods. The two-status sales policy and point-in-time evidence questions remain open in the [TA register](TA_APPROVAL_PENDING.md).
