# TESPH-DSS targeted data coverage and analytical eligibility verification

Baseline: `TESPH_DSS_Final_Acceptance_Release.zip`. Scope: new coverage/eligibility analysis only, not a repetition of the full audit. The relevant extracted code, prepared CSV and all 84 order workbooks matched the acceptance archive's CRCs. No source datasets or analytical methods changed.

## Source coverage

`monthly_historical_coverage.csv` has 72 months (May 2020–April 2026), with every month represented by a workbook. 80 source workbooks are within the period; eight months have two parts, and four earlier 2020 workbooks have no retained rows. All 72 assessment months have recorded transactions; no source-file rows fall outside the named month. File availability is not certification of the selected export start/end dates or completeness of days without rows. First and last observed dates are not confirmed export filter boundaries. April 25–30 is outside the supplied historical endpoint. The prior workbook reconciliation was reused; the six recent workbooks were freshly opened, with exact line-count and recognized-quantity matches. The report shows actual recorded values, not imputed sales. The recognized monetary measure is the existing buyer-payment proxy, not accounting settlement revenue.

| Month | Lines | Recognized units | Top 3 units | Forecast cohort units | First–last observed | Days with records |
|---|---:|---:|---:|---:|---|---:|
| 2025-11 | 65 | 54 | 19 | 19 | Nov 2–29 | 23 |
| 2025-12 | 24 | 27 | 16 | 16 | Dec 1–20 | 14 |
| 2026-01 | 71 | 93 | 2 | 2 | Jan 20–31 | 11 |
| 2026-02 | 123 | 157 | 20 | 20 | Feb 1–28 | 25 |
| 2026-03 | 28 | 27 | 7 | 7 | Mar 3–16 | 12 |
| 2026-04 | 86 | 2 | 0 | 0 | Apr 14–24 | 11 |

Full-period totals: 226,203 lines, 637,356 recognized units, PHP 25,911,943 recorded recognized buyer payments; Top 3: 142,706 units, PHP 15,378,905; eligible forecast cohort: 83,296 units, PHP 6,256,029. Top 3 categories: Electronics & Accessories, Kitchenware, Toys. Final 30 days (March 26–April 24): 86 source lines, two recognized units outside Top 3. Top 3 has 12 order lines/63 ordered units: 3 Cancelled/54 units; 4 Delivered/4 units; 4 open return-deadline lines/4 units; 1 Shipping/1 unit. None qualifies under the existing exact Completed / exact Order Received rule, which is explicitly provisional. Do not equate these unrecognized transactions with absence of customer orders. Original selected export windows, completeness confirmation, and status history remain necessary. No claim of confirmed zero demand for days without records.

## Module eligibility

All 2,116 product keys remain in descriptive history. The connected forecast population uses approved mapping or active catalog evidence, valid identities, selected category, and sufficient training/holdout (37+7 daily calendar observations). For the current stock-derived path the mapper also requires unique identity, valid nonnegative stock, and acceptable date. Valid zero stock is accepted. Direct reviewed client-approved mapping can be used by `run_forecasting_pipeline` without stock quantities. A separate historical estimate by exact product key exists in `utils/product_history_forecast.py` and is exposed by the Sales Forecast search; no stock required, no invented seller SKU, never persisted to prescriptive outputs. The connected MCA path obtains sales velocity and refund matches from safe stock-linked identities, so stock mapping currently restricts the cohort even though stock quantity is not a three-criterion input. Do not broaden this cohort without explicit methodology confirmation.

| Cohort | Keys |
|---|---:|
| No accepted mapping, outside Top 3 | 588 |
| No accepted mapping, within Top 3, enough calendar span | 436 |
| Accepted mapping outside Top 3 | 610 |
| Accepted mapping Top 3 but short history | 2 |
| Accepted mapping Top 3 and sufficient history | 480 |
| Total | 2,116 |

