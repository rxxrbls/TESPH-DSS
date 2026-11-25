# Restock plan audit — November 18, 2026

The supplied `purchase_plan_preliminary restock plan.csv` contains 14 unique SKUs. All overlapping fields reconcile to the saved recommendation bundle. Stock quantities independently match the source stock workbook. Forecast demand matches the selected models; the broader independent audit also reproduces validation metrics, refund rates, and MCA scores.

For each SKU the approved arithmetic is:
- Daily demand = seven-day forecast / 7.
- Safety stock = ceiling(daily demand × one safety day).
- Target = ceiling(daily demand × (supplier lead days + seven review days)) + safety stock.
- Recommended quantity = max(0, ceiling(target − stock)).

All 14 forecasts are zero for April 25–May 1, 2026, so all calculated replenishment quantities are zero. This is consistent arithmetic, not evidence of current demand or permission to skip replenishment. The stock snapshot is September 9, 2026, later than the forecast. Supplier lead time also uses the disclosed seven-day default.

## Changes

- Show stock/forecast dates and the existing date-mismatch warning on the restock page and product-details dialog.
- Include those dates and a historical-comparison assessment in every exported row; explicitly retain preliminary status for mismatched dates.
- Show SKU beneath each product name and in the details dialog to distinguish variants.
- Disclose fallback supplier lead time on the page.
- Replace the unqualified current-input claim with a request to review the uploaded input dates.

No model predictions, source transactions, inventory records, MCA scores, or replenishment formulas were changed. The user's original CSV remains untouched; use Export Restock Plan to obtain the dated export.

Current purchase decisions still require aligned sales and stock records and confirmed supplier lead times. Products outside the mapped forecast scope are not assessed by this plan.

Validation: 528 regression tests passed, plus five final page checks. Browser acceptance passed for date warnings, SKU identity, details dialog, the full 14-row export, and the two-row Toys export. Both supplied and newly downloaded CSVs reconcile. The independent backend audit passed for sales, model predictions and validation, inventory, replenishment, refunds, and MCA. The recommendation guide no longer claims monitored products necessarily have stock.
