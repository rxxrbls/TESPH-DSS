
"""Decision-support overview backed by the processed session dataset."""

from datetime import date
from html import escape
import os

import streamlit as st
from utils.release_presentation import recommendation_display_rows, attach_verified_variation
import pandas as pd
from analytics_calculations import (
    calculate_product_performance,
    calculate_sales_summary,
    calculate_sales_trends,
)
from methodology_config import TREND_FREQUENCY
from utils.display_filters import _sales_filter_metadata, coverage_title, sales_filters

from utils.analytics_display import (
    currency,
    number,
    render_category_mix,
    render_priority_recommendations,
    render_product_performance,
    render_sales_trend,
)
from utils.components import (
    empty_state,
    guard_protected_page,
    info_message,
    kpi_card,
    primary_button,
    page_eyebrow,
    render_page_shell,
    section_header,
)
from utils.state import (
    DataStatus,
    ensure_derived_outputs_for_active_dataset,
    ensure_prescriptive_results_loaded,
    get_analytics_error_message,
    get_analytics_results,
    get_data_status,
    get_inventory_data,
    get_inventory_snapshot_metadata,
    get_inventory_validation,
    get_prescriptive_error_message,
    get_prepared_transactions,
    get_recommendation_results,
    get_risk_results,
)



@st.cache_data(show_spinner=False, max_entries=8)
def _dashboard_analytics_keyed(cache_key: tuple, _transactions: pd.DataFrame):
    return {
        "sales_summary": calculate_sales_summary(_transactions),
        "product_performance": calculate_product_performance(_transactions),
        "sales_trends": calculate_sales_trends(_transactions, frequency=TREND_FREQUENCY),
    }


@st.cache_data(show_spinner=False, max_entries=8)
def _dashboard_analytics(transactions: pd.DataFrame, coverage_end: str):
    return {
        "sales_summary": calculate_sales_summary(transactions),
        "product_performance": calculate_product_performance(transactions),
        "sales_trends": calculate_sales_trends(transactions, frequency=TREND_FREQUENCY),
    }


def _reset_dashboard_filters(minimum, maximum) -> None:
    st.session_state["dashboard_applied_filters"] = None
    st.session_state["dashboard_date_draft"] = (minimum, maximum)
    st.session_state["dashboard_category_draft"] = []


def _db_icon(name: str, size: int = 28) -> str:
    paths = {
        "home": '<path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z"/>',
        "chart": '<path d="M3 21h18M6 17v-5h3v5M11 17V8h3v9M16 17V4h3v13"/>',
        "mix": '<rect x="4" y="5" width="16" height="16" rx="2"/><path d="M3 9h18M8 3v4M16 3v4"/>',
        "trophy": '<path d="M8 21h8m-4-4v4M7 4h10v7a5 5 0 0 1-10 0V4ZM7 6H4v3a4 4 0 0 0 4 4m9-7h3v3a4 4 0 0 1-4 4"/>',
        "target": '<circle cx="11" cy="13" r="9"/><circle cx="11" cy="13" r="5"/><circle cx="11" cy="13" r="1"/><path d="m12 12 9-9M17 3h4v4"/>',
        "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/>',
        "filter": '<path d="M4 4h16l-6 8v6l-4 2v-8Z"/>',
        "coins": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 2 16 2 16 0V5M4 11v6c0 4 16 4 16 0v-6"/>',
        "cart": '<circle cx="9" cy="21" r="1"/><circle cx="19" cy="21" r="1"/><path d="M2 3h3l2.5 12h12l2-9H6"/>',
        "box": '<path d="m12 2 9 5v10l-9 5-9-5V7l9-5Z"/><path d="m3 7 9 5 9-5M12 12v10"/>',
        "tag": '<path d="M20 13 12 21 3 12V4h8l9 9Z"/><circle cx="7.5" cy="8" r="1"/>',
    }
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
            'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
            'stroke-linejoin="round" aria-hidden="true">' + paths[name] + '</svg>')


def _db_heading(title: str, subtitle: str, icon: str) -> None:
    st.markdown(
        '<div class="db-section-head"><span class="db-section-icon">'
        + _db_icon(icon, 30) + '</span><div class="db-section-copy"><h3>'
        + escape(title) + '</h3><p>' + escape(subtitle)
        + '</p></div></div>', unsafe_allow_html=True
    )


