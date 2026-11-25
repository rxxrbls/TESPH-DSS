# Backend refinement and local acceptance — November 15, 2026

Handoff finalized November 16, 2026.

Working source: `Charcoal25/Streamlit-Community-Cloud`, branch `TESPH_DSS`, starting commit `1bb6a0e4249778b2ad34bd83d1fc832ac26e04de`. This report supersedes older test counts and acceptance claims for this refinement. No forecasting model or replenishment formula was replaced.

## Corrected behavior

- Approved MCA configuration and compatibility exports now use exactly Sales Velocity (benefit), Forecasted Demand (benefit), and Recorded Return/Refund Quantity Rate (cost), with equal thirds.
- Missing refund evidence/coverage produces unavailable MCA scores. Neither packaged historical audit rows, transaction row counts, nor sales `Returned quantity` can establish recorded refund coverage. Existing risk and replenishment outputs remain available when their own inputs are valid.
- The connected adapter recalculates from current inputs and persisted refund evidence. It cannot reuse arbitrary populated scores passed by an older caller. Incompatible historical coverage is retained for review and cannot supply current scores.
- Sensitivity results remain separate; callers cannot publish the sensitivity scenario as the active baseline.
- Forecast dates must match the coverage endpoint for every SKU. The pipeline no longer attempts to regenerate a forecast after already calculating risk from a different one.
- Analytical caching fingerprints source values and schema, so same-shape corrections and object-ID reuse cannot return stale values. Persisted bundle fingerprints now include additional analytical, inventory, review, and state implementations.
- A mixed sales upload accepts a header-only month only when all expected Shopee source columns exist. It records a zero-row warning; malformed/unreadable files still reject the batch, and an entirely empty batch cannot replace history.
- Expandable MCA and forecast validation details expose backend tables and full-precision CSV downloads alongside the existing UI. Preliminary replenishment outputs carry a visible review notice.

## Evidence completed

- Initial regression stopped at 12 failures with 393 passing tests. Outdated five-criterion assumptions and obsolete UI assertions were updated; numerical tests were retained and new accuracy regressions added.
- Full regression after the fixes: **492 passed, 1 warning**, 140.85 seconds. Focused upload tests: **32 passed**. The warning is retained in the local test log.
- Raw provenance reconciliation: 84 workbooks, including four header-only months; 226,205 populated source rows, two exact duplicates, 226,203 reconstructed prepared rows. Canonical comparison with the governed prepared baseline found **zero unmatched rows in either direction**.
- Browser upload of all 84 files succeeded after the fix. The runtime audit reports 226,205 staged rows, 226,202 existing normalized payloads, three within-batch normalized duplicates, zero additions/corrections/ambiguous identities, and 226,203 active rows. Normalized payload deduplication differs from exact raw-row deduplication; the governed history was preserved.
- Local Git LFS integrity passed after cloning the actual remote branch. Dataset availability was verified through the successful LFS checkout, not from GitHub's ZIP download.
- The local refund archive SHA-256 matches the documented handoff (`c7468d9b38805981122600e94ba4e105a3c44459aa5a17306e0082a9fb0f10ff`). It and the bundled CSV contain 3,705 rows and the same 34 columns; column order and one trailing product-name space differ.

- Real Edge browser accepted the actual stock workbook and refund CSV with the documented coverage. A fresh authenticated session restored results, and all six analytical pages rendered without application exceptions or browser page errors. Invalid credentials were rejected.
- Independent arithmetic passed against the active dataset and persisted analytical bundle: gross revenue PHP 25,366,956; net revenue after returns PHP 25,347,789; 133,586 distinct orders; 226,203 rows; 2,116 products; 637,356 gross-demand units; 223 sales-return units; completed-order AOV PHP 225.8695373437333.
- Reproduced all 42 SKU/model validation metric sets and all 14 selected model forecasts, their inventory/replenishment calculations, and all 14 three-criterion scores/ranks. Reviewed refund input contains 3,705 lines representing 2,839 requests. Sales-return units and recorded refunded units are separate measures.
- November 16 repeat refund upload passed, followed by all six result pages and a fresh independent audit. Request/line counts and numerical results remained consistent.
- Five CSVs downloaded through the actual frontend reconcile with the persisted backend: forecast validation, risk details, restock plan, MCA rankings, and MCA readiness. Aggregate audit evidence is reproducible through the committed QA scripts.
- These selected forecasts are zero under the approved models and supplied historical observations. Zero-demand outputs were independently reproduced; undefined metrics remain unavailable. MCA priority is relative and does not itself require replenishment.

