# TESPH-DSS — Final audit and correction report

**Disposition: PARTIALLY CORRECTED; RELEASE BLOCKED.** This is an actual source-level correction candidate, not an end-to-end verified deployment. It preserves the uploaded project and its authentic source workbooks. All 76 CSVs in the supplied archive are unresolved Git LFS pointers. Neither the genuine prepared sales CSV nor the refund CSV was available, and exact recovery was not possible in this environment. Do not present this candidate as a fully operational capstone release until the deployment acceptance gate is completed.

## Executive summary

The ZIP contained 588 files, totaling 82,507,764 uncompressed bytes. Original inventory and final hashes are provided in `final_system_manifest.json`. The prior publication manifest was checked against the actual uploaded bytes: 471 non-pointer files matched; 30 non-pointer files differed (including newer source changes), 11 were not listed; all 76 pointer OIDs and sizes agreed with the recorded payload identities. The 64 archival pointer exceptions are distinct from the 12 non-archival pointers. The release manifest contains older publication metadata; it is not evidence that these payloads are present in this source ZIP. No repository write was performed.

| Original extension | Count |
|---|---:|
| .py | 218 |
| .xlsx | 88 |
| .md | 84 |
| .csv | 76 (all pointers) |
| .json | 41 |
| .png | 26 |
| .log | 22 |
| .txt | 13 |
| No extension | 8 |
| .svg | 4 |
| .html | 3 |
| .toml, .example, .jpg, .sql, .docx | 1 each |

## Confirmed findings and changes

| Severity | Finding | Correction and verification status |
|---|---|---|
| Critical | Missing genuine baseline sales/refund and remaining 74 CSV payloads. | Preserve exact pointers and recorded identities. New read-only `baseline_integrity.py` verifies original size and SHA-256 and identifies missing LFS objects. Direct download probe failed DNS; Git LFS executable is absent. No replacement data fabricated. |
| High | `etl._rebuild_historical_baseline_if_stale` could write a regenerated CSV into the governed original based on coverage and row-count checks, without verifying exact payload identity. | Canonical loader now requires exact recorded bytes, never rewrites the original. Noncanonical test directories retain schema validation. `analytics_data.py`, final CSV reader and legacy stock CSV reader reject pointer text explicitly. This intentionally removes automatic nonidentical workbook reconstruction. |
| High | Bundled stock fallback set `stock_definition_confirmed=True` despite specific client evidence gaps. `docs/qa_validation/APR_SEP_2026_GAP_ANALYSIS.md` and `FINAL_READINESS_GAP_CLOSURE.md` say physical timing/sellability are unconfirmed; older final handoff has inconsistent row-count/confirmation claims. | Authenticated baseline workflows now require an active confirmed stock snapshot. Added original workbook activation in Upload & Manage Data, without upload, with explicit owner confirmation, documented September 9 date, hash check, existing workbook validator/crosswalk, and transactional insert-only bootstrap. Existing or previously inactive stock records cannot be replaced by that action. UI workflow is untested here. Legacy unauthenticated/headless helpers remain for compatibility; do not expose them as an authorized production workflow. |
| High | Refund baseline only became persisted during stock-linked computation, leaving first-login evidence status inconsistent. | When exact baseline sales load and no saved evidence exists, restore path checks refund payload and uses existing evidence validation/review transaction. `only_if_absent` prevents overwriting a concurrently saved policy or snapshot. Missing evidence remains missing, never zero. Guard tested on temporary SQLite; full evidence review blocked by missing CSV. |
| High | Runtime restoration failure was retried on ordinary reruns without actionable user feedback; malformed runtime schema could silently fall back. | Explicit safe error and retry control; no repeated restore after a failed attempt unless retried; successful ETL clears the message. Existing incomplete schema raises rather than silently reviving bundled data. Browser/runtime integration not verified. |
| High | Global active sales DB and global refund-review DB are shared across accounts while inventory/bundles are owner/dataset scoped. | Architecture finding remains unresolved: this is a single-business/single-authorized-account deployment only; do not use as isolated multi-tenant SaaS. Separate instances/storage or approved account-scoped migration are required before multi-account use. |
| Medium | Historical forecast persistent SQLite cache has no eviction; fallback cache identity `active` could be shared when no dataset ID passed. | Bound historical entries to 6 per dataset and 24 overall; fallback content-derived identity. Existing bounded Streamlit cache and lightweight bundle exclusions retained. SQLite physical file may retain freed pages; no unverified speed guarantee. Runtime test not possible. |
| Medium | Missing direct Altair dependency and disabled CORS/XSRF protections in Streamlit config. | Explicit Altair dependency; enable CORS and XSRF defaults. Verify real cloud upload and custom component operation after deployment; these settings are not a diagnosis of the reported HTTP 500. |
| Medium | Stock upload exception only surfaced a type to user, without reliable traceback in this handler. | Added server-side exception logging, retained safe business-facing error and prior snapshot. No verified HTTP endpoint fix without cloud logs/browser runtime. |

