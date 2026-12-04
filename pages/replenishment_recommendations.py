
"""Decision-support-only replenishment page backed by shared state."""

import pandas as pd
import streamlit as st
from utils.display_export import cached_public_csv
from utils.release_presentation import item_code_label, public_export, attach_verified_variation, display_product, record_code_verified
from utils.restock_guidance import before_restock, decision_guidance

from utils.restock_explain import display_quantity, recommendation_group, calculation_evidence, numeric
from utils.inventory_audit_view import input_dates, show_input_context
from category_scope import scope_notice
from utils.display_filters import (
    ALL_CATEGORIES, approved_categories, coverage_title, display_rows,
    filter_panel, saved_date, supports_date, exact_product_filter,
    compact_filter_heading, compact_filter_styles, compact_assessment_dates,
)
from utils.analytics_display import number
from utils.components import (
    empty_state,
    guard_protected_page,
    info_message,
    kpi_card,
    page_eyebrow,
    render_page_shell,
)
from utils.icons import icon_svg
from utils.state import (
    DataStatus,
    ensure_derived_outputs_for_active_dataset,
    ensure_prescriptive_results_loaded,
    get_analytics_results,
    get_data_status,
    get_prescriptive_error_message,
    get_recommendation_results,
    get_inventory_validation,
    get_inventory_data,
    get_forecast_results,
)


DISPLAY_COLUMNS = [
    "Product",
    "SKU",
    "Current Stock",
    "Forecast Demand",
    "Risk",
    "Movement",
    "Recommended Qty",
    "Status",
]

URGENCY_FILTER_KEY = "replenishment_urgency_filter"
PRODUCT_SEARCH_KEY = "replenishment_product_search"

PRIORITY_GROUPS = {
    "Immediate": "Urgent",
    "High": "Urgent",
    "Medium": "Recommended",
    "Low": "Recommended",
    "None": "Monitor",
}

ACTION_GROUPS = {
    "Replenish to target": "Recommended",
    "Maintain stock": "Monitor",
    "Monitor; no forecast demand": "Monitor",
}


# --------------------------------------------------
# RECOMMENDATION CLASSIFICATION
# --------------------------------------------------

def _clean_label(value: object) -> str | None:
    if pd.isna(value):
        return None

    label = str(value).strip()

    if not label or label.lower() == "nan":
        return None

    return label


def _recommendation_summary_group(
    row: pd.Series,
) -> str | None:
    priority = _clean_label(
        row.get("Recommendation Priority")
    )

    if priority in PRIORITY_GROUPS:
        return PRIORITY_GROUPS[priority]

    recommendation = _clean_label(
        row.get("Recommendation")
    )

    if recommendation in ACTION_GROUPS:
        return ACTION_GROUPS[recommendation]

    return None


# --------------------------------------------------
# SEARCH AND URGENCY FILTERS
# --------------------------------------------------

def filter_recommendations(
    recommendations: pd.DataFrame,
    urgency: str,
    search_query: str,
) -> pd.DataFrame:
    """Filter existing recommendations without recalculating them."""

    filtered = recommendations.copy()

    if urgency != "All":
        groups = filtered.apply(
            _recommendation_summary_group,
            axis=1,
        )

        filtered = filtered.loc[
            groups.eq(urgency)
        ]

    query = search_query.strip()

    if query:
        product = (
            filtered["Product"].astype("string").fillna("")
            if "Product" in filtered.columns
            else pd.Series("", index=filtered.index)
        )

        sku = (
            filtered["SKU"].astype("string").fillna("")
            if "SKU" in filtered.columns
            else pd.Series("", index=filtered.index)
        )

        matches = (
            product.str.contains(
                query,
                case=False,
                regex=False,
            )
            | sku.str.contains(
                query,
                case=False,
                regex=False,
            )
        )

        filtered = filtered.loc[matches]

    return filtered


def _urgency_filter() -> str:
    options = (
        "All",
        "Urgent",
        "Recommended",
        "Monitor",
    )

    return st.selectbox(
        "Urgency",
        options,
        key=URGENCY_FILTER_KEY,
        format_func=lambda value: value,
        label_visibility="collapsed",
    )


# --------------------------------------------------
# SUMMARY COUNTS
# --------------------------------------------------

def _products_reviewed(
    recommendations: pd.DataFrame,
) -> int:
    for column in ("SKU", "Product"):
        if column in recommendations:
            values = (
                recommendations[column]
                .dropna()
                .astype(str)
                .str.strip()
            )

            values = values.loc[
                values.ne("")
            ]

            if not values.empty:
                return int(values.nunique())

    return int(len(recommendations))


def _summary_counts(
    recommendations: pd.DataFrame,
) -> dict[str, int]:
    groups = recommendations.apply(
        _recommendation_summary_group,
        axis=1,
    )

    return {
        "Urgent": int(
            groups.eq("Urgent").sum()
        ),
        "Recommended": int(
            groups.eq("Recommended").sum()
        ),
        "Monitor": int(
            groups.eq("Monitor").sum()
        ),
        "Products Reviewed": _products_reviewed(
            recommendations
        ),
    }


# --------------------------------------------------
# MOVEMENT CLASSIFICATION
# --------------------------------------------------

def _with_movement(
    recommendations: pd.DataFrame,
) -> pd.DataFrame:
    display = recommendations.copy()

    if "Movement Classification" in display:
        return display

    analytics = get_analytics_results() or {}

    movement = analytics.get(
        "movement_classified"
    )

    if (
        not isinstance(movement, pd.DataFrame)
        or movement.empty
        or "Movement Classification" not in movement
    ):
        return display

    join_key = next(
        (
            column
            for column in (
                "Product Key",
                "SKU",
                "Product",
            )
            if (
                column in display.columns
                and column in movement.columns
            )
        ),
        None,
    )

    if join_key is None:
        return display

    movement_lookup = (
        movement[
            [
                join_key,
                "Movement Classification",
            ]
        ]
        .dropna(subset=[join_key])
        .drop_duplicates(subset=[join_key])
    )

    return display.merge(
        movement_lookup,
        on=join_key,
        how="left",
    )


# --------------------------------------------------
# DISPLAY TABLE
# --------------------------------------------------

def _display_recommendations(
    recommendations: pd.DataFrame,
) -> pd.DataFrame:
    source = _with_movement(
        recommendations
    )

    display = pd.DataFrame(
        index=source.index
    )

    display["Product"] = source.get(
        "Product"
    )

    display["SKU"] = source.get(
        "SKU"
    )

    display["Current Stock"] = source.get(
        "Current Stock"
    )

    display["Forecast Demand"] = source.get(
        "Forecast Demand"
    )

    display["Risk"] = source.get(
        "Stock-Out Risk"
    )

    display["Movement"] = source.get(
        "Movement Classification"
    )

    display["Recommended Qty"] = source.get(
        "Recommended Quantity"
    )

    display["Status"] = source.apply(
        _recommendation_summary_group,
        axis=1,
    )

    return display.loc[
        :,
        DISPLAY_COLUMNS,
    ]


# --------------------------------------------------
# EXPORT VALIDATION
# --------------------------------------------------

def _prepare_purchase_plan(
    recommendations: pd.DataFrame,
    filtered: pd.DataFrame,
    *, inputs=None,
) -> tuple[pd.DataFrame, bool, bool]:
    """Prepare a review-only CSV without modifying backend results."""

    export = filtered.copy()

    alias_map = {
        "SKU": "SKU",
        "Product": "Product Name",
        "Forecast Demand": "Forecast Demand",
        "Stock-Out Risk": "Stock-Out Risk",
        "Priority Level": "Product Priority",
        "SKU Priority Score": "Product Priority Score",
        "Recommendation": "Recommended Action",
        "Recommended Quantity": (
            "Recommended Replenishment Quantity"
        ),
    }

    export = export.rename(
        columns={
            source: target
            for source, target in alias_map.items()
            if source in export.columns
        }
    )

    if inputs is None:
        forecast_results = get_forecast_results()
        inventory = get_inventory_data()
        inventory_validation = get_inventory_validation() or {}
    else:
        forecast_results, inventory, inventory_validation = inputs
    if not isinstance(forecast_results, dict):
        forecast_results = {}

    forecast_output = forecast_results.get(
        "forecast_output"
    )

    selection_status = forecast_results.get(
        "selection_status"
    )

    provisional = bool(
        forecast_output is None
        or getattr(
            forecast_output,
            "empty",
            True,
        )
    )

    if (
        isinstance(selection_status, pd.DataFrame)
        and not selection_status.empty
        and "Historical Only" in selection_status.columns
    ):
        provisional = provisional or bool(
            selection_status[
                "Historical Only"
            ].fillna(True).any()
        )
    else:
        provisional = True

    provisional = provisional or not bool(
        inventory_validation.get(
            "valid",
            False,
        )
    )

    if (
        isinstance(inventory, pd.DataFrame)
        and not inventory.empty
        and "stock_as_of" in inventory.columns
    ):
        stock_dates = pd.to_datetime(
            inventory["stock_as_of"],
            errors="coerce",
        )

        latest_stock_date = stock_dates.max()

        if pd.notna(latest_stock_date):
            provisional = provisional or (
                latest_stock_date
                < pd.Timestamp.today().normalize()
            )

            export["Inventory Snapshot Date"] = (
                latest_stock_date
            )
        else:
            provisional = True
    else:
        provisional = True

    if (
        recommendations.attrs.get("diagnostic")
        or recommendations.attrs.get("provisional")
    ):
        provisional = True

    if "MCA Status" in filtered.columns:
        mca_provisional = (
            filtered["MCA Status"]
            .astype(str)
            .str.contains(
                "unavailable|provisional|diagnostic",
                case=False,
                na=False,
            )
            .any()
        )

        provisional = provisional or bool(
            mca_provisional
        )

    dates = input_dates(forecast_results)
    for column, value in dates.items():
        export[column] = value
    from utils.assessment_dates import context_for_rows
    context = context_for_rows(dates, filtered)
    misaligned = not context["Operational Date Candidate"]
    provisional = provisional or misaligned
    for column, value in context.items():
        export[column] = value
    export["Input Date Assessment"] = context["Date Alignment"]
    export["Output Status"] = (
        "Historical diagnostic only — not a purchase plan" if misaligned
        else "Diagnostic/provisional decision support" if provisional
        else "Decision support for business-owner review"
    )

    has_fallback_lead_time = (
        "Supplier Lead Time Source" in filtered.columns
        and filtered[
            "Supplier Lead Time Source"
        ]
        .astype(str)
        .str.startswith("Fallback ")
        .any()
    )

    return (
        export,
        provisional,
        bool(has_fallback_lead_time),
        bool(misaligned),
    )



# --------------------------------------------------
# RESTOCK RECOMMENDATIONS — REFERENCE-MATCHED PRESENTATION
# --------------------------------------------------
import html
from category_scope import selected_categories