def _db_filter_header(coverage_text: str) -> None:
    st.markdown(
        '<div class="db-filter-header">'
        '<strong class="db-filter-title">' + _db_icon("filter", 18) + 'Filter Results</strong>'
        '<div class="db-coverage">' + _db_icon("calendar", 17) +
        '<span>Sales data coverage: <strong>' + escape(coverage_text) + '</strong></span></div>'
        '</div>',
        unsafe_allow_html=True,
    )


guard_protected_page()
with st.spinner("Preparing your dashboard. The first load may take a few seconds..."):
    ensure_derived_outputs_for_active_dataset(include_forecast=False)
prescriptive_status = ensure_prescriptive_results_loaded()
render_page_shell("Dashboard", "Overview")

# Dashboard-specific styling based on the reference design.
st.markdown(
    """
    <style>
    [data-testid="stElementContainer"]:has(.dashboard-second-row-anchor) {
        display: none !important;
    }

    [data-testid="stElementContainer"]:has(.dashboard-second-row-anchor)
    + [data-testid="stHorizontalBlock"] .dashboard-recommendations-title {
        margin-top: .5rem !important;
    }

    .dashboard-top-title {
        margin: 0 !important;
    }

    .dashboard-overview-heading {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 1rem;
        margin: 0 0 .35rem;
    }

    .dashboard-sales-coverage {
        display: flex;
        align-items: center;
        gap: .65rem;
        width: fit-content;
        max-width: 100%;
        margin: 0;
        padding: .55rem .8rem;
        border: 1px solid #e8dfcb;
        border-radius: .55rem;
        background: #fffaf0;
        color: #554a35;
    }

    .dashboard-sales-coverage-icon {
        display: grid;
        flex: 0 0 1.4rem;
        place-items: center;
        width: 1.4rem;
        height: 1.4rem;
        border-radius: 50%;
        background: #f5e8c8;
        color: #8c6515;
        font-size: .78rem;
        font-weight: 800;
        line-height: 1;
    }

    .dashboard-sales-coverage-copy {
        display: flex;
        flex-wrap: wrap;
        align-items: baseline;
        gap: .2rem .55rem;
        min-width: 0;
        font-size: .8rem;
        line-height: 1.4;
    }

    .dashboard-sales-coverage-label {
        color: #6a5a36;
        font-weight: 700;
    }

    .dashboard-sales-coverage-value {
        color: #403a30;
    }

    .dashboard-recommendations-title {
        margin-bottom: .12rem !important;
    }

    .dashboard-recommendations-error {
        display: flex;
        align-items: flex-start;
        gap: .75rem;
        padding: .85rem 1rem;
        border: 1px solid #fecaca;
        border-left: 4px solid #dc2626;
        border-radius: .65rem;
        background: #fff5f5;
        color: #7f1d1d;
    }

    .dashboard-recommendations-error-icon {
        display: flex;
        flex: 0 0 1.35rem;
        align-items: center;
        justify-content: center;
        width: 1.35rem;
        height: 1.35rem;
        margin-top: .08rem;
        border-radius: 50%;
        background: #fee2e2;
        color: #b91c1c;
        font-size: .85rem;
        font-weight: 800;
        line-height: 1;
    }

    .dashboard-recommendations-error-title {
        margin: 0 0 .2rem;
        color: #991b1b;
        font-size: .9rem;
        font-weight: 750;
        line-height: 1.3;
    }

    .dashboard-recommendations-error-copy {
        margin: 0;
        color: #7f1d1d;
        font-size: .82rem;
        line-height: 1.45;
    }

    [data-testid="stElementContainer"]:has(
        div.st-key-view_all_recommendations
    ) {
        display: flex !important;
        justify-content: flex-end !important;
        width: 100% !important;
    }

    div.st-key-view_all_recommendations {
        width: auto !important;
        flex: 0 0 auto !important;
        align-self: flex-end !important;
        margin: 0 0 0 auto !important;
        transform: translateY(1.15rem);
    }

    div.st-key-view_all_recommendations .stButton {
        width: fit-content !important;
        margin-left: auto !important;
    }

    div.st-key-view_all_recommendations .stButton > button[kind="secondary"],
    div.st-key-view_all_recommendations button[kind="secondary"],
    div.st-key-view_all_recommendations button[kind="secondary"] p {
        width: auto !important;
        margin-left: auto !important;
        min-height: auto !important;
        height: auto !important;
        padding: 0 !important;

        background: transparent !important;
        background-color: transparent !important;
        background-image: none !important;

        border: 0 !important;
        outline: 0 !important;
        box-shadow: none !important;

        color: var(--tesph-brand) !important;
        font-size: .82rem !important;
        font-weight: 800 !important;
        line-height: 1.2 !important;
        cursor: pointer !important;
    }

    div.st-key-view_all_recommendations .stButton > button[kind="secondary"]:hover,
    div.st-key-view_all_recommendations .stButton > button[kind="secondary"]:focus,
    div.st-key-view_all_recommendations .stButton > button[kind="secondary"]:focus-visible,
    div.st-key-view_all_recommendations .stButton > button[kind="secondary"]:active,
    div.st-key-view_all_recommendations button[kind="secondary"]:hover,
    div.st-key-view_all_recommendations button[kind="secondary"]:focus,
    div.st-key-view_all_recommendations button[kind="secondary"]:focus-visible,
    div.st-key-view_all_recommendations button[kind="secondary"]:active {
        background: transparent !important;
        background-color: transparent !important;
        background-image: none !important;

        border: 0 !important;
        outline: 0 !important;
        box-shadow: none !important;

        color: var(--tesph-brand-strong) !important;
    }

    /* Only change text color on hover, focus, or click. */
    div.st-key-view_all_recommendations button:hover *,
    div.st-key-view_all_recommendations button:hover p,
    div.st-key-view_all_recommendations button:focus *,
    div.st-key-view_all_recommendations button:focus p,
    div.st-key-view_all_recommendations button:focus-visible *,
    div.st-key-view_all_recommendations button:focus-visible p,
    div.st-key-view_all_recommendations button:active *,
    div.st-key-view_all_recommendations button:active p {
        color: var(--tesph-brand-strong) !important;
    }


    div.st-key-view_all_recommendations a,
    div.st-key-view_all_recommendations a p {
        color:var(--tesph-brand) !important; font-size:.82rem !important;
        font-weight:800 !important; text-decoration:none !important;
        padding:0 !important; background:transparent !important;
    }
    div.st-key-view_all_recommendations a:hover {color:var(--tesph-brand-strong) !important;}

    /* Dashboard reference: consistent icon/text alignment and card geometry */
    .db-hero{display:flex;align-items:center;gap:16px;margin:0 0 10px;margin-top:-6rem!important;padding:5px 0 8px}
    .db-hero-icon{width:61px;height:61px;flex:0 0 61px;border-radius:14px;background:linear-gradient(140deg,#f2c568,#da9418);color:#fff;display:grid;place-items:center;box-shadow:0 5px 12px #a97a2420}
    .db-hero-copy{display:flex;flex-direction:column;justify-content:center;gap:5px;min-width:0}
    .db-hero h1{font-size:31px!important;line-height:1.15!important;color:#111b32!important;margin:0!important;padding:0!important;font-weight:800!important}
    .db-hero p{font-size:13px!important;line-height:1.35!important;color:#34435b!important;margin:0!important;padding:0!important}
    .db-filter-header{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:.45rem 1rem}
    .db-filter-title,.db-coverage{display:flex;align-items:center;gap:8px;min-width:0;max-width:100%}
    .db-coverage{font-size:11px;color:#4a3617;overflow-wrap:anywhere}
    .db-coverage svg{flex-shrink:0;color:#98640b}
    .db-coverage strong{font-weight:500}
    .db-kpi{box-sizing:border-box;display:flex;align-items:center;gap:13px;min-height:122px;padding:15px 14px;margin-bottom:14px;border:1px solid #eee7dc;border-radius:15px;background:linear-gradient(120deg,#fffdf9,#fff);box-shadow:0 3px 9px #52391b0c}
    .db-kpi-icon{display:grid;place-items:center;flex:0 0 55px;width:55px;height:55px;border-radius:13px;background:#fff7e7;color:#d38c00}
    .db-kpi-content{display:flex;flex-direction:column;justify-content:center;gap:7px;min-width:0}
    .db-kpi-content strong{font-size:12px;line-height:1.15;color:#131b2c;font-weight:750}
    .db-kpi-content b{font-size:clamp(18px,1.65vw,26px);line-height:1.14;color:#111;font-weight:850;white-space:nowrap}
    .db-kpi-content small{font-size:11px;line-height:1.3;color:#39535a}
    .st-key-db_trend_panel,.st-key-db_mix_panel,.st-key-db_products_panel,.st-key-db_recommendations_panel{box-sizing:border-box;border:1px solid #eee6d9;border-radius:15px;background:#fff;box-shadow:0 4px 12px #5d42150c;padding:14px 15px!important;margin-bottom:14px}
    .db-section-head{display:flex;align-items:center;gap:12px;margin:0 0 9px}
    .db-section-icon{display:flex;align-items:center;justify-content:center;flex:0 0 34px;width:34px;height:39px;color:#d79008}
    .db-section-copy{display:flex;flex-direction:column;justify-content:center;gap:4px;min-width:0}
    .db-section-copy h3{font-size:18px!important;line-height:1.2!important;margin:0!important;padding:0!important;color:#101b32!important;font-weight:800!important}
    .db-section-copy p{font-size:11.5px!important;line-height:1.35!important;margin:0!important;padding:0!important;color:#38445a!important}
    .st-key-db_trend_panel [data-testid="stVerticalBlock"],.st-key-db_mix_panel [data-testid="stVerticalBlock"],.st-key-db_products_panel [data-testid="stVerticalBlock"],.st-key-db_recommendations_panel [data-testid="stVerticalBlock"]{gap:7px!important}
    div.st-key-view_all_recommendations{transform:none!important;align-self:flex-end!important}
    .st-key-db_recommendations_panel{position:relative}
    .st-key-db_recommendations_panel div.st-key-view_all_recommendations{position:absolute!important;right:17px;top:17px;z-index:2}
    @media(max-width:1100px){.db-kpi{gap:8px;padding:10px}.db-kpi-icon{flex-basis:42px;width:42px;height:47px}.db-kpi-icon svg{width:26px;height:26px}.db-kpi-content b{font-size:20px}}
    @media(max-width:700px){.db-kpi{min-height:98px}.db-section-head{gap:8px}}

    /* All dashboard visualizations now live inside their matching card containers. */
    .st-key-db_trend_panel,.st-key-db_mix_panel,.st-key-db_products_panel,.st-key-db_recommendations_panel{overflow:hidden;padding:13px 15px 15px!important}
    .st-key-db_trend_panel [data-testid="stPlotlyChart"],.st-key-db_mix_panel [data-testid="stPlotlyChart"],.st-key-db_products_panel [data-testid="stPlotlyChart"]{width:100%!important}
    .st-key-db_trend_panel [data-testid="stVerticalBlock"],.st-key-db_mix_panel [data-testid="stVerticalBlock"],.st-key-db_products_panel [data-testid="stVerticalBlock"],.st-key-db_recommendations_panel [data-testid="stVerticalBlock"]{gap:8px!important}
    /* Only the two native shared form submit controls; preserve button surface shadows. */
    .stApp .st-key-display_panel_dashboard [data-testid="stFormSubmitButton"] button,
    .stApp .st-key-display_panel_dashboard [data-testid="stFormSubmitButton"] button:is(:hover,:active,:focus,:focus-visible),
    .stApp .st-key-display_panel_dashboard [data-testid="stFormSubmitButton"] button *,
    .stApp .st-key-display_panel_dashboard [data-testid="stFormSubmitButton"] button:is(:hover,:active,:focus,:focus-visible) *{color:#FFFFFF!important;-webkit-text-fill-color:#FFFFFF!important;text-shadow:none!important;filter:none!important;-webkit-filter:none!important;-webkit-text-stroke:0!important}
    .stApp .st-key-display_panel_dashboard [data-testid="stFormSubmitButton"] button *,
    .stApp .st-key-display_panel_dashboard [data-testid="stFormSubmitButton"] button *::before,
    .stApp .st-key-display_panel_dashboard [data-testid="stFormSubmitButton"] button *::after{box-shadow:none!important;text-shadow:none!important;filter:none!important;-webkit-filter:none!important}
    .stApp .st-key-display_panel_dashboard [data-testid="stFormSubmitButton"] button::before,
    .stApp .st-key-display_panel_dashboard [data-testid="stFormSubmitButton"] button::after{text-shadow:none!important;filter:none!important;-webkit-filter:none!important}
    .stApp .st-key-display_panel_dashboard [data-testid="stFormSubmitButton"] button svg [stroke]:not([stroke="none"]),
    .stApp .st-key-display_panel_dashboard [data-testid="stFormSubmitButton"] button svg[stroke]:not([stroke="none"]){stroke:#FFFFFF!important}
    .stApp .st-key-display_panel_dashboard [data-testid="stFormSubmitButton"] button svg [fill]:not([fill="none"]),
    .stApp .st-key-display_panel_dashboard [data-testid="stFormSubmitButton"] button svg[fill]:not([fill="none"]){fill:#FFFFFF!important}
    </style>
    """,
    unsafe_allow_html=True,
)