### Changed files

The machine manifest lists every modified, added and unchanged file. Principal changes: `baseline_integrity.py`, `etl.py`, `analytics_data.py`, `prescriptive_calculations.py`, `utils/state.py`, `app.py`, `pages/data_upload.py`, `utils/inventory_store.py`, `mca_refresh.py`, `return_refund_store.py`, `runtime_data_store.py`, `utils/historical_forecast_cache.py`, `.streamlit/config.toml`, `requirements.txt`, two test files, this report and deployment guide. Existing analytical formula implementations were not rewritten. No original tracked project files intentionally removed. Original source files and pointer files are unchanged. Generated caches, temporary test files, and runtime databases are excluded from packaging.

## Baseline and data integrity

| Input | Actual result |
|---|---|
| `final_outputs/prepared_transactions.csv` | Pointer only. Expected 179,231,122 bytes, SHA-256 `08f8ac67c5365f1308400d35d2715a4a5995c39c38b2d238a439fca7d3bbd12d`. |
| `prepared_return_refund_backend.csv` | Pointer only. Expected 1,950,874 bytes, SHA-256 `5c5b47ba3a7a0d3345d6163712ccebc90e239401a521de8afd70c93046a894b7`. |
| Stock workbook | Actual 156,153 bytes; SHA-256 `7fb4d666c526a6366d0e76dac0875cf097a3628d2df75a2ffa300dd88d3821cb` matches manifest. Real workbook loaded by project parser: 1,980 rows, all 1,980 structurally valid. Stock date recorded September 9, 2026; sellability pending client confirmation. No physical count verification. |
| Historical raw sales workbooks | Present; preserved byte-for-byte. No comprehensive raw-to-final reconstruction run or independent per-workbook ETL reconciliation performed. |
| All 76 pointer files | OID and size match old publication manifest. Pointers are not data. 64 archival and 12 non-archival; exact identities in final manifest. |

### Intended behavior after exact payload recovery

1. On login, restore persisted sales authority first; otherwise verify and load immutable baseline sales. If missing, show an actionable message, not fabricated results. Retry is explicit. Existing user sales authority takes precedence.
2. Original refund evidence is independently initialized using recorded client-confirmed coverage (sales order window May 22, 2020–April 24, 2026; request window May 1, 2020–April 24, 2026), only for baseline and absent evidence. A saved policy/evidence is never overwritten by this bootstrap.
3. Bundled inventory is available without reupload, after one-time legitimate sellable-stock confirmation in Upload & Manage Data. Existing snapshot metadata and downstream status remain separate. The app uses the existing save/restore workflow. Cloud runtime loss can necessitate confirmation again; durable persistence is not configured.
4. Connected outputs are prepared lazily using the existing pipeline when an applicable page requests them. Valid bundle restoration remains in place; no claim that restart avoids all computation. Historical forecast/stock comparison is not current purchasing advice.
5. Existing manual file upload and replacement pathways are retained; no browser HTTP 500 reproduction. Manual transaction ingestion uses add-only reconciliation against the baseline; it requires the original baseline or a valid existing runtime DB. A complete replacement-sales workflow is not newly implemented and would need an explicit policy/acceptance test. Do not work around missing baseline with partial input.

