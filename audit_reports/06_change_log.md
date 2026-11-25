# Significant changes
| File(s) | Purpose |
|---|---|
| `utils/forecast_table.py` | Validate daily forecast series and actual horizon; saved display period totals |
| `utils/filter_identity.py` (new), `utils/display_filters.py` | Exact stable SKU/product choices, scoped state and reset behavior; Sales Performance uses shared sales filter |
| `pages/demand_forecast.py` | Date interval, exact product, period KPIs, charts and exports; missing values remain unavailable |
| `pages/dashboard.py` | Descriptive cutoff correctness |
| `pages/stock_out_risk.py`, `pages/replenishment_recommendations.py`, `pages/product_prioritization.py` | Exact selection, scope/status/date provenance, preserve original ranks |
| `utils/forecast_view.py` | Prevent price evidence after saved cutoff |
| `prescriptive_pipeline.py` | Validate finite lead time |
| `active_inventory.py`, `prescriptive_calculations.py`, `etl.py` | Preserve identifiers and validate source data; controlled baseline reconstruction |
| `final_etl_handoff.py`, `utils/state.py` | Active prepared dimension reconstruction, correct dimension source |
| `mca_refresh.py` | Fail closed on missing/invalid refund payload |
| `tests/test_audit_filter_integrity.py` (new) | Targeted regressions (isolated fixtures, not production data) |
| `final_outputs/prepared_transactions.csv`, `raw_data/current_stock/current_stock_inventory_2026-09-09.csv` | Restore real data from included workbooks instead of LFS pointer text |
| `audit_reports/`, `README.md` | Reports, reproducible checks, setup and known limitations |

Existing assets, raw data, methodology, project structure, test files, and configuration examples retained. No new external dependency added. No live data or uploaded original ZIP overwritten.

Also rebuilt `final_outputs/fact_sales.csv`, `dim_product.csv`, `dim_date.csv`, `dim_order.csv`, `dim_shipping.csv` and `dim_payment.csv`; all six passed exact schema, unique key and fact foreign-key validation.
