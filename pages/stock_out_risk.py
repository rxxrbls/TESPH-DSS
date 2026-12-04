
"""Stock-out risk dashboard."""

from __future__ import annotations

import html

import pandas as pd
import streamlit as st
from utils.product_identity_display import identity_markup, IDENTITY_CSS
from utils.display_export import cached_public_csv
from utils.restock_explain import display_quantity
from utils.release_presentation import item_code_label, public_export, attach_verified_variation, display_product
from utils.restock_guidance import before_restock, decision_guidance

from category_scope import scope_notice
from utils.display_filters import (
    ALL_CATEGORIES, approved_categories, coverage_title, display_rows,
    filter_panel, saved_date, supports_date, exact_product_filter,
)
from utils.components import (
    empty_state,
    guard_protected_page,
    info_message,
    page_eyebrow,
    render_page_shell,
    section_header,
)
from utils.state import (
    DataStatus,
    ensure_derived_outputs_for_active_dataset,
    get_analytics_results,
    get_data_status,
    get_forecast_results,
    get_mca_results,
    get_prescriptive_error_message,
    get_risk_results,
)


RISK_FILTER_KEY = "stock_out_risk_filter"
MOVEMENT_FILTER_KEY = "stock_out_risk_movement_filter"
FORECAST_FILTER_KEY = "stock_out_risk_forecast_filter"
PRODUCT_SELECT_KEY = "stock_out_risk_product"
PRODUCT_SEARCH_KEY = "stock_out_risk_search"

DISPLAY_COLUMNS = [
    "Product",
    "Current Stock",
    "Forecast Demand",
    "Days of Supply (Runout Time)",
    "Movement",
    "Sales Velocity (units/day)",
    "Stock-Out Risk",
    "Priority",
]

RISK_COLORS = {
    "Critical": "#9F1239",
    "High": "#B84F3F",
    "Medium": "#C99416",
    "Low": "#3D7A53",
    "No Forecast Demand": "#81786D",
    "Insufficient Stock Data": "#526B84",
}

RISK_LEVELS = (
    "Critical",
    "High",
    "Medium",
    "Low",
    "No Forecast Demand",
    "Insufficient Stock Data",
)


def calculate_days_of_supply(stock_value: object, demand_value: object) -> str:
    """Display-only stock cover based on the seven-day forecast total."""
    stock = pd.to_numeric(stock_value, errors="coerce")
    demand = pd.to_numeric(demand_value, errors="coerce")

    if pd.isna(stock) or pd.isna(demand) or stock < 0 or demand < 0:
        return "Unavailable"

    if demand == 0:
        return "No Forecast Demand"

    return f"{float(stock) / (float(demand) / 7):.1f} days"


def filter_risk_records(
    base: pd.DataFrame,
    risk_filter: str,
    search_query: str,
    movement_filter: str = "All",
    forecast_filter: str = "All",
) -> pd.DataFrame:
    """Filter display rows without altering risk classifications."""
    filtered = base.copy()

    if movement_filter != "All":
        filtered = filtered.loc[
            filtered["Movement Classification"].eq(movement_filter).fillna(False)
        ]

    if risk_filter != "All":
        filtered = filtered.loc[
            filtered["Stock-Out Risk"].astype(str).eq(risk_filter)
        ]

    if forecast_filter == "No Forecast Demand":
        filtered = filtered.loc[
            filtered["Stock-Out Risk"].eq("No Forecast Demand").fillna(False)
        ]

    query = search_query.strip()

    if query:
        product = filtered["Product"].astype("string").fillna("")
        sku = filtered["SKU"].astype("string").fillna("")

        filtered = filtered.loc[
            product.str.contains(query, case=False, regex=False)
            | sku.str.contains(query, case=False, regex=False)
        ]

    return filtered


def _frame(value: object) -> pd.DataFrame:
    return value if isinstance(value, pd.DataFrame) else pd.DataFrame()


