# Upload and Manage Data audit - November 17, 2026

The screenshot's sales date range (May 22, 2020 through April 24, 2026), 133,586 distinct orders across all statuses, and 2,116 product/variation identities match the saved prepared transactions. Stock Ready refers to the active validated stock snapshot, not a claim that every source SKU is eligible for forecasting.

## Findings and fixes

- Return/refund availability depended on a browser-session filename flag. A fresh login incorrectly showed Not Uploaded despite persisted evidence. It now reads the saved review database.
- The old return total summed an MCA subset. The page now separates 2,839 uploaded distinct return/refund requests from 7,451 counted refunded units within the confirmed assessment. Counts use the full request review, not the 14 forecast-eligible SKUs.
- The current evidence has 48 unresolved source-status/dispute lines. These are excluded from counted units and correctly produce Needs Review. No replacement status or assumed refund amount has been invented.
- A missing/incomplete or invalidated request review cannot claim Ready or show an unsupported zero. Verified empty evidence remains distinguishable from absent evidence.
- Return/Refund Validation Details now provides a downloadable line-level review, including the reason for each decision. It explains unresolved lines. Counts refresh immediately after successful validation and persist across sessions.
- Sales upload identity includes a content hash, so a changed file with the same filename and byte count is not skipped while processing other datasets. Refund selection identity also uses content hashes.
- Registering routes before the login gate preserves the upload page when an authenticated browser refreshes. Data loading and protected page execution remain behind authentication.
- Automated tests isolate the default refund-review database from local operational data, preventing fixture reviews from reading or overwriting the user's evidence.

## Validation

The supplied refund CSV was revalidated in the actual app using the previously documented coverage. All six analytical pages and their downloads passed the existing browser checks. Independent backend reconciliation passed for source sales, forecast metrics, stock, replenishment, return-rate numerators/denominators, MCA scores and downloaded tables. Upload-specific tests cover persistent counts, unresolved/missing/invalidated/empty evidence, same-size changed uploads, confirmation gates and stock validation.

The browser acceptance script checks two independent login sessions, reloads, the displayed counts and the request-review CSV. Local credentials, SQLite files, downloaded reviews and screenshots remain excluded from Git.

## Remaining source-data work

Open Upload & Manage Data > Return/Refund Validation Details > Download return/refund request review. Filter Review Decision to Unresolved: 48 lines currently have the reason Unresolved source status/dispute. Check those requests in the seller's source records. Upload corrected/latest evidence and reconfirm its actual coverage when outcomes are known. Do not mark them refunded solely to remove the warning. No sales or stock re-upload is needed for these code fixes.

The 7,451 units are a count under the selected historical assessment, not a peso refund amount or a guarantee that all uploaded requests were refunded. Product totals are variation-level identities. The preserved confirmed dates are assessment orders May 22, 2020-April 24, 2026; requests May 1, 2020-April 24, 2026; documented export dates October 15-16, 2026.

Final validation: the full regression run passed 511 tests; after the final routing and saved-date adjustments, 26 focused authentication/upload checks and 20 focused coverage/upload checks passed. Browser tests verified two independent sessions, refresh persistence, exact counts and review downloads. Saved assessment/request/export dates now populate a fresh form without silently confirming coverage.