Historical evidence under `validation_outputs` is not silently regenerated or represented as current.

## Audit coverage

| Requested area | Completed check |
| --- | --- |
| Upload/ETL | All 84 files; canonical raw-to-prepared reconciliation; empty/malformed/duplicate handling regressions |
| Sales | Source-column revenue, units, distinct orders, AOV, product and monthly totals |
| Forecast | All held-out model metrics and independently reproduced selected predictions |
| Inventory | Actual snapshot upload; forecast-demand consistency and days-of-inventory arithmetic |
| Replenishment | Lead/review/safety horizon, target stock, nonnegative quantities; provisional notice |
| MCA | Exactly three criteria, equal thirds, min-max normalization, scores/ranks; separate sensitivity |
| Refund | Actual upload, explicit date coverage, source-matched denominators and recorded quantities |
| Cross-page/cache | Fresh-session persistence, five downloaded tables, source-value cache invalidation |
| Regression/handoff | 492 tests, browser acceptance, LFS integrity, tracked-file and ignore review |

No new runtime dependency was introduced. `requirements-dev.txt` already includes pytest and Playwright; the browser script uses an installed Microsoft Edge. `.gitignore` already excludes runtime state, local secrets, environments, and generated artifacts while allowing the new tests, QA scripts, and this report.

## Reproduce

```powershell
git switch TESPH_DSS
git pull --ff-only
git lfs install
git lfs pull
git lfs fsck
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
python -m streamlit run app.py
```

Use the application login configured for your local installation. GitHub authorization is separate from that login. Keep actual credentials and `.streamlit/secrets.toml` local.

Upload all sales files under `raw_data/2020` through `raw_data/2026`, then the stock workbook under `raw_data/current_stock`, then `prepared_return_refund_backend.csv` (or its handoff ZIP). Confirm the September 9, 2026 stock date and stock meaning. For the supplied historical refund assessment, the documented windows are:

- Orders: May 22, 2020–April 24, 2026.
- Return requests: May 1, 2020–April 24, 2026.
- Export requests: October 15–16, 2026.

For optional repeatable browser acceptance, run the app on port 8518 (`python -m streamlit run app.py --server.port 8518`), set `TESPH_QA_PASSWORD` locally without committing it, and run `python qa/browser_backend_refinement.py --upload-sales`. The script uses the documented historical windows. Use `--reuse-stock --reuse-refund` to check persisted results without re-uploading those inputs. Screenshots and downloaded CSVs remain under ignored `.artifacts/refinement/browser`.

After uploading all three inputs and confirming coverage, run `python qa/audit_backend_refinement.py --owner <your-login>` to check the current local persisted bundle. This writes aggregate audit results under ignored `.artifacts/refinement`.

## Remaining human responsibilities

The leader should pull the final commit and repeat acceptance on their own/demo machine before the November 18 internal deadline. Confirm source coverage and snapshot dates when using different data. These inputs are historical: sales end in April, and inventory is a September snapshot; they do not establish live November demand or stock. Do not replace missing evidence with zeros to make a dashboard look populated.

Runtime/account databases, local credentials, test logs, screenshots, and generated downloads are intentionally excluded from the push. Recreate operational state by uploading the datasets. Existing source data remains under its repository's Git LFS policy.


## November 16 login usability follow-up