def _inject_stock_risk_styles() -> None:
    st.markdown(
        """
        <style>
        .risk-page-title {
            margin-top:-.5rem !important;
        }

        .risk-card {
            min-height:5.4rem;
            margin-bottom:.55rem;
            padding:.7rem .85rem;
            border:1px solid var(--tesph-border);
            border-radius:var(--tesph-radius);
            background:var(--tesph-surface);
            box-shadow:var(--tesph-shadow);
            display:flex;
            flex-direction:column;
            align-items:center;
            justify-content:center;
            text-align:center;
        }

        .risk-card-title {
            margin:0 0 .22rem;
            color:var(--tesph-text-muted);
            font-size:.7rem;
            font-weight:700;
        }

        .risk-card-value {
            margin:0;
            color:var(--tesph-text);
            font-size:1.55rem;
            line-height:1;
            font-weight:750;
        }

        .risk-card-note {
            display:block;
            margin:.22rem 0 0;
            color:var(--tesph-text-subtle);
            font-size:.68rem;
            line-height:1.2;
        }

        .risk-summary-classification {
            display:flex;
            align-items:center;
            justify-content:space-between;
            gap:.5rem;
            padding:.15rem .1rem;
            color:var(--tesph-text-muted);
            font-size:.78rem;
        }

        .risk-summary-classification strong {
            color:var(--tesph-text);
            font-weight:750;
            text-align:right;
        }

        .st-key-stock_out_risk_product {
            padding-top:1.65rem;
        }

        .st-key-stock_forecast_panel {
            margin-top:.1rem;
        }

        .st-key-stock_out_risk_product .react-aria-ComboBox > [role="group"] {
            border:1.5px solid #D9980F !important;
            border-radius:var(--tesph-radius) !important;
            background-color:#FFFFFF !important;
            color:#22201D !important;
            box-shadow:none !important;
            outline:none !important;
        }

        .st-key-stock_out_risk_product .react-aria-ComboBox input {
            background:transparent !important;
            color:#22201D !important;
            caret-color:#22201D !important;
        }

        .st-key-stock_out_risk_product .react-aria-ComboBox button {
            border:0 !important;
            background:transparent !important;
            color:#22201D !important;
            box-shadow:none !important;
        }

        .st-key-stock_out_risk_product .react-aria-ComboBox button svg {
            color:#22201D !important;
            fill:#22201D !important;
        }

        .st-key-stock_out_risk_product .react-aria-ComboBox > [role="group"]:hover {
            border-color:#B77908 !important;
        }

        .st-key-stock_out_risk_product .react-aria-ComboBox > [role="group"]:focus-within {
            border-color:#B77908 !important;
            background-color:#FFFFFF !important;
            box-shadow:0 0 0 3px rgba(217, 152, 15, 0.24) !important;
            outline:none !important;
        }

        .st-key-stock_out_risk_product .react-aria-ComboBox input:focus,
        .st-key-stock_out_risk_product .react-aria-ComboBox *:focus {
            outline:none !important;
            box-shadow:none !important;
        }

        .st-key-stock_out_risk_product .react-aria-ComboBox span {
            color:#22201D !important;
        }

        .risk-overview-kpi {
            display:flex;
            min-height:6.45rem;
            height:100%;
            flex-direction:column;
            align-items:center;
            justify-content:center;
            padding:1rem 1.05rem;
            border:1px solid var(--tesph-border);
            border-radius:var(--tesph-radius);
            background:var(--tesph-surface);
            box-shadow:var(--tesph-shadow);
            text-align:center;
        }

        .risk-overview-kpi-high {
            border-color:#E8B7B0;
            background:#FFF4F2;
        }

        .risk-overview-kpi-critical {
            border-color:#E5B6C4;
            background:#FFF2F6;
        }

        .risk-overview-kpi-medium {
            border-color:#E8D18A;
            background:#FFFAE9;
        }

        .risk-overview-kpi-low {
            border-color:#BFD9C7;
            background:#F1F8F3;
        }

        .risk-overview-kpi[data-risk-condition] {
            border-color:#CBD5E1;
            background:#F8FAFC;
        }

        .risk-overview-kpi-label {
            color:var(--tesph-text-subtle);
            font-size:.68rem;
            font-weight:700;
            letter-spacing:.04em;
            text-transform:uppercase;
        }

        .risk-overview-kpi-high .risk-overview-kpi-label,
        .risk-overview-kpi-high .risk-overview-kpi-value {
            color:#A13D32;
        }

        .risk-overview-kpi-critical .risk-overview-kpi-label,
        .risk-overview-kpi-critical .risk-overview-kpi-value {
            color:#8B1538;
        }

        .risk-overview-kpi-medium .risk-overview-kpi-label,
        .risk-overview-kpi-medium .risk-overview-kpi-value {
            color:#8A6500;
        }

        .risk-overview-kpi-low .risk-overview-kpi-label,
        .risk-overview-kpi-low .risk-overview-kpi-value {
            color:#34704A;
        }

        .risk-overview-kpi-value {
            margin-top:.45rem;
            color:var(--tesph-text);
            font-size:clamp(1.25rem, 1.8vw, 1.58rem);
            font-weight:700;
            line-height:1.18;
        }

        .risk-distribution-title {
            margin-top:.5rem !important;
            color:var(--tesph-text-subtle);
            font-size:.68rem;
            font-weight:700;
            letter-spacing:.04em;
            text-align:left;
            text-transform:uppercase;
        }

        .st-key-risk_distribution_chart {
            margin-top:4px !important;
        }

        div[data-testid="stHorizontalBlock"]:has(.risk-overview-marker)
        div[data-testid="stVerticalBlockBorderWrapper"] {
            height:100% !important;
        }

        [data-testid="stElementContainer"]:has(.risk-product-section-anchor) {
            height:0 !important;
            margin:-1.5rem !important;
            padding:0 !important;
        }

        [data-testid="stElementContainer"]:has(.risk-product-section-anchor)
        + [data-testid="stElementContainer"] .section-title {
            margin-top:0 !important;
        }

        div.st-key-stock_out_risk_search [data-baseweb="input"],
        div.st-key-stock_out_risk_search [data-baseweb="base-input"] {
            height:2.45rem !important;
            min-height:2.45rem !important;
            box-sizing:border-box !important;
            padding:0 .75rem !important;
            border:1px solid #E4DDD2 !important;
            border-radius:.6rem !important;
            background:#FFFFFF !important;
            color:#22201D !important;
            box-shadow:none !important;
            font-family:inherit !important;
            font-size:.8rem !important;
            font-weight:500 !important;
            line-height:1.25 !important;
        }

        :is(.st-key-stock_out_risk_filter, .st-key-stock_out_risk_movement_filter) [data-baseweb="select"] > div,
        .st-key-risk_no_forecast_button button {
            height:2.45rem !important;
            min-height:2.45rem !important;
            box-sizing:border-box !important;
            padding:0 .75rem !important;
            border:1px solid #E4DDD2 !important;
            border-radius:.6rem !important;
            background:#FFFFFF !important;
            color:#22201D !important;
            box-shadow:none !important;
        }

        :is(.st-key-stock_out_risk_filter, .st-key-stock_out_risk_movement_filter) [data-baseweb="select"] *,
        .st-key-risk_no_forecast_button button,
        .st-key-risk_no_forecast_button button p {
            font-family:inherit !important;
            font-size:.8rem !important;
            font-weight:500 !important;
            line-height:1.25 !important;
            color:#22201D !important;
        }

        :is(.st-key-stock_out_risk_filter, .st-key-stock_out_risk_movement_filter) [data-baseweb="select"] > div:hover,
        .st-key-risk_no_forecast_button button:hover {
            border-color:#C9BDAA !important;
            background:#FFFFFF !important;
        }

        :is(.st-key-stock_out_risk_filter, .st-key-stock_out_risk_movement_filter) [data-baseweb="select"] > div:focus-within,
        .st-key-risk_no_forecast_button button:focus-visible {
            border-color:#C9BDAA !important;
            background:#FFFFFF !important;
            box-shadow:0 0 0 2px rgba(183,121,8,.12) !important;
            outline:none !important;
        }

        .st-key-risk_no_forecast_button button p {
            margin:0 !important;
            white-space:nowrap !important;
        }

        .st-key-risk_no_forecast_button button[kind="primary"],
        .st-key-risk_no_forecast_button button[kind="primary"]:hover,
        .st-key-risk_no_forecast_button button[kind="primary"]:focus-visible {
            border-color:#D9980F !important;
            background:#D9980F !important;
            color:#FFFFFF !important;
        }

        .st-key-risk_no_forecast_button button[kind="primary"] p {
            color:#FFFFFF !important;
        }

        :is(.st-key-stock_out_risk_filter, .st-key-stock_out_risk_movement_filter) [data-baseweb="select"] svg {
            color:#81786D !important;
            fill:#81786D !important;
        }

        div.st-key-stock_out_risk_search [data-testid="stTextInput"] [data-baseweb="input"],
        div.st-key-stock_out_risk_search [data-testid="stTextInput"] [data-baseweb="base-input"] {
            background:#FFFFFF !important;
            border-color:#E4DDD2 !important;
            box-shadow:none !important;
        }

        div.st-key-stock_out_risk_search [data-testid="stTextInput"] input {
            background:transparent !important;
        }

        div.st-key-stock_out_risk_search [data-testid="stTextInput"] [data-baseweb="input"] svg {
            background:transparent !important;
            color:#625C54 !important;
            fill:currentColor !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _number(value: object, decimals: int = 0) -> str:
    if pd.isna(value):
        return "Unavailable"

    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return str(value)

    if decimals == 0:
        return f"{numeric:,.0f}"

    return f"{numeric:,.{decimals}f}"


def _dedup(
    frame: pd.DataFrame,
    keys: list[str],
    columns: list[str],
) -> pd.DataFrame:
    available = [
        column for column in columns if column in frame.columns
    ]

    if not set(keys).issubset(frame.columns) or not available:
        return pd.DataFrame(columns=keys + available)

    return (
        frame[keys + available]
        .dropna(subset=keys, how="all")
        .drop_duplicates(keys)
    )


def _risk_base(
    risk: pd.DataFrame,
    analytics: dict[str, pd.DataFrame] | None,
    mca: pd.DataFrame,
) -> pd.DataFrame:
    base = risk.copy()
    analytics = analytics or {}

    for column in (
        "SKU",
        "Product",
        "Current Stock",
        "Forecast Demand",
        "Stock-Out Risk",
    ):
        if column not in base:
            base[column] = pd.NA

    movement = _dedup(
        _frame(analytics.get("movement_classified")),
        ["SKU"],
        ["Movement Classification"],
    )

    if not movement.empty and "SKU" in base:
        base = base.merge(movement, on="SKU", how="left")

    if "Movement Classification" not in base:
        base["Movement Classification"] = pd.NA

    if "Sales Velocity" not in base:
        mca_velocity = _dedup(
            mca,
            ["SKU"],
            ["Sales Velocity"],
        )

        if not mca_velocity.empty and "SKU" in base:
            base = base.merge(
                mca_velocity,
                on="SKU",
                how="left",
            )

    priority = _dedup(
        mca,
        ["SKU"],
        ["Priority Level"],
    )

    if not priority.empty and "SKU" in base:
        base = base.merge(priority, on="SKU", how="left")

    for column in (
        "Movement Classification",
        "Sales Velocity",
        "Priority Level",
    ):
        if column not in base:
            base[column] = pd.NA

    return base


def _display_table(base: pd.DataFrame) -> pd.DataFrame:
    stock = base.get(
        "Current Stock",
        pd.Series(index=base.index, dtype="object"),
    )
    demand = base.get(
        "Forecast Demand",
        pd.Series(index=base.index, dtype="object"),
    )

    display = pd.DataFrame(
        {
            "SKU": base.get("SKU", pd.Series(index=base.index, dtype="object")),
            "Product": base.get(
                "Display Product", base.get("Product", pd.Series(dtype="object"))),
            "Variation": base.get(
                "Variation",
                pd.Series(dtype="object"),
            ),
            "Current Stock": stock,
            "Forecast Demand": demand,
            "Days of Supply (Runout Time)": [
                calculate_days_of_supply(
                    stock_value,
                    demand_value,
                )
                for stock_value, demand_value in zip(stock, demand)
            ],
            "Movement": base.get(
                "Movement Classification",
                pd.Series(dtype="object"),
            ),
            "Sales Velocity (units/day)": base.get(
                "Sales Velocity",
                pd.Series(dtype="float"),
            ),
            "Stock-Out Risk": base.get(
                "Stock-Out Risk",
                pd.Series(dtype="object"),
            ),
            "Priority": base.get(
                "Priority Level",
                pd.Series(dtype="object"),
            ),
        }
    )

    for column in (
        "Current Stock",
        "Forecast Demand",
        "Sales Velocity (units/day)",
    ):
        display[column] = pd.to_numeric(
            display[column],
            errors="coerce",
        )

    for column in (
        "Product",
        "Movement",
        "Stock-Out Risk",
        "Priority",
    ):
        display[column] = display[column].fillna("Unavailable")

    extras = ['Variation', 'Category', 'Risk Index', 'Stock Gap', 'Forecast Daily Demand', 'Supplier Lead Time', 'Supplier Lead Time Source', 'Product Reference', 'mapping_review_required', 'match_status', 'Stock snapshot Shopee Product ID', 'Stock snapshot Shopee Variation ID']
    for name in extras:
        if name in base:
            display[name] = base[name]
    return display[['SKU', *DISPLAY_COLUMNS, *[name for name in extras if name in display]]]


def _render_kpi(
    title: str,
    value: object,
    note: str,
) -> None:
    display_value = (
        f"{value:,}"
        if isinstance(value, int)
        else str(value)
    )

    note_html = (
        f'<p class="risk-card-note">{html.escape(note)}</p>'
        if note
        else ""
    )

    st.markdown(
        f"""
        <div class="risk-card">
            <p class="risk-card-title">{html.escape(title)}</p>
            <p class="risk-card-value">{html.escape(display_value)}</p>
            {note_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_overview_kpi(
    title: str,
    value: int,
) -> None:
    risk_class = {
        "Critical Risk": "risk-overview-kpi-critical",
        "High Risk": "risk-overview-kpi-high",
        "Medium Risk": "risk-overview-kpi-medium",
        "Low Risk": "risk-overview-kpi-low",
    }.get(title, "")
    data_condition = title in {"No Forecast Demand", "Insufficient Stock Data"}
    st.markdown(
        f"""
        <div class="risk-overview-kpi {risk_class}"{' data-risk-condition="true"' if data_condition else ''}>
            <div class="risk-overview-kpi-label">
                {html.escape(title)}
            </div>
            <div class="risk-overview-kpi-value">
                {value:,}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_distribution(counts: pd.Series) -> None:
    order = list(RISK_LEVELS)

    data = pd.DataFrame(
        {
            "Risk": order,
            "Products": [
                int(counts.get(level, 0))
                for level in order
            ],
            "Color": [
                RISK_COLORS[level]
                for level in order
            ],
        }
    )

    chart = {
        "mark": {
            "type": "bar",
            "cornerRadiusEnd": 4,
        },
        "encoding": {
            "y": {
                "field": "Risk",
                "type": "nominal",
                "sort": order,
                "title": None,
                "axis": {
                    "labelColor": "#625C54",
                },
            },
            "x": {
                "field": "Products",
                "type": "quantitative",
                "title": None,
                "axis": {
                    "grid": True,
                    "gridColor": "#EAE5DC",
                    "gridOpacity": 1,
                    "labelColor": "#625C54",
                    "tickMinStep": 1,
                },
            },
            "color": {
                "field": "Risk",
                "type": "nominal",
                "scale": {
                    "domain": order,
                    "range": data["Color"].tolist(),
                },
                "legend": None,
            },
            "tooltip": [
                {
                    "field": "Risk",
                    "type": "nominal",
                },
                {
                    "field": "Products",
                    "type": "quantitative",
                    "format": ",",
                },
            ],
        },
        "height": 165,
        "config": {
            "view": {
                "stroke": None,
            },
            "axis": {
                "gridWidth": 1,
            },
        },
    }

    st.vega_lite_chart(
        data,
        chart,
        width="stretch",
    )


def _risk_filter() -> str:
    options = ("All", *RISK_LEVELS)
    current = st.session_state.get(RISK_FILTER_KEY, "All")
    # Migrate the former shared no-forecast state to its independent forecast toggle.
    if current == "No Forecast Demand":
        st.session_state.setdefault(FORECAST_FILTER_KEY, "No Forecast Demand")
    if current not in options:
        st.session_state[RISK_FILTER_KEY] = "All"
    return st.selectbox(
        "Filter by risk level",
        options=options,
        format_func=lambda value: "All risk levels" if value == "All" else value,
        key=RISK_FILTER_KEY,
        label_visibility="collapsed",
        width="stretch",
    )


def _forecast_filter() -> str:
    options = ("All", "No Forecast Demand")
    if st.session_state.get(FORECAST_FILTER_KEY, "All") not in options:
        st.session_state[FORECAST_FILTER_KEY] = "All"
    selected = st.session_state.get(FORECAST_FILTER_KEY, "All") == "No Forecast Demand"

    def toggle_forecast_filter() -> None:
        st.session_state[FORECAST_FILTER_KEY] = (
            "All" if st.session_state.get(FORECAST_FILTER_KEY) == "No Forecast Demand"
            else "No Forecast Demand"
        )

    st.button(
        "No Forecast Demand",
        key="risk_no_forecast_button",
        type="primary" if selected else "secondary",
        on_click=toggle_forecast_filter,
        width="stretch",
    )
    return st.session_state.get(FORECAST_FILTER_KEY, "All")


def _selected_product(
    base: pd.DataFrame,
) -> pd.Series | None:
    options = (
        base.assign(
            _label=(
                base["Product"].astype(str)
                + " ("
                + base["SKU"].astype(str)
                + ")"
            )
        )
        .sort_values(
            ["Product", "SKU"],
            kind="stable",
        )
        .reset_index(drop=True)
    )

    if options.empty:
        return None

    labels = options["_label"].tolist()

    if st.session_state.get(PRODUCT_SELECT_KEY) not in labels:
        st.session_state[PRODUCT_SELECT_KEY] = labels[0]

    selected = st.selectbox(
        "Select product",
        labels,
        key=PRODUCT_SELECT_KEY,
        label_visibility="collapsed",
    )

    selected_options = options.loc[
        options["_label"].eq(selected)
    ]

    if selected_options.empty:
        return options.iloc[0]

    return selected_options.iloc[0]


def _render_stock_vs_demand(row: pd.Series) -> None:
    stock = pd.to_numeric(
        row.get("Current Stock"),
        errors="coerce",
    )
    demand = pd.to_numeric(
        row.get("Forecast Demand"),
        errors="coerce",
    )

    chart_data = pd.DataFrame(
        {
            "Measure": [
                "Current Stock",
                "Forecast Demand",
            ],
            "Units": [
                stock,
                demand,
            ],
            "Color": [
                "#C8AE72",
                "#D9980F",
            ],
        }
    )

    chart = {
        "mark": {
            "type": "bar",
            "cornerRadiusEnd": 5,
            "size": 28,
        },
        "encoding": {
            "y": {
                "field": "Measure",
                "type": "nominal",
                "sort": None,
                "title": None,
                "axis": {
                    "labelPadding": 8,
                    "labelLimit": 150,
                    "labelColor": "#625C54",
                },
            },
            "x": {
                "field": "Units",
                "type": "quantitative",
                "title": "Units",
                "axis": {
                    "grid": True,
                    "gridColor": "#EAE5DC",
                    "gridOpacity": 1,
                    "labelColor": "#625C54",
                    "titleColor": "#625C54",
                    "tickMinStep": 1,
                },
            },
            "color": {
                "field": "Measure",
                "type": "nominal",
                "scale": {
                    "domain": [
                        "Current Stock",
                        "Forecast Demand",
                    ],
                    "range": [
                        "#C8AE72",
                        "#D9980F",
                    ],
                },
                "legend": None,
            },
            "tooltip": [
                {
                    "field": "Measure",
                    "type": "nominal",
                },
                {
                    "field": "Units",
                    "type": "quantitative",
                    "format": ",.0f",
                },
            ],
        },
        "height": 195,
        "padding": {
            "left": 4,
            "right": 8,
            "top": 8,
            "bottom": 4,
        },
        "config": {
            "view": {
                "stroke": None,
            },
            "axis": {
                "domain": False,
                "gridWidth": 1,
            },
        },
    }

    left, right = st.columns(
        (7, 3),
        gap="medium",
        vertical_alignment="top",
    )

    with left:
        if chart_data["Units"].notna().any():
            st.vega_lite_chart(
                chart_data.dropna(subset=["Units"]),
                chart,
                width="stretch",
            )
        else:
            info_message(
                "Current stock and forecast demand "
                "are unavailable for this product."
            )

    with right:
        _render_kpi(
            "Current Stock",
            _number(stock),
            "",
        )
        _render_kpi(
            "Forecast Demand",
            _number(demand),
            "",
        )
        st.markdown(
            (
                '<div class="risk-summary-classification">'
                '<span>Stock-Out Risk</span>'
                '<strong>'
                + html.escape(
                    str(
                        row.get(
                            "Stock-Out Risk",
                            "Unavailable",
                        )
                    )
                )
                + '</strong></div>'
            ),
            unsafe_allow_html=True,
        )




# Inventory Risk visual layer — scoped to this page, with existing calculations intact.
from category_scope import selected_categories


def _inject_reference_design() -> None:
    st.markdown("""
    <style>
    /* Keep the global shell/sidebar untouched; style this page's unique classes only. */
    .ir-hero{position:relative;display:flex;align-items:center;gap:20px;padding:22px 0;margin:2px 0 14px;overflow:visible;background:transparent;border:none;border-radius:0;box-shadow:none}
    /* Match Sales Forecast top spacing; only the Inventory Risk hero moves upward. */
    .ir-hero{margin-top:-7rem !important}
    @media(max-width:760px){.ir-hero{margin-top:-2rem!important}}
    .ir-hero:after{display:none}
    .ir-hero-icon{display:grid;place-items:center;flex:0 0 66px;height:66px;background:linear-gradient(145deg,#f8d68e,#d89418);border-radius:15px;color:white;font-size:34px;box-shadow:0 4px 12px #a9701b22}
    .ir-hero h1{font-size:clamp(27px,2.7vw,37px)!important;letter-spacing:-1.1px;color:#0c1830!important;margin:0!important;padding:0!important;line-height:1.14!important}
    .ir-hero p{font-size:14px;color:#3e4b65;margin:5px 0 0;line-height:1.5}
    /* Reference-matched category inclusion notice: white/cream surface, amber left rule */
    .ir-scope{box-sizing:border-box;display:flex;align-items:center;gap:15px;padding:10px 22px;margin:0 0 15px;background:linear-gradient(105deg,#ffffff 0%,#fffdfa 58%,#fff8f0 100%);border:1px solid #e9e0d8;border-left:3px solid #e99a00;border-radius:13px;box-shadow:0 3px 12px rgba(67,43,13,.055);color:#1c1b1c;min-height:60px}
    .ir-scope-icon{display:flex;align-items:center;justify-content:center;flex:0 0 24px;width:24px;height:24px;color:#e99a00;line-height:1}
    .ir-scope-icon svg{width:24px;height:24px;display:block;stroke:#e99a00}
    .ir-scope strong{display:block;font-size:14px;font-weight:750;line-height:1.2;color:#251d1b;margin:0 0 5px}
    .ir-scope p{font-size:12px;line-height:1.4;margin:0;color:#29282a}
    @media(max-width:640px){.ir-scope{padding:12px 14px;gap:11px;align-items:flex-start}}
    .ir-section-head{display:flex;align-items:center;gap:12px;margin:0 0 14px;color:#0d1b33}
    .ir-section-icon{display:grid;place-items:center;width:40px;height:40px;font-size:25px;color:#d59112;flex-shrink:0}
    .ir-section-head h3{margin:0!important;font-size:19px!important;color:#0d1b33!important;letter-spacing:-.35px;line-height:1.25!important}
    .ir-section-head p{margin:4px 0 0;font-size:12px;color:#526079;line-height:1.4}
    .ir-kpi{box-sizing:border-box;border-radius:16px;border:1px solid #e9e1d9;min-height:126px;padding:17px 16px;display:flex;gap:13px;align-items:flex-start;box-shadow:0 5px 15px #33210b0b;margin:0 0 14px}
    .ir-kpi .ir-icon{width:51px;height:51px;display:grid;place-items:center;border-radius:13px;font-size:28px;flex-shrink:0}
    .ir-kpi .ir-label{font-weight:760;font-size:14px;line-height:1.2;margin:1px 0 4px}
    .ir-kpi .ir-note{font-size:11px;color:#4b566b;line-height:1.35}
    .ir-kpi .ir-number{font-size:32px;font-weight:800;line-height:1.15;margin-top:8px;font-variant-numeric:tabular-nums}
    .ir-red{background:linear-gradient(135deg,#fff,#fff0f1);border-color:#f7d4d9;color:#a31534}.ir-red .ir-icon{background:#ffe5e9}
    .ir-amber{background:linear-gradient(135deg,#fff,#fff8eb);border-color:#f4dfbb;color:#8f570c}.ir-amber .ir-icon{background:#fff0d1}
    .ir-green{background:linear-gradient(135deg,#fff,#eef9f2);border-color:#d1e6d8;color:#096644}.ir-green .ir-icon{background:#dff3e7}
    .ir-gray{background:linear-gradient(135deg,#fff,#f6f7fa);border-color:#e2e3e8;color:#263249}.ir-gray .ir-icon{background:#efeff1}
    .ir-legend-row{display:grid;grid-template-columns:minmax(120px,44%) 1fr;align-items:stretch;gap:10px;padding:0;margin:7px 0;border:1px solid #eae5e0;border-radius:10px;background:#fff;font-size:12px;color:#2b3446;overflow:hidden}
    .ir-legend-tag{display:flex;align-items:center;font-size:12px;font-weight:750;padding:12px 10px;line-height:1.3}
    .ir-legend-description{display:flex;align-items:center;padding:10px 10px 10px 0;line-height:1.5}
    .ir-tag-red{background:#fff0f1;color:#a71936}.ir-tag-amber{background:#fff6e7;color:#8a550d}.ir-tag-green{background:#ecf8f0;color:#136846}.ir-tag-gray{background:#f3f3f5;color:#3d4451}
    .ir-action{background:linear-gradient(105deg,#fff,#fff8ed);border:1px solid #f0dfc5;border-radius:16px;padding:18px 20px;margin-top:14px;box-shadow:0 4px 12px #48300d0a}
    .ir-action h3{color:#0c1931!important;font-size:19px!important;margin:0 0 6px!important}
    .ir-action p{color:#43516b;font-size:12px;line-height:1.5;margin:0}
    .ir-muted{font-size:12px;color:#697489;margin:3px 0 10px;line-height:1.4}
    .st-key-ir_filter_panel{padding:16px 18px 9px;border:1px solid #e9e2d9;border-radius:17px;background:#fff;box-shadow:0 5px 15px #24190a0b;margin-bottom:17px}
    .st-key-ir_product_panel,.st-key-ir_legend_panel{padding:19px 18px 15px;border:1px solid #e9e2d9;border-radius:17px;background:#fff;box-shadow:0 5px 15px #24190a0b;min-height:365px}
    .st-key-ir_product_panel [data-testid="stDataFrame"]{border-radius:11px;overflow:hidden;border:1px solid #ece6de}
    .st-key-ir_product_panel [data-testid="stDataFrame"] [role="columnheader"]{background:#fcf7ef!important;color:#14223b!important;font-weight:700!important}
    .st-key-ir_product_panel [data-testid="stDataFrame"] [role="row"]{font-size:13px}
    .st-key-ir_action_button{padding-top:13px}
    .st-key-ir_action_button [data-testid="stPageLink-NavLink"]{background:linear-gradient(180deg,#efb43f,#c7840c)!important;color:#fff!important;border-radius:11px!important;padding:13px 17px!important;display:flex;justify-content:center;text-align:center;font-weight:700!important;text-decoration:none!important;box-shadow:0 3px 9px #a56b1830}
    .st-key-ir_action_button [data-testid="stPageLink-NavLink"] p{color:#fff!important;font-weight:700!important}
    .st-key-ir_apply button{background:linear-gradient(180deg,#eeb03c,#c9850d)!important;color:white!important;border:0!important;border-radius:10px!important;min-height:43px;font-weight:700}
    .st-key-ir_reset button{border:1px solid #e4c18d!important;border-radius:10px!important;min-height:43px}
    @media(max-width:1050px){.ir-kpi{padding:13px 11px;gap:9px}.ir-kpi .ir-icon{width:43px;height:43px;font-size:23px}.ir-kpi .ir-label{font-size:12px}.ir-kpi .ir-number{font-size:28px}.ir-legend-row{grid-template-columns:1fr}.ir-legend-description{padding:4px 10px 10px}}
    @media(max-width:760px){.ir-hero{padding:14px;gap:12px}.ir-hero-icon{flex-basis:49px;height:49px;font-size:26px}.ir-kpi{min-height:108px}.st-key-ir_product_panel,.st-key-ir_legend_panel{min-height:0;padding:14px}.ir-section-head h3{font-size:17px!important}}

    /* V2 — equal-height panels, spacing, button icons, consistent typography */
    .st-key-ir_filter_panel{padding:17px 18px 12px!important;margin-bottom:19px!important}
    .st-key-ir_filter_panel [data-testid="stHorizontalBlock"]{align-items:end}
    .st-key-ir_filter_panel [data-testid="stWidgetLabel"] p{font-size:12px!important;font-weight:700!important;color:#28354a!important}
    .st-key-ir_filter_panel [data-testid="stTextInput"] input,
    .st-key-ir_filter_panel [data-testid="stSelectbox"]{font-size:13px}
    .st-key-ir_filter_panel button{height:43px!important;min-height:43px!important;font-size:12px!important;gap:7px!important;white-space:nowrap}
    .st-key-ir_filter_panel button svg{width:18px!important;height:18px!important}
    .st-key-ir_apply button{background:linear-gradient(180deg,#edb13e,#c7840d)!important;border:1px solid #c7840d!important;box-shadow:0 2px 5px #c7840d25}
    .st-key-ir_reset button{background:#fff!important;color:#9c6109!important;border:1px solid #e7c58f!important}
    .st-key-ir_reset button:hover{background:#fff7e9!important}
    .ir-kpi{min-height:124px!important;margin-bottom:18px!important;padding:17px!important;align-items:flex-start}
    .ir-kpi .ir-icon svg,.ir-section-icon svg{display:block}
    .ir-kpi .ir-label{font-size:13px!important}.ir-kpi .ir-note{font-size:11px!important}
    .ir-section-head{min-height:55px;margin-bottom:12px!important}
    .ir-section-icon{color:#d9940d}
    .ir-section-head h3{font-size:18px!important}
    /* Both columns use the same row height, including their inner panels. */
    .st-key-ir_panels [data-testid="stHorizontalBlock"]{align-items:stretch!important}
    .st-key-ir_panels [data-testid="stColumn"]{display:flex!important;flex-direction:column!important;align-self:stretch!important}
    .st-key-ir_panels [data-testid="stColumn"] > [data-testid="stVerticalBlock"]{display:flex!important;flex-direction:column!important;flex:1 1 auto!important}
    .st-key-ir_product_panel,.st-key-ir_legend_panel{box-sizing:border-box!important;flex:1 1 auto!important;height:100%!important;min-height:0!important;padding:19px 18px 18px!important;border-radius:17px!important}
    .st-key-ir_product_panel > [data-testid="stVerticalBlock"],
    .st-key-ir_legend_panel > [data-testid="stVerticalBlock"]{height:100%!important;display:flex!important;flex-direction:column!important}
    .st-key-ir_product_panel [data-testid="stDataFrame"]{border-radius:10px!important}
    .st-key-ir_product_panel [data-testid="stDownloadButton"] button{background:#fffaf2!important;color:#9d650d!important;border:1px solid #ebd6b4!important;border-radius:9px!important;min-height:39px!important;font-size:12px!important;font-weight:650!important;gap:7px!important}
    .st-key-ir_product_panel [data-testid="stDownloadButton"] button:hover{background:#fff1d9!important}
    .ir-legend-row{grid-template-columns:minmax(145px,44%) minmax(0,1fr)!important;gap:0!important;margin:0 0 9px!important;min-height:65px!important}
    .ir-legend-tag{display:flex!important;gap:9px!important;padding:11px!important;white-space:normal;font-size:12px!important}
    .ir-legend-tag svg{width:20px;min-width:20px;height:20px}
    .ir-legend-description{padding:10px 12px!important;font-size:11.5px!important;line-height:1.5!important}
    /* Full-width CTA card; button is INSIDE the same bordered panel. */
    .st-key-ir_action_button{margin-top:18px!important;padding:20px 24px!important;border:1px solid #eedac0!important;border-radius:17px!important;background:linear-gradient(105deg,#fff,#fff8ed)!important;box-shadow:0 4px 12px #48300d0a}
    .ir-action-content{display:flex;align-items:center;gap:17px}
    .ir-action-symbol{color:#dd940b;flex:0 0 51px;display:grid;place-items:center}
    .ir-action-content h3{margin:0 0 5px!important;color:#0c1931!important;font-size:19px!important;line-height:1.25!important}
    .ir-action-content p{margin:0!important;color:#43516b;font-size:12px;line-height:1.5;max-width:470px}
    .st-key-ir_action_button [data-testid="stPageLink-NavLink"]{width:100%!important;min-height:48px!important;background:linear-gradient(180deg,#edb13e,#c7840d)!important;border-radius:11px!important;gap:10px!important;box-shadow:0 3px 9px #a56b1830}
    .st-key-ir_action_button [data-testid="stPageLink-NavLink"] svg{color:white!important;width:21px!important;height:21px!important}
    .st-key-ir_action_button [data-testid="stPageLink-NavLink"] p{font-size:13px!important;white-space:normal!important;text-align:center!important}
    @media(max-width:1000px){.ir-legend-row{grid-template-columns:1fr!important}.ir-legend-description{padding:9px 11px!important}.st-key-ir_action_button{padding:16px!important}}
    @media(max-width:760px){.st-key-ir_panels [data-testid="stColumn"]{height:auto!important}.st-key-ir_product_panel,.st-key-ir_legend_panel{height:auto!important}.st-key-ir_action_button{margin-top:13px!important}.ir-action-content{gap:10px}.ir-action-symbol{flex-basis:38px}}

    /* V3 — exact reference proportions and comfortable spacing */
    .st-key-ir_filter_panel{padding:17px 18px 14px!important;margin-bottom:20px!important}
    .st-key-ir_filter_panel [data-testid="stHorizontalBlock"]{gap:18px!important;align-items:flex-end!important}
    .st-key-ir_filter_panel [data-testid="stWidgetLabel"]{margin-bottom:5px!important}
    .st-key-ir_filter_panel [data-testid="stWidgetLabel"] p{font-size:13px!important;line-height:1.25!important}
    .st-key-ir_filter_panel [data-testid="stSelectbox"] [data-baseweb="select"]>div,
    .st-key-ir_filter_panel [data-testid="stTextInput"] [data-baseweb="input"]{min-height:43px!important;height:43px!important;border-radius:10px!important;border:1px solid #d8d9dc!important;background:#fff!important}
    .st-key-ir_filter_panel [data-testid="stTextInput"] input{font-size:13px!important;color:#15213a!important}
    .st-key-ir_filter_panel [data-testid="stTextInput"] input::placeholder{color:#687185!important}
    .st-key-ir_apply button,
    .st-key-ir_apply button:hover,
    .st-key-ir_apply button:focus-visible{background:linear-gradient(180deg,#edb13e 0%,#c7840d 100%)!important;border:1px solid #c7840d!important;color:#fff!important;border-radius:10px!important;min-height:43px!important;box-shadow:0 3px 8px #a56b1830!important}
    .st-key-ir_apply button :is(p,span,svg),
    .st-key-ir_apply button:hover :is(p,span,svg){color:#fff!important;fill:none!important;stroke:#fff!important}
    .st-key-ir_apply button p{font-weight:750!important}
    .st-key-ir_reset button{min-height:43px!important;background:#fff!important;color:#a66a0a!important}
    .st-key-ir_reset button :is(p,svg){color:#a66a0a!important}

    /* Remove extra space between panel titles and descriptions. */
    .ir-section-head{min-height:0!important;display:flex!important;align-items:center!important;gap:11px!important;margin:0 0 10px!important;padding:0!important}
    .ir-section-icon{width:37px!important;height:37px!important;align-self:center!important}
    .ir-section-head h3{margin:0!important;padding:0!important;font-size:18px!important;line-height:1.22!important}
    .ir-section-head p{margin:3px 0 0!important;padding:0!important;font-size:12px!important;line-height:1.3!important}
    .st-key-ir_product_panel .ir-muted{margin:4px 0 10px!important}

    /* The two white panels have identical outer heights on desktop. */
    @media(min-width:1101px){
      .st-key-ir_panels [data-testid="stHorizontalBlock"]{align-items:stretch!important}
      .st-key-ir_panels [data-testid="stColumn"]{align-self:stretch!important;display:flex!important;flex-direction:column!important}
      .st-key-ir_product_panel,.st-key-ir_legend_panel{height:480px!important;min-height:480px!important;max-height:480px!important;box-sizing:border-box!important;overflow:hidden!important}
      .st-key-ir_product_panel > [data-testid="stVerticalBlock"],
      .st-key-ir_legend_panel > [data-testid="stVerticalBlock"]{height:100%!important}
    }
    .st-key-ir_product_panel,.st-key-ir_legend_panel{padding:20px 18px!important}
    .ir-legend-row{min-height:67px!important;margin-bottom:9px!important}
    .ir-legend-description{line-height:1.4!important}

    /* Take Action: top-aligned icon, title + description, center divider. */
    .st-key-ir_action_button{padding:19px 25px!important;margin-top:18px!important;min-height:116px!important}
    .st-key-ir_action_button [data-testid="stHorizontalBlock"]{align-items:center!important;gap:24px!important}
    .st-key-ir_action_button [data-testid="stColumn"]:first-child{padding-right:20px!important}
    .st-key-ir_action_button [data-testid="stColumn"]:last-child{border-left:1px solid #edce9f!important;padding-left:28px!important;display:flex!important;align-items:center!important;justify-content:center!important;min-height:64px!important}
    .ir-action-content{display:flex!important;align-items:flex-start!important;gap:15px!important}
    .ir-action-symbol{flex:0 0 48px!important;display:flex!important;align-items:flex-start!important;justify-content:center!important;padding-top:0!important;transform:translateY(-2px)!important}
    .ir-action-content h3{font-size:20px!important;line-height:1.25!important;margin:0 0 4px!important}
    .ir-action-content p{font-size:13px!important;line-height:1.45!important;margin:0!important;max-width:540px!important}
    .st-key-ir_action_button [data-testid="stPageLink-NavLink"]{background:linear-gradient(180deg,#edb13e 0%,#c7840d 100%)!important;color:#fff!important;min-height:49px!important}
    .st-key-ir_action_button [data-testid="stPageLink-NavLink"] :is(p,span,svg){color:#fff!important;stroke:#fff!important}
    @media(max-width:1100px){
      .st-key-ir_product_panel,.st-key-ir_legend_panel{height:auto!important;min-height:0!important;max-height:none!important;overflow:visible!important}
      .st-key-ir_action_button [data-testid="stColumn"]:last-child{border-left:0!important;padding-left:0!important}
    }
    @media(max-width:760px){
      .st-key-ir_filter_panel [data-testid="stHorizontalBlock"]{gap:10px!important}
      .st-key-ir_action_button [data-testid="stColumn"]:first-child{padding-right:0!important}
      .st-key-ir_action_button [data-testid="stColumn"]:last-child{border-top:1px solid #edce9f!important;padding-top:15px!important}
    }
    /* V4 — polished reference-matched UI; scoped to Inventory Risk only. */
    .st-key-ir_filter_panel{padding:16px 18px 14px!important;border-radius:16px!important}
    .st-key-ir_filter_panel [data-testid="stHorizontalBlock"]{column-gap:16px!important;row-gap:8px!important}
    .st-key-ir_filter_panel [data-testid="stWidgetLabel"]{margin-bottom:6px!important}
    .st-key-ir_filter_panel [data-testid="stWidgetLabel"] p{font-size:13px!important;font-weight:700!important}
    .st-key-ir_filter_panel [data-testid="stSelectbox"] [data-baseweb="select"]>div,
    .st-key-ir_filter_panel [data-testid="stTextInput"] [data-baseweb="input"]{height:45px!important;min-height:45px!important;border:1px solid #d5d7dd!important;border-radius:11px!important;background:linear-gradient(180deg,#fff,#fcfcfd)!important}
    .st-key-ir_filter_panel button{height:45px!important;min-height:45px!important}
    .st-key-ir_apply button,
    .st-key-ir_apply button:hover,
    .st-key-ir_apply button:focus-visible,
    .st-key-ir_action_button [data-testid="stPageLink-NavLink"],
    .st-key-ir_action_button [data-testid="stPageLink-NavLink"]:hover{background:linear-gradient(180deg,#f0b844 0%,#d99616 53%,#bf7908 100%)!important;color:#fff!important;border:1px solid #c98a17!important;box-shadow:0 4px 10px #ac711c2b!important}
    .st-key-ir_apply button :is(p,span,svg),
    .st-key-ir_apply button:hover :is(p,span,svg),
    .st-key-ir_action_button [data-testid="stPageLink-NavLink"] :is(p,span,svg){color:#fff!important;stroke:#fff!important}
    .st-key-ir_reset button,
    .st-key-ir_reset button :is(p,span,svg){color:#c58212!important;stroke:#c58212!important}
    .st-key-ir_reset button{background:#fff!important;border:1px solid #e2bf8b!important}
    /* All four status cards use the same subtle diagonal gradient treatment. */
    .ir-red{background:linear-gradient(115deg,#fffefe 0%,#fff0f2 100%)!important}
    .ir-amber{background:linear-gradient(115deg,#fffefd 0%,#fff5e4 100%)!important}
    .ir-green{background:linear-gradient(115deg,#fffefd 0%,#eaf8ef 100%)!important}
    .ir-gray{background:linear-gradient(115deg,#fff 0%,#f1f2f6 100%)!important}
    .ir-kpi{box-shadow:0 5px 14px #4b33100c!important}
    /* Five table rows; keep scrolling and the full CSV export. */
    .st-key-ir_product_panel [data-testid="stDataFrame"]{border:1px solid #e9ded0!important;border-radius:11px!important;overflow:hidden!important}
    .st-key-ir_product_panel [data-testid="stDataFrame"] [role="columnheader"]{background:#fbf3e7!important;color:#15233b!important;font-weight:700!important}
    .st-key-ir_product_panel [data-testid="stDataFrame"] [role="row"]{border-bottom:1px solid #ece8e2!important}
    .st-key-ir_product_panel .ir-muted{margin:0 0 8px!important;font-size:11px!important}
    .st-key-ir_product_panel,.st-key-ir_legend_panel{border:1px solid #e9e0d5!important;border-radius:17px!important;box-shadow:0 5px 15px #32200a0b!important}
    .st-key-ir_product_panel .ir-section-head,.st-key-ir_legend_panel .ir-section-head{margin-bottom:8px!important;gap:10px!important}
    .st-key-ir_product_panel .ir-section-head p,.st-key-ir_legend_panel .ir-section-head p{margin-top:2px!important}
    .ir-legend-row{min-height:62px!important;margin-bottom:8px!important}
    .ir-legend-tag{padding:9px 10px!important}
    .ir-legend-description{padding:8px 10px!important;line-height:1.4!important}
    @media(min-width:1101px){
      .st-key-ir_panels [data-testid="stHorizontalBlock"]{align-items:stretch!important}
      .st-key-ir_product_panel,.st-key-ir_legend_panel{min-height:0!important;height:auto!important;max-height:none!important;overflow:visible!important}
    }
    /* Compact call-to-action: icon, heading and description share a single baseline group. */
    .st-key-ir_action_button{padding:17px 22px!important;min-height:104px!important;margin-top:16px!important}
    .st-key-ir_action_button [data-testid="stHorizontalBlock"]{align-items:center!important;gap:18px!important}
    .st-key-ir_action_button [data-testid="stColumn"]:first-child{padding-right:12px!important}
    .st-key-ir_action_button [data-testid="stColumn"]:last-child{border-left:1px solid #ebc995!important;padding-left:26px!important;min-height:58px!important}
    .ir-action-content{display:flex!important;align-items:center!important;gap:14px!important;min-height:62px!important}
    .ir-action-symbol{flex:0 0 48px!important;align-self:center!important;transform:none!important;padding:0!important;display:flex!important;align-items:center!important;justify-content:center!important}
    .ir-action-content h3{margin:0 0 4px!important;line-height:1.2!important;font-size:20px!important}
    .ir-action-content p{margin:0!important;line-height:1.4!important;font-size:13px!important}
    .st-key-ir_action_button [data-testid="stPageLink-NavLink"]{min-height:48px!important}
    @media(max-width:1100px){.st-key-ir_product_panel,.st-key-ir_legend_panel{height:auto!important;max-height:none!important;min-height:0!important;overflow:visible!important}}
    @media(max-width:760px){.st-key-ir_action_button [data-testid="stColumn"]:last-child{border-left:0!important;border-top:1px solid #ebc995!important;padding:14px 0 0!important}}
/* Product Risk Overview Table */
        .ir-table-wrap {
            border: 1px solid #ece5d8;
            border-radius: 12px;
            overflow: hidden;
            background: #ffffff;
        }
        .ir-table-scroll {
            max-height: 200px;
            overflow-y: auto;
        }
        table.ir-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
        }
        table.ir-table thead th {
            position: sticky;
            top: 0;
            z-index: 2;
            background: #f7f0e3;
            color: #111827;
            font-weight: 700;
            font-size: 12.5px;
            padding: 11px 14px;
            text-align: left;
            border-bottom: 1px solid #e8decb;
            line-height: 1.25;
        }
        table.ir-table thead th.num {
            text-align: right;
        }
        table.ir-table thead th.center {
            text-align: center;
        }
        table.ir-table tbody tr {
            border-bottom: 1px solid #f0ece3;
            background: #ffffff;
        }
        table.ir-table tbody tr:last-child {
            border-bottom: none;
        }
        table.ir-table tbody tr:hover {
            background: #fcf9f3;
        }
        table.ir-table tbody td {
            padding: 11px 14px;
            color: #1f2937;
            vertical-align: middle;
        }
        table.ir-table tbody td.prod-cell {
            font-weight: 500;
            color: #111827;
        }
        .ir-prod-flex {
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .ir-prod-thumb {
            width: 26px;
            height: 26px;
            border-radius: 6px;
            background: #f8f5ee;
            border: 1px solid #ebe3d5;
            display: grid;
            place-items: center;
            color: #b4780e;
            flex-shrink: 0;
        }
        table.ir-table tbody td.num {
            text-align: right;
            font-variant-numeric: tabular-nums;
            font-weight: 500;
            color: #1f2937;
        }
        table.ir-table tbody td.center {
            text-align: center;
        }
        .ir-pill {
            display: inline-block;
            padding: 4px 12px;
            border-radius: 999px;
            font-size: 11.5px;
            font-weight: 650;
            line-height: 1.3;
            white-space: nowrap;
        }
        .ir-pill-red { background: #fbe4e8; color: #9f1239; }
        .ir-pill-amber { background: #faeccd; color: #854d0e; }
        .ir-pill-green { background: #dcf0e3; color: #166534; }
        .ir-pill-gray { background: #e8eaef; color: #374151; }

        .ir-info-tip {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 15px;
            height: 15px;
            border-radius: 50%;
            border: 1px solid #6b7280;
            color: #4b5563;
            font-size: 10px;
            font-weight: 700;
            margin-left: 4px;
            vertical-align: middle;
            cursor: help;
        }

        /* Subtle CSV Export Link */
        .st-key-ir_product_panel [data-testid="stDownloadButton"] {
            margin-top: 10px !important;
        }
        .st-key-ir_product_panel [data-testid="stDownloadButton"] button {
            background: #fcf8f0 !important;
            color: #8c5808 !important;
            border: 1px solid #e7d5b5 !important;
            border-radius: 9px !important;
            min-height: 36px !important;
            font-size: 12px !important;
            font-weight: 650 !important;
        }
        .st-key-ir_product_panel [data-testid="stDownloadButton"] button:hover {
            background: #f7eedc !important;
        }

        .st-key-ir_product_panel [data-testid="stDownloadButton"] button {
    margin-top: 15px !important;
}

.st-key-ir_product_panel .ir-table-wrap{width:100%;overflow-x:auto}
.st-key-ir_product_panel .ir-table{min-width:540px}


    /* V5 compact layout: equal panels without the previous 480px empty space. */
    .st-key-ir_panels [data-testid="stHorizontalBlock"]{align-items:stretch!important;gap:16px!important}
    .st-key-ir_panels [data-testid="stColumn"]{align-self:stretch!important;display:flex!important;flex-direction:column!important}
    .st-key-ir_panels [data-testid="stColumn"] > [data-testid="stVerticalBlock"]{flex:1 1 auto!important}
    .st-key-ir_product_panel,.st-key-ir_legend_panel{
        box-sizing:border-box!important;min-height:0!important;height:100%!important;
        max-height:none!important;overflow:visible!important;padding:17px 18px 15px!important;
    }
    .st-key-ir_product_panel [data-testid="stVerticalBlock"],
    .st-key-ir_legend_panel [data-testid="stVerticalBlock"]{gap:.45rem!important}
    .st-key-ir_product_panel .ir-section-head,.st-key-ir_legend_panel .ir-section-head{margin:0 0 3px!important}
    .st-key-ir_product_panel .ir-muted{margin:0 0 5px!important;font-size:11px!important}
    .st-key-ir_product_panel .ir-table-scroll{height:308px!important;max-height:265px!important;overflow-y:auto!important}
    .st-key-ir_product_panel table.ir-table thead th{padding:10px 12px!important}
    .st-key-ir_product_panel table.ir-table tbody td{padding:10px 12px!important}
    .st-key-ir_product_panel [data-testid="stDownloadButton"]{margin-top:2px!important}
    .st-key-ir_product_panel [data-testid="stDownloadButton"] button{min-height:38px!important}
    .st-key-ir_legend_panel .ir-legend-row{min-height:64px!important;margin:0 0 7px!important}
    /* Take Action: avoid Streamlit's default block gaps and center the CTA. */
    .st-key-ir_action_button{margin-top:13px!important;padding:13px 19px!important;min-height:0!important}
    .st-key-ir_action_button > [data-testid="stVerticalBlock"],
    .st-key-ir_action_button [data-testid="stHorizontalBlock"]{gap:12px!important;align-items:center!important}
    .st-key-ir_action_button [data-testid="stColumn"]{justify-content:center!important;align-self:center!important}
    .st-key-ir_action_button [data-testid="stColumn"] > [data-testid="stVerticalBlock"]{
        display:flex!important;flex-direction:column!important;justify-content:center!important;gap:0!important;
    }
    .st-key-ir_action_button [data-testid="stColumn"]:first-child{padding-right:12px!important}
    .st-key-ir_action_button [data-testid="stColumn"]:last-child{
        border-left:1px solid #ebc995!important;padding-left:22px!important;
        display:flex!important;justify-content:center!important;align-items:stretch!important;min-height:58px!important;
    }
    .ir-action-content{align-items:center!important;gap:11px!important;min-height:0!important}
    .ir-action-symbol{align-self:center!important;flex:0 0 40px!important;transform:none!important}
    .ir-action-content h3{margin:0 0 2px!important;font-size:19px!important;line-height:1.15!important}
    .ir-action-content p{margin:0!important;font-size:12px!important;line-height:1.35!important}
    .st-key-ir_action_button [data-testid="stPageLink-NavLink"]{
        display:flex!important;align-items:center!important;justify-content:center!important;
        min-height:46px!important;margin:0!important;width:100%!important;
    }

    /* Space between subtitle and first risk row */
.st-key-ir_legend_panel .ir-legend-row:first-of-type {
    margin-top: 10px !important;
}

    @media(max-width:1100px){
        .st-key-ir_product_panel,.st-key-ir_legend_panel{height:auto!important}
    }
    @media(max-width:760px){
        .st-key-ir_panels [data-testid="stHorizontalBlock"]{gap:12px!important}
        .st-key-ir_action_button [data-testid="stColumn"]:last-child{
            border-left:0!important;border-top:1px solid #ebc995!important;padding:12px 0 0!important;
        }
    }

    /* V6: aligned product heading and consistent panel / CTA geometry. */
    .st-key-ir_product_panel .ir-product-heading{
        display:flex!important;align-items:center!important;justify-content:space-between!important;
        column-gap:18px!important;row-gap:5px!important;margin:0 0 11px!important;
    }
    .st-key-ir_product_panel .ir-product-heading .ir-section-head{
        flex:1 1 auto!important;min-width:0!important;margin:0!important;
    }
    .st-key-ir_product_panel .ir-product-count{
        flex:0 0 auto!important;text-align:right!important;color:#697489!important;
        font-size:11px!important;line-height:1.35!important;max-width:235px!important;
    }
    .st-key-ir_legend_panel{padding-bottom:calc(15px + 5%)!important}
    .st-key-ir_product_panel,.st-key-ir_legend_panel{height:100%!important;min-height:0!important}
    /* Match column heights without a fixed oversized desktop height. */
    .st-key-ir_panels [data-testid="stHorizontalBlock"]{align-items:stretch!important}
    .st-key-ir_panels [data-testid="stColumn"]{align-self:stretch!important}
    .st-key-ir_action_button{
        margin-top:14px!important;padding:14px 20px!important;min-height:0!important;
    }
    .st-key-ir_action_button [data-testid="stHorizontalBlock"]{
        align-items:center!important;gap:20px!important;
    }
    .st-key-ir_action_button [data-testid="stColumn"]{
        align-self:stretch!important;justify-content:center!important;
    }
    .st-key-ir_action_button [data-testid="stColumn"] > [data-testid="stVerticalBlock"]{
        display:flex!important;flex-direction:column!important;justify-content:center!important;
        height:100%!important;gap:0!important;
    }
    .st-key-ir_action_button [data-testid="stColumn"]:last-child{
        border-left:1px solid #ebc995!important;padding-left:24px!important;
        align-items:stretch!important;justify-content:center!important;
    }
    .st-key-ir_action_button .ir-action-content{
        display:flex!important;align-items:center!important;gap:12px!important;min-height:0!important;
    }
    .st-key-ir_action_button .ir-action-symbol{
        display:grid!important;place-items:center!important;flex:0 0 43px!important;
        align-self:center!important;transform:none!important;padding:0!important;
    }
    .st-key-ir_action_button .ir-action-content h3{
        margin:0 0 3px!important;line-height:1.2!important;
    }
    .st-key-ir_action_button .ir-action-content p{
        margin:0!important;line-height:1.4!important;
    }
    .st-key-ir_action_button [data-testid="stPageLink-NavLink"]{
        display:flex!important;align-items:center!important;justify-content:center!important;
        width:100%!important;min-height:49px!important;margin:0!important;
    }
    @media(max-width:1050px){
        .st-key-ir_product_panel .ir-product-heading{flex-wrap:wrap!important}
        .st-key-ir_product_panel .ir-product-count{max-width:none!important;text-align:left!important}
    }
    @media(max-width:760px){
        .st-key-ir_action_button [data-testid="stColumn"]:last-child{
            border-left:0!important;border-top:1px solid #ebc995!important;
            padding:12px 0 0!important;
        }
    }

    /* V7: force title/subtitle into one tight vertical group, center CTA in right half. */
    .st-key-ir_action_button{padding:14px 22px!important;min-height:0!important}
    .st-key-ir_action_button [data-testid="stHorizontalBlock"]{align-items:center!important;column-gap:18px!important}
    .st-key-ir_action_button [data-testid="stColumn"]{align-self:stretch!important;display:flex!important;flex-direction:column!important;justify-content:center!important}
    .st-key-ir_action_button [data-testid="stColumn"] > [data-testid="stVerticalBlock"]{height:100%!important;display:flex!important;flex-direction:column!important;justify-content:center!important;align-items:stretch!important;gap:0!important}
    .st-key-ir_action_button .ir-action-content{display:flex!important;align-items:center!important;gap:12px!important;min-height:0!important;margin:0!important;padding:0!important}
    .st-key-ir_action_button .ir-action-copy{display:flex!important;flex-direction:column!important;align-items:flex-start!important;justify-content:center!important;gap:3px!important;margin:0!important;padding:0!important}
    .st-key-ir_action_button .ir-action-copy h3,.st-key-ir_action_button .ir-action-copy p{display:block!important;margin:0!important;padding:0!important;min-height:0!important;max-height:none!important;transform:none!important}
    .st-key-ir_action_button .ir-action-copy h3{font-size:19px!important;line-height:1.25!important}
    .st-key-ir_action_button .ir-action-copy p{font-size:12px!important;line-height:1.35!important}
    .st-key-ir_action_button .ir-action-symbol{align-self:center!important;flex:0 0 43px!important;display:grid!important;place-items:center!important}
    .st-key-ir_action_button [data-testid="stColumn"]:last-child{border-left:1px solid #ebc995!important;padding-left:22px!important;align-items:center!important;justify-content:center!important}
    .st-key-ir_action_button [data-testid="stColumn"]:last-child > [data-testid="stVerticalBlock"]{width:100%!important;align-items:center!important;justify-content:center!important}
    .st-key-ir_action_button [data-testid="stPageLink"]{width:min(100%,330px)!important;margin-inline:auto!important}
    .st-key-ir_action_button [data-testid="stPageLink-NavLink"]{width:100%!important;min-height:49px!important;display:flex!important;align-items:center!important;justify-content:center!important;margin-inline:auto!important}
    @media(max-width:760px){.st-key-ir_action_button [data-testid="stColumn"]:last-child{border-left:0!important;border-top:1px solid #ebc995!important;padding:12px 0 0!important}}
    /* V8: lift only the Take Action icon and copy by 5px; preserve CTA button centering. */
    .st-key-ir_action_button .ir-action-content{transform:translateY(-5px)!important}
    @media(max-width:760px){.st-key-ir_action_button .ir-action-content{transform:translateY(-3px)!important}}
    /* V9: move the risk legend icon + label together toward the center of the colored area. */
    .st-key-ir_legend_panel .ir-legend-tag{
        padding-left:24px!important;
        padding-right:8px!important;
        align-items:center!important;
        justify-content:flex-start!important;
        gap:11px!important;
        box-sizing:border-box!important;
    }
    .st-key-ir_legend_panel .ir-legend-tag svg{flex-shrink:0!important}


    /* V10 — filter surface and controls matched to the three supplied references. */
    .st-key-ir_filter_panel{
        background:linear-gradient(110deg,#ffffff 0%,#fffefd 55%,#fff6e9 100%)!important;
        border:1px solid #ead8bf!important;
        box-shadow:0 5px 15px rgba(105,70,24,.07)!important;
        border-radius:17px!important;
        padding:16px 18px 15px!important;
    }
    .st-key-ir_filter_panel [data-testid="stHorizontalBlock"]{
        align-items:flex-end!important;
        column-gap:20px!important;
    }
    .st-key-ir_filter_panel [data-testid="stWidgetLabel"] p{
        color:#192338!important;font-size:13px!important;font-weight:750!important;
    }
    .st-key-ir_filter_panel [data-testid="stSelectbox"] [data-baseweb="select"] > div,
    .st-key-ir_filter_panel [data-testid="stTextInput"] [data-baseweb="input"]{
        min-height:45px!important;height:45px!important;
        background:linear-gradient(180deg,#fff,#fcfcfd)!important;
        border:1px solid #cfd2d8!important;
        border-radius:12px!important;
        box-shadow:none!important;
    }
    .st-key-ir_filter_panel [data-testid="stTextInput"] input{
        color:#1d2a42!important;font-size:13px!important;
    }
    .st-key-ir_filter_panel [data-testid="stTextInput"] input::placeholder{
        color:#667085!important;
    }
    .st-key-ir_filter_panel [data-testid="stSelectbox"] [data-baseweb="select"]:focus-within > div,
    .st-key-ir_filter_panel [data-testid="stTextInput"] [data-baseweb="input"]:focus-within{
        border-color:#d59b32!important;
        box-shadow:0 0 0 2px rgba(213,155,50,.12)!important;
    }
    .st-key-ir_apply button,
    .st-key-ir_apply button:hover,
    .st-key-ir_apply button:focus-visible{
        background:linear-gradient(180deg,#f0b844 0%,#d99616 53%,#bf7908 100%)!important;
        border:1px solid #c98a17!important;
        color:#fff!important;
        box-shadow:0 4px 10px rgba(172,113,28,.17)!important;
        min-height:45px!important;
        border-radius:11px!important;
    }
    .st-key-ir_apply button :is(p,span,svg){color:#fff!important;stroke:#fff!important}
    .st-key-ir_reset button{min-height:45px!important;border-radius:11px!important;background:#fff!important}
    .st-key-ir_reset button :is(p,span,svg){color:#c58212!important;stroke:#c58212!important}
    @media(max-width:760px){
        .st-key-ir_filter_panel [data-testid="stHorizontalBlock"]{column-gap:10px!important;row-gap:12px!important}
        .st-key-ir_filter_panel{padding:14px!important}
    }

    /* Inventory Risk Filter Results: target the actual shared form buttons.
       Preserve the button surfaces, geometry and outer box shadows. */
    .st-key-display_panel_ir [data-testid="stFormSubmitButton"] > button,
    .st-key-display_panel_ir [data-testid="stFormSubmitButton"] > button:is(:hover,:active,:focus,:focus-visible),
    .st-key-display_panel_ir [data-testid="stFormSubmitButton"] > button *,
    .st-key-display_panel_ir [data-testid="stFormSubmitButton"] > button:is(:hover,:active,:focus,:focus-visible) * {
        color: #FFFFFF !important;
        -webkit-text-fill-color: #FFFFFF !important;
        -webkit-text-stroke-width: 0 !important;
        text-shadow: none !important;
        filter: none !important;
        -webkit-filter: none !important;
    }
    .st-key-display_panel_ir [data-testid="stFormSubmitButton"] > button *,
    .st-key-display_panel_ir [data-testid="stFormSubmitButton"] > button *::before,
    .st-key-display_panel_ir [data-testid="stFormSubmitButton"] > button *::after {
        box-shadow: none !important;
        text-shadow: none !important;
        filter: none !important;
        -webkit-filter: none !important;
        color: #FFFFFF !important;
        -webkit-text-fill-color: #FFFFFF !important;
        -webkit-text-stroke-width: 0 !important;
    }
    .st-key-display_panel_ir [data-testid="stFormSubmitButton"] > button svg[stroke]:not([stroke="none"]),
    .st-key-display_panel_ir [data-testid="stFormSubmitButton"] > button svg [stroke]:not([stroke="none"]) {
        stroke: #FFFFFF !important;
    }
    .st-key-display_panel_ir [data-testid="stFormSubmitButton"] > button svg[fill]:not([fill="none"]),
    .st-key-display_panel_ir [data-testid="stFormSubmitButton"] > button svg [fill]:not([fill="none"]) {
        fill: #FFFFFF !important;
    }

    /* Inventory Risk — reference-matched compact, functional filter cards. */
    .st-key-ir_assessment_layout, .st-key-ir_combined_filters {
        background:#fff!important;border:1px solid #ead8bf!important;border-radius:14px!important;
        padding:13px 18px!important;box-shadow:0 3px 10px #6c46100b!important;
        min-width:0!important;box-sizing:border-box!important;
    }
    .st-key-ir_assessment_layout .st-key-display_panel_ha,
    .st-key-ir_combined_filters .st-key-display_panel_ir {
        border:0!important;padding:0!important;background:transparent!important;box-shadow:none!important;
    }
    :is(.st-key-ir_assessment_layout,.st-key-ir_combined_filters) [data-testid="stForm"] {
        padding:0!important;border:0!important;background:transparent!important;
    }
    :is(.st-key-ir_assessment_layout,.st-key-ir_combined_filters) [data-testid="stHorizontalBlock"] {
        gap:10px!important;align-items:flex-end!important;flex-wrap:wrap!important;
    }
    :is(.st-key-ir_assessment_layout,.st-key-ir_combined_filters) [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
        flex:1 1 min(100%,8rem)!important;min-width:0!important;width:auto!important;
    }
    :is(.st-key-ir_assessment_layout,.st-key-ir_combined_filters) [data-testid="stColumn"]:has([data-testid="stTextInput"]) {
        flex:1.45 1 min(100%,12rem)!important;
    }
    .st-key-ir_assessment_layout [data-testid="stColumn"]:has([data-testid="stSelectbox"]),
    .st-key-ir_assessment_layout [data-testid="stColumn"]:has([data-testid="stDateInput"]) {
        flex:1.35 1 min(100%,12rem)!important;
    }
    :is(.st-key-ir_assessment_layout,.st-key-ir_combined_filters) [data-testid="stColumn"]:has(button[kind="primaryFormSubmit"]) {
        flex:.8 1 min(100%,8rem)!important;
    }
    :is(.st-key-ir_assessment_layout,.st-key-ir_combined_filters) [data-testid="stColumn"]:has(button[kind="secondaryFormSubmit"]) {
        flex:.55 1 min(100%,5rem)!important;
    }
    .ir-filter-heading{display:flex;align-items:center;gap:10px;flex-wrap:wrap;color:#14213b;margin:0 0 3px;line-height:1.3}
    .ir-filter-heading strong{font-size:18px;font-weight:800}
    .ir-filter-symbol{display:grid;place-items:center;background:#fff1d6;border-radius:9px;color:#b77705;width:34px;height:34px;flex:none}
    /* Draw both header icons as CSS images; no dependency on inline SVG rendering. */
    .ir-filter-symbol svg{display:none!important}
    .st-key-ir_assessment_layout .ir-filter-symbol{
        background:#fff1d6 url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23b77705%22%20stroke-width%3D%221.9%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Crect%20x%3D%223%22%20y%3D%225%22%20width%3D%2218%22%20height%3D%2216%22%20rx%3D%222%22%2F%3E%3Cpath%20d%3D%22M16%203v4M8%203v4M3%2010h18%22%2F%3E%3C%2Fsvg%3E") center / 22px 22px no-repeat!important;
    }
    .st-key-ir_combined_filters .ir-filter-symbol{
        background:#fff1d6 url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23b77705%22%20stroke-width%3D%221.9%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22M4%204h16l-6%208v7l-4-2v-5Z%22%2F%3E%3C%2Fsvg%3E") center / 22px 22px no-repeat!important;
    }
    .ir-filter-description{border-left:1px solid #ead8bf;padding-left:14px;margin-left:3px;color:#45536b;font-size:12px}
    :is(.st-key-ir_assessment_layout,.st-key-ir_combined_filters) [data-testid="stWidgetLabel"] p{font-size:12px!important;font-weight:700!important;color:#16223a!important}
    :is(.st-key-ir_assessment_layout,.st-key-ir_combined_filters) [data-baseweb="select"] > div,
    :is(.st-key-ir_assessment_layout,.st-key-ir_combined_filters) [data-baseweb="input"] {
        min-height:40px!important;border-radius:9px!important;border:1px solid #e5e7eb!important;
        background:#f0f2f4!important;box-shadow:none!important;font-size:13px!important;
    }
    .st-key-ir_combined_filters [data-testid="stTextInput"] [data-baseweb="input"] {background:#fff!important;}
    :is(.st-key-ir_assessment_layout,.st-key-ir_combined_filters) [data-baseweb="input"] input{background:transparent!important;}
    :is(.st-key-ir_assessment_layout,.st-key-ir_combined_filters) [data-testid="stFormSubmitButton"] button{
        min-height:40px!important;border-radius:9px!important;font-size:12px!important;font-weight:700!important;
        white-space:normal!important;padding-inline:8px!important;box-shadow:none!important;
    }
    :is(.st-key-ir_assessment_layout,.st-key-ir_combined_filters) [data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"] {
        background:#d99500!important;border:1px solid #d99500!important;color:#fff!important;
    }
    :is(.st-key-ir_assessment_layout,.st-key-ir_combined_filters) [data-testid="stFormSubmitButton"] button[kind="primaryFormSubmit"] * {
        color:#fff!important;-webkit-text-fill-color:#fff!important;
    }
    /* Apply and Reset: same gold treatment with white text and white icons.
       Scope to the actual two form containers, including interactive states. */
    :is(.st-key-ir_assessment_layout .st-key-display_panel_ha,.st-key-ir_combined_filters .st-key-display_panel_ir)
    [data-testid="stFormSubmitButton"] > button,
    :is(.st-key-ir_assessment_layout .st-key-display_panel_ha,.st-key-ir_combined_filters .st-key-display_panel_ir)
    [data-testid="stFormSubmitButton"] > button:is(:hover,:focus,:focus-visible,:active) {
        background:#d99500!important;border:1px solid #d99500!important;
        color:#fff!important;-webkit-text-fill-color:#fff!important;
    }
    :is(.st-key-ir_assessment_layout .st-key-display_panel_ha,.st-key-ir_combined_filters .st-key-display_panel_ir)
    [data-testid="stFormSubmitButton"] > button *,
    :is(.st-key-ir_assessment_layout .st-key-display_panel_ha,.st-key-ir_combined_filters .st-key-display_panel_ir)
    [data-testid="stFormSubmitButton"] > button:is(:hover,:focus,:focus-visible,:active) * {
        color:#fff!important;-webkit-text-fill-color:#fff!important;
        text-shadow:none!important;filter:none!important;
    }
    :is(.st-key-ir_assessment_layout .st-key-display_panel_ha,.st-key-ir_combined_filters .st-key-display_panel_ir)
    [data-testid="stFormSubmitButton"] > button :is(svg[stroke]:not([stroke="none"]),svg [stroke]:not([stroke="none"])) {
        stroke:#fff!important;
    }
    :is(.st-key-ir_assessment_layout .st-key-display_panel_ha,.st-key-ir_combined_filters .st-key-display_panel_ir)
    [data-testid="stFormSubmitButton"] > button :is(svg[fill]:not([fill="none"]),svg [fill]:not([fill="none"])) {
        fill:#fff!important;
    }
    .st-key-ir_combined_filters .st-key-select_product_ir {
        border:0!important;border-top:1px solid #ead8bf!important;border-radius:0!important;
        padding:10px 0 0!important;background:transparent!important;box-shadow:none!important;
    }
    .st-key-ir_combined_filters .st-key-select_product_ir [data-testid="stHorizontalBlock"]{align-items:center!important;}
    .st-key-ir_combined_filters .st-key-select_product_ir [data-testid="stColumn"]:first-child{flex:1 1 min(100%,14rem)!important}
    .st-key-ir_combined_filters .st-key-select_product_ir [data-testid="stColumn"]:last-child{flex:2.2 1 min(100%,15rem)!important}
    .st-key-ir_combined_filters .tesph-select-heading small{font-size:12px!important;}
    .ir-applied-period{border:1px solid #d4e3f6;border-radius:8px;background:#e8f1fb;color:#16477e;padding:8px 12px;font-size:12px;line-height:1.45;}
    .ir-applied-period strong{color:#12447c;}
    @media(max-width:760px){.ir-filter-description{border:0;padding:0;margin:0;flex-basis:100%}.st-key-ir_assessment_layout,.st-key-ir_combined_filters{padding:12px!important}}
    /* Risk guide: keep the bottom breathing room inside the white card. */
    .st-key-ir_panels .st-key-ir_legend_panel {
        box-sizing: border-box !important;
        height: auto !important;
        min-height: 0 !important;
        max-height: none !important;
        padding-bottom: 20px !important;
        overflow: visible !important;
    }
    .st-key-ir_panels .st-key-ir_legend_panel > [data-testid="stVerticalBlock"] {
        height: auto !important;
        min-height: 0 !important;
        flex: 0 0 auto !important;
    }

    /* Product Risk Overview footer — match Product Rankings reference. */
    .stApp .st-key-ir_product_panel {container-type:inline-size;min-width:0!important;}
    .stApp .st-key-ir_product_panel .st-key-ir_risk_footer {
        width:100%!important;min-width:0!important;box-sizing:border-box;
        border-top:1px solid #e8e2dc!important;margin-top:8px!important;padding-top:24px!important;
        gap:10px!important;
    }
    .stApp .st-key-ir_product_panel .st-key-ir_risk_footer > [data-testid="stVerticalBlock"]{gap:10px!important;}
    .stApp .st-key-ir_risk_footer [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-ir_risk_pagination){
        display:grid!important;grid-template-columns:minmax(0,1fr) auto;align-items:center!important;
        gap:12px!important;width:100%!important;
    }
    .stApp .st-key-ir_risk_footer [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-ir_risk_pagination) > [data-testid="stColumn"]{
        width:auto!important;min-width:0!important;max-width:none!important;flex:none!important;align-self:center!important;
    }
    .stApp .st-key-ir_product_panel .st-key-ir_risk_footer [data-testid="stDownloadButton"]{margin:0!important;max-width:100%!important;}
    .stApp .st-key-ir_product_panel .st-key-ir_risk_footer [data-testid="stDownloadButton"] button{
        background:linear-gradient(180deg,#f0b844 0%,#dc9a1c 46%,#bf7908 100%)!important;
        border:1px solid #d39727!important;border-radius:9px!important;min-height:38px!important;
        margin:0!important;padding:6px 13px!important;box-shadow:0 2px 5px rgba(172,113,28,.15)!important;
        color:#fff!important;font-size:12px!important;font-weight:750!important;white-space:normal!important;max-width:100%!important;
    }
    .stApp .st-key-ir_product_panel .st-key-ir_risk_footer [data-testid="stDownloadButton"] button:is(:hover,:active,:focus-visible){
        background:linear-gradient(180deg,#f0b844 0%,#dc9a1c 46%,#bf7908 100%)!important;
    }
    .stApp .st-key-ir_product_panel .st-key-ir_risk_footer [data-testid="stDownloadButton"] button *{
        color:#fff!important;-webkit-text-fill-color:#fff!important;text-shadow:none!important;filter:none!important;
        -webkit-text-stroke:0!important;font-size:inherit!important;font-weight:750!important;
    }
    .stApp .st-key-ir_risk_footer .st-key-ir_risk_pagination{
        box-sizing:border-box;border:0!important;background:transparent!important;padding:0!important;margin:0!important;
        min-width:0!important;width:auto!important;overflow:visible!important;
    }
    .stApp .st-key-ir_risk_footer .st-key-ir_risk_pagination [data-testid="stHorizontalBlock"]{
        display:grid!important;grid-auto-flow:column;grid-auto-columns:36px;justify-content:end!important;align-items:center!important;
        gap:6px!important;min-width:0!important;width:max-content!important;margin-left:auto!important;
    }
    .stApp .st-key-ir_risk_footer .st-key-ir_risk_pagination [data-testid="stColumn"]{
        width:36px!important;min-width:36px!important;max-width:36px!important;flex:none!important;padding:0!important;margin:0!important;
    }
    .stApp .st-key-ir_risk_footer .st-key-ir_risk_pagination button{
        width:36px!important;height:36px!important;min-height:36px!important;padding:0!important;border:1px solid #e6dfd8!important;
        border-radius:9px!important;background:#fffdfb!important;color:#24334b!important;box-shadow:0 1px 2px #48301108!important;
        font-size:12px!important;font-weight:500!important;
    }
    .stApp .st-key-ir_risk_footer .st-key-ir_risk_pagination button *{
        color:inherit!important;-webkit-text-fill-color:currentColor!important;text-shadow:none!important;filter:none!important;font-size:inherit!important;
    }
    .stApp .st-key-ir_risk_footer .st-key-ir_risk_pagination button:is([kind="primary"],[data-testid="stBaseButton-primary"]):not(:disabled){
        background:linear-gradient(180deg,#efa92c,#c98208)!important;color:#fff!important;border-color:#de991c!important;
    }
    .stApp .st-key-ir_risk_footer .st-key-ir_risk_pagination button:disabled{
        background:#efe9e2!important;color:#7c8797!important;border-color:#e6ddd3!important;opacity:1!important;
    }
    .stApp .st-key-ir_risk_footer .st-key-ir_risk_pagination button:not(:disabled):hover{border-color:#d39727!important;}
    .stApp .st-key-ir_risk_footer .st-key-ir_risk_pagination :is(.st-key-ir_prev_page,.st-key-ir_next_page) button{
        font-size:23px!important;line-height:1!important;
    }
    .stApp .st-key-ir_risk_footer button:focus-visible{outline:2px solid #a66a0a!important;outline-offset:2px!important;}
    .stApp .st-key-ir_risk_footer .ir-footer-count{font-size:11px;line-height:1.35;color:#8591a5;margin:2px 0 0;}
    @container (max-width:460px){
        .stApp .st-key-ir_risk_footer [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-ir_risk_pagination){
            grid-template-columns:1fr!important;justify-items:start!important;gap:10px!important;
        }
        .stApp .st-key-ir_risk_footer .st-key-ir_risk_pagination [data-testid="stHorizontalBlock"]{margin-left:0!important;justify-content:start!important;}
    }
    @container (max-width:220px){
        .stApp .st-key-ir_risk_footer .st-key-ir_risk_pagination [data-testid="stHorizontalBlock"]{grid-auto-columns:30px;gap:4px!important;}
        .stApp .st-key-ir_risk_footer .st-key-ir_risk_pagination [data-testid="stColumn"],
        .stApp .st-key-ir_risk_footer .st-key-ir_risk_pagination button{width:30px!important;min-width:30px!important;max-width:30px!important;}
    }
    </style>
    """, unsafe_allow_html=True)


def _ir_icon(name: str, size: int = 24) -> str:
    """Decorative inline icons, no additional frontend dependency."""
    paths = {
        "box": '<path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5M12 22V12"/>',
        "alert": '<path d="m10.3 3.86-8.5 14.5A2 2 0 0 0 3.5 21h17a2 2 0 0 0 1.7-2.64l-8.5-14.5a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4m0 4h.01"/>',
        "minus": '<circle cx="12" cy="12" r="10"/><path d="M8 12h8"/>',
        "check": '<circle cx="12" cy="12" r="10"/><path d="m7.5 12 3 3 6-6"/>',
        "book": '<path d="M12 7v14m0-14C9 4.5 5 4 2 5v15c3-1 7-.5 10 2m0-15c3-2.5 7-3 10-2v15c-3-1-7-.5-10 2"/>',
        "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/><path d="m16 8 5-5m-5 5 5-1m-5 1 1-5"/>',
    }
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" '
            'fill="none" stroke="currentColor" stroke-width="1.8" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            + paths.get(name, paths["box"]) + '</svg>')


def _ir_kpi(label: str, count: int, note: str, style: str, symbol: str) -> None:
    st.markdown(
        f'<div class="ir-kpi {style}"><div class="ir-icon">{symbol}</div>'
        f'<div><div class="ir-label">{html.escape(label)}</div>'
        f'<div class="ir-note">{html.escape(note)}</div>'
        f'<div class="ir-number">{count:,}</div></div></div>',
        unsafe_allow_html=True,
    )


def _ir_section(symbol: str, title: str, subtitle: str) -> None:
    st.markdown(
        f'<div class="ir-section-head"><span class="ir-section-icon">{symbol}</span>'
        f'<div><h3>{html.escape(title)}</h3><p>{html.escape(subtitle)}</p></div></div>',
        unsafe_allow_html=True,
    )


def _ir_legend(tag: str, detail: str, style: str) -> None:
    st.markdown(
        f'<div class="ir-legend-row"><span class="ir-legend-tag {style}">{tag}</span>'
        f'<span class="ir-legend-description">{html.escape(detail)}</span></div>',
        unsafe_allow_html=True,
    )


def _ir_attach_category(base: pd.DataFrame, mca: pd.DataFrame) -> pd.DataFrame:
    """UI-only enrichment when MCA carries a unique SKU→category mapping."""
    if any(c in base.columns for c in ("Category", "Product Category", "category")):
        return base
    cat_col = next((c for c in ("Category", "Product Category", "category") if c in mca.columns), None)
    if cat_col is None or "SKU" not in mca.columns or "SKU" not in base.columns:
        return base
    mapping = mca[["SKU", cat_col]].dropna().drop_duplicates()
    if mapping["SKU"].duplicated().any():
        return base  # Ambiguous mapping: never invent a category.
    return base.merge(mapping, on="SKU", how="left", validate="many_to_one")


# --------------------------------------------------
# PAGE INITIALIZATION AND EXISTING DATA PIPELINE
# --------------------------------------------------
def _ir_page_numbers(current: int, total: int) -> list[int]:
    """Three adjacent page buttons, with arrows for every remaining page."""
    first = max(1, min(current - 1, total - 2))
    return list(range(first, min(first + 3, total + 1)))


def _ir_set_page(page: int, total: int) -> None:
    st.session_state["ir_page"] = max(1, min(page, total))


def _ir_render_navigation(page: int, page_count: int) -> None:
    numbers = _ir_page_numbers(page, page_count)
    with st.container(key="ir_risk_pagination"):
        nav = st.columns(len(numbers) + 2, gap="small", vertical_alignment="center")
        with nav[0]:
            st.button("‹", key="ir_prev_page", type="secondary", help="Previous page",
                      disabled=page <= 1, width="stretch", on_click=_ir_set_page, args=(page - 1, page_count))
        for col, number in zip(nav[1:-1], numbers):
            with col:
                st.button(str(number), key=f"ir_page_num_{number}", type="primary" if number == page else "secondary",
                          help=f"Go to page {number} of {page_count}", width="stretch",
                          on_click=_ir_set_page, args=(number, page_count))
        with nav[-1]:
            st.button("›", key="ir_next_page", type="secondary", help="Next page",
                      disabled=page >= page_count, width="stretch", on_click=_ir_set_page, args=(page + 1, page_count))


def _render_product_table(compact_df: pd.DataFrame) -> None:
    """Render styled HTML table matching the reference screenshot typography & pills."""
    rows_html: list[str] = []
    box_thumb = _ir_icon("box", 15)

    for _, row in compact_df.iterrows():
        prod_name = html.escape("Unavailable" if pd.isna(row["Product"]) else str(row["Product"]))
        sku = row.get('SKU', '')
        sku_note = identity_markup(row)
        stock_val = html.escape(display_quantity(row["Current Stock"]))
        demand_val = html.escape(display_quantity(row["Forecast Demand"]))
        risk_label = str(row["Stock-Out Risk"])

        if "High Risk" in risk_label:
            pill_cls = "ir-pill-red"
        elif "Keep an Eye" in risk_label:
            pill_cls = "ir-pill-amber"
        elif "Well Stocked" in risk_label:
            pill_cls = "ir-pill-green"
        else:
            pill_cls = "ir-pill-gray"

        rows_html.append(
            f"<tr>"
            f'<td class="prod-cell"><div class="ir-prod-flex">'
            f'<span class="ir-prod-thumb">{box_thumb}</span>'
            f'<div class="ir-product-copy">{prod_name}{sku_note}</div></div></td>'
            f'<td class="num">{stock_val}</td>'
            f'<td class="num">{demand_val}</td>'
            f'<td class="center"><span class="ir-pill {pill_cls}">{html.escape(risk_label)}</span></td>'
            f"</tr>"
        )

    if not rows_html:
        rows_html.append(
            '<tr><td colspan="4" style="text-align:center;padding:24px;color:#6b7280;">'
            "No products match the current filter selection."
            "</td></tr>"
        )

    table_html = (
        '<div class="ir-table-wrap"><div class="ir-table-scroll">'
        '<table class="ir-table">'
        "<thead><tr>"
        '<th style="width:42%;">Product</th>'
        '<th class="num" style="width:17%;">Recorded Stock</th>'
        '<th class="num" style="width:22%;">Forecast Demand<br>(7-Day Period) '
        '<span class="ir-info-tip" title="Forecasted unit demand over the dated seven-day period shown above">i</span></th>'
        '<th class="center" style="width:19%;">Risk Level</th>'
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "</table></div></div>"
    )
    st.markdown(table_html, unsafe_allow_html=True)


guard_protected_page()
with st.spinner("Preparing inventory risk assessment..."):
    ensure_derived_outputs_for_active_dataset(include_analytics=False, include_prescriptive=True)
render_page_shell("Inventory Risk", "Business Insights · Predictive")
_inject_reference_design()
st.html(IDENTITY_CSS)

forecast_results = get_forecast_results()
if not isinstance(forecast_results, dict):
    forecast_results = {}
categories = approved_categories(forecast_results)
title = coverage_title("Inventory Risk", "This page checks stock risks for products from the 3 selected categories.", categories)
st.markdown(f"""<div class="ir-hero"><div class="ir-hero-icon">&#9888;</div><div>
{page_eyebrow(__file__)}<h1>{title}</h1><p>Find out which products might run out of stock soon so you can act early.</p>
</div></div>""", unsafe_allow_html=True)

if get_data_status() is not DataStatus.DATA_READY:
    empty_state("No data available", "Upload and process sales and stock records to review inventory risk.")
    st.stop()

from utils.historical_assessment_ui import render_assessment_controls, check_assessment_authority
from utils.product_reference import identity_label
# Reserve the guidance card above the assessment controls. Fill it only from
# the applied assessment context, never from unsubmitted widget values.
_ir_guidance_slot = st.empty()
with st.container(key="ir_assessment_layout"):
    _historical = render_assessment_controls(forecast_results, inventory_risk=True)
    _ir_period_slot = st.empty()
if _historical is not None:
    categories = sorted(_historical["tables"]["risk_results"]["Category"].dropna().astype(str).unique())
risk_output = _historical["tables"]["risk_results"] if _historical is not None else get_risk_results()
if risk_output is None or risk_output.empty:
    error_message = get_prescriptive_error_message()
    info_message(error_message or "Inventory risk results are not available for the current data.")
    st.stop()

analytics_results = get_analytics_results()
mca_results = _historical["tables"]["mca_results"] if _historical is not None else _frame(get_mca_results())
from utils.state import get_prepared_transactions


@st.cache_data(show_spinner=False, max_entries=4)
def _cached_risk_base(
    cache_key: tuple,
    _risk_output: pd.DataFrame,
    _analytics_results: dict | None,
    _mca_results: pd.DataFrame,
    _transactions: pd.DataFrame | None,
    _sku_mapping: pd.DataFrame | None,
) -> pd.DataFrame:
    enriched = _ir_attach_category(_risk_base(_risk_output, _analytics_results, _mca_results), _mca_results)
    return attach_verified_variation(enriched, _transactions, _sku_mapping)


_ir_ds_id = st.session_state.get("active_dataset_id")
_ir_snap_id = st.session_state.get("inventory_snapshot_id")
_ir_tx = get_prepared_transactions()
if _historical is not None:
    base = _ir_attach_category(_risk_base(risk_output, {}, mca_results), mca_results)
elif _ir_ds_id:
    _ir_key = (
        st.session_state.get("authenticated_username"),
        str(_ir_ds_id),
        str(_ir_snap_id or ""),
        st.session_state.get("_stock_output_dependency_version"),
        len(risk_output),
        len(mca_results),
        len(_ir_tx) if isinstance(_ir_tx, pd.DataFrame) else 0,
    )
    base = _cached_risk_base(_ir_key, risk_output, analytics_results, mca_results, _ir_tx, forecast_results.get("sku_mapping")).copy()
else:
    base = _ir_attach_category(_risk_base(risk_output, analytics_results, mca_results), mca_results)
    base = attach_verified_variation(base, _ir_tx, forecast_results.get("sku_mapping"))

if _historical is None:
    from utils.product_reference import attach_stock_identifiers
    from utils.state import get_inventory_crosswalk
    base = attach_stock_identifiers(base, get_inventory_crosswalk(), forecast_results.get("sku_mapping"))
category_field = next((c for c in ("Category", "Product Category", "category") if c in base.columns), None)

from utils.inventory_audit_view import input_dates, show_input_context, validated_snapshot_options
risk_input_dates = input_dates(forecast_results)
from utils.assessment_dates import context_for_rows
risk_context = _historical["context"] if _historical is not None else context_for_rows(risk_input_dates, risk_output)
if _historical is not None:
    risk_input_dates = risk_context
assessment_date = saved_date(risk_input_dates["Stock Snapshot Date"])

# Historical results remain review-only even when their dates happen to align.
# Keep the safety message visible without the former multi-paragraph notices.
with _ir_guidance_slot.container():
    if not risk_context.get("Operational Date Candidate"):
        before_restock("Past sales and stock records are for review only, not a current purchase plan. "
                       "Update sales and confirm actual sellable stock before ordering.")
    else:
        before_restock("Review your actual stock and expected sales before deciding what to restock. "
                       + decision_guidance(risk_context))

# Compact applied-date summary; never show the unsubmitted custom date as active.
def _ir_date_text(value):
    parsed = saved_date(value)
    return parsed.strftime("%b %d, %Y") if parsed is not None else "Not available"

with _ir_period_slot.container():
    _ir_start = _ir_date_text(risk_context.get("Forecast Start"))
    _ir_end = _ir_date_text(risk_context.get("Forecast End"))
    _ir_stock = _ir_date_text(risk_context.get("Stock Snapshot Date"))
    _ir_context_label = ("Historical comparison only" if not risk_context.get("Operational Date Candidate")
                         else "Selected assessment")
    st.html('<div class="ir-applied-period"><strong>' + html.escape(_ir_context_label)
            + '</strong> &nbsp;·&nbsp; Expected sales: ' + html.escape(_ir_start + ' – ' + _ir_end)
            + ' &nbsp;·&nbsp; Stock recorded: ' + html.escape(_ir_stock) + '</div>')
scoped_base = display_rows(base, category_field, categories)
distinct_base = scoped_base.drop_duplicates(subset=["SKU"]) if "SKU" in scoped_base.columns else scoped_base
all_risks = "All Risk Levels"
risk_options = tuple(sorted(scoped_base["Stock-Out Risk"].dropna().astype(str).unique())) if not scoped_base.empty else ()


@st.fragment
def _render_risk_interactions() -> None:
    from utils.auth import is_authenticated
    if not is_authenticated():
        st.rerun(scope="app")
    check_assessment_authority(_historical)
    if _historical is not None:
        period = risk_context["Forecast Start"] + " – " + risk_context["Forecast End"]
        snap_options, default_snap_label = {period: (assessment_date, None)}, period
    else:
        snap_options, default_snap_label = validated_snapshot_options(assessment_date)
    def _ir_filter_header():
        st.html('<div class="ir-filter-heading"><span class="ir-filter-symbol">'
                '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 4h16l-6 8v7l-4-2v-5Z"/></svg>'
                '</span><strong>Filter Results</strong><span class="ir-filter-description">Narrow down products by category, risk or expected sales.</span></div>')
    with st.container(key="ir_combined_filters"):
        selected_date_label, active_category, active_search, active_risk, demand_status = filter_panel("ir", [
            ("Forecast period" if _historical is not None else "Stock snapshot date", "select", default_snap_label, tuple(snap_options.keys()) or ("Unavailable",)),
            ("Category", "select", ALL_CATEGORIES, (ALL_CATEGORIES, *categories)),
            ("Product / Item Code search", "search", "", ()),
            ("Risk level", "select", all_risks, (all_risks, *risk_options)),
            ("Demand status", "select", "All Products", ("All Products", "Products with Expected Demand", "Products with No Expected Demand")),
        ], scope=(_historical["key"] if _historical is not None else "latest",),
           render_header=_ir_filter_header, compact=True,
           field_labels={0: "Forecast period" if _historical is not None else "Stock record date",
                         2: "Find a product", 4: "Expected sales"},
           option_labels={0: {label: label.replace(" (active saved snapshot)", " (latest record)")
                              for label in snap_options},
                          3: {"Critical": "At High Risk – Urgent", "High": "At High Risk",
                              "Medium": "Keep an Eye On", "Low": "Well Stocked",
                              "Insufficient Stock Data": "Stock Information Missing"},
                          4: {"Products with Expected Demand": "With Expected Sales",
                              "Products with No Expected Demand": "No Expected Sales"}})
        selected_date = snap_options.get(selected_date_label, (None, None))[0]
        if not categories or not category_field:
            st.info("The approved category scope is unavailable for these inventory results.")
            return
        if _historical is None and not supports_date(selected_date, assessment_date, "stock snapshot date"):
            return
        filtered = display_rows(scoped_base, category_field, categories, active_category, active_search)
        if active_risk != all_risks:
            filtered = filtered.loc[filtered["Stock-Out Risk"].eq(active_risk)]
        if demand_status == "Products with Expected Demand":
            filtered = filtered.loc[filtered["Forecast Demand"].gt(0)]
        elif demand_status == "Products with No Expected Demand":
            filtered = filtered.loc[filtered["Forecast Demand"].eq(0) & filtered["Current Stock"].notna()]
        filtered = exact_product_filter("ir", filtered, compact=True)
    filtered_unique = filtered.drop_duplicates(subset=["SKU"])

    if filtered_unique.empty:
        st.info('No assessed products match these filters. This is an unavailable result, not a zero-risk assessment.')

    # Summary cards describe the current filter selection; original classifications stay intact.
    risk_counts = filtered_unique["Stock-Out Risk"].value_counts(dropna=False)
    high_count = int(risk_counts.get("Critical", 0) + risk_counts.get("High", 0))
    watch_count = int(risk_counts.get("Medium", 0))
    well_count = int(risk_counts.get("Low", 0))
    no_demand_count = int(risk_counts.get("No Forecast Demand", 0))
    missing_count = int(risk_counts.get("Insufficient Stock Data", 0))

    kpis = st.columns(4, gap="medium")
    with kpis[0]:
        _ir_kpi("At High Risk", high_count, "May run out of stock soon", "ir-red", _ir_icon("alert", 29))
    with kpis[1]:
        _ir_kpi("Keep an Eye On", watch_count, "May need closer monitoring", "ir-amber", _ir_icon("minus", 29))
    with kpis[2]:
        _ir_kpi("Well Stocked", well_count, "Enough stock for estimated demand", "ir-green", _ir_icon("check", 29))
    with kpis[3]:
        _ir_kpi("No Forecast Demand", no_demand_count, "No predicted sales; check stock separately", "ir-gray", _ir_icon("box", 29))

    with st.container(key="ir_panels"):
        left, right = st.columns((1.65, 1), gap="medium", vertical_alignment="top")
        with left:
            with st.container(key="ir_product_panel"):
                st.markdown(
                    '<div class="ir-product-heading">'
                    '<div class="ir-section-head">'
                    '<span class="ir-section-icon">' + _ir_icon("box", 30) + '</span>'
                    '<div><h3>Product Risk Overview</h3>'
                    '<p>Check stock, expected sales, and risk for each product.</p></div>'
                    '</div>'
                    f'<span class="ir-product-count">Showing {len(filtered_unique):,} of {len(distinct_base):,} products.'
                    + (f' · {missing_count:,} with missing stock information' if missing_count else '')
                    + '</span>' 
                    '</div>', unsafe_allow_html=True,
                )
                friendly = {
                    "Critical": "At High Risk – Urgent", "High": "At High Risk",
                    "Medium": "Keep an Eye On", "Low": "Well Stocked",
                    "No Forecast Demand": "No Forecast Demand",
                    "Insufficient Stock Data": "Stock Data Unavailable",
                }
                table = _display_table(filtered_unique)
                compact = table[["SKU", "Product", "Current Stock", "Forecast Demand", "Stock-Out Risk", *[c for c in ("Product Reference", "mapping_review_required", "match_status") if c in table]]].copy()
                compact["Stock-Out Risk"] = compact["Stock-Out Risk"].map(
                    lambda value: friendly.get(str(value), str(value))
                )
                # Styled HTML table using real risk results; export retains all columns.
                # Render only the current page. Keep all filtered rows for KPIs and CSV.
                page_size = 50
                page_count = max(1, (len(compact) + page_size - 1) // page_size)
                page = max(1, min(int(st.session_state.get("ir_page", 1)), page_count))
                st.session_state["ir_page"] = page
                start = (page - 1) * page_size
                _render_product_table(compact.iloc[start:start + page_size])
                # Keep the full filtered CSV, regardless of the current visible page.
                with st.container(key="ir_risk_footer"):
                    download_col, nav_col = st.columns((1.2, 1), gap="small", vertical_alignment="center")
                    with download_col:
                        st.download_button(
                            "Download Product Risk Details",
                            icon=":material/download:",
                            data=cached_public_csv(st.session_state,"ir",table.assign(**risk_context)),
                            file_name=("historical_inventory_risk_comparison.csv" if _historical is not None else "inventory_risk_details.csv"), mime="text/csv",
                            key="ir_download_details", type="primary", width="content", on_click="ignore")
                    with nav_col:
                        _ir_render_navigation(page, page_count)
                    count_text = (f"Showing {start + 1:,}–{min(start + page_size, len(compact)):,} of {len(compact):,} products"
                                  if len(compact) else "Showing 0 products")
                    st.html('<div class="ir-footer-count">' + html.escape(count_text) + '</div>')
        with right:
            with st.container(key="ir_legend_panel"):
                _ir_section(_ir_icon("book", 30), "How to Read the Risk Level", "A quick guide to each status.")
                _ir_legend(_ir_icon("alert", 21) + " At High Risk", "Stock could run out soon. Check whether restocking is needed.", "ir-tag-red")
                _ir_legend(_ir_icon("minus", 21) + " Keep an Eye On", "Stock may be running low. Monitor it closely.", "ir-tag-amber")
                _ir_legend(_ir_icon("check", 21) + " Well Stocked", "Current stock is enough for expected sales.", "ir-tag-green")
                _ir_legend(_ir_icon("box", 21) + " No Forecast Demand", "The model predicts zero units for the dated period. This does not prove that future sales will be zero.", "ir-tag-gray")
                # Real in-panel spacing: independent of the older percentage-height CSS.
                st.html('<div aria-hidden="true" style="display:block;height:-10px;min-height:-10px;flex-shrink:0;"></div>')


_render_risk_interactions()

with st.container(key="ir_action_button"):
    action_text, action_button = st.columns((1.65, 1), gap="large", vertical_alignment="center")
    with action_text:
        st.markdown(
            '<div class="ir-action-content">'
            '<span class="ir-action-symbol">' + _ir_icon("target", 37) + '</span>'
            '<div class="ir-action-copy"><h3>Take Action</h3>'
            '<p>Review products that may need restocking and decide what to do next.</p>'
            '</div></div>',
            unsafe_allow_html=True,
        )
    with action_button:
        st.page_link(
            "pages/replenishment_recommendations.py",
            label="Go to Restock Recommendations" if risk_context["Operational Date Candidate"] else "Review Historical Restock Comparison",
            icon=":material/sync:",
        )
