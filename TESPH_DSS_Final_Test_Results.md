# TESPH-DSS — Actual final audit testing results

Audit date: 2026-11-26. Scope: restored ZIP and isolated Linux backend audit (Python 3.13.5, pandas 2.2.3, NumPy 2.3.5, openpyxl 3.1.5, pytest 9.0.2). No Streamlit, Altair or PyArrow installed. Dependency installation failed due to DNS; no mock Streamlit installation was used.

## Runs (overlap; do not sum pass counts)

| Run | Passed | Failed | Skipped / blocked | Notes |
|---|---:|---:|---|---|
| Broad initial `python -m pytest --continue-on-collection-errors -q --tb=short` | 490 | 9 | 4 skipped; 20 collection errors | 201.96 seconds. Started before final patches; 7 failures from missing Streamlit, 2 assertions. |
| Focused final run across stock, persistence, priority explanation, integrity, upload summary and new safeguards | 34 | 1 | 0 | 1.37 seconds; old empty-evidence assertion remains. |
| Final targeted stock path + new safeguards + priority explanation | 7 | 0 | 0 | 0.25 seconds; includes the formerly failing real-stock CSV test. |
| `python baseline_integrity.py --all-lfs` | 77 checks | 0 | 0 | 76 CSVs and governed stock XLSX. |
| Independent original vs restored archive comparison | 593 files | 0 | 0 | 76 exact restored CSVs and 517 unchanged other entries. |
| Real-data `qa/final_acceptance_analysis.py` | 1 run | 0 | 0 | Reconstructed SKU-day histories and all forecast values; historical date gate; MCA constant normalization, weighted sum, rank preservation. |
| Isolated backend bootstrap (`qa/final_restored_bootstrap.py`) | 1 run | 0 | 0 | Actual sales and refund reads and saves, simulated stock confirmation, idempotent activation, restored snapshot. |

Broad initial run collected 503 test cases including four skipped; 499 ran to pass/fail. The 20 collection errors are **modules**, not an additional count of test cases. Browser, actual authentication/session, all-page Streamlit widgets, end-to-end uploads, complete exports and cloud-specific HTTP 500 remain blocked. Some backend tests for these functions ran independently. The broad run predates the decoupling of inventory storage from Streamlit; focused inventory tests now collect and pass. The full suite has not been rerun with installed UI dependencies.

## Initial failed tests

Seven dependency failures: four cases in `test_approved_mca_inputs.py`, one in `test_forecast_view_audit.py`, one in `test_runtime_transaction_lifecycle.py`, and one in `test_three_criterion_mca.py`. All attempted to import Streamlit. The priority explanation assertion (`test_all_constant_scores_disclose_sku_tie_break`) is fixed and passed on rerun. The remaining `test_upload_summary_audit.py::test_absent_and_verified_empty_evidence_are_distinct` inserts empty lists **without snapshot_columns** and expects a verified zero. The existing fail-closed rule intentionally treats this as unknown. The original test is preserved and still fails; a new regression verifies both unproven emptiness and schema-confirmed emptiness. Technical adviser/QA should review this outdated fixture, not weaken the evidence requirement. No failed test was deleted, skipped or redefined.

Initial collection errors: `test_account_profile`, `test_browser_sessions`, `test_bundled_baseline_integration`, `test_dashboard_export_audit`, `test_defense_workflow_integration`, `test_display_filters`, `test_final_audit_boundaries`, `test_forecast_accuracy_display`, `test_forecast_period_capabilities`, `test_history_chart`, `test_inventory_search_audit`, `test_inventory_store`, `test_local_streamlit_review`, `test_login_loading_recovery`, `test_product_prioritization_integration`, `test_recommendation_persistence`, `test_return_upload_confirmation`, `test_session_timeout`, `test_shared_state`, `test_synthetic_mca_staging`. Missing Streamlit or Altair. Seven warnings in broad run (pandas deprecation/date parsing); not silently suppressed.

## Reproduction

Run from the extracted project root after installing `requirements-dev.txt`:

```bash
python baseline_integrity.py --all-lfs
python -m pytest -q --tb=short
python qa/final_restored_bootstrap.py
python qa/final_acceptance_analysis.py
```

The last existing QA script writes an aggregate result to `audit_reports/31_acceptance_analysis.json`; use a disposable project copy to preserve historical evidence. New audit evidence is `audit_reports/final_restored_acceptance_analysis.json` and `audit_reports/final_restored_bootstrap_results.json`. The bootstrap script uses temporary databases and an audit-only simulated confirmation, never production authorization. No deployment, real credentials or browser login was tested. See current deployment guide for manual acceptance.

The subsequent automatic-baseline correction has separate targeted test evidence in `TESPH_DSS_Automatic_Baseline_Report.md`. The earlier simulated-confirmation bootstrap is retained as historical verification, not proof of client authorization.
