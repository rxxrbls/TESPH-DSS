# TESPH-DSS implementation audit
**November 22, 2026 · TESPH_DSS working tree based on ed913a0**

Scope covers the supplied order workbooks, governed baseline, dated stock export, return/refund handoff, local runtime publication, successful upload and retry tests, analytical calculations, and the six analysis pages. PASS below means verified locally within the stated scope. Supabase is tracked separately.

The user's earlier screenshot supplied the six-row acceptance checklist and its preliminary statuses. The rows below follow that checklist in order. Each current status is based on this audit's source, code, SQLite readback, or test evidence.

| Sir Manalang requirement | Status | Verification evidence |
|---|---|---|
| 1. Inspect actual client data | **PASS** | Fresh scan of all 84 available Shopee Orders workbooks (226,205 rows, 60 source fields), all 1,980 stock rows, and all 3,705 refund-handoff lines. All 60 shared order fields reconcile after normalization and exact deduplication. The 72 original monthly refund files are not individually available except the empty May 2020 export. |
| 2. Preserve original sources | **PASS** | Hashes before and after the full-source scan match for 87 inputs. The staging builder separately hashes tracked source and governed files around publication and checks all nine protected LFS files against their stored SHA-256; 97 tracked source and governed files matched before and after publication. Git has no tracked source/baseline differences. A regression test confirms SQLite publication refuses the baseline as a destination and the digest remains unchanged. |
| 3. Separate actual-sales table | **PASS** | Fresh, disposable SQLite publication. Physical `actual_sales_lines` stores one qualifying line as `source_rowid INTEGER PRIMARY KEY`, `sold_quantity REAL NOT NULL CHECK(sold_quantity > 0)`, `sales_date TEXT NOT NULL`. View `processed_sales` joins it to the canonical prepared row in the same immutable snapshot and exposes 79 columns. Readback verified 196,013 lines, 113,871 distinct orders and 195,995 distinct order–product pairs. Uploaded snapshots publish atomically. An older local snapshot derives the current projection in memory and refreshes its SQLite view once during the next valid equivalent upload, preserving canonical rows. Retried or renamed equivalent uploads are covered by lifecycle tests. |
| 4. Derive qualifying sales | **PASS** | Independently reconciled 226,205 raw → 226,203 prepared → 196,013 qualifying lines and 637,356 units. Quantity, dates, order identity, product identity, recorded source SKU and status all agree on readback. The baseline has 21 repeated order–product–date groups, zero overlapping statuses within those groups, and zero orders with mixed statuses. Distinct line payloads retain their grain. |
| 5. Integrate ETL and downstream | **PASS** | SQLite publication, processed-sales display, source-based analytics and forecasts traced. The fresh downstream run reproduced mapping, daily forecasting, risk, restock and MCA results from the same baseline. Details below. |
| 6. Validate results | **PASS** | Full SQLite line-by-line checks and 693,257 product-day history comparisons. Reconciled 480 forecast/risk/restock products, 462 MCA scores and all target/restock quantities. Relevant local regressions passed. Remote Supabase evidence remains **NOT VERIFIED**. |

## Integrity and actual sales

- The baseline SHA-256 is `53000638b7a3a80d549d0b6214b8d770281ddc1ff1777830f22f5a584810b717`. It matches the Git LFS OID and actual file bytes. Hash claims apply to supplied copies and the governed repository baseline. The audit has no earlier client-side checksum for proving provenance before handoff.
- The raw-to-prepared comparison shows two exact duplicates and zero unexplained source/ETL deltas. All 226,203 prepared order lines have a date and recorded order ID. All recorded order quantities are parseable, positive and finite. The handoff-backend refund comparison covers 34 shared fields and identifies one product-name whitespace difference.
- The project-requested provisional rule qualifies only exact Completed and Order Received after trim and case normalization. Delivered and other non-sale statuses are excluded, alongside received-with-deadline. All 19 Delivered lines remain in prepared data. Technical Adviser confirmation is pending. Recognized statuses require a valid date and positive finite quantity. Unknown statuses remain unresolved. There are no separate Returned or Refunded values in the baseline Order Status field. Recorded returned units and refund requests are treated under their existing distinct policies.
- Sales dates use canonical Shopee order creation date as a historical demand date. Recorded buyer-payment totals are descriptive proxies. The status history at each cutoff is unavailable, so rolling splits and replay use retrospective export-observed status and may have look-ahead leakage. Order IDs repeat across legitimate item lines. The source provides no stable universal line ID. The SQLite key is snapshot-local and the audit joins on run plus line ID, never order ID alone.
- The checkout had no published active transaction DB at inspection. The normal application path is `runtime_data/active_transactions.db`. The audit used an isolated full-size SQLite publication and exercised the production writer/reader. The original baseline, separate refund review DB and local app runtime were left intact.

## Dependency trace and numerical checks

