# Prioritized implementation plan
1. Reject corrupt forecast series and nonfinite lead times; preserve legitimate zero inputs.
2. Keep existing category selection and calculation functions; filter saved outputs only, never train or rerank on filter change.
3. Add dependent exact SKU/product-key controls; keep text search, Apply/Reset, and existing styling.
4. Correct date/period labels, dashboard cutoff, scope-aware status options, and missing-data messages.
5. Preserve atomic sales and inventory persistence; no migrations or destructive edits. Include source/data and existing tests.
6. Run targeted backend tests and compile all sources; attempt full suite and report environment blockers. Add tests for new logic, including corrupted forecasts and exact product identity.
7. Restore the historical CSV and stock snapshot from included workbooks using existing ETL routines; build fact/dimensions from the same prepared dataset. Leave unavailable LFS evidence flagged rather than inventing records. Retain original archive untouched.
