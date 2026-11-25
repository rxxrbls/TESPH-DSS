TESPH-DSS Frontend Audit and Implementation Blueprint
Audit status: Complete as a source-code and targeted-test review. No files were changed. The worktree remains clean on final; no commit, push, merge, or deployment was performed. This is a proposal for your review, not a redesign.

A. Executive summary
The app already has a coherent foundation: shared Streamlit components, a custom sidebar and header, reusable styling, session-state data handling, and controls for the core analysis workflows. The approved analytical scope is also represented in the implementation: descriptive analysis covers valid categories, while forecasting and prescriptive outputs use the automatically selected Top 3 eligible categories. The audit found no reason to change those methods.

The most important improvements are not decorative:

Critical — Inventory Risk does not make Critical risk visible in its summary cards, chart, or filter. Critical classifications exist elsewhere, so the page can understate risk.
High — stock upload feedback is not rendered through the page’s feedback helper. Error and warning outcomes can be stored, but the helper has no call site; its success branch also clears the message before displaying it.
High — restock recommendations’ provisional/diagnostic status is included in the CSV but not clearly surfaced on the page.
High — some metric labels and explanations can mislead. For example, “Total Transactions” is a distinct-order count, and “Net Revenue After Returns” is not calculated from actual cash refunds.
Medium — Settings and Help need closer alignment with actual configuration and controls. Settings reads deployment values but displays generic text; Help describes a forecast selection control that does not match the page.
Validation requires attention. Targeted scope tests passed, but two downstream rendering tests failed. An additional stock-upload/authentication run had 9 failures and 5 passes. These are test outcomes—not proof that every associated issue occurs in a live deployment—and should be reconciled before implementation.
The recommended direction is to repair decision-critical visibility and feedback first, then standardize terminology, data freshness explanations, layouts, navigation, and accessibility while reusing existing components.