Unmapped keys: 996 have no recorded source SKU; 28 have one source reference but no accepted mapping. Among the 436 unmapped Top 3 keys, 431 lack recorded source SKU and 5 have one; 66 Electronics & Accessories (2,640 lifetime recognized units), 149 Kitchenware (19,471), 221 Toys (37,299). All have enough calendar span for the existing minimum; this does not establish demand continuity or catalog activity. 427 have positive lifetime demand, nine none. Latest recorded qualifying sale among unmapped Top 3: Jan 28 2025. None sold in final 180 days, or in any month Nov 2025–Apr 2026. All 64 recognized Top 3 units in those six months belong to the 480 connected eligible keys. Two mapped but short-history keys (Transforming Dinosaur Car Toy variations) have eight calendar days and no qualifying units. No recently selling Top 3 key excluded by missing stock mapping. Two independently executed historical estimates for excluded Ball Squishy Toy variations (9,266 and 5,726 lifetime units, latest sales July 2 and May 2 2024) both select ES and predict zero over seven days. This does not assert all hypothetical expanded cohort forecasts are zero; the connected cohort has not changed.

| Module | Actual eligibility / observed result |
|---|---|
| Sales Performance / Dashboard descriptive | Valid history, all 20 categories, 2,116 product keys; no stock mapping required. |
| Sales Forecast connected | Approved/active mapping, Top 3, daily training+holdout; 480 keys/SKUs. Historical product estimate independent of stock. |
| Inventory Risk | Connected forecast, safe stock inputs, unique link, date/age validity; historical 480 results. Current operational date guard still blocks incompatible dates. |
| Replenishment | Forecast and valid stock, supplier/lead-time/review policy; historical 480 results. |
| MCA | Top 3 connected population with finite sales velocity, forecast and verified refund rate; 462 ranked, 14 unresolved evidence, 4 no positive denominator. Stock join is a cohort restriction, not an MCA scoring criterion. |

## Methodology comparison (repository supporting documents only)

No approved manuscript PDF/DOCX was attached or located in the accessible library or archive. The one DOCX in the archive is a cloud runtime audit, not the manuscript. Direct manuscript verification is blocked. `docs/qa_validation/TA_APPROVAL_PENDING.md` describes a prior manuscript comparison and reports an older six-criterion MCA description; the Oct 21 decisions recorded in `docs/three_criterion_implementation_results.md` supersede it with equal thirds and three criteria. This is second-hand repository evidence, not independently verified manuscript text or adviser approval.

| Topic | Implementation and repository evidence |
|---|---|
| MA/ES/LR | `sku_forecasting.py` three candidate models; `docs/week2_handoff.md` KAN-243–245 explicitly lists them. MA windows 3/7/14/30, ES alpha .1–.9, LR OLS nonnegative clipping. Legacy category/seasonal code is not the active SKU path. |
| Metrics/model selection | Adjusted MAPE (one-unit floor) then RMSE then alphabetical tie, raw MAPE separate; MAE/R2 diagnostic, nested rolling origins. Defaults 37 training days, 14 outer and 7 inner origins. Exact adjusted-MAPE and temporal defaults await final confirmation. |
| Seven-day horizon | Daily next seven days after historical cutoff; documented team default, preserved. |
| Sales qualification | Exact Completed/Order Received, valid date, finite positive qty; provisional two-status policy. Returned flag does not qualify a line. Some legacy prose says Completed/Returned; active code intentionally differs under later review policy. |
| Top 3 | All categories assessed before display restriction, latest 24 complete months, min 24 months history, >=75% completeness/consistency, equal demand/revenue contributions. Preserve existing implementation; direct manuscript comparison pending. |
| Product ID/activity | Reviewed client-approved or active-catalog mapping, verified internal IDs for blank source SKUs only where safe; repository team rule, TA confirmation pending. Independent historical estimates already supported. |
| Inventory risk | DOI = stock / daily forecast; Critical positive demand and stock <=0; High DOI <= lead time; Medium <=1.5*lead; Low above; risk index clipped uncovered demand share; zero demand distinct from zero stock. |
| Restock | Target = ceil(daily forecast*(lead+review)) + ceil(daily forecast*safety days); recommended max(target-stock,0), defaults 7 lead/7 review/1 safety/90 stock age documented; operating defaults need confirmation. |
| MCA | Sales Velocity and Forecasted Demand benefit, Recorded Return/Refund Quantity Rate cost; equal thirds, min-max, valid constant .5, complete finite population, score/rank tie ascending SKU, ceiling 25/75 cutoffs. Latest historical decision documented Oct 21; direct manuscript text unavailable. |

