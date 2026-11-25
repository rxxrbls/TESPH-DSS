# Final integrated system repair and QA

The repair started at `e2df21c4d1345b6d085b315ccae05630c39fa67d` on `tesph-ready` and used a separate Windows Git worktree. The existing frontend layout, authentication, uploads, and governed calculation code supplied the baseline.

## Environment and original failures

Windows, Python 3.13.3, Streamlit 1.64.0, pandas 3.0.6, NumPy 2.5.3, pytest 9.1.1, Playwright 1.63.0 with Edge, openpyxl 3.1.5, filelock 3.32.7, and Pillow 12.3.0. The existing environment's Pillow version exceeds the repository's declared `<12` bound. The tests below describe the environment actually used.

The complete baseline command `python -m pytest -q -ra` reproduced 10 failures, with 588 passes and one warning. The two legacy authentication anomalies did not reproduce in this environment's AppTest run. The warning came from a regression fixture that deliberately supplies a malformed date. Full logs and JUnit results contain local operational context and stay in the ignored QA directory.

| Reproduced test | Cause | Repair and retained assertion |
| --- | --- | --- |
| `test_downstream_page_rendering::test_authenticated_router_renders_populated_downstream_page_inputs` | Forecast and priority pages changed to styled HTML tables. The forecast fixture also supplied a single day. | Supply the dated seven-day fixture and assert real chart bindings, visible product rows, an eligibility export, and the original score. |
| `test_downstream_page_rendering::test_filters_update_page_outputs_and_keep_original_rank` | Legacy widget keys were removed. The redesign also dropped the Sales Status, forecast eligibility, risk level, and priority category filters. | Use the current Apply/Reset form controls and restore missing filters. Assert incompatible selections, filtered records, unchanged forecast data, and an unchanged rank and score. |
| `test_downstream_page_rendering::test_zero_demand_forecast_and_no_demand_risk_messages_render` | Fixtures omitted the historical cutoff or the eligible scope and stock assessment date. | Supply the current date and category contract. Verify the zero-demand explanation and downloadable risk output. |
| `test_downstream_page_rendering::test_risk_page_exposes_critical_and_unavailable_evidence_states` | The risk fixture lacked category and date metadata, and the replacement form lacked a risk-level filter. | Supply scoped inputs, assert both evidence states before filtering, then use the real filter to show only Critical. |
| `test_downstream_page_rendering::test_restock_page_marks_provisional_output_before_export` | The redesign removed the visible warning, and the old fixture lacked scope. | Display the dated historical comparison and preliminary guidance beside the export. Assert both notices and export availability. |
| `test_forecast_accuracy_display::test_constant_actual_reason_and_real_page_binding` | The forecast validation table was no longer reachable. | Expose the existing calculation details in a popover. Keep the exact metric-table comparison, missing R²/MAPE assertions, and selected-model count unchanged. |
| `test_product_prioritization_integration::test_product_prioritization_renders_three_criterion_results` | A small forecast fixture and archived rankings described different category scopes. | Derive the scope from governed history, then assert the original eligible rank, SKU, and score in the HTML table and the displayed equal weights. |
| `test_recommendation_persistence::test_real_priority_page_renders_saved_table_after_fresh_session` | The test expected the removed expander and omitted the archived rows' governed category scope. | Restore the actual SQLite bundle in a fresh session, check the scoped count and download, and compare the complete stored rankings and recommendations. |
| `test_synthetic_mca_staging::test_eight_sku_synthetic_staging` | The staging check targeted the removed dataframe and lacked the active prescriptive ID. | Assert visible original ranks and ratings and compare the downloaded CSV to the computed ranking. Keep the independent formula and persistence assertions. |
| `test_three_criterion_mca::test_three_criterion_connected_pipeline_and_frontend` | The test opened the removed calculation expander. | Check current HTML values, equal-weight text, and download availability. Compare full-precision session scores and preserve formula and audit assertions. |