B. Page-by-page UI/UX audit
1. Dashboard
Purpose and current content: At-a-glance business status. The page shows overall KPIs, sales trends, category mix, product performance, stock alerts, and restock recommendations. Sources include the descriptive analytics and prescriptive results held in shared state.
Business question: What needs attention now, and what are the main sales and inventory signals?
Usability and terminology: “Total orders” represents distinct order IDs across statuses, while Gross Revenue and Average Order Value use completed orders. Without clear definitions, users may assume those numbers use the same population. Explain the definition beside the affected KPI rather than changing the calculation.
Decision support: Keep the existing summary and action-oriented alerts. Make the dataset and inventory snapshot dates easy to find, and make any warning’s affected population and next step explicit if those details are available. Do not add comparisons or forecasts unless existing outputs support them.
Layout and interaction: Prioritize urgent alerts and the next action before lower-priority trends. Keep drill-through navigation direct and ensure charts and cards visibly follow the same active dataset.
Integration checks: Confirm KPI populations, date coverage, refresh behavior, and that alerts link to current—not stale—risk and recommendation results.
Priority: High for metric definitions and freshness context; Medium for layout consistency.
2. Upload & Manage Data
Purpose and current content: Upload and process transaction, current-stock, and return/refund files; show validation and data-processing status. The page depends on ETL, shared state, and downstream analytics/forecast/prescriptive pipelines.
Business question: Is the data valid and current enough to support decisions?
Usability and terminology: “Total Transactions” is a distinct-order count, so consider “Distinct orders”. Replace “ETL” in user-facing progress text with “Data processing”, retaining technical detail in Help or an optional methodology explanation. Make each upload’s required date and purpose explicit.
Verified feedback defect: _render_stock_feedback is defined but has no call site in data_upload.py. The success branch clears and returns before showing success. The page sets warning/error feedback and reruns, so this needs to be corrected as a workflow, not merely restyled.
Decision support and layout: Group upload, validation, and processing status by file type. Keep validation errors adjacent to the file that caused them; show whether the prior valid snapshot remains active after a failed attempt. Make the current data state and downstream refresh outcome persistent and unambiguous.
Integration checks: Test successful and failed upload paths, retained snapshots, derived-result invalidation, processing errors, and refresh timestamps. Ensure failed downstream processing never appears successful.
Priority: High.
3. Sales Performance
Purpose and current content: Descriptive analysis with date, category, and product filters; analytics are recomputed from the filtered transaction frame in sales_product_analytics.py.
Business question: Which products and categories are performing over the selected period?
Usability and terminology: Clarify what “revenue,” “orders,” and return-adjusted figures include. State the active date range and filter selections near the results.
Decision support: Preserve the existing metrics and visualizations. Ensure users can distinguish a true zero from unavailable data and understand whether results include all valid categories, as required for descriptive analytics.
Layout and interaction: Place filters together and make their effect on the page obvious; organize charts and tables consistently. Avoid introducing extra KPIs or comparisons unless supported by existing data.
Integration checks: Verify that every card, chart, table, and export reflects the same filtered transaction set; test date boundaries, empty filters, and refresh behavior.
Priority: High for consistent metric definitions; Medium for filter/layout clarity.
4. Sales Forecast
Purpose and current content: Forecasting uses the selected category’s chart, a seven-day SKU forecast table, model summary, and diagnostics. The forecast page has a category chart selector and searchable SKU table—not the product-view selector described in Help. See demand_forecast.py.
Business question: What demand is forecast for eligible categories and products, and how should uncertainty affect planning?
Usability and terminology: Consider “Forecast period” for “horizon” and “Model checks” for “diagnostics,” with technical labels available in methodology details. Explain that an automatically selected category is not necessarily the “best” or only category in the business.
Decision support: Make selected-category scope, forecast dates, and unavailable/no-demand cases clear. Show selection or eligibility explanations only where existing pipeline outputs support them; do not invent a rationale or change the selection rule.
Layout and interaction: Keep the category selector close to the chart; make the table’s search and forecast period apparent. Provide useful loading, no-data, and model-warning states.
Integration checks: Confirm forecast results match the active dataset and inventory snapshot, that only the approved Top 3 categories are used for predictive outputs, and that displayed dates agree with the forecast output.
Priority: High for scope and result explanations; Medium for terminology and layout.
5. Inventory Risk
Purpose and current content: Risk overview and product-level risk information, with summary cards, a distribution chart, a risk-level filter, and a detailed table in stock_out_risk.py.
Business question: Which products may run out of stock, and which need attention first?
Critical issue: The risk output can contain Critical, but the overview cards, chart, and filter omit that level. A detailed table or Dashboard alert does not compensate for an incomplete overview. Display Critical consistently and verify it is selectable and represented in the chart.
Decision support: Distinguish no forecast demand from unavailable risk results. Put the stock snapshot’s as-of date and any limitations of stale or missing inventory evidence near the results.
Layout and interaction: Order risk levels consistently across cards, chart, filter, and table. Make product comparison and filtering behavior understandable without requiring users to infer thresholds.
Integration checks: Verify each displayed classification maps directly from current risk results, that filters include every backend classification, and that inventory refresh invalidates dependent risk results.
Priority: Critical.
6. Restock Recommendations
Purpose and current content: Recommendations grouped by urgency, a recommendation table, filters, and CSV export in replenishment_recommendations.py.
Business question: What should be reviewed for replenishment, and how urgent is it?
High issue: The export includes an Output Status distinguishing diagnostic/provisional results from results requiring business-owner review, but that status is not comparably prominent in the page UI.
Decision support: Surface that status before the user acts or exports. Explain that recommendations are decision support—not purchase orders—and provide the available reason for each recommendation. Do not add budget, supplier, or order-date metrics unless supported by the backend.
Layout and interaction: Keep urgency grouping aligned with table filters and export. Use a visible review-required state for provisional outputs, and make clear that the export reflects active filters.
Integration checks: Compare filtered page data with exported rows, verify status consistency, and confirm recommendations match the same approved category scope and active inventory snapshot.
Priority: High.
7. Product Priorities
Purpose and current content: MCA-based product ranking with factor breakdown, weights, and sensitivity analysis in product_prioritization.py.
Business question: Which products should receive priority under the chosen criteria, and how sensitive is the ranking to weights?
Usability and terminology: Define MCA on first use as a multi-criteria prioritization method. Keep the research method name accessible, but lead with a business-friendly explanation. Explain weight and sensitivity concepts in plain language.
Decision support: Keep ranking, factor contributions, and weight/sensitivity outputs; ensure users can tell which settings are current and that rankings are not certainty guarantees. Do not change criteria, weights, or ranking methodology.
Layout and interaction: Present the ranked result first, then its factor explanation and sensitivity detail. Keep technical methodology available without crowding the default view.
Integration checks: Confirm MCA outputs update after the relevant data or inventory refresh and that displayed factors and sensitivity results are from the same calculation.
Priority: High for interpretability; Medium for layout.
8. Settings
Purpose and current content: Account, data, and system status/settings in settings.py.
Business question: What account and system configuration is active, and where can I manage relevant preferences?
Verified issue: The page reads TESPH_DEPLOYMENT_PLATFORM and TESPH_ENVIRONMENT but displays generic platform/environment text. Show the configured value accurately, or clearly state that it is unavailable/defaulted; do not present generic copy as live configuration.
Decision support: Distinguish configuration from status, and session-only upload timestamps from persisted runtime data. Make any notification preferences and their persistence scope clear.
Layout and interaction: Group account, data freshness, and environment details; make read-only versus editable items visually distinct.
Integration checks: Verify displayed values against their actual source and confirm timestamp behavior across reruns and sessions.
Priority: Medium.
9. Help & Guide
Purpose and current content: Static user guidance in help_user_guide.py.
Business question: How do I use the pages and interpret the results?
Usability issue: Help describes a product-view selection on forecasting that does not match the current category chart selector and searchable SKU table.
Decision support: Explain the business meaning and limits of forecast, risk, MCA, and restock results. Include the “all valid categories” descriptive scope versus “automatically selected Top 3 eligible categories” predictive/prescriptive scope. Clarify that return-adjusted net revenue is not necessarily cash refunds.
Layout and interaction: Organize instructions by task and link each guide section to the relevant page. Keep methodology detail optional.
Integration checks: Review Help against actual controls, labels, validation messages, and empty/error states after UI changes.
Priority: Medium.
10. Authentication and navigation
Purpose and current content: Authentication gates access; st.navigation(..., position="hidden") is paired with custom sidebar navigation in app.py and components.py.
Usability: The sidebar has expanded and collapsed states, grouped links, active-page styling, and a custom header. It is functional in concept, but the collapsed labels are visually clipped and there is no explicit per-link tooltip. Navigation labels and active state need verification at narrow widths and keyboard focus.
Decision support: Keep page groups task-oriented, and ensure the active page and data status remain understandable in both sidebar states.
Integration checks: Test the authenticated and unauthenticated route, every page link, collapse/expand, browser width changes, and session reruns. A targeted authentication navigation test failed to find all expected labels in the rendered sidebar; reconcile that test with actual labels/behavior.
Priority: Medium, with auth and route regressions treated as release blockers.
C. Technical terminology replacement table
These are visible-label proposals only; they do not change identifiers, columns, calculations, or research terminology.

