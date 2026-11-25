# TESPH-DSS limitations and final audit handoff

Compiled from this conversation on November 18, 2026. This document distinguishes remaining data/method limitations from defects already fixed. Figures below describe the supplied local historical dataset, not the whole live business.

## What can be claimed

The tested calculations reconcile to the supplied files and the configured methodology. The system can demonstrate ingestion, descriptive analytics, historical forecasting, mapped-stock comparisons, MCA, and review-only replenishment. Passing tests does not prove that every possible input is correct or establish future predictive accuracy.

## Remaining limitations

| Area | Limitation and its practical meaning | Action needed |
|---|---|---|
| Sales recency | Uploaded sales end April 24, 2026. The operational seven-day forecast is April 25–May 1, 2026, not November demand. Generate with unchanged history may produce unchanged results. | Obtain genuinely newer sales exports for a current-date forecast. |
| Stock/forecast alignment | Stock is dated September 9, 2026, later than the April/May forecast. Correct arithmetic across these inputs does not establish current stock-out risk or a current purchase plan. | Validate sales and stock for an aligned assessment date. Do not relabel old data as current. |
| Forecast coverage | Only 14 mapped SKUs are forecast-eligible out of 2,116 historical product/variation identities. The audit found 2,049 missing accepted SKU mappings and 53 outside the selected Top 3 category scope. Missing eligibility is not zero demand. | Verify exact product/variation-to-stock mappings from authoritative records. Changes to the approved category scope need methodology review. |
| Product identity | Repeated product names can be different variations/SKUs. Unrecorded SKUs cannot safely be guessed from similar names. | Review SKU/variation labels and unresolved crosswalk rows. Do not pool unrelated stock. |
| Zero forecasts | All 14 current mapped forecasts are zero for the historical horizon. Zeros are reproducible model outputs; they do not prove products are obsolete, stock is available, or current demand is zero. | Inspect source history and dates; validate on active-sales periods. Never add positive demand merely to fill a demo chart. |
| Validation evidence | The supplied 42 SKU/method metric rows summarize 3,906 held-out observations, all zero actual demand. Raw MAPE and R² are undefined in this case. Tiny/zero MAE, RMSE, and adjusted MAPE do not demonstrate active-sales accuracy. | Add rolling historical evaluations containing positive demand and report coverage and errors honestly. |
| Reliability label | Where available, the displayed reliability score is a transformation of MAPE, not a calibrated probability or prediction interval. In the all-zero validation window it remains unavailable. | Describe the metric correctly; do not call it a probability of being correct. |
| Historical product replay | Search can estimate demand for an exact historical variation with an earlier cutoff. Later records are excluded. An unmapped sales-history estimate is not used for inventory risk, MCA, or replenishment. | Label replay dates and keep replay estimates separate from operational stock decisions. |
| Forecast/model assumptions | The approved MA/ES/LR models and seven-day horizon have limits. Regression demand is clipped at zero. The implementation does not establish that these models are best for every intermittent or seasonal product. | Evaluate alternate methodology with the team/adviser if needed, using held-out evidence rather than desired positive outputs. |
| Sales versus observed demand | Transactions show recorded sales/orders; they do not directly measure unfulfilled customer demand, lost sales during stock-outs, or future promotions. | Obtain additional business evidence before interpreting sales as unconstrained demand. |
| Revenue estimates | Estimated net sales after returned units is not a cash-refund total. Expected sales uses historical completed-sales revenue per unit, which is not a guaranteed future price, profit, or margin. | Reconcile actual cash refunds separately; use current prices/costs for financial planning. |
| Counts and denominators | 133,586 distinct orders includes all statuses; average order value uses completed orders. 2,116 products means product/variation identities. Return-unit rate and return-order rate have different denominators. | Keep labels and denominators attached when presenting/exporting results. |
| Movement window | Sales velocity/movement uses the latest complete-month window; in the audited data it is January–March 2026. It is not lifetime sales and need not reflect every date in the visible overall data range. | Present the measurement window; distinguish no movement from no source records. |
| Refund coverage | Recorded return/refund quantity rates apply to confirmed order/request coverage, not lifetime returns. Refund-only outcomes do not prove physical inventory was returned or sellable. | Confirm coverage and physical-stock implications from source evidence. |
| Unresolved refund evidence | The upload audit identified 48 unresolved source-status/dispute lines. They are not silently counted as refunded. Complete review totals differ from the 14-SKU MCA subset. | Download the request review, resolve statuses from seller records, then re-upload and reconfirm coverage. Do not invent final statuses. |
| Supplier and buffer assumptions | Where supplier evidence is missing, lead time defaults to seven days. Replenishment extends the forecast's mean daily rate over lead plus seven review days and uses a one-day buffer. This is not a statistically calibrated service-level safety stock. | Confirm supplier lead times and approved planning/buffer assumptions. |
| Purchasing constraints | Recommended quantities are decision support. They do not by themselves confirm budget, supplier availability, pack sizes/MOQ, incoming orders, or all real-world purchasing constraints. | Business owner reviews the plan before ordering; preliminary exports are not purchase orders. |
| MCA constant criteria | Forecast and recorded refund rates are constant zero for these 14 SKUs. Neutral 0.5 normalization gives equal contributions to everyone; it is not positive demand or product-specific merit. Only sales velocity separates the current scores. | Explain the lack of discrimination. Do not claim all three criteria independently support the observed order. |
| MCA ties/group boundaries | Scores are 2/3, 1/2, and 1/3 for twelve tied SKUs. Rank cutoffs produce 4 High, 7 Medium, 3 Low; SKU orders equal scores. Different groups among tied SKUs are not measured performance differences. | Disclose tie-breaking. If equal scores should share groups, agree a revised grouping policy with the adviser before changing the approved baseline. |
| MCA sensitivity/approval | Unchanged ranks under 25%/25%/50% weights do not prove robustness in all datasets; two criteria are constant here. In-app approval labels describe the configured baseline/history, not independent approval of every new dataset or current purchasing use. | Confirm final methodology acceptance with the adviser and test varied datasets. |
| Operational setup | Localhost works only while the app server is running. Authentication configuration is intentionally excluded from Git. Email password recovery needs a configured mail account; notification toggles concern in-app alerts, not SMS/email delivery. | Follow deployment setup, configure credentials/mail locally, and start the app before the demo. |
| Scope of verification | Automated tests, independent arithmetic, and local browser checks cover tested paths. They cannot guarantee absence of all defects, portability to every environment, or production-scale capacity. | Perform an independent clean-checkout test on the leader's machine and repeat audits when data, dependencies, or methodology changes. |

