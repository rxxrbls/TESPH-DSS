# SKU eligibility and displayed totals audit — November 21, 2026

## Reproduction

Ran the committed baseline through `runtime_data_store.load_active_state`, the
bundled September 9 stock workbook and product dimension, the production
forecasting pipeline, and the prescriptive risk/replenishment pipeline. The
active snapshot bootstrapped from the governed baseline; no uploaded batch was
present. The source window is May 22, 2020–April 24, 2026.

## Results

| Stage | Result |
| --- | ---: |
| Historical product/variation identities | 2,116 |
| Current-stock rows | 1,980 |
| Current catalog SKU/product matches accepted | 67 |
| Forecast-eligible SKUs in approved Top 3 categories | 14 |
| Forecast rows (7 days × 14 SKUs) | 98 |
| Forecast demand units | 0 |
| Stock-risk rows | 14 |
| Replenishment recommendation rows | 14 |
| Total recommended quantity | 0 |

The 2,116 identities reconcile as 2,049 without an accepted SKU mapping, 53
outside the selected category scope, and 14 eligible. The current-stock review
excludes 1,712 rows with missing seller SKUs, 111 with missing or duplicate
product keys, and 90 rows with reused SKUs whose stock pool is unresolved.
Those exclusions cannot be repaired by fabricating seller SKU references.

The selected categories are Electronics & Accessories, Kitchenware, and Toys.
All forecasts for the 14 eligible SKUs are zero for April 25–May 1, 2026. The
backend risk and replenishment stages consume those same 14 SKUs and produce
zero recommended units. These are historical calculations: stock is dated
September 9, 2026, after the forecast horizon, and sales history ends April 24.
They do not establish current demand or a current purchasing plan.

## Frontend consistency

Demand Forecast derives its displayed inventory-linked count from the SKU
forecast table. Stock-out Risk and Replenishment Recommendations use the
connected risk and recommendation outputs. The reproduced backend counts
therefore agree at 14 → 14 → 14. The existing
`validation_outputs/forecast_accuracy/selection_status.csv` says 59, but that
saved export is not read by the application and does not match the current
stock-linked computation.

MCA was not counted in this audit: reproducing it requires the separately
persisted return/refund evidence and its confirmed coverage dates. Without
that evidence the pipeline correctly returns no eligible MCA scores; it does
not substitute an unsupported zero return rate.

## Deployment state

The audited branch was `TESPH_DSS` at commit `ccf7466`. Local Streamlit
responded with HTTP 200 on port 8501. This confirms the local app is reachable;
the repository alone cannot establish whether a Community Cloud app exists or
which URL it was assigned. See [the current Cloud deployment steps](../DEPLOY_STREAMLIT_CLOUD.md).