Existing wording or concept	Suggested user-facing wording	Preserve/clarify
Total Transactions	Distinct orders	State that the count is unique order IDs.
Total orders	Distinct orders (all statuses)	Do not imply it uses the completed-order population used by some revenue metrics.
Net Revenue After Returns	Estimated net sales after returned units	Explain that it is not actual cash refunds.
ETL	Data processing	Keep “ETL” in optional technical details.
Forecast horizon	Forecast period	Preserve forecast date range and analytical meaning.
Diagnostics	Model checks	Retain technical diagnostics in optional details.
MCA	Product priority score (multi-criteria method)	Preserve the formal methodology name in the explanation.
Stock-out risk	Risk of running out of stock	Keep backend risk classifications unchanged.
SKU	Product / SKU	Define once; retain SKU where useful for identification.
Provisional/diagnostic output	Preliminary — review before ordering	Keep the exact backend status available in details/export.
Top 3 eligible categories	Selected categories for forecasting	Explain these are automatically selected; do not imply all categories are forecast.
Stock snapshot as-of date	Stock data date	Preserve the exact date represented.
D. Decision-support information audit
Page	Core decision	Keep and make clear	Missing or needs emphasis
Dashboard	What needs attention now?	Existing KPIs, trends, category/product views, alerts, recommendations	Data freshness and metric population definitions
Upload & Manage Data	Is the data valid/current?	Validation, file status, ETL/processing outcome	Persistent success, warning, and error feedback; retained-snapshot state
Sales Performance	What sold in the selected period?	Filtered descriptive metrics and views	Consistent filter population and revenue/order definitions
Sales Forecast	What demand is expected?	Forecast and SKU outputs, model status	Selected category, date coverage, limitations, and unavailable-demand explanations
Inventory Risk	What may run out?	Product-level classification and current-stock context	Critical risk visibility across overview, chart, and filter
Restock Recommendations	What should be reviewed for replenishment?	Urgency and recommended outputs	Prominent provisional status and clear review-before-ordering guidance
Product Priorities	Which products rank higher, and why?	MCA ranking, contribution and sensitivity details	Plain-language interpretation and limits of the ranking
Settings	What configuration is active?	Account, data, and system information	Accurate environment values and persistence scope
Help & Guide	How do I use and interpret the system?	Task and methodology guidance	Match current controls and explain the approved category scope
Do not add fabricated metrics or unsupported explanatory results. Where additional explanation is proposed, use existing backend output (such as eligibility/status data) or identify it as requiring separately approved logic.

