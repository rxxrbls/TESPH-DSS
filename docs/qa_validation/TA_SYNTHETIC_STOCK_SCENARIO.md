# TA-directed April–September synthetic stock scenario

**SYNTHETIC DATA — TA-Directed Inventory Scenario.** Generated order events model the gap in the supplied records. The September 9 workbook quantity is a verified endpoint. The reconciliation tests conservation under declared assumptions. It cannot establish which sales or stock movements occurred.

## Build and reproduce locally

From the review repository root, activate the project Python environment and run:

```powershell
$tesphPython = "..\..\..\.venv\Scripts\python.exe"
& $tesphPython qa/analyze_apr_sep_gap.py
& $tesphPython qa/build_ta_stock_reconciliation_scenario.py
```

Use `$tesphPython = "python"` for an activated environment. The builder requires the hydrated governed baseline and preserved local QA run `37589497-2e8b-43b1-9ab1-a10e43520f7c`. It verifies 97 protected file hashes and eight QA CSV hashes. Each completed run prints a UUID and writes a separate `scenario_manifest.json` under `.artifacts/ta_stock_scenarios/<scenario-id>/`. A complete manifest indicates the exports finished. Keep the entire folder private, including the variation alias crosswalk, historical lookup identities and stock quantities. The published review only contains code, tests and sanitized summaries.

The default seed is `20260909`, with a 365-day lookback and an event-rate multiplier of 1. Optional flags are `--seed`, `--lookback-days`, and `--event-rate-multiplier`. Use the defaults to reproduce the review results. A new run uses a new namespace for IDs. Relative order, values and dates are deterministic with the same inputs, configuration and numerical libraries. This review used NumPy 2.5.3 and pandas 3.0.6. The replay matched every transaction and all 150,696 daily stock rows with the same seed.

## Construction and audit

- Use the existing exact SKU or normalized product-and-variation match and unique catalog admission. The real Seller SKU field stays blank in synthetic transaction data. The offline calculations join by the verified historical product key. The private exports use scenario aliases where appropriate. Each event ID starts with `SYN-TA-`, followed by the scenario namespace and a sequence. No buyer fields are created.
- For each accepted identity, draw an independent event indicator on each of the 138 days. The default daily probability is the product's observed positive-demand day count divided by 365. The multiplier scales that probability up to one. A generated event takes an integer quantity sampled from that product's observed positive daily totals with replacement. Products without observed demand in the lookback generate no events. This preserves sparse demand and variable order volumes. It assumes a stationary rate and independent days, so company closures, seasonality and variation listing dates during the gap remain unavailable.
- Use simulated Completed or Order Received labels under the provisional sales rule. The prepared analytics contract uses a simulated line payment based on the product's pre-gap median recorded unit price, or zero if a valid price is unavailable. It supports the existing category revenue inputs without constructing buyer records or actual payment evidence. The draw uses pre-gap profiles and the verified identity selection, without using stock quantity to choose demand.
- Assume end-of-day availability on September 9. Derive April 25 opening stock as the observed endpoint plus all generated sold units. The scenario assumes zero receipts, sellable returns, positive adjustments and other outflows. Replay all daily movements and require nonnegative whole-unit balances, unique transaction IDs and complete daily ledgers. Verify every modeled closing balance against its corresponding observed stock row. This is a conditional consistency check.
- Preserve all 1,980 source rows in `stock_reconciliation.csv`. It contains source row, matched identity and alias where available, recorded ending stock, derived opening balance, simulated sales and movement fields, simulated ending stock, difference, result, and assumption provenance. `daily_stock_ledger.csv` holds every modeled product-day. `synthetic_transactions.csv` uses a scenario-specific schema and stays outside the normal upload workflow.

## Results with the default seed

