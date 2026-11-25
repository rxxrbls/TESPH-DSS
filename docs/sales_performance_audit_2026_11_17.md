# Sales Performance audit - November 17, 2026

Audited the supplied November 16 17:10 sales-trend/product-performance exports and 17:11 underperforming-products export against active source transactions. All 1,094 monthly/category rows, ten top product identities, and 2,096 review identities reconcile. Numeric product fields, revenue/demand aggregates, movement counts, positive-demand months and the category 25th-percentile review rule were checked. New browser exports were also reconciled after the display changes.

| Indicator | Verified value / interpretation |
| --- | --- |
| Gross revenue | PHP 25,366,956.00 |
| Estimated net revenue after sales-export returned units | PHP 25,347,789.00 |
| Gross demand | 637,356 units |
| Sales-export returned quantity | 223 units |
| Return quantity rate | 223 / 637,356 = 0.0349882954%; now displayed as 0.035% |
| Return order rate | 1,728 / 113,871 demand orders = 1.51750665%; displayed 1.5% |
| Cancelled orders / quantity | 19,657 / 102,790 units |
| Cancellation order rate | 19,657 / 133,586 all-status orders; displayed 14.7% |
| Movement assessment | January-March 2026, the latest three complete months |
| Fast / regular / slow / no movement | 3 / 14 / 40 / 2,056 product identities |
| Not classified before complete-month cutoff | 3 additional identities; all-period total is 2,116 |
| Review list | 2,096 identities |

## Fixed issues

- A nonzero unit-return rate was rounded to 0.0%. Small nonzero rates now receive sufficient display precision.
- Business Highlights incorrectly described No Movement as applying to the entire selected sales period. It now states the exact movement window; the page explains the three identities outside the complete-month cutoff.
- The movement cards used full-dataset classifications while the review list recalculated classifications on filtered records. A shared view now uses the selected endpoint, the approved three-complete-month history, and the same historical category thresholds for both. Date/search/category filters select displayed identities; they do not silently redefine the historical category comparison population. Revenue and trend figures continue to reflect the selected sales records.
- Review rows and business insights now identify variations where available. Missing source SKUs display Not recorded, without inventing identifiers.
- Cancellation cards use the pipeline's distinct cancelled-order total and cancelled quantity, rather than taking only the first matching status row.
- View Products uses a partial update, preserving the existing chart DOM while showing/hiding the table.

The dashboard Priority Recommendations View all link already contained the prior fix. It was retested in the actual current app and opens Restock Recommendations successfully; no duplicate navigation workaround was introduced.

## Validation

516 regression tests passed (one existing malformed-date test warning). The browser exercised View all, displayed rates/counts/window, all three CSV downloads, chart/table restoration, the review-table partial update, product filtering and Reset. Independent backend checks passed for sales, forecast validation, shared forecast demand, inventory coverage, replenishment, recorded refund rates and MCA normalization/rankings, including the existing five downstream downloads.

Reproduction tools: `qa/audit_sales_exports.py` (explicit sales/products/review/categories file arguments), `qa/browser_sales_acceptance.py` (local app on port 8520 and TESPH_QA_PASSWORD environment variable), and `qa/audit_backend_refinement.py`. Local credentials, databases, screenshots and exported customer records remain ignored by Git.

The 223 units here come from the sales export's returned-quantity field. They are distinct from the uploaded return/refund request review's 7,451 counted units and must not be substituted into that review or MCA rate. The previously reported 48 unresolved source-request lines remain a separate source-data follow-up.

Refresh Sales Performance and re-export its review CSV to obtain clearer variation labels. No source-data re-upload is needed for these fixes. These checks establish correctness for the supplied dataset and exercised paths, not for every possible future upload.