st.markdown(
    '<div class="db-hero"><span class="db-hero-icon">' + _db_icon("home", 37) +
    '</span><div class="db-hero-copy">' + page_eyebrow(__file__) + '<h1>'
    + coverage_title("Dashboard", "This page covers all product categories in your store.") + '</h1>'
    '<p>A quick overview of your store’s performance, inventory, and key recommendations.</p>'
    '</div></div>',
    unsafe_allow_html=True,
)


# ---------------------------------------------------------
# DATA AVAILABILITY CHECK
# ---------------------------------------------------------

if get_data_status() is not DataStatus.DATA_READY:
    empty_state(
        "No data available yet",
        "Upload your Shopee transaction file to begin analysis.",
        "Data",
    )

    left, action, right = st.columns([1, 1.15, 1])

    with action:
        if primary_button("Upload data", key="go_to_upload"):
            st.switch_page("pages/data_upload.py")

    st.stop()


# ---------------------------------------------------------
# ANALYTICS AVAILABILITY CHECK
# ---------------------------------------------------------

analytics = get_analytics_results()

if (
    not analytics
    or analytics.get("sales_summary") is None
    or analytics["sales_summary"].empty
):
    empty_state(
        "Analytics are not available",
        "Your transaction data completed ETL, but the descriptive "
        "analytics output is unavailable for this session.",
        "Data",
    )

    if get_analytics_error_message():
        info_message(get_analytics_error_message())

    st.stop()