E. Frontend-backend integration findings
Verified from source inspection
Approved scope is implemented: descriptive analysis includes valid categories; predictive and prescriptive analyses use the same automatically selected Top 3 eligible categories. The scope logic is in category_scope.py and downstream use is visible in forecasting_pipeline.py and prescriptive_pipeline.py. Preserve it.
State is dataset/snapshot-aware: state.py checks dataset and inventory snapshot identity for derived outputs. Audit invalidation behavior during implementation; do not replace this mechanism casually.
Sales Performance recomputes from its filtered transaction frame. Verify every displayed result and export uses that same frame.
Restock export contains a status that needs corresponding on-page visibility.
Inventory Risk’s UI omits Critical even though the risk classifications can include it.
Stock upload stores feedback but does not render it through its helper.
Metric terminology does not always reflect the underlying population or calculation. In particular, distinct-order counts, completed-order revenue/AOV populations, and return-adjusted revenue need accurate explanations.
Not verified as defects; check during implementation
Whether every page’s cards, charts, filters, and exports refresh together after each upload type.
Whether any cached prepared transactions or retained runtime snapshots can make a page appear fresher than its underlying data.
Whether all unavailable/no-demand states distinguish “no demand” from missing or stale input.
Whether session-held stock/returns timestamps are clearly distinguished from persisted transaction timestamps.
Whether custom navigation and CSS behave consistently in live browser layouts and keyboard use. This audit did not include live-browser visual or assistive-technology testing.
F. Shared design system proposal
Use the current shared styling and components as the foundation—not a replacement. Consolidate page-specific styling only where it reduces inconsistency.