def _rr_svg(name: str, size: int = 26) -> str:
    paths = {
        "cart": '<circle cx="9" cy="21" r="1"/><circle cx="20" cy="21" r="1"/><path d="M1 1h4l2.7 13.4a2 2 0 0 0 2 1.6h9.7a2 2 0 0 0 2-1.6L23 6H6"/>',
        "alert": '<path d="m10.3 3.86-8.5 14.5A2 2 0 0 0 3.5 21h17a2 2 0 0 0 1.7-2.64l-8.5-14.5a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4m0 4h.01"/>',
        "box": '<path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5M12 22V12"/>',
        "eye": '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/>',
        "tag": '<path d="M3 3h8l10 10-8 8L3 11V3Z"/><circle cx="7.5" cy="7.5" r="1"/>',
        "check": '<circle cx="12" cy="12" r="10"/><path d="m7 12 3.5 3.5L17 9"/>',
        "info": '<circle cx="12" cy="12" r="10"/><path d="M12 11v6m0-10h.01"/>',
        "list": '<path d="M9 6h13M9 12h13M9 18h13"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/>',
        "book": '<path d="M12 7v14m0-14C9 4.5 5 4 2 5v15c3-1 7-.5 10 2m0-15c3-2.5 7-3 10-2v15c-3-1-7-.5-10 2"/>',
        "truck": '<path d="M10 17h4V5H2v12h3"/><path d="M14 9h4l4 4v4h-3"/><circle cx="7.5" cy="17.5" r="2.5"/><circle cx="17.5" cy="17.5" r="2.5"/>',
        "bulb": '<path d="M9 18h6m-5 3h4M9 14a6 6 0 1 1 6 0l-1 2H10l-1-2Z"/>',
        "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18M8 14h.01M12 14h.01M16 14h.01"/>',
    }
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
            'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
            'stroke-linejoin="round" aria-hidden="true">' + paths[name] + '</svg>')


def _rr_group(row: pd.Series) -> str:
    return recommendation_group(row)


def _rr_status_class(label: str) -> str:
    return {"Restock Soon": "red", "Consider Restocking": "amber", "Keep Monitoring": "blue", "Stock is Enough": "green"}.get(label, "gray")


def _rr_status_icon(label: str) -> str:
    return _rr_svg({"Restock Soon": "alert", "Consider Restocking": "box", "Keep Monitoring": "eye", "Stock is Enough": "check"}.get(label, "info"), 19)


def _rr_card(label: str, value: int, subtitle: str, kind: str, icon: str) -> None:
    st.markdown(f'<div class="rr-kpi rr-{kind}"><span class="rr-kpi-icon">{_rr_svg(icon,32)}</span>'
                f'<div class="rr-kpi-copy"><strong>{html.escape(label)}</strong><b>{value:,}</b>'
                f'<span>{html.escape(subtitle)}</span></div></div>', unsafe_allow_html=True)


def _rr_category_column(frame: pd.DataFrame) -> str | None:
    return next((col for col in ("Category", "Product Category", "category") if col in frame.columns), None)


def _rr_safe_value(value: object) -> str:
    if value is None or pd.isna(value):
        return "Unavailable"
    return str(value)


def _rr_detail_markup(record, detail_context):
    """Presentation only: use the selected saved row, without recalculating it."""
    escape = html.escape
    product = escape(display_product(record))
    category = _rr_safe_value(record.get("Category", record.get("Product Category")))
    stock_value = numeric(record.get("Current Stock"))
    demand_value = numeric(record.get("Forecast Demand"))
    quantity_value = numeric(record.get("Recommended Quantity"))
    stock, demand, quantity = map(display_quantity, (stock_value, demand_value, quantity_value))
    label = _rr_group(pd.Series(record))
    kind = _rr_status_class(label)
    review_only = (not detail_context.get("Operational Date Candidate")
                   or detail_context.get("Historical Comparison Only", False))
    if label == "Review Needed":
        guidance = "Some information is missing. Check the records before deciding how much to order."
        actions = ("Check missing records.", "Review expected demand.", "Verify actual stock before ordering.")
    elif label in ("Restock Soon", "Consider Restocking"):
        guidance = (f"Suggested extra stock: {quantity} {'unit' if quantity_value == 1 else 'units'} for this period. "
                    "Check actual stock and supplier delivery before ordering.")
        actions = ("Review the suggested quantity.", "Check supplier delivery time.", "Verify actual stock before ordering.")
    elif label == "Stock is Enough":
        guidance = "Recorded stock covers the calculated need for this period. Keep checking actual stock and demand."
        actions = ("No extra stock suggested.", "Keep checking sales trends.", "Verify actual stock before ordering.")
    else:
        guidance = "No additional units are suggested for this period. Monitor demand and check your available stock regularly."
        actions = ("No urgent restocking suggested.", "Keep checking sales trends.", "Verify actual stock before ordering.")
    velocity = numeric(record.get("Sales Velocity"))
    recent = numeric(record.get("Recent Sales"))
    if recent is not None:
        recent_text = f"Recorded recent sales measure: {display_quantity(recent)}."
    elif velocity is not None:
        # Sales Velocity is the saved average monthly qualifying demand, not a sales count.
        v = f"{velocity:,.2f}".rstrip("0").rstrip(".")
        if velocity != 0 and float(v.replace(",", "")) == 0:
            v = display_quantity(velocity)
        recent_text = f"Average recent sales: {v} units per month."
    else:
        recent_text = "Recent sales information is unavailable."
    if demand_value is None:
        demand_text = "Expected demand is unavailable."
    elif demand_value == 0:
        demand_text = "No demand is predicted for this 7-day period."
    else:
        demand_text = f"Estimated demand for this period: {demand} units."
    if stock_value is None:
        stock_text = "No verified stock record is available."
    elif stock_value == 0:
        stock_text = "The stock record shows 0 units. Check actual stock."
    else:
        stock_text = f"The stock record shows {stock} units. Check actual available stock."
    evidence = (("cart", "Recent sales", recent_text), ("calendar", "Expected demand", demand_text),
                ("box", "Recorded stock", stock_text))
    rows = "".join('<div class="rr-detail-evidence"><span class="rr-detail-evidence-icon">'
                   + _rr_svg(icon, 24) + '</span><strong>' + escape(heading) + '</strong><span>'
                   + escape(description) + '</span></div>' for icon, heading, description in evidence)
    next_steps = "".join('<div class="rr-detail-step">' + _rr_svg("check", 23)
                         + '<span>' + escape(action) + '</span></div>' for action in actions)
    footer = ("Past results are for review only. Check current sales and actual stock before ordering."
              if review_only else "Use this suggestion as a guide. Check actual stock before ordering.")
    def context_date(key):
        day = saved_date(detail_context.get(key))
        return day.strftime("%b %d, %Y") if day is not None else "Unavailable"
    period = context_date("Forecast Start") + " – " + context_date("Forecast End")
    stock_date = context_date("Stock Snapshot Date")
    return (
        '<div class="rr-detail-content">'
        '<div class="rr-detail-intro"><div class="rr-detail-icon">' + _rr_svg("eye", 32) + '</div>'
        '<div><h3>Product Details</h3><p>See the stock status, expected need, and restock recommendation for this product in simple terms.</p></div></div>'
        '<div class="rr-detail-product"><h3>' + product + '</h3><div class="rr-detail-tags">'
        '<span class="rr-detail-item-code">' + escape(identity_label(record)) + '</span>'
        + (('<span class="rr-detail-category">' + escape(category) + '</span>') if category != "Unavailable" else '')
        + '</div></div>'
        '<div class="rr-detail-metrics">'
        '<div class="rr-detail-metric"><span>' + _rr_svg("box", 26) + ' Recorded Stock</span><strong>' + escape(stock) + '</strong></div>'
        '<div class="rr-detail-metric rr-detail-demand"><span>' + _rr_svg("calendar", 26) + ' Expected Need<br>(7-Day Period)</span><strong>' + escape(demand) + '</strong></div>'
        '<div class="rr-detail-metric rr-detail-status rr-detail-' + kind + '"><span>' + _rr_svg("info", 26) + ' Recommendation</span><strong>' + escape(label) + '</strong></div></div>'
        '<div class="rr-detail-recommendation rr-detail-' + kind + '"><strong>' + _rr_status_icon(label) + escape(label) + '</strong><p>' + escape(guidance) + '</p></div>'
        '<div class="rr-detail-heading">' + _rr_svg("list", 26) + '<strong>Why this suggestion?</strong></div>'
        '<div class="rr-detail-evidence-list">' + rows + '</div>'
        '<div class="rr-detail-heading rr-detail-next-heading">' + _rr_svg("check", 26) + '<strong>What to do next</strong></div>'
        '<div class="rr-detail-steps">' + next_steps + '</div>'
        '<div class="rr-detail-footnote">' + _rr_svg("info", 19) + '<span>' + escape(footer) + '</span></div>'
        '<div class="rr-detail-period">Expected need: ' + escape(period) + ' · Stock recorded: ' + escape(stock_date) + '</div>'
        '</div>'
    )


@st.dialog(" ", width="large")
def _rr_show_product_details(record):
    from utils.assessment_dates import context_for_rows
    check_assessment_authority(_historical)
    detail_context = _historical["context"] if _historical is not None else context_for_rows(decision_dates, pd.DataFrame([record]))
    st.markdown(_rr_detail_markup(record, detail_context), unsafe_allow_html=True)
    # Keep calculation evidence available on demand, not in the main business view.
    with st.expander("See how the quantity was worked out", expanded=False):
        fields, lead_source, note, equations = calculation_evidence(record)
        simple_labels = ("Recorded stock", "Expected need (7 days)", "Expected need per day",
                         "Supplier delivery time", "Time between stock checks", "Extra days of stock",
                         "Extra stock for safety", "Suggested stock level", "Suggested restock quantity")
        rows = []
        for simple, (_, value, unit) in zip(simple_labels, fields):
            unit = "day" if unit == "days" and value == 1 else unit
            suffix = f" {unit}" if value is not None else ""
            rows.append('<div class="rr-detail-calc-row"><span>' + html.escape(simple) + '</span><strong>'
                        + html.escape(display_quantity(value) + suffix) + '</strong></div>')
        if lead_source.lower().startswith("fallback"):
            source = "Supplier delivery time uses a default because verified delivery information is unavailable."
        else:
            source = lead_source
        st.markdown('<div class="rr-detail-calc">' + ''.join(rows) + '</div>', unsafe_allow_html=True)
        st.caption(source)
        st.caption(note)
        # Full original equations and actual substitutions remain available for audit.
        st.markdown("**Calculation details**")
        for equation in equations:
            st.write(equation)
        st.caption("Saved decision rule: " + _rr_safe_value(record.get("Recommendation")))
        for field in ("Stock snapshot Shopee Product ID", "Stock snapshot Shopee Variation ID"):
            if pd.notna(record.get(field)) and str(record.get(field)).strip():
                st.caption(field + ": " + str(record[field]))
    if st.button("Close", key="rr_detail_close", width="stretch"):
        st.rerun()