# ---------------------------------------------------------
# STOCK-OUT RISK ALERT
# Preserved from the second code.
# ---------------------------------------------------------

inventory_data = get_inventory_data()
inventory_validation = get_inventory_validation()
from utils.assessment_dates import current_decision_rows
all_risk_data = get_risk_results()
risk_data = current_decision_rows(all_risk_data)
historical_comparison = isinstance(all_risk_data, pd.DataFrame) and not all_risk_data.empty and risk_data.empty


stock_data_available = (
    isinstance(inventory_data, pd.DataFrame)
    and not inventory_data.empty
    and isinstance(inventory_validation, dict)
    and bool(inventory_validation.get("valid", False))
)
valid_risk_structure = (
    isinstance(risk_data, pd.DataFrame)
    and not risk_data.empty
    and {"SKU", "Current Stock", "Stock-Out Risk"}.issubset(risk_data.columns)
)
has_assessment_records = (
    valid_risk_structure
    and risk_data[["SKU", "Current Stock"]].notna().all(axis=1).any()
)

if valid_risk_structure:
    valid_risk_rows = risk_data.dropna(
        subset=["SKU", "Current Stock", "Stock-Out Risk"]
    )

    crit_count = int(
        (valid_risk_rows["Stock-Out Risk"].astype(str) == "Critical").sum()
    )

    high_count = int(
        (valid_risk_rows["Stock-Out Risk"].astype(str) == "High").sum()
    )

    if crit_count > 0 or high_count > 0:
        st.warning(
            f"⚠️ **Potential risk — verify before action**: "
            f"{crit_count} Critical and {high_count} High "
            "stock-out risk item(s) detected. "
            "Navigate to **Replenishment Recommendations** "
            "to review purchasing quantities."
        )
