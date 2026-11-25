# Manual QA and integration checklist

Use a normal browser window and record **Pass**, **Fail**, or **Not applicable** for every step. A failure means: take one screenshot, copy the visible error, and stop that workflow. Do not keep uploading more files or overwrite existing data while investigating.

## Before you start

1. On GitHub, open `Charcoal25/Streamlit-Community-Cloud` and switch to the `TESPH_DSS` branch.
2. Confirm the latest commit is the one requested for testing, then in Streamlit Community Cloud choose **Manage app → Reboot app**. The app must deploy from the `TESPH_DSS` branch and `app.py` at the repository root.
3. Open the deployed URL in an incognito/private browser window. This avoids using an old login session.
4. Sign in with the team-provided credentials. Confirm the Dashboard opens without a red error card.

## Upload and validate data

1. Open **Upload & Manage Data**.
2. Upload all sales exports for the agreed period. Process them and wait for the success message. Expand **Transaction Data Details** and record the data range, order count, and product count.
3. Upload the current-stock workbook. Confirm its snapshot date and the meaning of its quantity before validating it. Expand **Stock Verification & Details** and save a screenshot of the validation summary.
4. Upload the original `prepared_return_refund_backend.csv` (or its supported ZIP). Confirm the displayed coverage dates match the actual file. Tick the confirmation box, then choose **Validate Return/Refund Data**.
5. Expected result: the refund evidence is saved. It must not require you to first open the forecast or risk page. If connected results are pending, that message is acceptable; it means stock-linked outputs still need their inputs.
6. Refresh the browser. Return to Upload & Manage Data and confirm that processed dataset statuses remain visible.

## Check the analytical pages

1. **Dashboard:** record Gross Revenue, Orders, Products, and Average Order Value. Open chart data or download it and compare a few totals against Sales Performance.
2. **Sales Performance:** test a category filter, product search, Apply Filters, and Reset. Confirm the selected filter changes the page and Reset restores it. Download the requested CSV and keep it with the test record.
3. **Sales Forecast:** type part of a product name, select a suggestion, generate a forecast, then Reset. Record the displayed forecast period. A zero forecast is valid only when it is labelled as historical/no demand; do not treat it as a current forecast.
4. **Inventory Risk:** test category and product search, then Reset. Confirm every displayed risk row has a SKU, stock value, and forecast period. Treat the date-comparison notice as a limitation when the stock snapshot and forecast dates differ.
5. **Restock Recommendations:** search and filter one product. Open its details and download the plan. Confirm that the plan shows the stock snapshot date and forecast period. Do not place an order directly from a preliminary plan.
6. **Product Priorities:** search for a product, select another product in the explanation selector, and change pages in the ranking table. Download MCA rankings and readiness audit. Confirm product/SKU labels distinguish variations.
7. **Settings and Help:** open each Settings tab and each Help topic. Confirm they render without errors. Do not change passwords or authentication settings during a shared test unless the team has agreed to it.

## What to record

For each step, record the date/time, tester, page, input filename(s), visible counts/dates, outcome, download filename, and one screenshot for any failure. Save exports separately; they are evidence for reconciliation, not files to re-upload.

## Stop-and-report conditions

- A red Streamlit error, ImportError, blank page, or repeated loading state.
- Upload validation fails for a file that previously worked.
- Dashboard, export, and detail-table values disagree for the same filters.
- A missing SKU is silently matched to a similarly named product.
- A current purchasing claim is being made from the historical April/May forecast and September stock snapshot.

## Important limits for the defense

The supplied history ends in April 2026 and the validated stock snapshot is September 2026. The current mapped forecasts are historical and may be zero. Present them as reproducible results for the supplied evidence, not proof of November demand, current stock safety, or an automatic purchase order.
