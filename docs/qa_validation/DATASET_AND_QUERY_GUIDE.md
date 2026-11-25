# TESPH-DSS Supabase verification guide

The application publishes to local SQLite. Its configured path is `runtime_data/active_transactions.db`; this checkout was using the bundled baseline. The separately stored refund-review database is not the actual-sales database. The audit published and read a disposable SQLite snapshot through the same writer. There is no Supabase application integration identified in the inspected repository. Existing remote tables, their contents, and their equivalence to SQLite need manual confirmation. SQL A01–A02 discover the remote objects accessible to your SQL Editor role.

The names below are a **defined staging contract for the generated CSVs**, independent of any existing Supabase tables. Use this contract if existing tables cannot be proven to contain the same data and line grain. A current app table bearing a similar name is insufficient evidence.

## Local package

Run `python qa/build_supabase_qa.py` with the project environment from the repository root to regenerate the package. Use the completed UUID directory under `.artifacts/supabase_qa/` containing `local_manifest.json`. The folder provides nine CSVs and a manifest with local results, SQLite column metadata, source and export SHA-256 digests, and the run ID. Use all files from one UUID directory. Check `LATEST_VALIDATED_RUN.txt` and the manifest rule version `completed-received-exact-provisional-v3`. Three-status packages that admitted Delivered are superseded. Files carry a shared run ID and consistent keyed pseudonyms for order, product, SKU and request IDs. The key is discarded. The package contains commercial quantities, dates and statuses and should stay in a client-authorized private project. Keep raw client workbooks, the complete SQLite database, credentials and raw identifiers out of the import and evidence screenshots.

| CSV/base table | Grain and purpose |
|---|---|
| `tesph_qa_source` | One canonical prepared order line. This is the **post-deduplication** comparison source. Raw-to-prepared reconciliation is performed locally on all workbooks. |
| `tesph_qa_actual` | One qualifying line read from the SQLite publication. Joins to source by `(run_id, line_id)`. |
| `tesph_qa_mapping` | One accepted product-to-analysis-SKU mapping with explicit identity provenance. |
| `tesph_qa_stock` | One stock workbook row with crosswalk status. A missing product token is normal for unresolved rows. |
| `tesph_qa_refunds` | One backend refund evidence line with the application review decision. Joins to distinct source order-and-product keys. This is not an independent recomputation of all approved refund semantics in PostgreSQL. |
| `tesph_qa_eligibility` | One evaluated historical product with an eligibility reason. |
| `tesph_qa_forecast` | One operational forecast day per eligible analysis SKU. |
| `tesph_qa_decisions` | One assessed analysis SKU with risk inputs, restock outputs and optional MCA fields. Join to mapping and forecasts on `(run_id, analysis_sku_token)`. |
| `tesph_qa_manifest` | One expected data-file count and digest per staged dataset. It omits its own digest to avoid self-reference. |

## Manual steps

