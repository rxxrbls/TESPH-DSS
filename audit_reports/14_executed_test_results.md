# Executed second-pass tests

- Expanded 34-module suite: 364 collected; 361 passed, two Streamlit import failures and one SQLite exception-type mismatch. The latter was corrected in the test expectation (the foreign-key rejection is valid); rollback assertions retained. Subsequent DB/new-regression suite: 10 passed, including the repaired test. This yields 362 distinct passing cases across the first expanded suite after the correction.
- Runtime lifecycle suite: 21 passed, one explicitly deselected UI-specific case. Includes concurrent upload serialization, idempotent re-upload of a genuine historical workbook, immutable source, rollback and active dataset publication.
- Two subsequent new regressions: existing supported Linear Regression forecast remains displayable; parallel distinct prepared datasets do not mix cached values. Latest targeted run: 27 passed, overlapping previous tests. Total 385 distinct passing test cases across these runs, not 361+10+21+27. Two previously blocked tests still fail to import Streamlit; one UI-state test deselected. The separate UI collection attempt had one import error and one skipped module; inventory-store collection also blocked by Streamlit.
- Compilation: all Python files compile with `python -m compileall -q -x '/(\.git|\.pytest_cache|raw_data)/' .`.
- App startup attempt: `/opt/pyvenv/bin/python: No module named streamlit`. Package installation of declared Streamlit/PyArrow range failed at resolution. Neither AppTest nor actual browser tests ran. No live Cloud deployment attempted.
- Source reconciliation printed zero unmatched fingerprints in both directions, then passed category and fact comparison assertions. Its first stock step incorrectly used the Excel loader on CSV; separate corrected `qa/final_fact_stock_check.py` passed exact stock identifiers and values. See JSON for measured totals. This is not a claim of byte-for-byte LFS equality.
- Real-data verification: see `10_real_data_results.json` and `15_real_data_execution.log` for actual final rerun. Earlier attempt discovered a display validator that excluded Linear Regression; fixed without changing algorithm. The QA script's first attempt also incorrectly expected a Category column on the rank-only MCA result (the population is checked via its SKU subset and audit category). These are not successful executions of the full real-data validation; only the final rerun determines its status.

Reproduce in project root:

```bash
python qa/final_source_reconciliation.py
python qa/final_fact_stock_check.py
python qa/final_real_data_validation.py
python -m pytest -q tests/test_runtime_transaction_lifecycle.py -k 'not current_stock_session_state'
python -m pytest -q tests/test_final_completion.py tests/test_backend_refinement.py tests/test_audit_filter_integrity.py tests/test_db_csv_reconciliation.py
```

With the full runtime installed, run the complete test suite without exclusions and manual acceptance checks. Genuine refund evidence is required for full MCA ranking and any data-dependent assertions expecting the original 3,705 request lines. No production data was synthesized to satisfy these tests.
