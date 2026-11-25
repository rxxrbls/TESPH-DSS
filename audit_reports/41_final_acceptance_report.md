# TESPH-DSS targeted acceptance report — 2026-11-26

## Scope and result

Continued from `TESPH_DSS_Final_Audited_Validated.zip`, the most recent source-integration archive. No wholesale audit, dataset recovery, or methodology redesign. The historical forecast and MCA calculations are reproduced; the operational date distinction is corrected. This is a backend-validated historical research candidate, not a live-application acceptance certification.

## 1. Zero forecasts: executed root-cause investigation

Run `python qa/final_acceptance_analysis.py`. See `31_acceptance_analysis.json` and `32_acceptance_execution.log`. The script reconstructs the actual daily histories from the reconciled transaction source and verifies their alignment with the selected models and saved forecasts. All 693,241 eligible product-day histories reconciled. 476 of 480 eligible SKUs had historical qualifying demand, totalling 83,296 units. The final 7 and 30 days had zero eligible demand; the final 90 days had 28 units from 16 SKUs. Latest qualifying eligible sale: 2026-03-15, 40 days before the training cutoff of 2026-04-24. The last qualifying sale anywhere was April 21; only two units were sold under the active sales rule during the final 30 days across all categories. April contained 86 transaction lines: 22 cancelled, 20 shipping, 19 delivered, 19 open-return-deadline, 4 to ship, and 2 completed. The exact Completed/Order Received rule is explicitly provisional in the repository; do not broaden it without adviser confirmation.

The 432 selected ES models had numerical predictions of zero, consistent with prolonged zero histories; six MA models used zero-valued recent windows; 42 LR models had negative unconstrained predictions and were clipped under the existing nonnegative demand rule. No selected positive value was removed by the final residual tolerance. All 3,360 saved predictions are zero. No formulas or tolerances were changed. Examples (all final seven-day predictions are zero):

| Product | Training start | Training days | Lifetime units | Last positive date | Selected model | First raw prediction |
|---|---|---:|---:|---|---|---:|
| LED Pop Tubes Sensory Toy | 2022-07-25 | 1370 | 7560 | 2024-10-11 | ES alpha 0.8 | 0 |
| Tray Transparent Acrylic Food Cover | 2022-09-29 | 1304 | 864 | 2026-03-15 | LR | -0.7158139075 |
| 2000ml Cup Juice Container | 2024-01-31 | 815 | 11 | 2025-12-19 | MA 3 | 0 |
| Microwave Food Cover | 2024-02-16 | 799 | 5 | 2024-12-26 | ES alpha 0.8 | 0 |
| 3x3 Magnetic Rubix Cube | 2026-03-09 | 47 | 1 | 2026-03-13 | LR | -0.0314523589 |

For every example the final 14 training observations are zero. The JSON includes exact IDs, daily histories for the final 14 days, full seven raw and clipped predictions, model parameters and evaluation metrics. The 46,970 selected rolling holdout observations are all zero and all 480 selected models have zero adjusted MAPE and RMSE. Origins April 4–17; holdout dates follow origin and do not exceed cutoff. Overlapping rolling observations are not independent days. Perfect metrics on zero demand do not demonstrate useful forecasting accuracy in active-demand periods. The source exports establish the documented calendar bounds but not independently complete account activity/status availability on every day; missing rows within the bounded calendar use the existing assumption, and dates beyond the cutoff are not zero-filled. No current demand or prospective accuracy claim is supported.

## 2. Methodology provenance

`docs/week2_handoff.md` KAN-243/244/245 documents MA, ES and LR. `methodology_config.py` retains daily horizon 7, minimum training 37 days, 14 outer origins and 7 inner origins, MA windows 3/7/14/30, ES alpha 0.1–0.9, adjusted MAPE then RMSE then alphabetical tie rule; ES tuning by RMSE/MAE/alpha. The approved Top 3, criteria, equal thirds and Min-Max rules were not altered. No separately inspectable signed manuscript is present; LR and provisional exact sales-status policy, internal IDs, cutoff-dated status evidence, and operating defaults require adviser/manuscript confirmation per `docs/qa_validation/TA_APPROVAL_PENDING.md`. The repository records historical MCA acceptance and equal-third approval. Do not claim independent adviser approval.

## 3. Date alignment and implemented safeguards

