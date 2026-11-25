# April–September 2026 evidence gap

The supplied order history ends on **April 24, 2026**. The last qualifying sale under the provisional two-status rule is dated **April 21**. The **138 calendar days from April 25 through September 9, inclusive**, have no supplied order-creation records. This is an observation gap. The September workbook records one stock balance and cannot identify what happened during those days.

## Source evidence

`python qa/analyze_apr_sep_gap.py` verifies the protected run hashes, inspects every supplied 2026 order workbook, and compares aggregate dates, inventory mapping and refund evidence. The archived [source inspection](IMPLEMENTATION_AUDIT.md) covers all 84 order workbooks and the two duplicates excluded from the governed 226,203 rows.

| 2026 Orders workbook | Lines | First through last creation date | Rows in gap |
| --- | ---: | --- | ---: |
| January | 71 | Jan 20–31 | 0 |
| February | 123 | Feb 1–28 | 0 |
| March | 28 | Mar 3–16 | 0 |
| April | 86 | Apr 14–24 | 0 |

The missing interval comprises Apr 25–30, all of May through August, and Sep 1–9. The availability statement applies to supplied files. The absence of an export does not establish the shop's sales, closures, or returns.

| Input | Classification | Evidence and use |
| --- | --- | --- |
| Original Shopee Orders | VERIFIED | `raw_data/2026/Order.all.*2026.xlsx`; dates above are order-creation dates. |
| Canonical sales qualification, dates and historical series | DERIVED | `final_outputs/prepared_transactions.csv`, then the provisional Completed and exact Order Received projection. The audited totals are 196,013 lines and 637,356 gross units. |
| Stock quantities recorded for September 9 | VERIFIED | `raw_data/current_stock/shopee_current_stock_raw_2026-09-09.xlsx` has 1,980 rows and is byte-identical to the supplied stock workbook. `current_stock_inventory_2026-09-09.csv` is a same-date derivative, so there is one observed snapshot. |
| Stock availability semantics or time of day | UNAVAILABLE | The date is documented. The export filename and workbook do not establish whether units are net sellable or whether the balance is beginning-of-day, end-of-day or intraday. |
| April opening balance or any other stock snapshot in the gap | UNAVAILABLE | No April 24 closing or April 25 opening stock ledger was supplied. No independent month-end stock checkpoints were supplied. |
| Receipts, inbound stock, transfers, adjustments, shrinkage or other outflows | UNAVAILABLE | No movement ledger or supplier deliveries tied to the order interval and variations was supplied. Earlier cancelled orders are order evidence and do not establish inventory movements. |
| Refund request and refund-order evidence | VERIFIED for supplied historical handoff | The 3,705-line backend handoff contains zero gap records on order creation, return creation, refund completion or return delivery completion dates. Its newest return creation is April 22. A refund or delivery record alone cannot establish a return to sellable stock. |
| Product/variation crosswalk | DERIVED from verified identifiers | Existing uniqueness, stock and conflict gates accept 1,092 rows. There are 65 exact SKU methods and 1,027 normalized product-and-variation methods. By analysis-ID provenance, 67 use a recorded seller SKU and 1,025 use internal identities. |
| Scenario timing, sellability and movements | ASSUMED | The demonstration treats September 9 as end of day and its recorded units as available for the scenario. Receipts, sellable returns and other movements are set to zero for this scenario only. |
| April opening stock for simulation | DERIVED from ASSUMED inputs | Ending units plus generated sales under the zero-movement assumption. It has no independent historical verification. |

The crosswalk leaves **834 unmatched** and **54 in review**. Ninety workbook rows have reused Seller SKUs across those statuses. Blank source references, repeated name pairs, conflicting historical SKU values, and multiple plausible matches are retained in the private audit. A blank reference is admissible only when the existing stock verification produces a unique internal identity. Zero workbook rows failed the existing numerical stock check.

The **480 official forecast-eligible identities** are a subset of the 2,116 historical identities. Of the rest, 1,024 have no accepted stock link, 610 fall outside the selected Top 3 category scope, and two have insufficient history for training and holdout. Stock reconciliation starts with verified links and does not imply forecast eligibility.

## Inventory conservation

`Ending Stock = Beginning Stock + Receipts + Sellable Returns + Positive Adjustments − Sales − Other Outflows`

The equation has multiple unknowns for each variation. A ledger that fixes ending stock and derives opening stock from modeled sales can be checked line by line for consistency. Independent reconstruction of historical sales would require an observed opening balance and movements at the same SKU grain, or direct order exports covering all 138 days. The TA-directed exercise uses the conditional interpretation. See [Scenario construction and replay](TA_SYNTHETIC_STOCK_SCENARIO.md).