Typography: Establish a small, consistent scale for page title, section title, body, labels, and helper text. Avoid making essential table, status, or navigation text overly small.
Color: Keep the existing warm-neutral canvas, white surfaces, amber brand accent, and semantic status colors. Reserve red/orange/green/blue for consistent error, warning, success, and information meanings; do not signal risk by color alone.
Spacing and shape: Define a shared spacing scale and consistent border radius, border, and shadow rules. Prefer clear grouping and alignment over extra card decoration.
Cards and buttons: Reuse existing shared cards; standardize primary, secondary, disabled, hover, and keyboard-focus states.
Forms and filters: Group related controls, use consistent labels/help text, and show active filter state and its effect on results.
Tables: Keep readable headers, sufficient contrast, visible status labels, and predictable horizontal overflow; ensure responsive behavior does not hide essential fields.
Charts: Use consistent titles, units, date labels, legends, and semantic colors. Provide useful empty-data explanations.
Alerts, tooltips, and states: Standardize error, warning, success, loading, empty, and stale-data patterns. Do not rely on hover-only information.
Responsive and accessibility: Preserve keyboard focus visibility, readable contrast, meaningful labels, and reduced-motion preferences. Test collapsed navigation, narrow layouts, and screen-reader access to key status.
Implementation constraint: Shared styles currently rely on Streamlit DOM data-testid selectors and :has; minimize dependence on unstable internals and test selectors against the installed Streamlit version before broad CSS changes.
G. Sidebar and navigation plan
Keep Streamlit’s existing routing and custom sidebar architecture.
Preserve navigation groups and visible active-page indication.
In the collapsed state, provide accessible labels/tooltips for icon-only links; do not rely on clipped text or hover alone.
Verify text wrapping/overflow, active state, focus ring, and header alignment in both states.
Keep data freshness/status visible in a predictable location without crowding the navigation.
Test state persistence across page links and Streamlit reruns; do not promise persistence across browser sessions unless implemented.
Validate route authorization and all page links with automated tests.
H. Interaction and animation recommendations
Use subtle, short transitions only for sidebar collapse and hover/focus feedback; avoid animated chart entrances and decorative motion.
Respect prefers-reduced-motion.
Give uploads and refreshes a clear processing state, followed by a persistent result that identifies success, warning, or failure.
Keep filter interactions predictable and ensure dependent outputs update together.
Provide actionable empty states and errors that say what happened and what the user can do next.
Ensure all essential tooltip/help content is available without hover.
I. Prioritized implementation roadmap
Priority	Work
Critical	Add Critical risk consistently to Inventory Risk summaries, chart, and filter; test against actual classifications.
High	Wire stock feedback into the page; correct the success display path; verify retained-snapshot and downstream failure messages.
High	Surface provisional/diagnostic status on the Restock Recommendations page and preserve parity with its export.
High	Clarify revenue, order, and return-adjusted metric definitions across Dashboard, Upload, and Sales Performance.
High	Verify consistent Top 3 scope and data freshness across Forecast, Risk, Product Priorities, and Restock pages; do not alter methods.
Medium	Correct Settings values and distinguish persisted from session-only status.
Medium	Update Help to match actual controls, terminology, and approved scope.
Medium	Standardize shared component spacing, typography, status states, and navigation behavior using existing components.
Low	Add optional visual polish only after accessibility and interaction checks; avoid motion or effects that do not improve decision-making.
J. Files and components likely to require modification after approval
Shared navigation, header, components, and CSS: components.py, app.py
Page implementations: dashboard.py, data_upload.py, sales_product_analytics.py, demand_forecast.py, stock_out_risk.py, replenishment_recommendations.py, product_prioritization.py, settings.py, help_user_guide.py
Regression coverage: test_top3_category_scope.py, test_downstream_page_rendering.py, test_stock_upload_ui.py, and test_authentication_navigation.py
Treat category_scope.py, forecasting_pipeline.py, sku_forecasting.py, and prescriptive_pipeline.py as protected analytical behavior unless a separately approved methodology change is requested.
K. Risks and regression testing
Scope/methodology regression: Assert descriptive all-valid-category behavior and identical Top 3 predictive/prescriptive scope. Existing scope tests should remain central.
Stale output risk: Test transaction replacement, stock replacement, and failed downstream refresh; verify old derived results are not presented as current.
Upload feedback risk: Cover successful, invalid, warning, and downstream-failure paths, including reruns and retained valid snapshots.
Risk visibility regression: Test every backend risk label, especially Critical and no-forecast-demand, across cards, charts, filters, and tables.
Export mismatch: Compare exported recommendation rows and statuses to the currently displayed filtered results.
Terminology regression: Check that displayed labels and help preserve calculation meaning.
Navigation/accessibility risk: Test authenticated routes, active-page state, collapsed and expanded navigation, keyboard focus, and narrow layouts.
Test evidence gathered:

Targeted category-scope/downstream tests: 21 passed, 2 failed. One failure is a Sales Performance AppTest fixture that supplies only Order ID while the page requires canonical transaction columns. The other expects an “April 2026 forecast horizon” string that the current UI does not render for that fixture. Reconcile test expectations and page behavior; do not change the analytical method merely to satisfy the test.
Additional stock-upload and authentication tests: 5 passed, 9 failed across those modules. Failures include expected stock feedback, stock date behavior, downstream failure messaging, and all-authorized-navigation label assertions. Treat these as release-validation issues; confirm each against intended behavior and live Streamlit rendering before changing production behavior.
L. Final recommendation
Approve a first implementation phase focused on Critical-risk visibility, upload outcome feedback, and explicit provisional restock status, followed by metric definitions and Settings/Help accuracy. Then refine shared layouts and navigation using the existing Streamlit components. Keep all backend calculations, risk thresholds, MCA criteria, replenishment formulas, and the approved Top 3 category-selection behavior unchanged.

No redesign has begun.