| Module | Actual input path and evidence |
|---|---|
| Upload & Manage Data | `etl_streamlit` → runtime snapshot publishing → `actual_sales_lines` and `processed_sales` projection. `get_processed_sales` uses the matching persisted projection or the same in-memory derivation for a bundled/older snapshot. |
| Dashboard and Sales Performance | Active prepared rows → shared recognized-quantity rule in `prepare_transactions` → descriptive metrics and charts. The sales projection and analytical qualifying quantity agree line by line. Recorded return flags and returned quantities are accounted for separately and cannot admit any line into gross demand. |
| Sales Forecasting | Prepared analytics gross demand → `prepare_sku_history` → approved Top 3/category and SKU eligibility/model pipeline. Verified history rows by exact product/day and reconciled 3,360 forecast rows. |
| Current Inventory | The dated 1,980-row September 9, 2026 workbook is the stock authority. Crosswalk yielded 1,092 candidates, 834 unmatched, 54 review. The 1,092 accepted identities are unique in both directions and include 1,025 internal IDs linked by verified variation. The sales table retains missing source SKUs on 195,331 qualifying lines. |
| Risk and Restock | Forecast totals by SKU join one accepted stock identity. Verified every risk demand and configured target/safety/restock quantity. No sales postdate stock; the April 25–May 1 forecasts and September snapshot are historical comparisons. The system does not retrospectively deduct historical sales from that stock. |
| Priorities and Refunds | Existing refund request review matches order/product/variation, applies recorded coverage and gates the published criteria. 2,134 counted lines (7,451 recorded refunded units), 1,523 rejected/cancelled, 48 unresolved. The order-line return field has 223 units on the demand basis and is distinct from request evidence. All 462 score sums reconcile; 18 assessed products lack complete MCA evidence. |

The analytics modules use the shared per-line derivation from active prepared transactions. They do not separately query SQLite's processed-sales view. This allows the same calculations to operate for an upload or immutable baseline, and their quantities were independently compared to the persisted projection.

## Confirmed defects and fixes

1. A conflicting return flag could restore a line to gross demand, including unknown or missing statuses. Demand and buyer-payment qualification now depend on the same valid two-status quantity as the SQLite projection. Tests cover excluded, missing and zero-quantity cases, valid sales with returns and forecast pricing. Delivered exclusion reduces the earlier run by 19 lines and 19 units.
2. The SQLite writer accepted arbitrary destination paths. It now rejects protected input paths before creating or replacing a database, including explicit baseline paths and source file formats. Normal publication and retry behavior still pass.
3. The first staging export serialized optional integer ranks as decimals. The exporter now preserves nullable integer CSV values so typed PostgreSQL imports accept them. The new version supersedes all older three-status CSVs and their manifests.

## Page-specific analysis filters

| Page | Status | Verified behavior |
|---|---|---|
| Dashboard | **PASS** | Date and category intersection, no-results message, reset to unfiltered KPIs. Stock results retain snapshot dates. |
| Sales Performance | **PASS** | Date/category/product controls and sales status; zero-sales selection and reset tested. Exact product selection uses the existing product key. |
| Sales Forecasting | **PASS** | Category/product search and supported eligibility options; exclusion table responds, excluded selection hides eligible-only overview, reset restores both fixture rows. |
| Inventory Risk | **PASS** | Exact SKU is intersected with risk level and category; incompatible selections show zero matches and reset restores all fixture products. |
| Restock Recommendations | **PASS** | Category, SKU and recommendation selectors scope KPI counts, table and CSV; status and reset exercised. |
| Product Prioritization | **PASS** | Category and level scope visible rows, details and exports; selected fixture retained original rank and score and the source ranking frame was unchanged. |

The revised branch passed the six-page controlled AppTest interaction regression. The earlier three-status client-record walkthrough is historical evidence. Fresh full-data calculations verified 480 eligible forecasts, all with zero projected units, and 462 MCA rankings under the provisional rule. Public deployment and manual Supabase rendering/results are **NOT VERIFIED**.

## Evidence inventory

The separate [zero-forecast investigation](ZERO_FORECAST_ROOT_CAUSE.md) independently reconciles the 480 daily histories and selected model outputs. The same source snapshot and forecast cutoff still yield zero projected units after adding calendar validation.

- Local source profiler and aggregate outputs under ignored `.artifacts/client_data_audit/`; no raw buyer records in audit output.
- Private CSV package and `local_manifest.json` under ignored `.artifacts/supabase_qa/<run-id>/`.
- The revised focused suite passed 128 tests, including the two-status rule, six-page filter/reset interactions and a stale-view upload followed by an idempotent retry. One date-format warning occurred in the deliberately invalid-date fixture. The full local package independently reconciles the revised SQLite and downstream outputs.
- All 21 verification statements ran in read-only transactions on isolated local PostgreSQL 18.2. Eight staged counts matched the manifest, four exception queries returned no rows, and all checked join/aggregation counters were zero. This is a local PostgreSQL rehearsal, not remote evidence.
- Use the manifest for the newest local run with rule version `completed-received-exact-provisional-v3`; earlier three-status runs are superseded. [TA decisions](TA_APPROVAL_PENDING.md).
- [Supabase verification procedure](DATASET_AND_QUERY_GUIDE.md) and [read-only SQL](SUPABASE_VERIFICATION.sql).