## Changes and governance

- `utils/display_filters.py` and `pages/sales_product_analytics.py` restore the product-level sales status filter using the existing qualifying-sales function. Scoped category selections cannot widen the approved result set.
- `pages/demand_forecast.py` exposes validation metrics and the eligible and excluded populations for inspection and download. The displayed eligibility audit does not change any forecast.
- `pages/stock_out_risk.py`, `pages/replenishment_recommendations.py`, and `pages/product_prioritization.py` restore risk and category filters, dated restock warnings, and a full-precision filtered MCA export. Sorting and filtering preserve stored ranks and scores.
- The regression tests and `qa/synthetic_mca_staging.py` check the integrated interface contract. The 66-test repair, display-filter, and authentication run passed.

The provisional exact Completed and Order Received sales policy, the approved three-criterion weights, and the model, risk, and restock formulas are unchanged. Formal Technical Adviser confirmation of the provisional policy and remote Supabase verification remain pending. Local verification establishes software behavior. It does not measure future forecast accuracy or certify the dated results for purchasing decisions.

## Data integrity and browser evidence

All 97 protected input hashes matched. The governed historical source still contains 226,203 prepared rows and no synthetic orders. Processing yields 196,013 qualifying sales lines and 637,356 units. The synthetic SQLite integrity check verified the separate `actual_sales_lines` table and `processed_sales` view, including the same historical prefix and the distinct synthetic records.

| Output | Historical | Isolated synthetic |
| --- | ---: | ---: |
| Forecast-eligible products | 480 | 482 |
| Daily forecast rows | 3,360 | 3,374 |
| Forecast units | 0 | About 0.413343 |
| No Forecast Demand / Low inventory risk | 480 / 0 | 481 / 1 |
| Risk and restock rows | 480 each | 482 each |
| Positive restock recommendations | 0 | 0 |

The real browser downloaded 1,440 method-validation rows, confirmed the eligibility count, applied and reset sales status, and reconciled the complete risk export after an unmatched search. It displayed the preliminary historical stock warning and paged through the restock and MCA lists. The MCA export contained 462 rankings. Search and reset preserved every exported score and original rank. The synthetic browser showed 218 simulated sales lines and 488 simulated units when the gap filter was applied. These tests used loopback services and disposable runtimes.

Browser refresh retained the authorized session and full MCA export. A second Streamlit process loaded the same persisted results. Confirmed logout hid the protected view. A separate signed-out browser could not open the protected inventory page, and its first invalid submission was rejected. A single valid submission opened the authenticated app and its data. A cold direct link can spend several minutes preparing the bundled historical outputs before the decision view settles.

The authentic stock workbook persisted 1,980 rows, and revalidating it created a replacement snapshot with the same scope and row count. Negative stock quantities preserved the active snapshot. The authentic refund CSV persisted 3,705 evidence lines, and the Current Data Summary showed 2,839 distinct requests and 7,451 counted units. The documented 48 unresolved evidence lines remain under review.

Repeated refund upload preserved the evidence and its coverage. A malformed CSV and a Git LFS pointer each produced an error and preserved the previous stock and refund data. After those workflows, the active bundle still contained 3,360 daily forecast rows, 480 risk rows, 480 restock rows, and 462 historical MCA rankings. Dashboard, Upload & Manage Data, Sales Performance, Sales Forecast, Inventory Risk, Restock Recommendations, Product Priorities, Settings, and Help & Guide were opened in the browser.

## Final regression results

| Run | Passed | Failed | Skipped | Warnings |
| --- | ---: | ---: | ---: | ---: |
| Original `e2df21c` baseline | 588 | 10 | 0 | 1 |
| Complete candidate suite | 598 | 0 | 0 | 1 |
| Repeat complete candidate suite | 598 | 0 | 0 | 1 |

Each complete run used `python -m pytest -q -ra`. Only implementation, test, and non-sensitive documentation files belong in the candidate commit.