## Analytical and filter review

Inspected key state, loading/cache, ETL readers, refund processing, inventory persistence, historical cache, filter backend and page integration entry points. The existing pure filter backend uses inclusive dates, eligible sales quantities for sales-status filters and non-regex text matching. No comprehensive interactive verification of all six pages, dependent selectors, resets, chart/KPI consistency, downloads, browser tabs or model isolation was possible. No claim that all filters have been corrected. Existing source and test coverage retained. Forecast methodology, seven-day horizon, retrospective category policy, MCA equal thirds, normalization, rankings, and stock thresholds were not intentionally altered. Test results below cover calculation units, not the baseline aggregate outputs.

| Regression reference supplied by user | Expected | Independently reproduced in this run |
|---|---:|---|
| Historical transaction rows | 226,203 | Blocked |
| Distinct orders | 133,586 | Blocked |
| Product/variation records | 2,116 | Blocked |
| Descriptive categories | 20 | Blocked |
| Structurally validated stock rows | 1,980 | 1,980 |
| Refund requests | 2,839 | Blocked |
| Counted refunded units | 7,451 | Blocked |
| Forecast eligible products | 480 | Blocked |
| Daily forecast records | 3,360 | Blocked |
| Inventory Risk rows | 480 | Blocked |
| Restock Recommendation rows | 480 | Blocked |
| MCA-ranked products | 462 | Blocked |
| Zero baseline demand April 25–May 1, 2026 | All eligible | Blocked; not overwritten |

The September stock snapshot postdates the historical forecast period. Do not represent that comparison as April stock availability or current stock/purchasing. No new TA-methodology decision was made. The inconsistent stock confirmation documentation requires owner confirmation, not invented evidence.

## Executed tests and environment

- Python source AST syntax: all 220 Python files parsed successfully after changes. This is syntax validation, not full import validation.
- First selected test run: 59 passed, 1 failed. Final selected run including 3 newly added integrity/stock/refund tests: **62 passed, 1 failed** (1.03 s pytest-reported). The failure was `tests/test_prescriptive_calculations.py::StockRiskTests::test_default_current_stock_path_is_repo_relative_and_loadable` because its default stock CSV is a pointer; error now explicitly identifies Git LFS. This test is retained, not skipped or redefined as a pass.
- Exact invocation: `python -m pytest -q tests/test_final_audit_payload_integrity.py tests/test_forecasting_calculations.py tests/test_prescriptive_calculations.py tests/test_mca_normalization.py tests/test_mca_weights.py tests/test_mca_ranking.py tests/test_etl_file_formats.py tests/test_return_order_connection.py`.
- Baseline preflight correctly rejected the two missing primary payloads and accepted the original stock workbook (nonzero exit expected). Structural stock validation used real workbook; isolated regression tests used temporary fixtures only.
- Installed pandas 2.2.3, NumPy 2.3.5, openpyxl 3.1.5, filelock 3.29.0. Streamlit, PyArrow and Altair unavailable. Dependency installation failed DNS; direct GitHub media probe failed DNS; Git LFS executable unavailable. Full import validation, authentication, browser/component tests, complete genuine analytics, performance profiling, manual upload and deployment acceptance remain unexecuted. No 1–3 second speed claim.
- Existing historical test logs are preserved evidence from earlier runs, not new pass results.

## Release gate and remaining risks

Restore exact LFS objects and rerun preflight, complete regression suite and browser acceptance using genuine inputs. Review all cross-account isolation requirements before adding accounts. Validate secrets, password recovery, Remember Me/logout, concurrent writes, runtime DB recovery, all page filters and exports, first-login and repeated-login behavior, manual stock/refund replacement and the reported cloud 500 with server logs. Reconfirm stock semantics and reconcile real baseline counts and values, including MCA exclusion details. Runtime storage on Community Cloud is not durable by contract; loss of saved replacements, credentials changes and confirmations must be planned for. The original data may contain customer information; use a private repository and authorized deployment, never publicly publish this archive without data-owner approval. This audit did not independently verify authorization or anonymize genuine data. A corrected source package is delivered, not a complete data-restored release.