elif stock_data_available and not historical_comparison:
    snapshot_metadata = get_inventory_snapshot_metadata() or {}
    downstream_status = snapshot_metadata.get("downstream_status", "pending")
    status_message = get_prescriptive_error_message()
    if not status_message:
        status_message = (
            "Validated stock inventory is active. Risk and replenishment outputs are pending; "
            "open Inventory Risk to prepare them."
            if downstream_status == "pending"
            else "Validated stock inventory is active, but its dependent outputs could not be refreshed. Open Inventory Risk to review the issue."
        )
    info_message(status_message)


# ---------------------------------------------------------
# STORE OVERVIEW
# ---------------------------------------------------------

transactions = get_prepared_transactions()
filtered_transactions = transactions
selected_categories: list[str] = []
local_review_mode = os.getenv("TESPH_LOCAL_REVIEW_MODE")
coverage_text = "Unavailable"
tx_bounds = None
if isinstance(transactions, pd.DataFrame) and "order_date" in transactions:
    _dates_series, tx_bounds, _, _ = _sales_filter_metadata(transactions)
    if tx_bounds is not None:
        coverage_text = (
            f"{tx_bounds[0]:%B} {tx_bounds[0].day}, {tx_bounds[0].year} "
            "– "
            f"{tx_bounds[1]:%B} {tx_bounds[1].day}, {tx_bounds[1].year}"
        )

