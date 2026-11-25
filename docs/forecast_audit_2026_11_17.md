# Sales Forecast audit - November 17, 2026

Audited the supplied validation_metrics.csv, November 17 forecast-method-accuracy export, and product forecast export against saved model outputs and held-out predictions. Both validation exports reconcile: 42 rows (14 governed SKUs x three methods). The seven-day operational forecast runs April 25-May 1, 2026, immediately after the last uploaded sale on April 24. All 14 forecast quantities are zero.

## Findings and corrections

- Generate Forecast previously called an ensure-loaded routine, which reused valid results, then rerendered a fragment containing old outer-scope tables. It now explicitly reruns forecasting using the validated stock-to-product mapping, recomputes connected inventory/risk/MCA/replenishment results, persists those results and refreshes the page's display data. It reports success or failure. Unchanged inputs can correctly generate identical numbers.
- Reset clears category, search and horizon selections and reports that all eligible products are shown. It remains a partial update.
- All 14 supplied product-export expected-sales cells were missing even though matching historical completed sales exist. Pricing now joins through governed product_key/SKU identities. Estimated gross revenue per unit is completed-sales Total Buyer Payment divided by completed Quantity for that identity. It does not borrow a price from another variation with the same name. Each expected-sales value is correctly PHP 0.00 for this zero-demand horizon. A partially priced selection does not silently report a partial sum as a full total.
- The reliability helper treated MAPE percentage points as fractions, and a global positive-demand check could qualify unrelated zero-demand SKUs. It now uses only each selected model with positive validation actuals, and the score is max(0, 100 - MAPE). The filtered summary uses only displayed SKU scores and states its coverage. This score is not a probability or calibrated confidence interval.
- Historical forecast dates are now explicit near the controls. Generate recalculates the supported seven-day horizon; it cannot advance April sales history into a current November forecast without newer input data.

## What is correctly unavailable or zero

All 3,906 SKU/method validation observations in these exports have zero actual demand. Raw MAPE is undefined at zero actuals; R-squared is undefined for constant actual demand. Zero/tiny MAE, RMSE and adjusted-denominator MAPE reconcile with the predictions but do not demonstrate performance during active sales. Reliability remains unavailable for these SKUs. The adjusted MAPE calculation is 100 * mean(abs(predicted-actual) / max(abs(actual), 1)).

The category demand distribution is correctly unavailable when all projected category totals are zero. Do not fabricate category shares, demand or reliability to fill these panels. The active eligibility rules still admit 14 SKUs; no methodology thresholds, forecast horizon or model-selection rules were relaxed.

## Verification

`qa/audit_forecast_exports.py` reconciles the supplied raw/formatted metric tables and product demand export, independently recomputes MAE/RMSE/adjusted MAPE and checks zero-actual conditions. `qa/browser_forecast_acceptance.py` proves Generate creates a new connected review run, Reset clears a real search, and the downloaded product table has 14 zero-demand/zero-sales rows with unavailable reliability. It requires the local app on port 8520 and TESPH_QA_PASSWORD in the environment. `qa/audit_backend_refinement.py` independently checks selected-model predictions, shared demand, inventory, replenishment and MCA. The six-page browser regression also passed after regeneration.

Tests cover identity-safe weighted pricing, no same-name price substitution, MAPE percentage units, per-SKU positive validation gating and keeping existing results when model calculation fails. Local credentials, databases and exported customer records remain ignored.

Refresh Sales Forecast and re-export Product Forecast to replace its missing expected-sales values. No re-upload is needed to use these fixes. To obtain a forecast for current dates, supply the latest actual sales history and validate the corresponding stock; rerunning the old historical inputs will not manufacture current demand.

Final result: 519 regression tests passed (one existing malformed-date warning), plus four focused pricing/reliability/regeneration-failure tests. Actual Generate and Reset actions passed. All six analytical pages passed after regeneration, and all five downstream CSVs reconciled with the saved backend and independent calculations.
