# Historical forecasting defense demonstration

## Start the local app

1. Open PowerShell in the TESPH-DSS checkout on `review/actual-sales-etl-filters`. Run `git branch --show-current` to confirm the branch.
2. Activate the project's Python environment. For the capstone workspace's nested review checkout, use the commands below. In a checkout with an active environment, set `$tesphPython = "python"`.

   ```powershell
   $tesphPython = "..\..\..\.venv\Scripts\python.exe"
   Test-Path ".artifacts/historical_forecast/viewer-v1/pseudonymized_daily.csv"
   ```

3. If the check returns `False`, rebuild the viewer from the **saved local half-year evaluation**. The input folder must contain `private_daily_observations.csv` and `private_product_weeks.csv`. The script uses the local prepared transaction baseline for the category lookup. If those inputs are missing, restore them from the authorized local copy before presenting.

   ```powershell
   & $tesphPython qa/prepare_historical_forecast_view.py .artifacts/historical_forecast/half-year-v1
   ```

   The builder reads saved evaluation outputs and creates three local CSVs. To verify regeneration while keeping the active viewer, run the following. The active viewer always reads `viewer-v1`. The check writes a separate folder. Keep these folders and all screenshot captures with product-level results in ignored local storage.

   ```powershell
   $viewerLabel = "viewer-defense-check-" + (Get-Date -Format yyyyMMdd-HHmmss)
   & $tesphPython qa/prepare_historical_forecast_view.py .artifacts/historical_forecast/half-year-v1 --output-label $viewerLabel
   if ($LASTEXITCODE -ne 0) { throw "Viewer regeneration failed" }
   foreach ($name in "pseudonymized_daily.csv", "enhanced_daily_metrics.csv", "enhanced_weekly_metrics.csv") {
       $active = (Get-FileHash ".artifacts/historical_forecast/viewer-v1/$name").Hash
       $rebuilt = (Get-FileHash ".artifacts/historical_forecast/$viewerLabel/$name").Hash
       if ($active -ne $rebuilt) { throw "Viewer check failed for $name" }
   }
   git check-ignore ".artifacts/historical_forecast/$viewerLabel/pseudonymized_daily.csv"
   ```

4. Use the existing local app login. Setup for a fresh machine is in the [integrated app README](../../README.md#integrated-streamlit-application). Start the app from the repository root, then open [localhost on port 8501](http://localhost:8501).

   ```powershell
   & $tesphPython -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
   ```

## Show the results

1. Sign in with the audited local baseline active. In the sidebar open **Sales Forecast**. Show the official April 25–May 1, 2026 view before using the historical controls. Its audited baseline has 480 eligible products and zero projected units. Leave the official forecast period and data inputs in place during the demo.
2. Expand **Historical forecast evaluation · exploratory** and tick **Show historical results**.
3. Click **Show positive-demand example**. This chooses the earliest inventory-mapped cutoff with any positive recorded seven-day demand. Within that cutoff it takes the product with the largest recorded total, breaking ties by ascending anonymized label. This selects the July 4–10, 2022 evaluation week with July 3 as the training cutoff. All three model forecasts are positive for this example and all three come in below the recorded total. The rule uses recorded demand and dates for illustration. Model predictions and errors play no role in the example selection.
4. Keep **Selected by prior validation** first. Point to the actual-versus-forecast chart and the seven dated rows. Then cycle **Comparison model** through **Moving Average**, **Exponential Smoothing**, and **Linear Regression**. The chart and predicted total follow the selected model. The seven-day comparison table shows all models side by side, with signed error equal to predicted minus actual. Daily MAE and RMSE use product-day observations. Raw MAPE is undefined when any observed actual is zero. The adjusted percentage uses a one-unit denominator floor.
5. Click **Show zero-actual example**. This takes the first anonymized label with recorded-zero total in the same week. The example's forecasts are also zero. Show how it differs from the positive example, then scroll to **Wider evaluation · inventory-mapped products**. The pooled table uses all inventory-mapped product-weeks regardless of the current filters. Use **Reset Historical Filters** to return to all categories and products. The operational April view above can be checked again after either preset or reset.

## Short presentation script

> We used the recorded sales available through each historical cutoff, trained and selected models using the earlier series, and compared each forecast with the following seven days of recorded sales. For this July example, we picked the product using recorded demand and a fixed rule. All three models forecast positive demand, and all three came in below the observed total. Here are their seven daily values and model errors.
>
> Across eight evaluated cutoffs, 184 of 2,485 inventory-mapped product-weeks had positive recorded demand. The prior-validation selector predicted positive demand in 89 of those 184 weeks and underpredicted 158. On positive weeks the selector's MAE was 2.943 units, versus 3.935 for forecasting zero. Across all weeks the zero benchmark had lower adjusted MAPE, 7.40% versus 10.86%. Exponential Smoothing had the lowest positive-week MAE among the three fixed models at 2.160 units. This is evidence of limited historical demand signal, with substantial underprediction.
>
> The official April forecast used the April 24, 2026 export cutoff. None of its 480 eligible products had qualifying sales in the last 30 days. All 46,970 selected validation observations, counted across overlapping rolling origins, had zero actual demand. The selected models produced zero for April 25–May 1 before the final small-value cleanup. The export ends on April 24, so we cannot score that target week. The positive demo uses an earlier cutoff with different recorded demand.

## Screenshots and verification checklist

- [ ] Confirm the viewer CSV is ignored by Git and the saved half-year evaluation is available locally. For bundle regeneration, require the three matching hashes before presenting.
- [ ] Capture the positive example's chart and seven-day totals. Include the training cutoff and evaluation dates. Keep this capture local or show it live to the authorized panel. Compare the seven displayed daily values with the total, allowing for rounding.
- [ ] Capture the seven-day model comparison with the signed errors. Switch all three models once and confirm that the actual series stays fixed and their forecasts change.
- [ ] Click **Show zero-actual example**, confirm its recorded total is zero, and capture the pooled evaluation table with model and zero-benchmark rows. The pooled metrics should remain the same on both presets.
- [ ] Use **Reset Historical Filters** and confirm **All categories** and **All products**. Return to the operational view to confirm the April 25–May 1 window and zero total remain intact.
- [ ] Have the aggregate-only [error chart](figures/historical_forecast_error.svg) ready as a backup if you cannot show private product-level screens. Keep the [root-cause summary](ZERO_FORECAST_ROOT_CAUSE.md) available for the April question.

The evaluation uses final export-observed statuses and the provisional Completed plus exact Order Received rule. Original as-of statuses and complete day-by-day coverage are unavailable. An observed zero can reflect unrecorded activity. The inventory mapping comes from a later stock snapshot, so historical listing availability is unverified. The smaller stock-independent sample had only 14 positive product-weeks and its selector did not beat the zero benchmark on that segment. These retrospective results do not establish prospective accuracy, historical stock availability, or current replenishment needs. See [the rolling evaluation report](HISTORICAL_FORECAST_EVALUATION.md).