| Check | Result |
| --- | --- |
| Stock rows accounted for | 1,980 |
| Conditionally reconciled | 1,092 unique products, all with zero ending-stock difference. This is 100% of admitted products and 55.15% of source rows. |
| Excluded | 834 unmatched, 54 in mapping review |
| Generated demand | 218 synthetic lines, 488 units, 90 products with generated events |
| Intermittency | 150,478 zero-sale product-days of 150,696 modeled |
| September 3–9 synthetic holdout | 482 products. Generated outcomes total 3 units. Prior-validation forecast totals 3.443 units. Its pooled daily MAE is 0.001875 units. The zero benchmark's pooled daily MAE is lower at 0.000889, reflecting sparse target demand. |
| September 10–16 forward scenario | 482 eligible products and 3,374 dated forecasts. One positive seven-day forecast, about 0.413 units across the eligible cohort. |
| Risk and replenishment | 481 No Forecast Demand and one Low risk. Zero positive restock recommendations. Positive-demand restock logic is also verified independently with a zero-stock test fixture. |
| MCA | 0 complete scenario rankings. Computed sales velocity and forecast values remain available where eligible. Refund-rate evidence for the new gap is unavailable. |

## Run the defense in two parts

**REAL DATA — Historical Client Records.** Start the existing Streamlit app. Follow the [historical defense guide](FORECAST_DEFENSE_DEMO_GUIDE.md) to show the official April 25–May 1 zero forecast and the independent retrospective July example. In the manuscript, report 196,013 qualifying sales lines and 637,356 units among 2,116 historical identities. Explain why verified stock links, Top 3 scope and the history gate admit 480 official forecast products. Weekly and monthly comparisons remain experimental.

**SYNTHETIC DATA — TA-Directed Inventory Scenario.** Switch to this offline evidence folder and keep its label visible on screen. Show the coverage chart or `scenario_manifest.json`, then sort `stock_reconciliation.csv` by status to show that excluded rows remain accounted for. The sanitized chart has counts only. For an authorized local panel, select a variation in `daily_stock_ledger.csv` that has generated units and follow opening, sold and closing amounts to its September anchor. Derived opening stock is a labeled scenario assumption.

Next, open `synthetic_holdout.csv` or its aggregate chart. The September 2 training cutoff excludes all seven target days. The same approved model kernels compare predictions with the subsequently generated values. The retrospective fit receives no September 9 stock quantities or age. The modeled population was selected retrospectively against the verified September catalog, so this is a scenario-level exercise. `holdout_metrics.csv` compares Moving Average, Exponential Smoothing, Linear Regression, the prior-validation selector and a zero benchmark. The forward run uses September 9 as the cutoff and forecasts September 10–16 only. It supplies the September balance once to risk and restock. Simulated pre-snapshot sales are already reflected in the ledger, so they are never deducted again. Use `forecast_daily.csv`, `risk.csv`, `restock.csv` and `mca_availability.csv` to trace that flow locally.

The offline run builds a temporary in-memory assessment using the real pre-gap prefix and explicitly generated gap rows. This satisfies the 24-month category-history gate without changing approved logic. It writes only scenario products and results under ignored artifacts. It creates no mixed transaction export, has no application upload path and leaves operational SQLite and Supabase outside its write path.

### Suggested explanation

> For April 25 through September 9 we have an inventory endpoint and no supplied order or stock-movement series. We sampled plausible intermittent sales from the earlier records, assumed no other stock movements, and derived the opening stock each variation would need. All 1,092 safely matched variations reached the recorded endpoint. The 888 remaining rows stayed excluded or in review. This verifies stock arithmetic under the scenario assumptions. It cannot recover missing real sales. The models and restock formulas ran end to end, including zero recommendations where the modeled stock was sufficient.

Keep the real findings, retrospective forecast scores, synthetic scenario results, and software test outcomes in separate manuscript subsections. Confirm snapshot timing, sellability, coverage and use of the scenario with the TA before academic sign-off. Operational accuracy and actual purchasing suitability require new aligned evidence.