if (local_review_mode == "synthetic"
        and st.session_state.get("active_dataset_id") == f"synthetic-{os.getenv('TESPH_LOCAL_SCENARIO_ID')}"):
    gap = (date(2026, 4, 25), date(2026, 9, 9))
    def show_demo_gap():
        st.session_state["dashboard_display_filters"] = [gap, []]
        st.session_state["dashboard_display_filters_0"] = gap
        st.session_state["dashboard_display_filters_1"] = []

    st.button("Show simulated gap · April 25–September 9", on_click=show_demo_gap)

sales_view = analytics
if isinstance(transactions, pd.DataFrame) and {"order_date", "final_category"}.issubset(transactions):
    filtered_transactions, coverage_end = sales_filters(
        "dashboard", transactions, render_header=lambda: _db_filter_header(coverage_text)
    )
    applied_filters = st.session_state.get("dashboard_display_filters")
    period_sel = None
    if isinstance(applied_filters, (list, tuple)) and applied_filters:
        if isinstance(applied_filters[0], (tuple, list)) and len(applied_filters[0]) == 2:
            period_sel = (applied_filters[0][0], applied_filters[0][1])
        if len(applied_filters) >= 2 and isinstance(applied_filters[1], list):
            selected_categories = list(applied_filters[1])
    if coverage_end is None or filtered_transactions.empty:
        st.info("No valid transactions match these filters.")
        sales_view = {}
    elif tx_bounds is not None and period_sel == tx_bounds and not selected_categories and analytics:
        sales_view = analytics
    else:
        ds_id = st.session_state.get("active_dataset_id")
        if ds_id:
            cache_key = (str(ds_id), str(period_sel), tuple(sorted(selected_categories)), len(transactions), len(filtered_transactions), str(coverage_end))
            sales_view = _dashboard_analytics_keyed(cache_key, filtered_transactions)
        else:
            sales_view = _dashboard_analytics(filtered_transactions, str(coverage_end))

summary = sales_view["sales_summary"].iloc[0] if sales_view else None
if summary is not None and local_review_mode in {"real", "synthetic"}:
    review_counts = st.columns(2)
    review_counts[0].metric("Qualifying sales lines in selection", number(summary["Demand Line Count"]))
    review_counts[1].metric("Qualifying sold units in selection", number(summary["Gross Demand"]))

if summary is not None:
    kpis = (
        (
            "Gross revenue",
            currency(summary["Gross Revenue"]),
            False,
        ),
        (
            "Distinct orders (all statuses)",
            number(summary["Order Count"]),
            False,
        ),
        (
            "Products",
            number(summary["Product Count"]),
            False,
        ),
        (
            "Average order value",
            currency(summary["Average Order Value"]),
            False,
        ),
    )

    for column, (label, value, accent), icon_name, subtitle in zip(
        st.columns(4, gap="small"),
        kpis,
        ("coins", "cart", "box", "tag"),
        ("Total sales before returns", "All order statuses",
         "Product/variation records", "Per qualifying sales order"),
        strict=True,
    ):
        with column:
            st.markdown(
                '<div class="db-kpi"><span class="db-kpi-icon">' + _db_icon(icon_name, 33)
                + '</span><div class="db-kpi-content"><strong>' + escape(label.title())
                + '</strong><b>' + escape(value) + '</b><small>'
                + escape(subtitle) + '</small></div></div>',
                unsafe_allow_html=True,
            )