Training cutoff Apr 24; forecast Apr 25–May 1; snapshot/assessment Sep 9. The 138 inclusive days Apr 25–Sep 9 are not covered by supplied order records. The September snapshot is later than the entire forecast and cannot be used as April opening stock. The comparison is not an operational inventory assessment. MCA order window May 22 2020–Apr 24 2026; request coverage May 1 2020–Apr 24 2026; export Oct 15–16 2026. Observed final statuses and later inventory identity can create hindsight in retrospective studies even though rolling numerical splits are ordered. No point-in-time evidence establishes when each status became known.

`utils/assessment_dates.py` and `prescriptive_pipeline.py` attach forecast origin, horizon, snapshot, assessment date and diagnostic status to results; mixed, missing, inconsistent or out-of-date provenance cannot become a current date candidate. A conservative **presentation/action safety gate**, not a change to mathematical eligibility: stock snapshot, assessment and training cutoff must share a calendar date, and the server day must be cutoff or first forecast day; even aligned data is only a candidate requiring operator confirmation. Results and ranks remain available for historical research. The dashboard excludes historical rows from operational alert/recommendation presentation; Inventory Risk and Restock show provenance; mismatched/expired restock exports are explicitly historical diagnostic comparisons, not purchase plans; MCA export includes temporal provenance and keeps ranks. Forecast page labels historical zero demand and its interpretation. Cache fingerprints now include date safety implementation. Backend date gate tested; UI changes compiled only, live widgets not tested.

For a September assessment, provide all source order exports from Apr 25 through Sep 9 inclusive (including verified empty periods), stock snapshot on Sep 9 with confirmed sellable stock semantics, and return/refund exports covering the extended order and request window. For an April forecast backtest, obtain true Apr 24 opening/end-of-training stock, order actuals Apr 25–May 1, and cutoff-available order/status/catalog evidence. For a current assessment, extend through the latest complete verified sales date and obtain matching stock and new refund coverage; avoid bridging missing dates by assuming zero. Source owner must confirm timestamp ordering and sellable stock, and TA must confirm status eligibility/point-in-time policy.

## 4. Mapping and stock exception evidence

`qa/final_mapping_exceptions.py`, `34_mapping_exceptions.csv` and `35_mapping_summary.json` record the 888 unresolved inventory lines without assigning uncertain identities. 1,092 unique candidates: 67 exact seller-SKU matches, 1,025 exact normalized product/variation matches (internal identity only where seller SKU absent and evidence unique). 610 accepted outside selected scope; 482 accepted Top 3 candidates, 2 lack sufficient history, 480 eligible. 832 unmatched: 132 share a catalog Product ID with a mapped variation; six further records have historical normalized product-name evidence but unverified variation; 694 lack exact historical name/SKU evidence (new, renamed or never sold cannot be distinguished). 56 review rows, 90 reused SKU rows across entire inventory, 24 repeated name-pair rows. 677 unmatched lines lack seller SKU; the historical product dimension does not carry Shopee Product ID or Variation ID, preventing a direct ID join. No forced fuzzy joins or inferred category assignments. Category for unmatched cannot be certified; require seller master with historical/current Product/Variation IDs, SKU aliases, approved category, active status, and reused-SKU stock-pool decisions. Catalog presence is not proof of activity or client mapping approval.

Genuine source stock 1,980 lines, 17,333,004 units, 1,044 zero-stock entries. 668 quantities >= 9,999; 403 exactly 20,000; maximum 200,000. These are original numeric Stock values (not Maximum Purchase Quantity); no evidence confirms they are physically sellable or placeholders. Do not change quantities without owner confirmation/physical inventory evidence. Large balances should be reviewed before purchasing.

## 5. Downstream regression

The executed full genuine-data pipeline reproduced all 480 risk and replenishment rows, 480 No Forecast Demand, 480 No Immediate Restock / Monitor Demand, and 0 recommended quantity. These results are dated diagnostics, not current decisions. New date guards produced zero current operational rows even at Sep 9. MCA 462 ranked; high 116, medium 231, low 115; 18 excluded under unchanged evidence/denominator requirements. Forecasted Demand constant normalized value 0.5; equal-third weighted contribution 1/6 per ranked SKU. Actual score totals and exact SKU filtered rank preservation checked. Genuine return evidence and previously reconciled datasets unchanged. No unsupported positive demand or adjustment to weights, thresholds, or formulas.

## 6. Tests and application acceptance

