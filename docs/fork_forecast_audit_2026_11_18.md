# Fork-variation forecast and chart audit

Input: `product_history_forecast.csv` and the screenshots/chart exported on
November 17, 2026. Audited variation: **1 dozen fork**, product key
`prd_6a190178504a4d2fcff12c42a7a2e2bd352cfab19275b1765f2bd14e96e2653b`.
History cutoff: **January 1, 2026**.

## Reconciliation

- Source-column arithmetic confirms **2,047 gross-demand units** through cutoff.
- **December 5, 2025–January 1, 2026**, the inclusive 28-day window, has **0 units**.
- Last recorded positive demand: **November 15, 2025**.
- The selected method is **Linear Regression**. An independent least-squares
  calculation predicts approximately −0.736 to −0.757 units per day for
  **January 2–8, 2026**. The existing nonnegative-demand rule clips these to zero.
- The supplied seven forecast rows and estimated sales of **₱0.00** reconcile.
- MAE, RMSE and adjusted MAPE reconcile independently to the held-out observations.
  Each method has 98 held-out observations, all zero. This does not establish
  predictive accuracy during active sales; raw MAPE and R² are undefined here.

This is the fork variation at a different cutoff from the earlier spoon example.
It is not expected to reproduce that example's 17.64 units.

## Corrections

No numeric forecast correction was needed for this input. The chart now specifies
calendar-date axis and tooltip formats, a UTC date scale, a product/variation
title, and the historical cutoff. All-zero series use a clear 0–1 unit axis;
their values remain zero. Both actual and forecast series retain their dates.
This removes ambiguous repeated time-of-day labels from PNG exports.

The page also shows the last positive-demand date and the actual 28-day window.
New CSVs include **Variation**, **History Cutoff**, and **Forecast Basis**, so an
export cannot be mistaken for another variation or a current inventory forecast.
The existing input CSV is preserved; download a new export to get the metadata.

## Verification

`qa/audit_fork_forecast.py` verifies the supplied CSV, raw-column daily demand,
independent least-squares predictions and held-out errors. Numerical, chart-schema,
and downstream rendering tests pass (27 checks). `qa/browser_fork_forecast.py`
checks real selection, cutoff changes, chart/CSV exports, Generate, Reset, and
unchanged saved inventory forecasts, risk, MCA, and replenishment.