def _rr_table(frame: pd.DataFrame, page: int, page_size: int = 5) -> None:
    """Native Streamlit action buttons remain clickable in each table row."""
    visible = frame.iloc[(page - 1) * page_size:page * page_size]
    st.markdown('<div class="rr-native-head"><span>Product</span><span>Recorded Stock</span>'
                '<span>Expected Need<br>(7-Day Period)</span><span>Restock Qty</span><span>Recommendation</span>'
                '<span>Action</span></div>', unsafe_allow_html=True)
    if visible.empty:
        st.info("No products match the selected filters.")
        return
    for index, record in visible.iterrows():
        with st.container(key=f"rr_product_row_{page}_{str(index).replace(' ', '_')}"):
            cols = st.columns((2.1, 1.05, 1.25, .95, 1.65, 1.15), gap="small", vertical_alignment="center")
            product = html.escape(display_product(record))
            stock_value = record.get("Current Stock")
            demand_value = record.get("Forecast Demand")
            stock = display_quantity(stock_value)
            demand = display_quantity(demand_value)
            label = _rr_group(record)
            kind = _rr_status_class(label)
            with cols[0]:
                code = identity_label(record)
                code = {"Item code unavailable": "Item Code N/A",
                        "Item code not verified": "Item Code Not Verified"}.get(code, code)
                st.markdown(
                    '<div class="rr-native-product"><span class="rr-product-box">'
                    + _rr_svg("box", 26) + '</span><div class="rr-product-copy">'
                    + '<span class="rr-product-name">' + product + '</span>'
                    + '<span class="rr-item-code">' + _rr_svg("tag", 16)
                    + '<span>' + html.escape(code) + '</span></span></div></div>',
                    unsafe_allow_html=True,
                )
            with cols[1]:
                st.markdown('<div class="rr-native-number">' + html.escape(str(stock)) + '</div>', unsafe_allow_html=True)
            with cols[2]:
                st.markdown('<div class="rr-native-number">' + html.escape(str(demand)) + '</div>', unsafe_allow_html=True)
            with cols[3]:
                st.markdown('<div class="rr-native-number">' + html.escape(display_quantity(record.get("Recommended Quantity"))) + '</div>', unsafe_allow_html=True)
            with cols[4]:
                st.markdown('<span class="rr-pill rr-pill-' + kind + '">' + _rr_status_icon(label)
                            + html.escape(label) + '</span>', unsafe_allow_html=True)
            with cols[5]:
                if st.button("View Details", key=f"rr_details_{page}_{index}", width="stretch"):
                    _rr_show_product_details(record.to_dict())


def _rr_page_numbers(page: int, pages: int) -> list[int | None]:
    """Compact numbered navigation; ellipses represent skipped pages."""
    if pages <= 6:
        return list(range(1, pages + 1))
    if page <= 3:
        return [1, 2, 3, 4, None, pages]
    if page >= pages - 2:
        return [1, None, *range(pages - 3, pages + 1)]
    return [1, None, page - 1, page, page + 1, None, pages]


def _rr_render_pagination(page: int, pages: int, total: int, move_page) -> None:
    """Use native Streamlit controls and the existing page-state callback."""
    with st.container(key="rr_pagination", horizontal=True, wrap=True,
                      horizontal_alignment="distribute", vertical_alignment="center", gap="small"):
        st.button("Previous", icon=":material/chevron_left:", key="rr_prev",
                  disabled=page <= 1, on_click=move_page, args=(-1,), width="content")
        st.html('<div class="rr-page-summary"><span class="rr-page-box" aria-hidden="true"></span>'
                + '<strong aria-current="page">Page ' + str(page) + ' of ' + str(pages)
                + '</strong><span aria-hidden="true">·</span><span>' + f'{total:,} products'
                + '</span></div>', width="content")
        with st.container(key="rr_pagination_numbers", horizontal=True, wrap=True,
                          horizontal_alignment="center", vertical_alignment="center", gap="xsmall"):
            for number in _rr_page_numbers(page, pages):
                if number is None:
                    st.html('<span class="rr-page-ellipsis" aria-label="Skipped pages">…</span>', width="content")
                else:
                    st.button(str(number), key=f"rr_page_num_{number}",
                              type="primary" if number == page else "secondary",
                              on_click=move_page, args=(number - page,), width="content")
        st.button("Next", icon=":material/chevron_right:", icon_position="right", key="rr_next",
                  disabled=page >= pages, on_click=move_page, args=(1,), width="content")