The newer source login omitted the older project's recovery flow. Restored a Forgot Password dialog and token-based reset form. With no SMTP configured, the dialog explains that administrator help is needed; it does not claim an email was sent. To enable delivery, configure the private `[email]` settings from `.streamlit/secrets.toml.example`, use the deployed app URL as `app_base_url`, and verify a real account recovery email. Reset tokens are stored hashed, expire after 30 minutes, and cannot be reused. Tests mock email delivery; real mail-provider delivery still requires team configuration and verification.

Login now shows explicit saved-data/dashboard loading messages. Bounded copy-on-read caches reuse runtime snapshots and analytics across sessions. Database replacement/WAL changes and complete transaction-value fingerprints invalidate cached results. First startup still reads and computes the historical dataset; subsequent sign-ins reuse the cached results. No credentials, databases, or source datasets were changed for this follow-up.

A missing recommendation bundle no longer erases a freshly computed forecast during a getter call. Forecasts are retained only for the current dataset, inventory snapshot, and implementation version. This allows stock-linked outputs to rebuild after a code update.

Validation: full regression 496 passed (one existing malformed-date warning), followed by 17 focused cache, recovery, state, and inventory-refresh checks including the new forecast-retention regression. Browser measurements observed 24.54 seconds for the first login during concurrent testing and 5.05 seconds for a subsequent fresh-session login. These are local measurements, not guaranteed timings; the initial server load remains slower. Recovery email transport was mocked in tests; no real reset email was sent.

Final browser check passed all six analytical pages after regeneration, and the independent audit again reconciled all five downloaded CSVs with the saved backend and source arithmetic.


## November 16 interaction and refresh follow-up

- Browser refresh restores login through a random server-validated session token. Passwords are never stored in browser storage. Without Remember Me, the token is held in tab session storage; with Remember Me, it is held in browser local storage. Origin/port changes have separate storage. Inactivity timeout still applies. Logout revokes the token on the server, and password changes invalidate sessions. Remembered tokens also have a 30-day absolute lifetime (ordinary tokens: one day).
- Notification/profile menus, priority ranking controls, restock filtering/pagination, and forecast controls use partial updates. Sales and inventory draft filters are submitted together. Downloads no longer trigger a script rerun. Page navigation, accepted uploads, and applying data filters still legitimately update their affected views.
- Removed outer chart/dataframe clipping that hid native hover toolbar controls after Show data. The native table view offers Show chart and CSV tools; PNG export is available again after returning to chart view.
- Added browser regression coverage for refresh, second-tab restoration, logout revocation, unchanged chart/summary DOM during menu/pagination interactions, chart/table switching, PNG download, and forecast reset. Added token forgery, expiry, revocation, and password-change unit coverage. Recovery and login appearance are preserved.
- Streamlit minimum is now the tested 1.64 release; install updated requirements on other machines. No external authentication service or additional Python dependency is required. Tokens and account state remain in the ignored local runtime database.

Validation for this follow-up: 501 regression tests passed (one existing malformed-date warning), plus 11 focused session/forecast checks after the final fragment adjustment. The complete browser interaction script and all six analytical pages passed. All five downloaded tables again reconciled with independent calculations and the saved backend.

## Dashboard follow-up: November 16

See [Dashboard screenshot and CSV audit](dashboard_audit_2026_11_16.md) for the verified monetary totals, variation-chart correction, recommendation badges, and View all navigation fix.

## Upload-page follow-up: November 17

See [Upload and Manage Data audit](upload_audit_2026_11_17.md) for persisted refund status/count corrections, unresolved evidence review, content-based upload identities and refresh routing.

## Sales Performance follow-up: November 17

See [Sales Performance screenshot and export audit](sales_performance_audit_2026_11_17.md) for reconciled rates/counts, consistent movement filtering, variation labels, and browser validation.

## Sales Forecast follow-up: November 17

See [Sales Forecast export and control audit](forecast_audit_2026_11_17.md) for genuine regeneration, Reset feedback, governed historical pricing, MAPE-score fixes and interpretation of this zero-demand historical horizon.
