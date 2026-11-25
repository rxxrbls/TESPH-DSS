# Preliminary technical validation report

**Project:** TESPH-DSS
**Date:** November 22, 2026
**Build:** Local TESPH_DSS working tree based on ed913a0
**Validation state:** Local checks performed. Supabase project confirmation pending.

## Objective and scope

Determine whether the system preserves supplied records and publishes a source-backed actual-sales dataset, whether downstream modules consume equivalent sales facts and verified stock identities, and whether filters restrict display results while preserving approved decision rules. The validation envelope includes the supplied historical baseline and private staging exports. It excludes unavailable original refund exports and operational decisions made with newer client records.

## Architecture and test method

The order ETL produces the immutable prepared baseline and publishes active transactions to a separate SQLite snapshot. This snapshot holds `actual_sales_lines` and the joined `processed_sales` view. Its sales-line primary key refers to a prepared row within that publication. Dashboard, Sales Performance and Forecasting use the same qualifying quantity derivation from active prepared rows. Current Inventory is a separate dated stock source. Forecasts flow into stock risk and restock. The MCA pipeline also consumes independently reviewed return/refund evidence.

The audit scanned the supplied order files, compared normalized shared fields with the governed baseline, hashed protected inputs around processing, published a disposable full runtime snapshot, compared row quantities and identifiers, reconciled demand by product and day, and reran the downstream pipeline. Automated Streamlit fixtures exercised page interactions. The package records a single common run ID and source digest for PostgreSQL comparison.

## Evidence and acceptance

| Acceptance requirement | Local status | Result |
|---|---|---|
| Inspect client data | PASS | 84 order workbooks, 1,980 stock records, 3,705 refund-handoff lines |
| Preserve supplied files | PASS | Protected hashes stable, governed CSV matches its LFS digest, writer guard tested |
| Separate actual-sales relation | PASS | SQLite physical fact table and 79-column view; full-size readback |
| Status and quantity derivation | PASS | No unexplained row differences; exact criteria and breakdown below |
| Downstream integration | PASS | Verified mapping, daily demand inputs, model eligibility, risk, restock and MCA joins |
| Final calculations and reruns | PASS | Full local recalculation and upload retry regressions, with defined historical scope |
| Six-page filters and reset | PASS | Automated interaction checks; original MCA rank and score preserved |
| Remote schema and matching data | NOT VERIFIED | Awaiting Supabase discovery and authorized import or equivalence evidence |
| Remote query evidence | NOT VERIFIED | Awaiting SQL Editor execution and retained screenshots/CSV |

### Source-to-processed reconciliation

| Classification | Lines | Units |
|---|---:|---:|
| Raw Shopee Orders | 226,205 | Refer to local source profile |
| Exact redundant records removed | 2 | Recorded once in prepared data |
| Prepared total | 226,203 | Entire canonical population |
| Included: Completed | 191,127 | 624,139 |
| Included: exact Order Received | 4,886 | 13,217 |
| **Processed total** | **196,013** | **637,356** |
| Excluded: Delivered | 19 | 19 |
| Excluded: Cancelled | 30,128 | 102,790 |
| Excluded: Shipping and To ship | 24 | 25 |
| Excluded: received with open return/refund deadline | 19 | 19 |
| Excluded: invalid sale date/quantity; unresolved statuses | 0 | 0 |

All 226,203 prepared lines have one decision. There are 113,871 distinct qualifying orders and 195,995 distinct qualifying order/product pairs. Twenty-one repeated prepared order-product-date groups are retained after exact deduplication. They contain no overlapping statuses. Source identifiers remain separate from analysis identities; 195,331 processed lines lack a recorded seller SKU. The historical refund request results supplement the gross sales totals and must not be deducted twice.

### Inventory-linked results

| Measure | Locally verified |
|---|---:|
| Identified stock variations with accepted mapping | 1,092 |
| Verified internal identities where source seller SKU is blank | 1,025 |
| Forecast eligibility | 480 of 2,116 historical product keys |
| Excluded: missing mapping / outside Top 3 / insufficient history | 1,024 / 610 / 2 |
| Forecast rows / verified historical daily inputs | 3,360 / 693,257 |
| Positive forecast products / total modelled 7-day units | 0 / 0 |
| Risk and restock rows / positive restock products | 480 each / 0 |
| MCA ranks | 462 |
| Refund request lines counted / not counted / unresolved | 2,134 / 1,523 / 48 |
| Counted refund quantity under the approved review | 7,451 units |

