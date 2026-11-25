# Dashboard audit - November 16, 2026

Audited the three user-supplied November 16 dashboard CSVs against the active prepared transaction dataset, as well as the dashboard screenshots. All 1,094 sales-trend rows, six category rows, and ten product rows reconcile. The audit checks product identities, timestamps, all 20 exported numeric product fields, and independently aggregates revenue and demand from source transactions.

| Figure | Verified result | Meaning |
| --- | ---: | --- |
| Gross revenue | PHP 25,366,956.00 | Completed sales before returns |
| Net revenue after returns | PHP 25,347,789.00 | Quantity-adjusted sales revenue |
| Distinct orders, all statuses | 133,586 | Includes non-completed orders |
| Completed orders | 112,308 | Average-order-value denominator |
| Average order value | PHP 225.87 | Gross revenue / completed orders |
| Product identities | 2,116 | Product/variation records |
| Category shares | 100% | Top five categories plus Other |

## Corrections

- Dashboard View all uses the registered Streamlit page link to Restock Recommendations. Actual browser navigation was verified.
- Top-performing products previously plotted ten identities against seven names, combining same-name variations into misleading bars. It now displays ten distinct variations, with Rank and Variation in the exported data and details in chart tooltips. The shared Sales Performance chart receives the same correction.
- Missing source SKUs are displayed as Not recorded; no SKU identifiers were invented or written back to source data.
- Zero-unit recommendations display Monitor rather than inheriting an Urgent badge from the separate MCA product-priority classification. SKU labels distinguish same-name stock items, and ties use the saved priority rank.
- Average order value explicitly says Per completed order. Category mix explicitly identifies net revenue; product count identifies variation records.
- Categories beyond the original palette receive distinct warm colors instead of recycling existing category colors. Chart/category identities use a consistent scale.

The existing layout is retained. No financial, forecasting, inventory, or MCA calculation formulas were changed. Zero restock quantities in this historical dataset remain zero; they are not replaced with fabricated demand.

## Verification and reproduction

- `qa/audit_dashboard_exports.py --sales <sales.csv> --categories <category.csv> --products <products.csv>` independently reconciles the supplied exports.
- `qa/browser_dashboard_acceptance.py` checks the live dashboard, zero-unit badges, ten distinct exported product identities and their revenue, Show data / Show chart, PNG export, and View all navigation. Provide TESPH_QA_PASSWORD through the environment; credentials are not embedded in the script. Headless testing forces Streamlit's standard CSV download fallback because the OS save picker is unavailable in automation.
- `qa/audit_backend_refinement.py` passes the existing independent sales, forecast, inventory, replenishment, refund and MCA checks, including reconciliation of the five previously downloaded downstream CSVs.
- Regression tests cover distinct product variations, source-data immutability, zero-unit badges, ranking order, category colors, and persisted recommendation restoration. The isolated-page persistence fixture stubs navigation registration; the real link is verified through the running app.

Refresh the local dashboard at port 8520 after updating. Re-export the product chart CSV to obtain the new variation labels. Existing supplied CSV monetary values were correct. These checks validate this dataset and the exercised paths; screenshots alone cannot establish correctness for every future upload.

Final validation: 505 tests passed (one existing malformed-date test warning). Live browser checks passed View all navigation, CSV/PNG exports, chart restoration, sign-in persistence, logout revocation, menus, pagination and forecast controls. The newly downloaded product CSV also passed the independent source reconciliation.
