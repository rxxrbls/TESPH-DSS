# Refund upload prerequisite fix — November 18, 2026

The refund validator previously disabled its button unless stock and forecasts were loaded. This could block a valid CSV in a fresh session and required an unrelated analytical page visit as a workaround.

Refund evidence is now validated against processed sales identities and explicit confirmed coverage, then saved transactionally without stock or forecasts. Missing/malformed columns and invalid coverage still reject the upload without replacing prior evidence. Repeat uploads upsert request items rather than double-counting them.

After saving, the page clears session-derived outputs and attempts to restore/recalculate connected results. Missing inputs or downstream failure produce a separate pending message; they do not undo or misreport an accepted refund file. Stock-linked MCA/risk/replenishment outputs are not fabricated. The existing evidence fingerprint invalidates older bundles when the evidence changes. Later stock processing consumes the saved evidence normally.

No new CSV is required. Use the original `prepared_return_refund_backend.csv` or its supported ZIP. Process sales first, select the refund file, verify its coverage dates, confirm coverage, and validate. Stock and forecast setup is needed for dependent decision outputs, not to save the refund evidence.

For the original supplied evidence only: order assessment May 22, 2020–April 24, 2026; request coverage May 1, 2020–April 24, 2026; export request dates October 15–16, 2026. Confirm actual source coverage for any different file.

Validation:
- Full regression: 553 passed (one existing warning from a deliberate malformed-date test).
- Follow-up integration suite: 19 passed, including an additional case proving deferred connected calculation and invalidation after changed refund evidence.
- Real browser: original CSV accepted directly from Upload & Manage Data, without visiting Inventory Risk or Sales Forecast first; all six analytical pages passed afterward.
- Independent backend audit: sales, forecasts, stock, replenishment, refund calculations, MCA scores/ranks, and five newly downloaded CSVs reconciled.
- The no-stock/failed-forecast UI regression verifies successful evidence acceptance and an explicit pending message; transactional tests cover invalid uploads, coverage rejection, repeat uploads, and later recomputation.

Deployment: pull this fix on branch `TESPH_DSS`, restart Streamlit, and reload the upload page. Local runtime data and credentials are not pushed. Historical data, incomplete SKU mapping, and date-alignment limitations remain as documented in the limitations report.