def _rr_styles() -> None:
    st.markdown("""
<style>
/* Scoped to Restock Recommendations only. Do not alter the shared navigation. */
/* Scoped restock notice refinements */
.rr-notice{display:flex;align-items:center;gap:12px;padding:10px 15px;margin:0 0 9px;border-radius:11px;min-height:45px;box-sizing:border-box}
.rr-notice-icon{display:flex;align-items:center;justify-content:center;flex:0 0 25px;width:25px}
.rr-notice-copy{display:flex;flex-direction:column;gap:2px;min-width:0}
.rr-notice-copy strong{font-size:13px;font-weight:750;line-height:1.2;color:#162033}
.rr-notice-copy span{font-size:11.5px;line-height:1.35;color:#263246}
.rr-notice-review{border:1px solid #f0e2d2;border-left:3px solid #eaa016;background:linear-gradient(100deg,#fffdfb,#fff7ee);box-shadow:0 2px 7px #704f1309;color:#e69a00}
.rr-notice-stock{border:1px solid #f2e6c9;background:linear-gradient(105deg,#fffdf7,#fff2cf);color:#e79a00}
.rr-notice-warning{border:1px solid #f3e2c9;background:linear-gradient(100deg,#fffdf9,#fff5e8);color:#e69a00}
.rr-notice-supplier{border:1px solid #cfe3fa;background:linear-gradient(100deg,#f8fcff,#dfedff);color:#1769aa}
@media(max-width:760px){.rr-notice{padding:10px 12px}}

.rr-hero{display:flex;align-items:center;gap:1.15rem;min-height:88px;padding:.35rem .15rem .55rem;margin:0 0 13px;background:transparent;border:0;box-shadow:none}
.rr-hero-icon{width:64px;height:64px;flex:0 0 64px;display:grid;place-items:center;border-radius:15px;background:linear-gradient(145deg,#f7d58b,#d79518);color:#fff;box-shadow:0 6px 14px #d996123f}
.rr-hero-copy{display:flex;flex-direction:column;justify-content:center;gap:4px;min-width:0}
.rr-hero h1{margin:0!important;padding:0!important;font-size:2rem!important;font-weight:800!important;letter-spacing:-.02em!important;line-height:1.18!important;color:#162033!important}
.rr-hero p{margin:0!important;padding:0!important;font-size:.92rem!important;line-height:1.4!important;color:#4a5568!important}
.rr-review{display:flex;align-items:center;gap:15px;padding:14px 20px;margin:0 0 16px;border:1px solid #efd6ac;border-radius:14px;background:linear-gradient(105deg,#fffdf8,#fff6e8);color:#b87a07}
.rr-review-copy{display:flex;flex-direction:column;gap:3px}.rr-review-copy strong{font-size:16px;color:#56300c;line-height:1.2}.rr-review-copy span{font-size:12.5px;color:#28364a;line-height:1.4}
.rr-kpi{display:flex;align-items:center;gap:14px;min-height:112px;padding:16px;border:1px solid #e9dfd5;border-radius:16px;box-shadow:0 4px 13px #4b33100b;margin:0 0 16px}
.rr-kpi-icon{width:54px;height:54px;flex:0 0 54px;border-radius:14px;display:grid;place-items:center;background:#ffffff90}
.rr-kpi-copy{display:flex;flex-direction:column;gap:2px;min-width:0}.rr-kpi-copy strong{font-size:14px;line-height:1.2}.rr-kpi-copy b{font-size:29px;line-height:1.2}.rr-kpi-copy span{font-size:11.5px;color:#3d4b60;line-height:1.35}
.rr-red{background:linear-gradient(115deg,#fff,#fff0f2);border-color:#f5d4da;color:#ae1633}.rr-amber{background:linear-gradient(115deg,#fff,#fff7e8);border-color:#f0dec1;color:#855008}.rr-blue{background:linear-gradient(115deg,#fff,#eef5ff);border-color:#d6e1f2;color:#315d94}.rr-green{background:linear-gradient(115deg,#fff,#eef9f2);border-color:#d4e7dc;color:#147647}
.rr-section{display:flex;align-items:center;gap:11px;margin:0 0 13px}.rr-section-icon{display:grid;place-items:center;color:#d18a06;width:35px;flex:0 0 35px}.rr-section-copy{display:flex;flex-direction:column;gap:3px;min-width:0}.rr-section h3{margin:0!important;font-size:18px!important;line-height:1.22!important;color:#132039!important}.rr-section p{margin:0!important;font-size:12px!important;line-height:1.35!important;color:#526079!important}
.st-key-rr_filters{background:linear-gradient(105deg,#fff,#fffdf8);border:1px solid #e9e0d5;border-radius:15px;padding:14px 16px 25px;margin-bottom:17px;box-shadow:0 4px 13px #4b331009}
.st-key-rr_filters [data-testid="stHorizontalBlock"]{align-items:end!important;gap:14px!important}
.st-key-rr_filters [data-testid="stWidgetLabel"] p{font-size:12px!important;font-weight:700!important;color:#18243b!important}
.st-key-rr_filters [data-baseweb="select"]>div,.st-key-rr_filters [data-baseweb="input"]{min-height:42px!important;border-radius:10px!important;background:#fff!important;border:1px solid #d9dce2!important}
.st-key-rr_filters [data-testid="stTextInput"] input{font-size:12px!important}
.st-key-rr_export button{min-height:42px!important;border-radius:10px!important;background:linear-gradient(180deg,#efb23d,#c9860b)!important;color:white!important;border:1px solid #ca8a15!important}
.st-key-rr_export button :is(p,svg,span){color:white!important;stroke:white!important}
.st-key-rr_product_panel,.st-key-rr_how_panel,.st-key-rr_guide_panel{background:#fff;border:1px solid #e8e0d8;border-radius:16px;box-shadow:0 4px 14px #3e2a0b0a}
.rr-table-scroll{overflow-x:auto;width:100%;border:1px solid #eee6db;border-radius:11px}.rr-table{width:100%;border-collapse:collapse;font-size:12px;min-width:590px}.rr-table th{text-align:left;background:#fcf5e9;padding:12px 11px;color:#142038;font-weight:750;line-height:1.25}.rr-table td{padding:12px 11px;border-top:1px solid #eeeae4;color:#17243a;vertical-align:middle}.rr-table tr:hover td{background:#fffdfa}.rr-table .rr-num{text-align:center;font-variant-numeric:tabular-nums}.rr-product-name{font-weight:600}.rr-pill{display:inline-flex;align-items:center;justify-content:center;gap:6px;border-radius:30px;padding:5px 9px;font-size:11px;font-weight:700;white-space:nowrap}.rr-pill-red{background:#fcebed;color:#a71731}.rr-pill-amber{background:#fff3dd;color:#925a0a}.rr-pill-blue{background:#e9f3ff;color:#3565a0}.rr-pill-green{background:#e8f8ec;color:#116b35}.rr-pill-gray{background:#f0f2f5;color:#475569}.rr-empty{text-align:center;color:#64748b!important;padding:24px!important}
.rr-guide-row{display:grid;grid-template-columns:minmax(135px,58%) 1fr;align-items:stretch;gap:0;border:1px solid #eee9e3;border-radius:12px;padding:0;margin:0;min-height:48px;overflow:hidden;background:#fff}.rr-guide-row + .rr-guide-row{margin-top:3px}.rr-guide-row > span{padding:7px 10px!important;border-radius:11px!important;justify-content:flex-start!important;width:100%;min-width:0;box-sizing:border-box}.rr-guide-row > p{display:flex;align-items:center;padding:6px 10px!important;box-sizing:border-box}.rr-guide-row > .rr-pill-red{background:linear-gradient(90deg,#fff5f5,#fff1f3)!important}.rr-guide-row > .rr-pill-amber{background:linear-gradient(90deg,#fff9ee,#fff5e8)!important}.rr-guide-row > .rr-pill-blue{background:linear-gradient(90deg,#f1f7ff,#eaf3ff)!important}.rr-guide-row > .rr-pill-green{background:linear-gradient(90deg,#effbf2,#e9f8ed)!important}.rr-guide-row span{display:flex;align-items:center;gap:9px;font-size:12px;font-weight:700;white-space:nowrap}.rr-guide-row p{margin:0;font-size:11.5px;color:#344156;line-height:1.3}.rr-guide-row svg{flex-shrink:0;color:currentColor!important;stroke:currentColor!important}.rr-guide-item{display:flex;align-items:center;gap:12px;border:1px solid #ece5db;border-radius:10px;padding:9px 12px;margin:0 0 8px}
/* Hide Streamlit's redundant native dialog title and top-right X.
   Keep the custom Product Details header and bottom Close button. */
div[data-testid="stDialog"]:has(.rr-detail-intro) [data-testid="stDialogHeader"],
div[data-testid="stDialog"] [role="dialog"]:has(.rr-detail-intro) [data-testid="stDialogHeader"]{display:none!important}
/* Remove Streamlit's own duplicate modal title AND close control. The custom
   Product Details intro and the bottom Close button remain available. */
div[data-testid="stDialog"] [data-testid="stDialogHeader"],
div[data-testid="stDialog"] [data-testid="stDialogTitle"],
div[data-testid="stDialog"] [data-testid="stDialogCloseButton"],
div[data-testid="stDialog"] [role="dialog"] > header,
div[data-testid="stDialog"] [role="dialog"] > div:first-child:has(> button[aria-label="Close"]),
div[data-testid="stDialog"] [role="dialog"] button[aria-label="Close"],
div[data-testid="stDialog"] [role="dialog"] button[aria-label="Close dialog"]{
 display:none!important;visibility:hidden!important;height:0!important;min-height:0!important;
 padding:0!important;margin:0!important;border:0!important;
}
div[data-testid="stDialog"] [role="dialog"]:has(.rr-detail-intro) > div:first-child:has(h1,h2):not(:has(.rr-detail-intro)){
 display:none!important;
}
/* Streamlit versions differ in native title markup. Hide the native heading,
   without affecting our custom h3 Product Details header. */
div[role="dialog"]:has(.rr-detail-intro) h1,
div[role="dialog"]:has(.rr-detail-intro) h2,
div[data-testid="stDialog"]:has(.rr-detail-intro) h1,
div[data-testid="stDialog"]:has(.rr-detail-intro) h2{display:none!important}
div[role="dialog"]:has(.rr-detail-intro) :is(header,[data-testid="stDialogHeader"],[data-testid="stDialogTitle"]),
div[data-testid="stDialog"]:has(.rr-detail-intro) :is(header,[data-testid="stDialogHeader"],[data-testid="stDialogTitle"]){display:none!important;height:0!important;min-height:0!important;margin:0!important;padding:0!important}
/* Right-side product details drawer: reposition Streamlit dialog as a full-height slide-in panel. */
@keyframes rrDrawerEnter{from{transform:translateX(100%);opacity:.7}to{transform:translateX(0);opacity:1}}
@keyframes rrBackdropEnter{from{opacity:0}to{opacity:1}}
div[data-testid="stDialog"]:has(.rr-detail-intro) [role="dialog"],
div[data-testid="stDialog"] [role="dialog"]:has(.rr-detail-intro){
 position:fixed!important;top:0!important;right:0!important;bottom:0!important;left:auto!important;
 width:min(760px,94vw)!important;max-width:min(760px,94vw)!important;height:100dvh!important;
 max-height:100dvh!important;margin:0!important;border-radius:22px 0 0 22px!important;
 overflow-y:auto!important;overflow-x:hidden!important;padding:18px 25px 22px!important;
 background:#fff!important;box-shadow:-15px 0 45px #1c263133!important;
 animation:rrDrawerEnter .28s cubic-bezier(.2,.8,.2,1) both!important;
}
div[data-testid="stDialog"]:has(.rr-detail-intro) [data-testid="stDialogHeader"],
div[data-testid="stDialog"] [role="dialog"]:has(.rr-detail-intro) [data-testid="stDialogHeader"]{
 position:absolute!important;right:14px!important;top:13px!important;z-index:4!important;
 width:auto!important;min-height:0!important;padding:0!important;
}
div[data-testid="stDialog"]:has(.rr-detail-intro) [data-testid="stDialogHeader"] h2,
div[data-testid="stDialog"] [role="dialog"]:has(.rr-detail-intro) [data-testid="stDialogHeader"] h2{display:none!important}
div[data-testid="stDialog"]:has(.rr-detail-intro) [data-testid="stDialogHeader"] button,
div[data-testid="stDialog"] [role="dialog"]:has(.rr-detail-intro) [data-testid="stDialogHeader"] button{
 background:#fff!important;border:1px solid #eee8df!important;border-radius:12px!important;
 box-shadow:0 3px 10px #00000014!important;
}
div[data-testid="stDialog"]:has(.rr-detail-intro) .rr-detail-intro{padding:5px 48px 12px 0!important;margin-bottom:6px!important;background:linear-gradient(115deg,#fff,#fffaf1)!important}
div[data-testid="stDialog"]:has(.rr-detail-intro) .rr-detail-product{padding:15px 0!important}
div[data-testid="stDialog"]:has(.rr-detail-intro) .rr-detail-metrics{margin-top:5px!important}
div[data-testid="stDialog"]:has(.rr-detail-intro) .rr-detail-evidence{grid-template-columns:42px 145px minmax(0,1fr)!important}
@media(max-width:650px){div[data-testid="stDialog"] [role="dialog"]:has(.rr-detail-intro){width:100vw!important;max-width:100vw!important;border-radius:0!important;padding:15px!important}.rr-detail-metrics{grid-template-columns:1fr!important}.rr-detail-evidence{grid-template-columns:36px 105px minmax(0,1fr)!important}}

/* Interactive table with a real per-row View Details action */
.rr-native-head{display:grid;grid-template-columns:2.1fr 1.05fr 1.25fr .95fr 1.65fr 1.15fr;gap:8px;align-items:center;background:linear-gradient(90deg,#fff9ef,#fff4e4);border-radius:10px 10px 0 0;padding:10px 9px;color:#152039;font-size:10.5px;font-weight:800;line-height:1.2}
[class*="st-key-rr_product_row_"]{border-bottom:1px solid #eeece8;padding:4px 7px!important;min-height:48px}
[class*="st-key-rr_product_row_"] [data-testid="stHorizontalBlock"]{align-items:center!important;gap:8px!important}
[class*="st-key-rr_product_row_"] [data-testid="stMarkdownContainer"] p{margin:0!important}
.rr-native-product{font-size:11px;font-weight:600;color:#152039;line-height:1.25}
.rr-native-number{font-size:11px;font-weight:600;color:#152039;text-align:center}
[class*="st-key-rr_details_"] button{min-height:28px!important;padding:3px 6px!important;border-radius:18px!important;border:1px solid #e9b54c!important;background:#fff!important;color:#a96d08!important;font-size:10px!important;font-weight:700!important;white-space:nowrap!important}
[class*="st-key-rr_details_"] button:hover{background:#fff7e8!important;border-color:#d69213!important}
.rr-detail-intro{display:flex;align-items:center;gap:12px;padding:8px 0 12px;border-bottom:1px solid #eee9df}
.rr-detail-intro>div:last-child{display:flex;flex-direction:column;justify-content:center;align-items:flex-start;gap:3px;min-width:0;flex:1}
.rr-detail-intro .rr-detail-icon{align-self:center}
.rr-detail-intro h3{margin:0!important;padding:0!important;line-height:1.16!important}
.rr-detail-intro p{margin:0!important;padding:0!important;line-height:1.28!important}
.rr-detail-icon{display:grid;place-items:center;width:57px;height:57px;flex:0 0 57px;border-radius:15px;background:linear-gradient(145deg,#f9d06d,#e5a017);color:white}
.rr-detail-intro h3,.rr-detail-product h3{font-size:23px;color:#0c1934;margin:0 0 3px;line-height:1.15}
.rr-detail-intro p{font-size:12px;color:#55627b;margin:0;line-height:1.35}
.rr-detail-product{padding:17px 0 12px}.rr-detail-category{display:inline-block;padding:5px 12px;border-radius:20px;background:#fff3dd;color:#a36a0a;font-size:12px;font-weight:700}
.rr-detail-metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:5px 0 16px}
.rr-detail-metric{border:1px solid #f2dfb8;background:#fffbf3;border-radius:13px;padding:13px 10px;min-width:0}
.rr-detail-metric span{display:flex;align-items:center;gap:6px;font-size:11px;font-weight:700;line-height:1.25;color:#23304a}
.rr-detail-metric svg{color:#d88c05;flex-shrink:0}.rr-detail-metric strong{display:block;margin:8px 0 0;font-size:21px;color:#101a32}
.rr-detail-demand{background:#f1f7ff;border-color:#dceafb}.rr-detail-demand svg{color:#438bdc}
.rr-detail-status{background:#f0fbf3;border-color:#d8eddd}.rr-detail-status svg,.rr-detail-status strong{color:#138039}
.rr-detail-recommendation{border-radius:13px;padding:12px 15px;background:#effaf1;border:1px solid #d6ecd9;color:#187c35;margin:3px 0 18px}
.rr-detail-recommendation strong{display:flex;align-items:center;gap:8px;font-size:15px}.rr-detail-recommendation p{margin:5px 0 0;color:#27593a;font-size:12px}
.rr-detail-red{background:#fff1f1;border-color:#f6d6d6;color:#bc2626}.rr-detail-amber{background:#fff8e9;border-color:#f3e3bf;color:#ad710b}.rr-detail-blue{background:#f0f9f2;border-color:#d7ecdd;color:#16813a}
.rr-detail-heading{display:flex;align-items:center;gap:8px;font-size:16px;color:#111d36;margin:0 0 9px}.rr-detail-heading svg{color:#d8910b}
.rr-detail-evidence{display:grid;grid-template-columns:42px 145px 1fr;align-items:center;gap:9px;border:1px solid #eee8e0;border-radius:11px;padding:6px 9px;margin:6px 0;font-size:11px;color:#33415a}
.rr-detail-evidence strong{color:#172039}.rr-detail-evidence-icon{display:grid;place-items:center;height:34px;border-radius:8px;background:#fff8e9;color:#d38b07}
.st-key-rr_detail_close{margin-top:16px!important}
@media(max-width:680px){.rr-native-head{font-size:9px;gap:3px}.rr-detail-metrics{grid-template-columns:1fr}.rr-detail-evidence{grid-template-columns:35px 95px 1fr}}
/* Product Recommendations: reference-matched compact header and table */
.st-key-rr_product_panel .rr-section-icon{width:29px!important;flex:0 0 29px!important;display:grid!important;place-items:center!important;align-self:center!important}
.st-key-rr_product_panel .rr-section-copy{display:flex!important;flex-direction:column!important;justify-content:center!important;gap:2px!important}
.st-key-rr_product_panel .rr-section h3{margin:0!important;padding:0!important;font-size:16px!important;line-height:1.2!important}
.st-key-rr_product_panel .rr-section p{margin:0!important;padding:0!important;font-size:11px!important;line-height:1.25!important}
.st-key-rr_product_panel .rr-table-scroll{border:0!important;border-radius:10px!important;overflow-x:auto!important}
.st-key-rr_product_panel .rr-table{font-size:11px!important;min-width:560px!important}
.st-key-rr_product_panel .rr-table th{padding:9px 8px!important;background:linear-gradient(90deg,#fff9ef,#fff4e4)!important;font-size:10.5px!important;line-height:1.2!important}
.st-key-rr_product_panel .rr-table td{padding:7px 8px!important;line-height:1.25!important}
.st-key-rr_product_panel .rr-pill{font-size:10px!important;padding:4px 7px!important;gap:5px!important}
.st-key-rr_product_panel .rr-pill svg{width:15px!important;height:15px!important}
.st-key-rr_product_panel .rr-product-name{font-size:11px!important}
.st-key-rr_product_panel .rr-table tbody tr:last-child td{border-bottom:1px solid #eeeae4}
.st-key-rr_how_panel .rr-section-icon{width:32px!important;flex:0 0 32px!important;align-self:center!important;display:grid!important;place-items:center!important}
.st-key-rr_how_panel .rr-section-copy{display:flex!important;flex-direction:column!important;justify-content:center!important;gap:2px!important}.st-key-rr_how_panel .rr-section h3{font-size:16px!important;line-height:1.2!important;margin:0!important;padding:0!important}
.st-key-rr_how_panel .rr-section p{margin:0!important;padding:0!important;line-height:1.25!important}
.st-key-rr_how_panel .rr-guide-item{min-height:46px;box-sizing:border-box;gap:10px;padding:3px 7px;margin:0!important;border-radius:10px;background:linear-gradient(90deg,#fffdf9,#fff);border:1px solid #eae5df}
.st-key-rr_how_panel .rr-guide-item-icon{flex:0 0 55px;height:39px;border-radius:8px;background:linear-gradient(90deg,#fff7e8,#fffaf2)}
.st-key-rr_how_panel .rr-guide-item-copy{gap:1px;justify-content:center}
.st-key-rr_how_panel .rr-guide-item-copy strong{font-size:12px;line-height:1.15}
.st-key-rr_how_panel .rr-guide-item-copy span{font-size:11px;line-height:1.2}
.rr-guide-item-icon{display:grid;place-items:center;flex:0 0 40px;height:40px;border-radius:9px;background:#fff7e9;color:#d28a0a}.rr-guide-item-copy{display:flex;flex-direction:column;gap:2px}.rr-guide-item-copy strong{font-size:12px;color:#17243a}.rr-guide-item-copy span{font-size:11px;color:#4c5870}
/* Let each panel grow around its own header and content. */
.stApp .st-key-rr_panels{
    --tesph-panel-padding:20px;
    --rr-card-gap:12px;
    --rr-table-columns:minmax(0,2.1fr) minmax(0,1.05fr) minmax(0,1.25fr) minmax(0,.95fr) minmax(0,1.65fr) minmax(0,1.15fr);
}
.stApp .st-key-rr_panels :is(.st-key-rr_product_panel,.st-key-rr_how_panel,.st-key-rr_guide_panel){
    box-sizing:border-box;
    padding:var(--tesph-panel-padding)!important;
    min-width:0;
    height:auto!important;
    min-height:0!important;
    max-height:none!important;
    overflow:visible!important;
}
.st-key-rr_panels :is(.st-key-rr_product_panel,.st-key-rr_how_panel,.st-key-rr_guide_panel),
.st-key-rr_panels :is(.st-key-rr_product_panel,.st-key-rr_how_panel,.st-key-rr_guide_panel) > [data-testid="stVerticalBlock"]{
    gap:0!important;
}
/* Streamlit offsets Markdown blocks by 1rem. Keep HTML panel content in flow. */
.st-key-rr_panels [data-testid="stMarkdown"] [data-testid="stMarkdownContainer"]{
    margin-bottom:0!important;
}
.stApp .st-key-rr_panels .rr-section{
    align-items:center!important;
    gap:12px!important;
    margin:0!important;
    padding:0 0 16px!important;
}
.st-key-rr_panels .rr-section-copy{
    flex:1;
    min-width:0;
    gap:4px!important;
    overflow-wrap:anywhere;
}
.st-key-rr_panels .rr-section-copy p{margin:0!important}
.st-key-rr_panels :is(.rr-how-items,.rr-guide-items){
    display:grid;
    gap:var(--rr-card-gap);
}
.st-key-rr_guide_panel .rr-guide-row{margin:0;min-height:48px}
.st-key-rr_guide_panel .rr-guide-row + .rr-guide-row{margin:0}
.st-key-rr_guide_panel .rr-guide-row > span{white-space:normal}
.st-key-rr_how_panel .rr-guide-item{padding:5px 8px}
.st-key-rr_recommendation_table{
    overflow-x:auto;
    min-width:0;
    gap:0!important;
}
.st-key-rr_recommendation_table > [data-testid="stVerticalBlock"]{gap:0!important}
.st-key-rr_recommendation_table :is(.rr-native-head,[class*="st-key-rr_product_row_"]){
    min-width:660px;
    box-sizing:border-box;
}
.st-key-rr_recommendation_table .rr-native-head,
.st-key-rr_recommendation_table [class*="st-key-rr_product_row_"] [data-testid="stHorizontalBlock"]{
    display:grid!important;
    grid-template-columns:var(--rr-table-columns);
    align-items:center!important;
    gap:8px!important;
}
.st-key-rr_recommendation_table .rr-native-head{padding:9px}
.st-key-rr_recommendation_table .rr-native-head > span:not(:first-child){text-align:center}
.st-key-rr_recommendation_table [class*="st-key-rr_product_row_"]{padding:7px 9px!important}
.st-key-rr_recommendation_table [class*="st-key-rr_product_row_"] [data-testid="stColumn"]{
    min-width:0!important;
    width:auto!important;
}
.st-key-rr_recommendation_table [data-testid="stColumn"]:nth-child(5) [data-testid="stMarkdownContainer"]{text-align:center}
.st-key-rr_recommendation_table .rr-native-product{overflow-wrap:anywhere}
.st-key-rr_recommendation_table .rr-pill,
.st-key-rr_recommendation_table [class*="st-key-rr_details_"] button{white-space:normal!important}
.st-key-rr_pagination{margin-top:8px!important}
[class*="st-key-rr_details_"] button{background:linear-gradient(180deg,#fffdf9,#fff9ef)!important;border:1px solid #e3a53c!important;color:#a66700!important;box-shadow:0 1px 3px #d79a1920!important}
[class*="st-key-rr_details_"] button p{color:#a66700!important;font-weight:750!important}
[class*="st-key-rr_details_"] button:hover{background:#fff0d3!important;border-color:#cc8709!important;color:#925900!important}
.st-key-rr_detail_expander{margin-top:8px}
.rr-small-note{font-size:11px;color:#657083;line-height:1.4;margin:2px 0 0}
@media(max-width:900px){.rr-kpi{padding:12px;gap:8px}.rr-kpi-icon{width:40px;height:40px;flex-basis:40px}.rr-kpi-copy strong{font-size:12px}.rr-kpi-copy b{font-size:24px}.rr-guide-row{grid-template-columns:minmax(130px,58%) 1fr}}
@media(max-width:760px){.rr-hero{min-height:0;gap:12px}.rr-hero-icon{width:56px;height:56px;flex-basis:56px}.rr-hero h1{font-size:1.65rem!important}.rr-hero p{font-size:.86rem!important}.rr-review{padding:12px}}

/* Final reference refinements — Product Recommendations only. */
.stApp .st-key-rr_panels .st-key-rr_product_panel{
    container-type:inline-size;
    padding:clamp(14px,2vw,24px)!important;
    border:1px solid #ece3db!important;border-radius:18px!important;
    background:#fff!important;box-shadow:0 4px 16px rgba(78,51,22,.035)!important;
    --rr-table-columns:minmax(0,2.6fr) minmax(0,1fr) minmax(0,1.4fr) minmax(0,.95fr) minmax(0,1.6fr) minmax(0,1.4fr);
}
.stApp .st-key-rr_product_panel .rr-section{gap:clamp(10px,2.5cqi,30px)!important;padding:4px 3px clamp(16px,2.5cqi,30px)!important;}
.stApp .st-key-rr_product_panel .rr-section-icon{width:clamp(30px,4.4cqi,52px)!important;flex:0 0 clamp(30px,4.4cqi,52px)!important;color:#e29500!important;}
.stApp .st-key-rr_product_panel .rr-section-icon svg{width:100%;height:auto;stroke-width:2.1;}
.stApp .st-key-rr_product_panel .rr-section h3{font-size:clamp(18px,2.8cqi,34px)!important;font-weight:800!important;color:#101a30!important;letter-spacing:-.025em;line-height:1.2!important;}
.stApp .st-key-rr_product_panel .rr-section p{font-size:clamp(12px,1.7cqi,21px)!important;line-height:1.4!important;color:#26344a!important;}
.stApp .st-key-rr_product_panel .st-key-rr_recommendation_table{overflow-x:auto!important;}
.stApp .st-key-rr_product_panel .st-key-rr_recommendation_table :is(.rr-native-head,[class*="st-key-rr_product_row_"]){min-width:760px;}
.stApp .st-key-rr_product_panel .rr-native-head,
.stApp .st-key-rr_product_panel [class*="st-key-rr_product_row_"] [data-testid="stHorizontalBlock"]{
    grid-template-columns:var(--rr-table-columns)!important;gap:8px!important;align-items:center!important;
}
.stApp .st-key-rr_product_panel .rr-native-head{padding:clamp(12px,1.4cqi,20px) 12px!important;min-height:clamp(52px,6.4cqi,82px);border-radius:14px 14px 0 0!important;background:linear-gradient(100deg,#fcf6eb,#fcf2e6)!important;color:#101a30!important;font-size:clamp(12px,1.45cqi,19px)!important;font-weight:800!important;}
.stApp .st-key-rr_product_panel [class*="st-key-rr_product_row_"]{padding:clamp(11px,1.3cqi,17px) 12px!important;min-height:clamp(70px,8.4cqi,110px);border-bottom:1px solid #eae7e3!important;display:flex!important;flex-direction:column!important;justify-content:center!important;}
.stApp .st-key-rr_product_panel [class*="st-key-rr_product_row_"] > [data-testid="stVerticalBlock"]{width:100%;gap:0!important;}
.stApp .st-key-rr_product_panel .rr-native-product{display:flex;align-items:center;gap:clamp(8px,1.3cqi,17px);min-width:0;font-size:clamp(12px,1.6cqi,20px)!important;line-height:1.32;color:#101a30;}
.stApp .st-key-rr_product_panel .rr-product-box,.stApp .st-key-rr_product_panel .rr-page-box{display:grid;place-items:center;flex-shrink:0;border:1px solid #f0d4ad;border-radius:12px;background:#fcf4e6;color:#dc9000;}
.stApp .st-key-rr_product_panel .rr-product-box{width:clamp(32px,4.1cqi,54px);height:clamp(34px,4.3cqi,56px);}
.stApp .st-key-rr_product_panel .rr-product-box svg{width:64%;height:64%;}
.stApp .st-key-rr_product_panel .rr-product-copy{min-width:0;display:flex;flex-direction:column;align-items:flex-start;gap:5px;}
.stApp .st-key-rr_product_panel .rr-product-name{font-size:inherit!important;font-weight:550!important;overflow-wrap:anywhere;}
.stApp .st-key-rr_product_panel .rr-item-code{display:inline-flex;align-items:center;gap:5px;max-width:100%;padding:3px 9px;border-radius:999px;background:#e9e9e9;color:#34435a;font-size:clamp(10px,1.35cqi,17px);line-height:1.25;box-sizing:border-box;font-weight:500;}
.stApp .st-key-rr_product_panel .rr-item-code svg{flex:none;width:1em;height:1em;color:#52647a;}
.stApp .st-key-rr_product_panel .rr-item-code span{min-width:0;overflow-wrap:anywhere;}
.stApp .st-key-rr_product_panel .rr-native-number{font-size:clamp(12px,1.65cqi,21px)!important;font-weight:500!important;color:#111b31!important;}
.stApp .st-key-rr_product_panel .rr-pill{display:inline-flex;align-items:center;justify-content:center;gap:6px!important;padding:clamp(6px,.8cqi,11px) clamp(8px,1.2cqi,16px)!important;border-radius:999px!important;font-size:clamp(11px,1.45cqi,19px)!important;font-weight:750!important;line-height:1.25;max-width:100%;box-sizing:border-box;white-space:normal!important;text-align:center;}
.stApp .st-key-rr_product_panel .rr-pill svg{width:1.25em!important;height:1.25em!important;flex:none;}
.stApp .st-key-rr_product_panel .rr-pill-blue{background:#e3f0ff!important;color:#205fa8!important;}
.stApp .st-key-rr_product_panel [class*="st-key-rr_details_"] button{background:#fffdfb!important;border:1px solid #d9c6ae!important;border-radius:999px!important;min-height:clamp(34px,4.1cqi,53px)!important;padding:5px 7px!important;color:#9e650b!important;font-size:clamp(12px,1.9cqi,24px)!important;font-weight:750!important;box-shadow:0 1px 3px #5a3b1110!important;}
.stApp .st-key-rr_product_panel [class*="st-key-rr_details_"] button *{font-size:inherit!important;color:inherit!important;font-weight:inherit!important;}
.stApp .st-key-rr_product_panel [class*="st-key-rr_details_"] button:hover{background:#fff5e4!important;border-color:#d9ab60!important;}
/* Native pagination; wrap on narrow panels instead of shrinking or clipping. */
.stApp .st-key-rr_product_panel .st-key-rr_pagination{box-sizing:border-box;min-width:0!important;margin-top:16px!important;padding:clamp(10px,1.6cqi,21px)!important;border:1px solid #ecdfd3!important;border-radius:16px!important;background:#fbf8f4!important;gap:8px!important;}
.stApp .st-key-rr_pagination .rr-page-summary{display:flex;align-items:center;justify-content:center;gap:8px;white-space:nowrap;color:#34435c;font-size:clamp(11px,1.65cqi,21px);line-height:1.25;}
.stApp .st-key-rr_pagination .rr-page-summary strong{color:#101a30;font-weight:800;}
.stApp .st-key-rr_pagination .rr-page-box{width:clamp(27px,3.6cqi,46px);height:clamp(28px,3.7cqi,47px);border-radius:9px;}
.stApp .st-key-rr_product_panel .st-key-rr_pagination .rr-page-box{background-image:url("data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%20fill%3D%22none%22%20stroke%3D%22%23dc9000%22%20stroke-width%3D%221.8%22%20stroke-linecap%3D%22round%22%20stroke-linejoin%3D%22round%22%3E%3Cpath%20d%3D%22M21%208a2%202%200%200%200-1-1.73l-7-4a2%202%200%200%200-2%200l-7%204A2%202%200%200%200%203%208v8a2%202%200%200%200%201%201.73l7%204a2%202%200%200%200%202%200l7-4A2%202%200%200%200%2021%2016Z%22%2F%3E%3Cpath%20d%3D%22m3.3%207%208.7%205%208.7-5M12%2022V12%22%2F%3E%3C%2Fsvg%3E")!important;background-repeat:no-repeat!important;background-position:center!important;background-size:65% 65%!important;}
.stApp .st-key-rr_pagination .rr-page-ellipsis{display:flex;align-items:center;justify-content:center;min-width:16px;color:#26344a;}
.stApp .st-key-rr_pagination button{min-height:clamp(34px,4.3cqi,55px)!important;border-radius:10px!important;font-size:clamp(12px,1.65cqi,21px)!important;font-weight:550!important;padding:5px 11px!important;white-space:nowrap!important;box-shadow:none!important;}
.stApp .st-key-rr_pagination button *{font-size:inherit!important;color:inherit!important;-webkit-text-fill-color:currentColor!important;text-shadow:none!important;filter:none!important;}
.stApp .st-key-rr_pagination button{ text-shadow:none!important;filter:none!important; }
.stApp .st-key-rr_pagination [class*="st-key-rr_page_num_"] button{min-width:clamp(32px,4cqi,52px)!important;padding:4px 8px!important;background:#fffdfa!important;border:1px solid #e9d9c8!important;color:#162033!important;}
.stApp .st-key-rr_pagination :is(.st-key-rr_prev,.st-key-rr_next) button:not(:disabled),
.stApp .st-key-rr_pagination [class*="st-key-rr_page_num_"] button:is([kind="primary"],[data-testid="stBaseButton-primary"]){background:linear-gradient(150deg,#da9100,#eca413)!important;border:1px solid #dc9200!important;color:#fff!important;}
.stApp .st-key-rr_pagination :is(.st-key-rr_prev,.st-key-rr_next) button:not(:disabled):hover,
.stApp .st-key-rr_pagination [class*="st-key-rr_page_num_"] button:is([kind="primary"],[data-testid="stBaseButton-primary"]):hover{background:#c78300!important;border-color:#c78300!important;}
.stApp .st-key-rr_pagination [class*="st-key-rr_page_num_"] button:is([kind="secondary"],[data-testid="stBaseButton-secondary"]):hover{background:#fff2dc!important;}
.stApp .st-key-rr_pagination :is(.st-key-rr_prev,.st-key-rr_next) button:disabled{background:#ece5da!important;border:1px solid #dfd0bd!important;color:#71665a!important;opacity:1!important;cursor:not-allowed;}
.stApp .st-key-rr_pagination button:focus-visible{outline:2px solid #ad740c!important;outline-offset:2px;}
@container (max-width:660px){.stApp .st-key-rr_pagination{justify-content:center!important;}.stApp .st-key-rr_pagination .rr-page-summary{white-space:normal;flex-wrap:wrap;}}
/* Export surface: sampled from the supplied gold gradient reference. */
.stApp .st-key-rr_header_export [data-testid="stDownloadButton"] button,
.stApp .st-key-rr_header_export [data-testid="stDownloadButton"] button:is(:hover,:active,:focus,:focus-visible){
    background:linear-gradient(180deg,#f0b844 0%,#dc9a1c 46%,#bf7908 100%)!important;
    border:1px solid #c98a17!important;border-radius:13px!important;
    color:#fff!important;-webkit-text-fill-color:#fff!important;
    font-weight:750!important;min-height:44px!important;padding:10px 17px!important;
    box-shadow:0 5px 13px rgba(172,113,28,.17)!important;text-shadow:none!important;filter:none!important;
}
.stApp .st-key-rr_header_export [data-testid="stDownloadButton"] button *{color:#fff!important;-webkit-text-fill-color:#fff!important;text-shadow:none!important;filter:none!important;box-shadow:none!important;}
/* Actual shared form controls: same shadow correction as Sales Forecast. */
/* Keep the form button surfaces/dimensions; remove shadows from white content only. */
.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button,
.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button:is(:hover,:active,:focus,:focus-visible),
.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button *,
.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button:is(:hover,:active,:focus,:focus-visible) * {
    color:#fff!important; -webkit-text-fill-color:#fff!important;
    text-shadow:none!important; filter:none!important;
}
.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button *,
.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button *::before,
.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button *::after {box-shadow:none!important; text-shadow:none!important; filter:none!important;}
.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button :is(svg,[data-testid="stIconMaterial"]) {color:#fff!important; text-shadow:none!important; filter:none!important;}
.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button :is(svg,[data-testid="stIconMaterial"]) [stroke]:not([stroke="none"]),
.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button svg[stroke]:not([stroke="none"]) {stroke:#fff!important;}
.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button svg [fill]:not([fill="none"]),
.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button svg[fill]:not([fill="none"]) {fill:#fff!important;}

.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button,
.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button *,
.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button::before,
.stApp .st-key-display_panel_rr [data-testid="stFormSubmitButton"] > button::after{
    -webkit-filter:none!important;-webkit-text-stroke:0!important;text-shadow:none!important;
}

/* Compact reference layout — Restock Recommendations only. */
.stApp .st-key-rr_page_layout{position:relative!important;overflow:visible!important;min-width:0!important;}
.stApp .st-key-rr_page_layout :is([data-testid="stVerticalBlock"],[data-testid="stVerticalBlockBorderWrapper"]):has(.st-key-rr_header_export):not(.st-key-rr_page_layout):not(.st-key-rr_header_export){position:static!important;}
.stApp .st-key-rr_page_layout .rr-hero{padding:5px 0 8px!important;margin:0!important;min-height:76px!important;}
@media(min-width:1250px){
 .stApp .st-key-rr_page_layout .rr-hero-copy{max-width:calc(100% - 280px);}
 .stApp .st-key-rr_page_layout .st-key-rr_header_export{position:absolute!important;top:19px!important;right:0!important;width:fit-content!important;max-width:270px!important;z-index:3;}
}
@media(max-width:1249px){.stApp .st-key-rr_page_layout .st-key-rr_header_export{position:static!important;width:100%!important;}}
.stApp .st-key-rr_panels{--tesph-panel-padding:16px;--rr-card-gap:10px;}
.stApp .st-key-rr_panels .st-key-rr_product_panel{padding:16px!important;}
.stApp .st-key-rr_product_panel .rr-section{gap:10px!important;padding:0 0 12px!important;}
.stApp .st-key-rr_product_panel .rr-section-icon{width:34px!important;flex:0 0 34px!important;}
.stApp .st-key-rr_product_panel .rr-section h3{font-size:20px!important;}
.stApp .st-key-rr_product_panel .rr-section p{font-size:12px!important;}
.stApp .st-key-rr_product_panel .rr-native-head{min-height:40px!important;padding:9px!important;font-size:11px!important;}
.stApp .st-key-rr_product_panel [class*="st-key-rr_product_row_"]{min-height:54px!important;padding:7px 9px!important;}
.stApp .st-key-rr_product_panel .rr-product-box{width:32px!important;height:34px!important;border-radius:8px!important;}
.stApp .st-key-rr_product_panel .rr-native-product,.stApp .st-key-rr_product_panel .rr-native-number{font-size:12px!important;}
.stApp .st-key-rr_product_panel .rr-item-code{font-size:10px!important;}
.stApp .st-key-rr_product_panel .rr-pill{font-size:11px!important;padding:5px 8px!important;}
.stApp .st-key-rr_product_panel [class*="st-key-rr_details_"] button{min-height:33px!important;font-size:11px!important;}
.stApp .st-key-rr_product_panel .st-key-rr_pagination{margin-top:10px!important;padding:9px!important;}
.stApp .st-key-rr_panels .st-key-rr_how_panel,.stApp .st-key-rr_panels .st-key-rr_guide_panel{padding:16px 16px 25px!important;height:auto!important;min-height:0!important;}
.stApp .st-key-rr_how_panel .rr-section h3,.stApp .st-key-rr_guide_panel .rr-section h3{font-size:19px!important;}
.stApp .st-key-rr_how_panel .rr-guide-item{min-height:53px!important;}
.rr-kpi{box-sizing:border-box;min-height:105px!important;margin:0 0 4px!important;padding:13px!important;}
.rr-kpi-copy b{order:3;}.rr-kpi-copy span{order:2;}
/* Product Details — compact reference drawer, isolated from other pages. */
div[data-testid="stDialog"] [role="dialog"]:has(.rr-detail-intro){
 width:min(800px,94vw)!important;max-width:min(800px,94vw)!important;
 padding:18px 26px 20px!important;box-sizing:border-box!important;
}
.rr-detail-content{color:#101a34;font-size:14px;line-height:1.45;min-width:0;}
.rr-detail-content *{box-sizing:border-box;}
div[data-testid="stDialog"] .rr-detail-content .rr-detail-intro{
 padding:7px 12px 12px!important;margin:0!important;gap:15px!important;border:0!important;
 border-radius:11px;background:linear-gradient(105deg,#fffdf8,#fcf5e9)!important;
}
.rr-detail-content .rr-detail-icon{width:65px;height:65px;flex:0 0 65px;border-radius:17px;background:linear-gradient(145deg,#fbd16f,#e6a01c);}
.rr-detail-content .rr-detail-intro h3{font-size:26px!important;font-weight:750!important;letter-spacing:-.025em;}
.rr-detail-content .rr-detail-intro p{font-size:14px!important;line-height:1.4!important;color:#4e5d73!important;}
div[data-testid="stDialog"] .rr-detail-content .rr-detail-product{padding:20px 4px 15px!important;}
.rr-detail-content .rr-detail-product h3{font-size:25px!important;line-height:1.25!important;font-weight:700!important;letter-spacing:-.015em;margin:0 0 12px!important;padding:0!important;overflow-wrap:anywhere;}
.rr-detail-tags{display:flex;align-items:center;gap:10px;flex-wrap:wrap;}
.rr-detail-item-code,.rr-detail-content .rr-detail-category{padding:5px 13px;border-radius:999px;font-size:13px;font-weight:500;line-height:1.3;overflow-wrap:anywhere;}
.rr-detail-item-code{background:#eeeff1;color:#4a586c;}
.rr-detail-content .rr-detail-category{background:#fff0d0;color:#9a6109;font-weight:650;}
div[data-testid="stDialog"] .rr-detail-content .rr-detail-metrics{grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:0 0 17px!important;}
.rr-detail-content .rr-detail-metric{min-height:101px;padding:13px 15px;border:1px solid #f1d9b4;border-radius:14px;background:linear-gradient(125deg,#fffdf8,#fcf6e9);}
.rr-detail-content .rr-detail-metric span{font-size:13px;gap:9px;font-weight:650;min-height:30px;}
.rr-detail-content .rr-detail-metric strong{font-size:26px;font-weight:700;line-height:1.2;margin:8px 0 0;overflow-wrap:anywhere;}
.rr-detail-content .rr-detail-demand{background:linear-gradient(125deg,#eff6ff,#e8f1fc);border-color:#d3e4fa;}
.rr-detail-content .rr-detail-demand svg{color:#3285df;}
.rr-detail-content .rr-detail-status strong{font-size:23px;}
.rr-detail-content .rr-detail-blue,.rr-detail-content .rr-detail-green{background:linear-gradient(110deg,#f0fbf3,#e9f7ed);border-color:#cce8d4;color:#14813b;}
.rr-detail-content .rr-detail-red{background:#fff1f2;border-color:#f4cdd4;color:#b4233a;}
.rr-detail-content .rr-detail-amber{background:#fff8e9;border-color:#efd6a6;color:#9a6109;}
.rr-detail-content .rr-detail-gray{background:#f4f6f8;border-color:#dce2e9;color:#526077;}
.rr-detail-content .rr-detail-status svg,.rr-detail-content .rr-detail-status strong{color:inherit;}
.rr-detail-content .rr-detail-status span{color:#23304a;}
.rr-detail-content .rr-detail-status.rr-detail-blue svg,.rr-detail-content .rr-detail-status.rr-detail-green svg{color:#14813b;}
.rr-detail-content .rr-detail-status.rr-detail-red svg{color:#b4233a;}
.rr-detail-content .rr-detail-status.rr-detail-amber svg{color:#9a6109;}
.rr-detail-content .rr-detail-status.rr-detail-gray svg{color:#526077;}
.rr-detail-content .rr-detail-recommendation{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.9fr);align-items:center;gap:15px;padding:12px 16px;margin:0 0 18px;min-height:68px;border-radius:14px;}
.rr-detail-content .rr-detail-recommendation strong{font-size:18px;gap:10px;font-weight:700;line-height:1.3;}
.rr-detail-content .rr-detail-recommendation strong svg{width:26px;height:26px;flex-shrink:0;}
.rr-detail-content .rr-detail-recommendation p{margin:0!important;padding:0 0 0 16px!important;border-left:1px solid #c9d8cb;color:#25354a;font-size:14px;line-height:1.45;}
.rr-detail-content .rr-detail-heading{gap:12px;margin:0 0 10px;font-size:20px;font-weight:700;line-height:1.25;}
.rr-detail-content .rr-detail-heading svg{flex-shrink:0;color:#db9000;}
.rr-detail-evidence-list{display:grid;gap:6px;}
div[data-testid="stDialog"] .rr-detail-content .rr-detail-evidence{grid-template-columns:47px minmax(95px,.85fr) minmax(0,2fr)!important;gap:12px;padding:4px 12px;margin:0;min-height:44px;border:1px solid #e9e2da;border-radius:12px;font-size:13px;background:#fff;}
.rr-detail-content .rr-detail-evidence strong{font-size:14px;font-weight:650;}
.rr-detail-content .rr-detail-evidence-icon{height:33px;border-radius:9px;background:#fff4dd;color:#df9300;}
.rr-detail-content .rr-detail-next-heading{margin-top:20px;}
.rr-detail-steps{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;}
.rr-detail-step{display:flex;align-items:center;gap:10px;min-height:60px;padding:10px 12px;background:linear-gradient(110deg,#fffdf7,#fcf6e9);border:1px solid #f0e2c7;border-radius:11px;font-size:13px;font-weight:550;color:#17243a;}
.rr-detail-step svg{color:#07863b;flex-shrink:0;}
.rr-detail-footnote{display:flex;align-items:flex-start;gap:9px;margin:16px 4px 3px;font-size:12.5px;color:#5c6c84;line-height:1.4;}
.rr-detail-footnote svg{flex-shrink:0;}
.rr-detail-period{font-size:12px;color:#59677d;margin:4px 4px 0 32px;line-height:1.35;}
.rr-detail-calc{display:grid;gap:0;}
.rr-detail-calc-row{display:flex;justify-content:space-between;gap:14px;border-bottom:1px solid #eee7dc;padding:7px 2px;font-size:13px;color:#40506a;}
.rr-detail-calc-row strong{color:#17243a;text-align:right;font-weight:650;}
.st-key-rr_detail_close{margin-top:2px!important;}
.st-key-rr_detail_close button{border:1px solid #d8cbb9!important;background:#fff!important;color:#152039!important;min-height:43px!important;border-radius:10px!important;font-weight:650!important;}
.st-key-rr_detail_close button:hover{background:#fff9ef!important;border-color:#d8a24b!important;}
@media(max-width:650px){
 div[data-testid="stDialog"] [role="dialog"]:has(.rr-detail-intro){width:100vw!important;max-width:100vw!important;padding:12px 16px!important;border-radius:0!important;}
 div[data-testid="stDialog"] .rr-detail-content .rr-detail-metrics{grid-template-columns:1fr!important;gap:8px;}
 .rr-detail-content .rr-detail-metric{min-height:74px;}
 .rr-detail-content .rr-detail-recommendation{grid-template-columns:1fr;gap:8px;}
 .rr-detail-content .rr-detail-recommendation p{border:0;padding:0!important;}
 div[data-testid="stDialog"] .rr-detail-content .rr-detail-evidence{grid-template-columns:36px minmax(0,1fr)!important;gap:8px;}
 .rr-detail-content .rr-detail-evidence>span:last-child{grid-column:2;}
 .rr-detail-steps{grid-template-columns:1fr;gap:7px;}
 .rr-detail-step{min-height:44px;}
 .rr-detail-content .rr-detail-intro h3,.rr-detail-content .rr-detail-product h3{font-size:21px!important;}
}
</style>
""", unsafe_allow_html=True)


