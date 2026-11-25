# Forecast search, coverage, and historical replay

The Sales Forecast search now suggests exact product variations from all uploaded
sales history. Matching is case-insensitive: a single letter matches the beginning of the
product name, while longer queries match words anywhere in the product/variation
label (including `1 dozen`). Search spans all categories. Suggestions filter
locally; a short debounce synchronizes draft text so stale overview totals are
not mistaken for a selected product result. Choosing a suggestion selects its
exact variation. The dropdown overlays a fixed-height slot without stretching
the filter row. Arrow keys, Enter, Escape, and Reset are supported.
No additional dependency is required.

## What explains the zero baseline

The active dataset contains 2,116 historical product variations. The persisted
eligibility report has 2,049 missing accepted SKU mappings, 53 outside the
configured top-three category scope, and 14 eligible inventory-linked SKUs.
The current-stock review has 1,712 missing seller SKUs, 111 missing/duplicate
product keys, 90 reused SKUs, and 67 accepted exact catalog matches.

The top-three categories remain Kitchenware, Toys, and Electronics & Accessories.
Their last positive recorded gross-demand dates are March 15, March 13, and
March 7, 2026, respectively. Thus broadening identity coverage alone does not
establish positive demand near the full export cutoff, April 24, 2026.
The 14 mapped SKUs last recorded positive demand on March 13, 2026.
No forecast has been forced positive and no source SKU has been invented.

## New sales-history view

Selecting a suggestion shows actual daily demand and the exact variation's
sales-history estimate, including why it is excluded from inventory forecasting.
It uses the existing moving-average, exponential-smoothing, and linear-regression
models, nested temporal tuning, seven-day horizon, model-selection criteria,
minimum history, and top-three category rules. A product key identifies the
series; it is never presented or persisted as a seller SKU. The numerical helpers'
legacy SKU grouping name is adapted privately and renamed in every returned table.

The new view does not write inventory forecasts, MCA, risk, or replenishment.
Those operational calculations still require a valid stock/SKU mapping.
Generate recalculates the selected sales-history estimate; Reset clears the
selection and replay date and returns to the inventory-linked overview.
No-match text now reports an unavailable match instead of displaying zero demand.

Historical replay is explicit. Choose an earlier history cutoff to train and
validate using only data at or before that date. The same cutoff excludes later
sales from price estimation and category selection. The default remains the
full export cutoff, not the selected product's last sale. Missing calendar days
within the supplied history retain the existing zero-demand convention.
Zero forecasts and insufficient-history/category exclusions remain visible.

## Defense walkthrough

1. Open Sales Forecast and type `f`. Suggestions appear immediately and narrow
   as you type. Choose a product variation to inspect its actual history.
2. For a verified active-period example, search
   `12 Pcs 1 Dozen Stainless Steel Spoon And Fork` and select **1 dozen spoon**.
   Its product key in the exported report is
   `prd_fe7793659394176fbc356f20e00cc325cc0c4ae92b9751c6148b29e8fdb20d93`.
3. Set **History cutoff (historical replay)** to **January 31, 2024**.
   Actual gross demand in the preceding 28 days is **306 units**. The model
   selects linear regression and estimates **17.64235538585512 units** for
   **February 1–7, 2024**. These are real calculations from the uploaded history,
   not current-demand claims or synthetic demonstration values.
4. Export the sales-history forecast and validation observations for review.
   Keep the historical-replay label visible when presenting.

To support current operational decisions, the team still needs newer actual
sales and verified seller-SKU/stock identities. Historical replay does not fill
those evidence gaps or change the approved inventory eligibility rules.

## Verification

- Numerical tests cover positive demand, zero demand, insufficient history,
  category exclusions, variation identity, missing seller SKUs, full-export
  cutoff, independent metric arithmetic, and exclusion of future sales/prices.
- Browser checks cover prefix narrowing (92 `f` matches to 18 `food storage`
  matches), selection, Generate, Reset, historical replay, and CSV reconciliation.
- Saved operational forecasts, risk, MCA, and replenishment are identical before
  and after sales-history exploration and regeneration.
- Full regression and connected-page acceptance results are recorded in the
  local ignored `.artifacts/refinement/product-search-*` evidence files.
- The complete suite passed **525 tests**, followed by **22 focused page and
  numerical checks** after the final interaction changes. All six analytical
  pages passed browser acceptance.

## Search layout follow-up

Browser checks reproduce the reported screenshots: the Generate button stays
within 3 pixels of its original vertical position while suggestions are open;
`1 dozen` and the longer spoon name find the expected variations; the Electronics
overview filter does not hide Kitchenware search results. Unselected draft text
shows a selection prompt rather than unrelated zero KPIs. The forecast numerical
logic is unchanged.