# ---------------------------------------------------------
# FIRST ROW: SALES TREND AND CATEGORY MIX
# ---------------------------------------------------------

trend_column, mix_column = st.columns(
    (1.45, 1),
    gap="medium",
)

with trend_column:
    with st.container(key="db_trend_panel"):
        _db_heading("Sales Trend", "Track your monthly sales performance (net after returns).", "chart")

        if not render_sales_trend(
            sales_view.get("sales_trends"),
            height=360,
        ):
            info_message(
                "Sales trend data is unavailable for this processed dataset."
            )


with mix_column:
    with st.container(key="db_mix_panel"):
        _db_heading("Category Mix", "Share of net revenue after returns by category.", "mix")

        if not render_category_mix(
            sales_view.get("sales_trends"),
            height=360,
        ):
            info_message(
                "Category mix data is unavailable for this processed dataset."
            )


# ---------------------------------------------------------
# SECOND ROW SPACING ANCHOR
# ---------------------------------------------------------

st.markdown(
    '<span class="dashboard-second-row-anchor" '
    'aria-hidden="true"></span>',
    unsafe_allow_html=True,
)


# ---------------------------------------------------------
# SECOND ROW: PRODUCT PERFORMANCE AND RECOMMENDATIONS
# ---------------------------------------------------------

products_column, recommendations_column = st.columns(
    (1.35, 1),
    gap="medium",
)


with products_column:
    with st.container(key="db_products_panel"):
        _db_heading("Top-Performing Products", "Product variations ranked by gross revenue.", "trophy")

        if not render_product_performance(
            sales_view.get("product_performance"),
            height=340,
            transactions=filtered_transactions if isinstance(filtered_transactions, pd.DataFrame) else transactions,
        ):
            info_message(
                "Product performance data is unavailable for this processed dataset."
            )


with recommendations_column:
    applied = st.session_state.get("dashboard_display_filters")
    period = applied[0] if isinstance(applied, (list, tuple)) and applied else None
    recommendations, historical_recommendations = recommendation_display_rows(
        get_recommendation_results(), period, selected_categories)

    from utils.state import get_forecast_results
    forecast_mapping = (get_forecast_results() or {}).get("sku_mapping")
    recommendations = attach_verified_variation(recommendations, transactions, forecast_mapping)
    recommendations_available = (
        recommendations is not None
        and not recommendations.empty
    )

    with st.container(key="db_recommendations_panel"):
        _db_heading(
            "Priority Recommendations",
            ("Historical recommendations from the selected dates are for review only."
             if historical_recommendations else "Key products to review for restocking and inventory planning."),
            "target",
        )
        if recommendations_available:
            with st.container(key="view_all_recommendations"):
                st.page_link("pages/replenishment_recommendations.py", label="View all \u2192")

        if not render_priority_recommendations(
            recommendations,
            height=310, historical=historical_recommendations,
        ):
            recommendation_message = ("No date-supported saved recommendations match this selection. Review the Restock Recommendations page; current purchasing is not supported." if historical_comparison else get_prescriptive_error_message())
            if not recommendation_message and selected_categories and isinstance(recommendations, pd.DataFrame):
                recommendation_message = "No recommendations match the selected categories."
            recommendation_message = recommendation_message or (
                "Priority Recommendations are pending generation for the current dataset."
                if prescriptive_status == "pending"
                else "Priority recommendations are unavailable for the current inputs."
            )
            st.markdown(
                '<div class="dashboard-recommendations-error" role="alert">'
                '<span class="dashboard-recommendations-error-icon" '
                'aria-hidden="true">!</span>'
                '<div>'
                '<p class="dashboard-recommendations-error-title">'
                'Priority recommendations unavailable'
                '</p>'
                '<p class="dashboard-recommendations-error-copy">'
                f"{escape(recommendation_message)}"
                '</p>'
                '</div>'
                '</div>',
                unsafe_allow_html=True,
            )