guard_protected_page()
with st.spinner("Preparing restock recommendations..."):
    ensure_derived_outputs_for_active_dataset(include_forecast=False, include_prescriptive=True)
prescriptive_status = ensure_prescriptive_results_loaded()
render_page_shell("Restock Recommendations", "Action Planning · Prescriptive")
_rr_styles()
compact_filter_styles("rr")

with st.container(key="rr_page_layout"):
    forecasts = get_forecast_results()
    if not isinstance(forecasts, dict):
        forecasts = {}
    categories = approved_categories(forecasts)
    title = coverage_title("Restock Recommendations", "This page shows restock suggestions for products from the 3 selected categories.", categories)


    st.markdown('<div class="rr-hero"><div class="rr-hero-icon">' + _rr_svg("cart", 35) + '</div>'
                '<div class="rr-hero-copy">' + page_eyebrow(__file__) + '<h1>' + title + '</h1>'
                '<p>See which products to restock, monitor, or maintain using recorded stock and expected demand.</p>'
                '</div></div>', unsafe_allow_html=True)

    if get_data_status() is not DataStatus.DATA_READY:
        empty_state("No data available", "Upload and process sales and stock records to review restock recommendations.")
        st.stop()

    from utils.historical_assessment_ui import render_assessment_controls, check_assessment_authority
    from utils.product_reference import identity_label
    _rr_guidance_slot = st.empty()
    with st.container(key="rr_assessment_layout"):
        _historical = render_assessment_controls(forecasts, compact_page="rr")
        _rr_period_slot = st.empty()
    if _historical is not None:
        categories = sorted(_historical["tables"]["risk_results"]["Category"].dropna().astype(str).unique())
    recommendations = _historical["tables"]["recommendation_results"] if _historical is not None else get_recommendation_results()
    if recommendations is None or recommendations.empty:
        info_message(get_prescriptive_error_message() or "Restock recommendations are not available for the current data.")
        st.stop()

    # Keep the backend's recommendation and export validation exactly as provided.
    from utils.state import get_prepared_transactions
    if _historical is None:
        recommendations = attach_verified_variation(recommendations, get_prepared_transactions(), forecasts.get("sku_mapping"))
        from utils.product_reference import attach_stock_identifiers
        from utils.state import get_inventory_crosswalk
        recommendations = attach_stock_identifiers(recommendations, get_inventory_crosswalk(), forecasts.get("sku_mapping"))
    category_col = _rr_category_column(recommendations)
    if category_col is None:
        # Category names may be present in analytics. Join only an unambiguous SKU mapping.
        analytics = get_analytics_results() or {}
        for source in analytics.values() if isinstance(analytics, dict) else []:
            if not isinstance(source, pd.DataFrame) or "SKU" not in source.columns:
                continue
            candidate = _rr_category_column(source)
            if candidate and "SKU" in recommendations.columns:
                lookup = source[["SKU", candidate]].dropna().drop_duplicates()
                if not lookup["SKU"].duplicated().any():
                    recommendations = recommendations.merge(lookup, on="SKU", how="left", validate="many_to_one")
                    category_col = candidate
                    break

    decision_dates = input_dates(forecasts)
    assessment_date = saved_date(decision_dates["Stock Snapshot Date"])
    from utils.assessment_dates import context_for_rows
    restock_context = _historical["context"] if _historical is not None else context_for_rows(decision_dates, recommendations)
    if _historical is not None:
        decision_dates = restock_context
        assessment_date = saved_date(restock_context["Stock Snapshot Date"])
    with _rr_guidance_slot.container():
        if not restock_context.get("Operational Date Candidate") or restock_context.get("Historical Comparison Only", False):
            before_restock("Past sales and stock records are for review only, not a current purchase plan. Update sales and confirm actual sellable stock before ordering.")
        else:
            before_restock("Review your actual stock and expected sales before ordering. " + decision_guidance(restock_context))
    with _rr_period_slot.container():
        compact_assessment_dates(restock_context)
    scoped_recommendations = display_rows(recommendations, category_col, categories) if category_col else recommendations.iloc[0:0]
    precomputed_groups = scoped_recommendations.apply(_rr_group, axis=1) if not scoped_recommendations.empty else pd.Series(dtype=str)
    available_groups = tuple(sorted(set(precomputed_groups))) if not precomputed_groups.empty else ()
    export_inputs = (forecasts, get_inventory_data(), get_inventory_validation() or {}) if _historical is None else None


    @st.fragment
    def _render_restock_interactions():
        from utils.auth import is_authenticated
        if not is_authenticated():
            st.rerun(scope="app")
        check_assessment_authority(_historical)
        # Keep the export widget inside this fragment so it always follows applied filters.
        with st.container(key="rr_header_export", horizontal=True, horizontal_alignment="right"):
            export_slot = st.empty()
        from utils.inventory_audit_view import validated_snapshot_options
        if _historical is not None:
            period = restock_context["Forecast Start"] + " – " + restock_context["Forecast End"]
            snap_options, default_snap_label = {period: (assessment_date, None)}, period
        else:
            snap_options, default_snap_label = validated_snapshot_options(assessment_date)
        with st.container(key="rr_combined_filters"):
            selected_date_label, category, status, search, quantity_status = filter_panel("rr", [
                ("Forecast period" if _historical is not None else "Stock snapshot date", "select", default_snap_label, tuple(snap_options.keys()) or ("Unavailable",)),
                ("Category", "select", ALL_CATEGORIES, (ALL_CATEGORIES, *categories)),
                ("Recommendation type", "select", "All Recommendations",
                 ("All Recommendations", *available_groups)),
                ("Product / Item Code search", "search", "", ()),
                ("Quantity status", "select", "All Quantities", ("All Quantities", "Positive Quantity", "Zero Quantity", "Unavailable")),
            ], scope=(_historical["key"] if _historical is not None else "latest",), compact=True,
               render_header=lambda: compact_filter_heading("Filter Results", "Narrow down products by category, recommendation, or restock quantity."),
               field_labels={0: "Forecast period" if _historical is not None else "Stock record date",
                             2: "Recommendation", 3: "Find a product", 4: "Restock quantity"},
               option_labels={0: {label: label.replace(" (active saved snapshot)", " (latest record)") for label in snap_options},
                              4: {"Positive Quantity": "More Than 0 Units", "Zero Quantity": "0 Units", "Unavailable": "Quantity Unavailable"}})
            selected_date = snap_options.get(selected_date_label, (None, None))[0]
            if not categories or not category_col:
                st.info("The approved category scope is unavailable for these recommendations.")
                return
            if _historical is None and not supports_date(selected_date, assessment_date, "stock snapshot date"):
                return

            filtered = display_rows(scoped_recommendations, category_col, categories, category, search)
            groups = precomputed_groups.loc[filtered.index] if not filtered.empty else pd.Series(dtype=str)
            if status != "All Recommendations":
                filtered = filtered.loc[groups.eq(status)] if not groups.empty else filtered
                groups = groups.loc[filtered.index]
            if quantity_status != "All Quantities":
                qty = pd.to_numeric(filtered["Recommended Quantity"], errors="coerce")
                filtered = filtered.loc[{"Positive Quantity":qty.gt(0),"Zero Quantity":qty.eq(0),"Unavailable":qty.isna()}[quantity_status]]
            filtered = exact_product_filter("rr", filtered, compact=True)
        groups = groups.loc[filtered.index]
        status_counts = groups.value_counts()
        quantities = pd.to_numeric(filtered["Recommended Quantity"], errors="coerce")
        known_total = f"{quantities.sum():,.0f} units" if quantities.notna().any() else "Quantity unavailable"
        prefix = "Historical comparison — " if not restock_context.get("Operational Date Candidate") else ""
        quantity_note = (f"{prefix}{known_total} across {quantities.gt(0).sum():,} products with positive quantities; "
                         f"{quantities.isna().sum():,} quantities unavailable; "
                         f"{int(status_counts.get('Review Needed', 0)):,} products need review.")
        for column, args in zip(st.columns(4, gap="medium"), [
            ("Restock Soon", int(status_counts.get("Restock Soon", 0)), "Check recorded stock and demand", "red", "alert"),
            ("Consider Restocking", int(status_counts.get("Consider Restocking", 0)), "Review potential shortfall", "amber", "box"),
            ("Keep Monitoring", int(status_counts.get("Keep Monitoring", 0)), "Watch for changes in demand", "blue", "eye"),
            ("Stock is Enough", int(status_counts.get("Stock is Enough", 0)), "Enough for expected demand", "green", "check"),
        ]):
            with column:
                _rr_card(*args)

        if not filtered.empty:
            if _historical is not None:
                export = filtered.copy()
                export["Output Status"] = "Historical comparison — not a purchase plan"
                export = export.rename(columns={"Recommended Quantity":"Diagnostic Replenishment Quantity"})
                provisional, misaligned = True, True
            else:
                export, provisional, _, misaligned = _prepare_purchase_plan(recommendations, filtered, inputs=export_inputs)
            from methodology_config import REPLENISHMENT_CONFIG
            export["Displayed Recommendation"] = groups.reindex(export.index)
            export["Stock Review Period (Days)"] = REPLENISHMENT_CONFIG.review_period_days
            export["Safety Stock Buffer (Days)"] = REPLENISHMENT_CONFIG.safety_stock_days
            export_slot.download_button("Export Historical Comparison" if misaligned else "Export Restock Plan", data=cached_public_csv(st.session_state,"rr",export),
                               file_name="historical_restock_comparison.csv" if misaligned else ("purchase_plan_preliminary.csv" if provisional else "purchase_plan_for_review.csv"),
                               mime="text/csv", type="primary", icon=":material/download:", key="rr_export",
                               help="Review recorded stock and forecast dates before ordering.", on_click="ignore")

        with st.container(key="rr_panels"):
            left, right = st.columns((1.85, 1), gap="medium", vertical_alignment="top")
            with left:
                with st.container(key="rr_product_panel"):
                    st.markdown('<div class="rr-section"><span class="rr-section-icon">' + _rr_svg("list", 29) + '</span>'
                                '<div class="rr-section-copy"><h3>Product Recommendations</h3>'
                                '<p>A list of products with their stock status and restock suggestion.</p></div></div>', unsafe_allow_html=True)
                    if quantity_note:
                        st.html('<p class="rr-small-note">' + html.escape(quantity_note) + '</p>')
                    page_size = 5
                    pages = max(1, (len(filtered) + page_size - 1) // page_size)
                    page = max(1, min(int(st.session_state.get("rr_page", 1)), pages))
                    st.session_state["rr_page"] = page
                    with st.container(key="rr_recommendation_table"):
                        _rr_table(filtered, page, page_size)

                    def move_page(delta):
                        st.session_state["rr_page"] = page + delta

                    _rr_render_pagination(page, pages, len(filtered), move_page)
            with right:
                with st.container(key="rr_how_panel"):
                    st.markdown('<div class="rr-section"><span class="rr-section-icon">' + _rr_svg("book", 29) + '</span>'
                                '<div class="rr-section-copy"><h3>How the Recommendation Works</h3>'
                                '<p>The system looks at three things to suggest what to do:</p></div></div>', unsafe_allow_html=True)
                    how_items = [
                        ("cart", "Recent sales", "How often the product sells"),
                        ("calendar", "Expected demand", "How many may be needed soon"),
                        ("box", "Recorded stock", "How many units were recorded"),
                    ]
                    how_rows = "".join(
                        '<div class="rr-guide-item"><span class="rr-guide-item-icon">' + _rr_svg(icon, 25) + '</span>'
                        '<div class="rr-guide-item-copy"><strong>' + html.escape(title) + '</strong><span>'
                        + html.escape(detail) + '</span></div></div>'
                        for icon, title, detail in how_items
                    )
                    st.markdown('<div class="rr-how-items">' + how_rows + '</div>', unsafe_allow_html=True)
                with st.container(key="rr_guide_panel"):
                    st.markdown('<div class="rr-section"><span class="rr-section-icon">' + _rr_svg("info", 29) + '</span>'
                                '<div class="rr-section-copy"><h3>Recommendation Guide</h3></div></div>', unsafe_allow_html=True)
                    guide_items = [
                        ("Restock Soon", "Recorded stock may be too low for expected sales. Check stock before ordering."),
                        ("Consider Restocking", "Review the amount needed before ordering."),
                        ("Keep Monitoring", "Monitor demand and verify stock; this status does not establish stock availability."),
                        ("Stock is Enough", "Recorded stock covers the expected need for this period."),
                    ]
                    guide_rows = "".join(
                        '<div class="rr-guide-row"><span class="rr-pill-' + _rr_status_class(label) + '">'
                        + _rr_status_icon(label) + html.escape(label) + '</span><p>' + html.escape(detail) + '</p></div>'
                        for label, detail in guide_items
                    )
                    st.markdown('<div class="rr-guide-items">' + guide_rows + '</div>', unsafe_allow_html=True)



    _render_restock_interactions()
