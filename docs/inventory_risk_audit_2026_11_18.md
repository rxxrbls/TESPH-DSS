# Inventory Risk and product-search audit

The screenshots show Inventory Risk, including the all-category and Toys-filtered
views. No new inventory CSV was attached to this request, so validation uses fresh
browser downloads and the original supplied stock workbook.

## Numerical findings

All **14 assessed SKUs** reconcile to the stock workbook and saved seven-day
forecasts. The displayed **10,000** units for SKU **1102351352** are present in
the original workbook; the other same-named rows have different SKUs and stock
quantities. They are not duplicate copies of the same stock pool. The Toys filter
correctly contains **two** assessed SKUs.

All 14 selected forecasts are zero, so the existing dated comparison has:
0 high/critical, 0 medium, 0 low, and 14 **No Forecast Demand** results. Days of
inventory are undefined at zero daily demand; they must not be interpreted as
zero days of supply or proof of safety. Source stock, summed forecasts, daily
demand, stock gaps, risk indices and downloaded rows were reconciled by SKU.

The stock snapshot is **September 9, 2026**, whereas the forecast is **April 25–May
1, 2026**. These mismatched dates cannot establish current operational risk.
The page and CSV now expose both dates, with an explicit historical-comparison
notice. Current operational use requires aligned sales and stock evidence.

## Corrections

- Missing stock now takes precedence over zero forecast demand when classifying
  an item. Unknown stock produces **Insufficient Stock Data**, not **No Forecast
  Demand**. The 14 rows in these screenshots all have stock evidence, so their
  calculations are unchanged. Regression coverage includes both missing and
  known-zero stock at zero forecast demand.
- Product rows and downloads include SKUs; the CSV retains the numerical risk
  fields, supplier lead-time evidence and input dates.
- **No Demand Yet / No sales expected soon** is replaced with **No Forecast
  Demand / Zero predicted units in this period**. A zero model estimate is not a
  guarantee of no future sales.
- Inventory Risk searches all historical product variations. An unassessed
  selection shows its eligibility reason and matching uploaded stock evidence;
  it never borrows another variation's risk merely because the product names
  match. No stock pools are merged or invented. A sales-history page link is
  available for further inspection; replay forecasts do not enter inventory risk.
- Product suggestions also work on Sales Performance, Restock Recommendations
  and Product Priorities. The latter two suggest the records available in their
  assessed outputs. Existing category/status filters still apply.
- Dropdowns use the same fixed-height overlay as Sales Forecast. Apply/Reset
  semantics are preserved, and selecting an identifier keeps separate SKUs apart.

## Verification

`qa/audit_inventory_risk.py` checks the original stock workbook, forecast totals,
risk arithmetic and fresh CSV by SKU. `qa/audit_backend_refinement.py` reconciles
sales, forecasts, inventory, replenishment, refund evidence, MCA and five browser
downloads. All six analytical pages passed browser acceptance. The dedicated
search browser check exercises all four new integrations, selection, stable
layout, Apply/Reset, unassessed products and the dated inventory export.
The full regression suite passed **528 tests**; seven focused checks passed
after the final exact-variation selection change. Selecting the cover-with-handle
variation exports exactly SKU **11035412**, rather than the three similarly named
microwave-cover rows. Sales filtering and Reset also passed their browser audit.

The local ignored `inventory-search-*` artifacts contain test/browser evidence.
Historical input limitations remain explicit; no positive forecast or high-risk
classification was fabricated to make the defense demonstration appear fuller.