Historical pre-fix reference was 14 forecast products under seller-SKU-only matching. The current increase to 480 reflects verified stock identities. The provisional two-status revision excludes 19 Delivered lines and 19 units without changing the 480 eligible product count. The earlier positive forecast disappears on the revised inputs. The approved forecast model and weights are unchanged; revised inputs may change individual MCA ranks. Stock is September 9, 2026 and the forecast window is April 25–May 1, 2026. No sales follow the stock snapshot in this data. New aligned source dates, and confirmed rules for post-snapshot stock adjustments or new order statuses, are required before drawing current purchasing conclusions.

### Automated validation and corrections

The revised focused suite passed 128 tests covering two-status eligibility, all six filter/reset interactions, refunds, guarded writes, and ETL retries. The full client-data SQLite experiment checked the revised sales facts line by line, and the local analytical run verified the forecast, risk and MCA outputs. The SQLite destination guard protects inputs, and only a qualifying two-status line can contribute to gross sales or gross demand. A return flag never changes that gate. The baseline remained byte-for-byte unchanged. The export preserves integer CSV fields, uses a run-local pseudonym key, and omits identifying and monetary fields. Refer to the [implementation audit](IMPLEMENTATION_AUDIT.md) for code paths and per-page filter evidence.

## Local PostgreSQL rehearsal

All nine CSVs from a single audited run imported into a loopback-only PostgreSQL 18.2 database. The 21 queries ran in read-only transactions. A03 returned eight matching data-table counts. C01 and C02 returned no line reconciliation or duplicate-key exceptions. D03 returned no invalid accepted identities. E04 returned no forecast/risk/restock arithmetic exceptions. E01 found zero unmatched refund order/product references, E05 recorded zero product-month quantity differences, and E06 found zero forecast/eligibility/mapping join exceptions.

## Supabase manual evidence form

Use the [staging guide](DATASET_AND_QUERY_GUIDE.md) and execute the [read-only SQL](SUPABASE_VERIFICATION.sql) by ID. Save evidence privately. No project connection or remote modification was performed during this audit.

| Query IDs | Evidence to attach | Actual Supabase result | Interpretation / disposition |
|---|---|---|---|
| A01–A02 | Schema discovery and keys | Pending | Record whether any existing app data is authoritative or staging is needed |
| A03–A04 | Manifest counts, run ID, dates and critical fields | Pending | Upload run ID: ____ · Source SHA: ____ |
| B01–B02 | Status totals and independent classifications | Pending | Mismatch or unresolved counts: ____ |
| C01–C04 | Exceptions, duplicate and grain checks, sold units | Pending | Actual lines ____ / orders ____ / sold units ____ |
| D01–D04 | Coverage, missing or conflicting SKU evidence | Pending | Accepted-key exceptions ____ |
| E01–E02 | Refund dispositions and dated stock checks | Pending | Unresolved ____ / post-stock sales ____ |
| E03–E07 | Eligibility, forecast totals, decision exceptions and ranks | Pending | Forecast products ____ / decision exceptions ____ / MCA rows ____ |

**Reviewer / date:** ____
**Private evidence folder or screenshot references:** ____
**Discrepancies and follow-up decisions:** ____

## Conclusion

The [zero-forecast investigation](ZERO_FORECAST_ROOT_CAUSE.md) found no recorded qualifying sales among the 480 eligible products in the final 30 days and no positive demand in the selected holdout observations. Independent numerical checks reproduced the same forecast and downstream totals after the calendar safeguards. The validated package remains the comparison baseline.

The supplied datasets support the local sales, forecasting and integration findings above. The two-status rule is a review-branch proposal pending Technical Adviser confirmation. Source exports lack cutoff-level status history, so the historical forecasts cannot establish point-in-time accuracy. [TA decisions](TA_APPROVAL_PENDING.md). The same validation cannot yet be attributed to the Supabase project. Complete schema discovery, verify or import the same run, and attach the actual SQL results before marking remote acceptance complete.