## Defects fixed during this conversation

The work addressed stale caches and inconsistent forecast reuse; unsupported historical refund/MCA substitutions; legitimate header-only batch files; same-filename changed uploads; persisted refund status/counts; product identity/pricing joins; misleading precision and missing dates in exports; Generate/Reset behavior; dashboard navigation; chart toolbar clipping; refresh-safe login and revocation; login recovery visibility; product suggestions and dropdown geometry; missing SKU labels; constant-criterion explanations; outdated Help instructions; and header overlap.

Those fixes do not remove the underlying limitations listed above. Source workbooks, evidence, and original user exports remain preserved.

## This follow-up audit

Two additional boundary defects were confirmed and corrected:

1. Replenishment functions accepted boolean/fractional/infinite forecast horizons, and direct safety-stock calls accepted invalid buffer-day types. An infinite horizon could incorrectly yield zero demand per day. These inputs now raise a clear ValueError; valid positive whole-day forecasts and nonnegative whole-day buffers retain their formulas.
2. Selecting a suggestion in Restock Recommendations or Product Priorities still applied substring matching. A selected SKU could match a longer SKU with the same prefix. Selections now match an exact SKU; unselected free text retains literal case-insensitive search.

Neither defect explains the current all-zero forecast. Valid-data arithmetic and source inputs were not changed.

## Manual handoff priorities

1. Obtain aligned, current sales and stock evidence and verified SKU mappings if presenting current purchasing usefulness.
2. Resolve the outstanding refund-request evidence and confirm actual request/order coverage.
3. Confirm supplier lead times and discuss MCA tie/group policy and forecasting validation coverage with the adviser.
4. Re-export reports after updates so dates, SKU identity, and explanations accompany the numbers.
5. Have the leader test the pushed TESPH_DSS branch from a clean checkout, including Git LFS files and local authentication setup. Keep credentials and runtime databases outside Git.
6. Describe a defense demonstration as historical decision support wherever the evidence remains historical. Do not present a zero-filled validation window as perfect forecasting accuracy.

The detailed page audit reports in this folder and QA scripts in `qa/` provide reproducible checks. Final validation results for this pass are recorded below after execution.

## Verification completed for this pass

- Full regression suite: **551 passed** in 137 seconds. The sole warning comes from the deliberate malformed-date rejection test; it was not a failing calculation.
- Real browser: invalid-login rejection, valid sign-in, and all six analytical pages passed (Dashboard, Sales Performance, Sales Forecast, Inventory Risk, Restock Recommendations, Product Priorities).
- Product suggestions: Inventory Risk, Sales Performance, Restock Recommendations, and Product Priorities passed suggestion, stable-layout, and selected-product checks. Inventory filtered and full exports, an unassessed-product result, and Reset were also checked.
- Independent backend reconciliation passed: source-column sales arithmetic, product/month/year revenue totals, held-out forecast metrics, selected-model predictions, shared forecast demand, stock coverage, replenishment quantities, refund numerators/denominators, and equal-third MCA normalization/scores/rankings.
- Five CSVs downloaded from the real browser reconciled with the persisted backend results.
- New regression cases explicitly reject invalid planning horizons/buffers and verify that selected SKUs do not include prefix collisions, while free-text matching stays literal and case-insensitive.

No additional discrepancies were found in these executed checks. This is a bounded verification result, not a guarantee that every possible defect has been eliminated. The source-data and methodology limitations above remain unresolved by code alone.

Reproduction: `python -m pytest -q`; `python qa/browser_backend_refinement.py --url http://127.0.0.1:8520 --reuse-stock --reuse-refund`; `python qa/browser_inventory_search.py`; `python qa/audit_backend_refinement.py --output .artifacts/refinement/final-system-backend.json`. Browser checks require the local server and the local `TESPH_QA_PASSWORD` environment variable. Test logs and generated downloads are intentionally excluded from Git; the tests, scripts, and this report are tracked.