- `36_acceptance_regression.log`: 74 passed; 1 blocked at import of `streamlit.testing.v1` (not an analytical failure). Includes connected MCA, forecast, scope and date guards.
- `40_final_backend_regression.log`: final targeted rerun 56 passed after adding origin/source-date check (overlap, do not sum counts).
- `37_ui_retest.log`: two prior UI-dependent modules still blocked during collection; Streamlit missing.
- `39_full_suite_collection.log`: 485 tests collected, 20 collection errors; full suite not executed.
- `38_compilation.log`: compileall exit 0. Actual genuine-data end-to-end analytics execution separate from browser acceptance.
- `33_dependency_diagnostics.log`: Python 3.13.5; explicit PyPI query failed with DNS `Temporary failure in name resolution`; Streamlit and PyArrow unavailable. PyPI 1.64.0 is a published universal wheel and explicitly supports Python 3.13 (https://pypi.org/project/streamlit/1.64.0/); the declared version constraint is valid. No dependency downgrade, fake module, or unverified browser result.

| Page | Backend evidence | Live UI |
|---|---|---|
| Dashboard / Sales Performance | Prior genuine reconciliation, all 20 categories preserved, filter tests; new dashboard operational guard | blocked |
| Forecast | Real-data training/metrics/recalculation, forecast output filtering tested; historical warning added | blocked |
| Risk / Restock | Real-data classifications and date gate tested; historical exports labeled in code | blocked |
| MCA | Genuine 462 rankings and exact SKU rank preservation; provenance fields added | blocked |
| Upload / Manage Data | Previously tested data lifecycle, no new source upload changes | blocked |
| Authentication, Settings, Help | prior code retained; compilation | blocked |

## 7. Local VS Code acceptance (Windows PowerShell)

Extract archive privately, open the extracted project root, use a supported Python 3.11–3.13 environment (3.13 tested for backend, not full Streamlit runtime):

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m pip check
python -m pytest -q
python qa/final_acceptance_analysis.py
python qa/final_mapping_exceptions.py
Copy-Item .streamlit\secrets.toml.example .streamlit\secrets.toml
# Edit secrets.toml with private authorized settings, then:
python -m streamlit run app.py
```

If package index fails, run `Resolve-DnsName pypi.org` and `python -m pip index versions streamlit --index-url https://pypi.org/simple`; use an authorized working network/index. Do not downgrade blindly. Install browser binary with `python -m playwright install chromium` if running browser QA. Use tests in `tests/test_product_prioritization_integration.py`, `tests/test_recommendation_persistence.py`, `tests/test_downstream_page_rendering.py`, `tests/test_display_filters.py` in addition to full suite; do not treat collection as execution.

Manual acceptance: sign in using authorized account; navigate every page; verify historical data coverage and all 20 descriptive categories, category/SKU/search/date/reset controls, combined filters, empty states and KPI/table/chart synchronization; verify Top 3 only for analytics, no retrain on ordinary filters, forecast horizon April 25–May 1 with zero output, inventory date Sep 9 and diagnostic warning, no dashboard operational alert/current purchase plan for dated inputs, historical restock CSV includes dates and diagnostic label, MCA 462 original ranks with filters preserving scores, evidence coverage and excluded SKU messages. Upload separate isolated authorized test batch and verify version invalidation, two sessions, logout and error handling; never overwrite operational data for testing. Confirm no console errors, and re-run after any change. This checklist is pending, not executed here.

## 8. Change log and final status

`prescriptive_pipeline.py`, `utils/assessment_dates.py`, `utils/recommendation_store.py`, `utils/inventory_audit_view.py`, `pages/dashboard.py`, `pages/demand_forecast.py`, `pages/stock_out_risk.py`, `pages/replenishment_recommendations.py`, `pages/product_prioritization.py`: new date provenance, safe presentation and export restrictions; no model/math/scope changes. `tests/test_acceptance_dates.py`: targeted date tests. `qa/final_acceptance_analysis.py` and `qa/final_mapping_exceptions.py`: reproducible evidence. Reports 31–41 and updated README. Original raw data and earlier audit evidence retained for traceability, with no added secrets or operational database. The archive contains private original business exports (potential personal fields); do not publish it or put it in a public Git repository. A separately approved redacted deployment package is advisable.

Final disposition: historical backend analytical results verified; date safety backend fixed/tested; UI presentation edits compiled, not acceptance-tested; actual deployment not verified. Remaining requirements: working Streamlit runtime, current aligned source evidence, physical stock confirmation and mapping master, TA confirmation of manuscript and provisional status/identity/temporal assumptions. No claim of production readiness.