## Minimal code correction and validation

`sku_forecasting.py`: saved selection status now exposes whether a confirmed-period calendar was supplied. `pages/demand_forecast.py`: explicit unconfirmed-calendar warning for current and older saved results, even when forecast is positive. `utils/product_history_forecast.py`: forward optional confirmed calendar to existing guard and include provenance in historical exports. `utils/product_history_view.py`: warn that continuity is assumed. Two added regression tests in `tests/test_product_history_forecast.py` and `tests/test_top3_category_scope.py` verify assumed/confirmed status, identical numerical outputs with a complete supplied calendar, and rejection of a known uncovered period. 18 focused tests passed, including date-alignment tests; modified Python files compiled. This is metadata/validation plumbing and presentation only, no formula, scope, ranking, or source-data modification. Existing 480 forecasts, 3,360 daily zero estimates, 480 risk/restock and 462 historical rankings remain the prior executed results; the entire expensive pipeline was not rerun because no numerical input or method changed. The new metadata is attached when forecasting is regenerated, older results fail safely to the unconfirmed warning. No new dependency installation attempt or actual Streamlit UI run was made in the known DNS-blocked environment.

## Local acceptance

Extract the updated archive privately. In VS Code PowerShell: `py -3.13 -m venv .venv`; `.\.venv\Scripts\Activate.ps1`; `python -m pip install -r requirements-dev.txt`; `python -m pip check`; copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`, enter authorized credentials; `python -m pytest -q`; `python -m streamlit run app.py`. Do not overwrite an existing configured secret file. In a disposable local dataset/database, test login/logout, navigation, dashboard date/category and all-category metrics, Sales Performance date/category/SKU/search/reset, Forecast category/product/date and history replay, new calendar warning, inventory risk date/category/risk/SKU, restock date/category/type/SKU and historical export warnings, MCA date/category/priority/SKU and stable scores/ranks, upload invalid/duplicate/valid data, stock/refund coverage and invalidation, error/empty states, combined filters, chart/table/KPI totals, session isolation, settings and help. Compare exports against backend outputs; do not deploy until acceptance. Existing configuration and date safeguards retained.

## Remaining required evidence

1. Approved manuscript methods/metrics sections (and final dated TA amendments), especially eligibility, Linear Regression, exact two-status rule and internal IDs, forecast calendar/metric defaults, restock fallbacks and updated MCA criteria.
2. Original Shopee order Export History or signed client confirmation for selected start/end dates, all split parts and status/date filter coverage; priority Nov 2025–Apr 24 2026 and especially March 26–April 24. If incomplete, supply missing exports rather than zero-fill as confirmed. Status histories or cutoff-dated exports for prospective validation.
3. Sales from Apr 25–Sep 9, 2026 inclusive and actual aligned stock/evidence for a September assessment, or latest complete sales plus matching current stock/refund windows for operational use; historical April 24 stock if reproducing an aligned April assessment.
4. Verified product/variation master or client-approved mapping, confirmation of seller stock semantics/large balances. No uncertain mappings forced. Genuine unresolved dispute outcomes if those products are to become eligible.
5. Local Streamlit acceptance and full regression run. No production-ready claim.
