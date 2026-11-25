# Second-pass changes (previous reports retained)

- `mca_refresh.py`: tie automatic bundled coverage to original LFS SHA-256; explicitly uploaded replacements still supported.
- `prescriptive_pipeline.py`: confirmed dates alone cannot imply a zero refund numerator; existing formulas unchanged.
- `pages/data_upload.py`, `pages/product_prioritization.py`: clear actual-evidence-plus-coverage requirement.
- `utils/forecast_table.py`: accept the existing supported forecasting model set including Linear Regression; no model changes.
- `analytics_calculations.py`: use a single captured cache entry across concurrent lookups.
- `tests/test_final_completion.py`: absent vs explicit empty evidence, supported model display, concurrent cache isolation.
- `tests/test_db_csv_reconciliation.py`: compatible constraint-exception assertion, preserves rollback assertions.
- `tests/test_runtime_transaction_lifecycle.py`: lazy import for one UI-specific case so remaining backend tests run without Streamlit.
- `qa/final_source_reconciliation.py`, `qa/final_fact_stock_check.py`, `qa/final_real_data_validation.py`: reproducible read-only targeted validation scripts; report aggregates only.
- `audit_reports/09_targeted_completion.md` and second-pass logs/reports: targeted results and unresolved requirements.

No production data or approved mathematical rules changed. No original archive overwritten. No deployment attempted to an external service.
