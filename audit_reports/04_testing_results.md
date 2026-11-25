# Testing and quality assurance

## Executed checks (current environment)
Python 3, pandas 2.2.3, NumPy 2.3.5 and openpyxl 3.1.5 were available. Streamlit and PyArrow were not installed; installation could not retrieve Streamlit. No hosted Streamlit service, credentials, or remote production database were available.

| Test case | Expected | Actual | Status |
|---|---|---|---|
| Selected 24 pytest modules (309 collected tests) | Backend, ETL, scope, SKU, forecast, risk, MCA, schema and regression tests pass | 307 passed, 2 failed to import Streamlit; 7 warnings; 8.76s | 307 passed; 2 environment-blocked |
| New audit regression tests | Duplicate/gapped/nonfinite/negative forecast rejection, scope, exact SKU, preserved rank, zero stock, missing evidence, cutoff and period totals | All cases included in the passing count | Pass |
| Python compilation | All Python source parses | `python -m compileall -q -x '/(\.git\|\.pytest_cache\|raw_data)/' .` exit 0 | Pass |
| Raw sales reconstruction | 226,203 rows, dates 2020-05-22 to 2026-04-24, product match, prepared schema | 226,203 rows; 20 categories; schema and date/product checks passed | Pass |
| Real stock workbook | Preserve recorded values including zero, valid numeric quantities | 1,980 rows validated by repository stock preparation; real workbook converted to CSV | Pass |
| Missing return/refund evidence | No fabricated coverage/score | New test passes with invalid pointer input | Pass |
| SQLite table contracts | Existing selected schema stability tests pass | Included in 307 | Pass on controlled tests, not live deployment |
| UI launch, browser navigation and filter interactions, auth/SMTP, Streamlit Cloud, parquet | Live environment validates end-to-end | Not run; missing dependencies/service/credentials | Not tested |
| Full suite and full real-data forecast/prescriptive recomputation | All outputs compared against approved reference | Not completed; targeted tests are not a substitute | Not tested |

Two blocked cases: `tests/test_forecast_view_audit.py::test_regeneration_does_not_replace_saved_results_when_calculation_fails` and `tests/test_three_criterion_mca.py::test_three_criterion_connected_pipeline_and_frontend`; both raised `ModuleNotFoundError: No module named 'streamlit'`. They are not calculation assertion failures. No claim of full pass.

## Reproduce selected suite
From the repository root, install `requirements.txt` and `requirements-dev.txt`, then:

```bash
python -m pytest -q tests/test_audit_filter_integrity.py tests/test_top3_category_scope.py tests/test_analytics_calculations.py tests/test_forecasting_calculations.py tests/test_prescriptive_calculations.py tests/test_week3_prescriptive_pipeline.py tests/test_week2_alignment.py tests/test_week2.py tests/test_loaders.py tests/test_etl_file_formats.py tests/test_sku_identifier_preservation.py tests/test_forecast_view_audit.py tests/test_sales_view_audit.py tests/test_three_criterion_mca.py tests/test_etl.py tests/test_analytics_loader.py tests/test_derived_metrics.py tests/test_star_schema_stability.py tests/test_mca_normalization.py tests/test_mca_ranking.py tests/test_mca_weights.py tests/test_mca_methodology.py tests/test_sales_processing.py tests/test_inventory.py --disable-warnings
```

Earlier overlapping runs are not added to the final count. The original Git LFS byte hashes could not be independently matched against all reconstructed files; reconstructed data is verified against the documented row, date and schema contracts, not asserted byte-identical.

## Executed fact and dimension reconstruction
Rebuilt all six previously pointer-only fact/dimension CSVs from the recovered prepared transaction data. Every output passed the existing exact schema validator, all primary identifiers were non-null and unique, and every fact foreign key matched its corresponding dimension. Fact and prepared row counts both equal 226,203.

| Table | Rows |
|---|---:|
| fact_sales | 226,203 |
| dim_product | 2,116 |
| dim_date | 2,004 |
| dim_order | 133,586 |
| dim_shipping | 132,334 |
| dim_payment | 7 |

This verifies structural integrity, not byte-for-byte equality with the unavailable original LFS objects.