1. Open the authorized Supabase project **SQL Editor** and run only A01 and A02 first. Save schema discovery output. If matching tables already exist, record their schema, keys and source/run identifiers and verify whether the contract matches. Otherwise use a new private staging schema.
2. For staging, review and run the setup block below **once** in the approved project. It only creates a new schema and empty QA tables and will fail if that schema name already exists. Leave this schema out of Data API exposed schemas. Keep grants restricted to authorized operators. The setup block is separate from the read-only verification SQL.
3. In **Table Editor**, select `tesph_qa_private` and import each CSV into its matching empty table using **Insert → Import Data from CSV**. Import source first, then actual, followed by mapping, stock, refunds, eligibility, forecast, decisions, and manifest. Headers already match the column names. Keep empty optional fields as SQL NULL. If any import is uncertain, run A03 before retrying. Do not append another batch to a successful import. [Supabase CSV import](https://supabase.com/docs/guides/database/import-data) · [Private schema and access](https://supabase.com/docs/guides/database/tables#schemas)
4. Compare file SHA-256 digests locally with `local_manifest.json` using `Get-FileHash -Algorithm SHA256`. Then run A03 and confirm eight PASS rows with one run ID, the same source SHA and rule version, and matching expected/imported counts. A03 compares run IDs and counts; C01 checks actual line content. A copied digest column alone does not verify the bytes uploaded.
5. Run A04, B01–B02, C01–C04, D01–D04, then E01–E07. Save the specified evidence and record exceptions in the validation report. If A03 fails, correct the staging selection before interpreting later queries.
6. For a repeat with newly generated identifiers, use a separately approved staging run and compare the aggregate counts, sums and exception results. Compare line IDs only within a package; tokens change across packages. Local repeated-upload idempotency is covered by the lifecycle tests.

### Manual staging setup only

Run this in Supabase only when you have chosen the private import route above. All queries in `SUPABASE_VERIFICATION.sql` are read-only.

```sql
BEGIN;
CREATE SCHEMA tesph_qa_private;
CREATE TABLE tesph_qa_private.tesph_qa_source (
    line_id bigint, order_token text, product_token text, seller_sku_token text, order_status text, order_date date, quantity numeric, order_returned_units numeric, historical_demand_units numeric, reported_decision text,
    run_id uuid NOT NULL, PRIMARY KEY (run_id, line_id)
);
CREATE TABLE tesph_qa_private.tesph_qa_actual (
    line_id bigint, sold_quantity numeric, sales_date date, order_token text, product_token text, seller_sku_token text, order_status text,
    run_id uuid NOT NULL, PRIMARY KEY (run_id, line_id),
    FOREIGN KEY (run_id, line_id) REFERENCES tesph_qa_private.tesph_qa_source (run_id, line_id)
);
CREATE TABLE tesph_qa_private.tesph_qa_mapping (
    product_token text, analysis_sku_token text NOT NULL, seller_sku_token text, identity_basis text,
    run_id uuid NOT NULL, PRIMARY KEY (run_id, product_token), UNIQUE (run_id, analysis_sku_token)
);
CREATE TABLE tesph_qa_private.tesph_qa_stock (
    stock_line_id bigint, product_token text, seller_sku_token text, stock_units numeric, snapshot_date date, match_status text,
    run_id uuid NOT NULL, PRIMARY KEY (run_id, stock_line_id)
);
CREATE TABLE tesph_qa_private.tesph_qa_refunds (
    refund_line_id bigint, request_token text, order_token text, product_token text, refund_status text, recorded_units numeric, review_decision text, review_reason text,
    run_id uuid NOT NULL, PRIMARY KEY (run_id, refund_line_id)
);
CREATE TABLE tesph_qa_private.tesph_qa_forecast (
    analysis_sku_token text, forecast_date date, forecast_units numeric,
    run_id uuid NOT NULL, PRIMARY KEY (run_id, analysis_sku_token, forecast_date)
);
CREATE TABLE tesph_qa_private.tesph_qa_eligibility (
    product_token text, analysis_sku_token text, eligibility_reason text, eligible boolean,
    run_id uuid NOT NULL, PRIMARY KEY (run_id, product_token)
);
CREATE TABLE tesph_qa_private.tesph_qa_decisions (
    analysis_sku_token text, forecast_units numeric, stock_units numeric, lead_days integer, target_units numeric, restock_units numeric, mca_score numeric, mca_rank integer,
    run_id uuid NOT NULL, PRIMARY KEY (run_id, analysis_sku_token)
);
CREATE TABLE tesph_qa_private.tesph_qa_manifest (
    dataset text, expected_rows bigint, file_sha256 text, source_sha256 text, rule_version text,
    run_id uuid NOT NULL, PRIMARY KEY (run_id, dataset)
);
REVOKE ALL ON SCHEMA tesph_qa_private FROM PUBLIC;
COMMIT;
```

## Query evidence checklist

The SQL file contains the executable text for every ID below. All 21 statements were exercised against these exports on local PostgreSQL 18.2 before handoff. Table names in the Inputs column omit the shared `tesph_qa_` prefix. Numeric expectations in this guide apply to the audited baseline and should be replaced by the local manifest figures when auditing a newer approved snapshot.

| ID | Inputs | Output and interpretation | Acceptance / failure criteria | Save |
|---|---|---|---|---|
| A01 | Catalog | Schema, relation and type of accessible candidates | Classify actual availability or provision staging; zero discovery results do not establish global absence | Screenshot |
| A02 | Catalog | Column types, nullability and key types | Compare staged names/types and keys to the contract; missing or incompatible fields block comparisons | CSV |
| A03 | Manifest and all eight data tables | Count and run/digest provenance per dataset | Eight PASS rows under one expected run and source SHA; extra runs/mismatches fail | CSV and screenshot |
| A04 | Source, actual | Two rows of counts, grain, missing keys/SKUs, date and quantity checks | Unique line count equals total, zero invalid critical keys, missing dates or invalid actual quantities; record missing SKU and prepared-only anomalies separately | CSV |
| B01 | Source | Status/decision counts and units | Totals reconcile to A04 and approved status evidence; verify Delivered remains excluded and review unknown statuses without reclassifying them | CSV |
| B02 | Source | Independently derived decision vs ETL label | Zero mismatches; unresolved rows remain disclosed | Screenshot |
| C01 | Source, actual | Missing, extra or unequal sales-line exceptions | Zero rows; any row is a failed reconciliation | Screenshot |
| C02 | Source, actual | Duplicate run/line keys | Zero rows. This checks staging keys, while exact raw duplicates were verified locally | Screenshot |
| C03 | Source | Repeated business identity and overlapping status summary | Baseline has 21 repeated prepared order-product-date groups, each verified as retained by ETL; zero conflicting status groups/orders. Repeated IDs alone are not defects | CSV |
| C04 | Actual | Per-status and grand-total distinct orders and quantities | 196,013 lines, 113,871 orders, 637,356 units overall. Distinct orders should use the grand total | Screenshot |
| D01 | Source, actual | Distinct products/references; products with/without qualifying sales | All source products accounted for; 2,116 total keys, 2,069 with and 47 without qualifying sales | CSV |
| D02 | Actual | Sold units and lines per tokenized seller SKU | Sum matches C04 including missing-SKU group; do not infer a seller SKU for those rows | CSV |
| D03 | Mapping | Duplicate/missing/inconsistent accepted identities | Zero rows; seller and internal provenance must match their source evidence | Screenshot |
| D04 | Source | Source SKU reused across products | Document review population; verify against D03 so reused IDs never pass as multiple accepted analysis mappings | CSV |
| E01 | Source, refunds | Grouped refund decisions, units and unmatched order-product identifiers | 3,705 lines. Baseline 2,134 counted / 1,523 not counted / 48 unresolved; 7,451 counted units. Review unmatched or unresolved independently | CSV |
| E02 | Stock, actual | Snapshot coverage and post-snapshot sales | Baseline 1,980 stock rows, dated September 9; zero post-snapshot lines or units | Screenshot |
| E03 | Eligibility, forecast | Eligibility reasons, forecast products, day coverage, positive forecasts | Baseline 480 outputs, 7 days per product, 0 positive forecasts, no invalid day counts. Compare reason counts to manifest | CSV |
| E04 | Forecast, decisions | Forecast/risk demand and target/restock exceptions | Zero rows. Review any missing matched output or arithmetic difference | Screenshot |
| E05 | Source, actual | Monthly units and count of differing product-months | Baseline zero differences. In another dataset separately reconcile approved returned-demand exceptions; investigate unexplained differences | CSV |
| E06 | Forecast, eligibility, mapping | Forecasts without eligibility, eligible without output, and missing accepted mapping | All three counters zero | Screenshot |
| E07 | Decisions | Rank coverage, null-pair consistency, and restock summary | 480 decisions, 462 distinct ranks, consistent score/rank availability and zero positive restock for the baseline | Screenshot |

Monetary fields and buyer details are outside the stage contract. The original Return/Refund handoff and historic orders remain the local evidence for verifying source-level decisions. Supabase results are about imported staging contents, not a claim that the application runs against Supabase.
