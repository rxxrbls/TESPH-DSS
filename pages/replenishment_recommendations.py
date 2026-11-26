
"""Decision-support-only replenishment page backed by shared state."""

import pandas as pd
import streamlit as st
from utils.release_presentation import item_code_label, public_export, attach_verified_variation, display_product
from utils.restock_guidance import before_restock, decision_guidance

from utils.product_details import prepare_product_details
from utils.inventory_audit_view import input_dates, show_input_context
from category_scope import scope_notice
from utils.display_filters import (
    ALL_CATEGORIES, approved_categories, coverage_title, display_rows,
    filter_panel, saved_date, supports_date, exact_product_filter,
)
from utils.analytics_display import number
from utils.components import (
    empty_state,
    guard_protected_page,
    info_message,
    kpi_card,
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

    forecast_results = get_forecast_results()

    if not isinstance(forecast_results, dict):
        forecast_results = {}

    inventory = get_inventory_data()
    inventory_validation = get_inventory_validation() or {}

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
    priority = _clean_label(row.get("Recommendation Priority"))
    action = _clean_label(row.get("Recommendation"))
    risk = _clean_label(row.get("Stock-Out Risk"))
    if priority in ("Immediate", "High") or action == "Replenish to target" and risk in ("Critical", "High"):
        return "Restock Soon"
    if priority == "Medium" or priority == "Low" or action == "Replenish to target":
        return "Consider Restocking"
    if action == "Maintain stock" and risk == "Low":
        return "Stock is Enough"
    if action in ("Maintain stock", "Monitor; no forecast demand") or priority == "None":
        return "Keep Monitoring"
    return "Review Needed"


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


@st.dialog(" ", width="large")
def _rr_show_product_details(record):
    details = prepare_product_details(record)
    from utils.assessment_dates import context_for_rows
    detail_context = context_for_rows(input_dates(get_forecast_results() or {}), pd.DataFrame([record]))
    if not detail_context["Operational Date Candidate"]:
        st.caption("Historical review only — not a current purchase instruction.")
    st.caption(item_code_label(record.get("SKU")))

    product = html.escape(display_product(record))
    category = html.escape(_rr_safe_value(record.get("Category", record.get("Product Category"))))
    stock_value = record.get("Current Stock")
    demand_value = record.get("Forecast Demand")
    stock = number(stock_value) if pd.notna(stock_value) else "Unavailable"
    demand = number(demand_value) if pd.notna(demand_value) else "Unavailable"
    label = _rr_group(pd.Series(record))
    kind = _rr_status_class(label)
    st.markdown(
        '<div class="rr-detail-intro"><div class="rr-detail-icon">' + _rr_svg("eye", 30) + '</div>'
        '<div><h3>Product Details</h3><p>View the stock status, demand, and restock recommendation for this product.</p></div></div>'
        '<div class="rr-detail-product"><h3>' + product + '</h3>'
        + (('<span class="rr-detail-category">' + category + '</span>') if category != "Unavailable" else '')
        + '</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="rr-detail-metrics">'
        '<div class="rr-detail-metric"><span>' + _rr_svg("box", 25) + ' Recorded Stock</span><strong>' + html.escape(str(stock)) + '</strong></div>'
        '<div class="rr-detail-metric rr-detail-demand"><span>' + _rr_svg("calendar", 25) + ' Expected Need (7-Day Period)</span><strong>' + html.escape(str(demand)) + '</strong></div>'
        '<div class="rr-detail-metric rr-detail-status"><span>' + _rr_svg("info", 25) + ' Recommendation</span><strong>' + html.escape(label) + '</strong></div>'
        '</div>', unsafe_allow_html=True)
    guidance = {
        "Restock Soon": "This product may run out of stock soon. Review quantity before ordering.",
        "Consider Restocking": "Consider reviewing the quantity needed before placing an order.",
        "Keep Monitoring": "No sales are predicted for this period. Continue monitoring your stock levels and upload updated sales data for a more current assessment.",
        "Stock is Enough": "The saved comparison indicates sufficient recorded stock for its forecast period.",
        "Review Needed": "Review the underlying records before deciding on a restock action.",
    }
    st.markdown('<div class="rr-detail-recommendation rr-detail-' + kind + '"><strong>'
                + _rr_status_icon(label) + ' ' + html.escape(label) + '</strong><p>'
                + html.escape(guidance.get(label, guidance["Review Needed"])) + '</p></div>',
                unsafe_allow_html=True)
    st.markdown('<div class="rr-detail-heading">' + _rr_svg("list", 24) + '<strong>Why This Recommendation?</strong></div>', unsafe_allow_html=True)
    evidence = [
        ("cart", "Recent Sales", record.get("Recent Sales", record.get("Sales Velocity"))),
        ("calendar", "Expected Demand", demand_value),
        ("box", "Current Stock", stock_value),
    ]
    for icon, heading, value in evidence:
        if heading == "Recent Sales" and (value is None or pd.isna(value)):
            description = "Recent sales figures are not available in this recommendation record."
        elif heading == "Expected Demand":
            description = ("Expected demand: " + html.escape(str(demand)) + " units.") if pd.notna(value) else "Expected demand is unavailable."
        elif heading == "Current Stock":
            description = ("Recorded stock: " + html.escape(str(stock)) + " units.") if pd.notna(value) else "Current stock is unavailable."
        else:
            description = html.escape(str(value))
        st.markdown('<div class="rr-detail-evidence"><span class="rr-detail-evidence-icon">'
                    + _rr_svg(icon, 24) + '</span><strong>' + heading + '</strong><span>'
                    + description + '</span></div>', unsafe_allow_html=True)
    if st.button("Close", key="rr_detail_close", width="stretch"):
        st.rerun()


def _rr_table(frame: pd.DataFrame, page: int, page_size: int = 5) -> None:
    """Native Streamlit action buttons remain clickable in each table row."""
    visible = frame.iloc[(page - 1) * page_size:page * page_size]
    st.markdown('<div class="rr-native-head"><span>Product</span><span>Recorded Stock</span>'
                '<span>Expected Need<br>(7-Day Period)</span><span>Recommendation</span>'
                '<span>Action</span></div>', unsafe_allow_html=True)
    if visible.empty:
        st.info("No products match the selected filters.")
        return
    for index, record in visible.iterrows():
        with st.container(key=f"rr_product_row_{page}_{str(index).replace(' ', '_')}"):
            cols = st.columns((2.1, 1.05, 1.25, 1.65, 1.15), gap="small", vertical_alignment="center")
            product = html.escape(display_product(record))
            stock_value = record.get("Current Stock")
            demand_value = record.get("Forecast Demand")
            stock = number(stock_value) if pd.notna(stock_value) else "Unavailable"
            demand = number(demand_value) if pd.notna(demand_value) else "Unavailable"
            label = _rr_group(record)
            kind = _rr_status_class(label)
            with cols[0]:
                product += "<br><small>" + html.escape(item_code_label(record.get("SKU"))) + "</small>"
                st.markdown('<div class="rr-native-product">' + product + '</div>', unsafe_allow_html=True)
            with cols[1]:
                st.markdown('<div class="rr-native-number">' + html.escape(str(stock)) + '</div>', unsafe_allow_html=True)
            with cols[2]:
                st.markdown('<div class="rr-native-number">' + html.escape(str(demand)) + '</div>', unsafe_allow_html=True)
            with cols[3]:
                st.markdown('<span class="rr-pill rr-pill-' + kind + '">' + _rr_status_icon(label)
                            + html.escape(label) + '</span>', unsafe_allow_html=True)
            with cols[4]:
                if st.button("View Details", key=f"rr_details_{page}_{index}", width="stretch"):
                    _rr_show_product_details(record.to_dict())


def _rr_styles() -> None:
    st.markdown("""
<style>
/* Scoped to Restock Recommendations only. Do not alter the shared navigation. */
/* Scoped restock notice refinements */
.rr-hero{margin-top:-6rem!important}
.rr-notice{display:flex;align-items:center;gap:12px;padding:10px 15px;margin:0 0 9px;border-radius:11px;min-height:45px;box-sizing:border-box}
.rr-notice-icon{display:flex;align-items:center;justify-content:center;flex:0 0 25px;width:25px}
.rr-notice-copy{display:flex;flex-direction:column;gap:2px;min-width:0}
.rr-notice-copy strong{font-size:13px;font-weight:750;line-height:1.2;color:#162033}
.rr-notice-copy span{font-size:11.5px;line-height:1.35;color:#263246}
.rr-notice-review{border:1px solid #f0e2d2;border-left:3px solid #eaa016;background:linear-gradient(100deg,#fffdfb,#fff7ee);box-shadow:0 2px 7px #704f1309;color:#e69a00}
.rr-notice-stock{border:1px solid #f2e6c9;background:linear-gradient(105deg,#fffdf7,#fff2cf);color:#e79a00}
.rr-notice-warning{border:1px solid #f3e2c9;background:linear-gradient(100deg,#fffdf9,#fff5e8);color:#e69a00}
.rr-notice-supplier{border:1px solid #cfe3fa;background:linear-gradient(100deg,#f8fcff,#dfedff);color:#1769aa}
@media(max-width:760px){.rr-hero{margin-top:-2rem!important}.rr-notice{padding:10px 12px}}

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
.st-key-rr_product_panel,.st-key-rr_how_panel,.st-key-rr_guide_panel{background:#fff;border:1px solid #e8e0d8;border-radius:16px;padding:17px 16px;box-shadow:0 4px 14px #3e2a0b0a}
.st-key-rr_product_panel [data-testid="stVerticalBlock"],.st-key-rr_how_panel [data-testid="stVerticalBlock"],.st-key-rr_guide_panel [data-testid="stVerticalBlock"]{gap:.55rem!important}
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
.rr-native-head{display:grid;grid-template-columns:2.1fr 1.05fr 1.25fr 1.65fr 1.15fr;gap:8px;align-items:center;background:linear-gradient(90deg,#fff9ef,#fff4e4);border-radius:10px 10px 0 0;padding:10px 9px;color:#152039;font-size:10.5px;font-weight:800;line-height:1.2}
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
@media(max-width:680px){.rr-native-head{font-size:9px;gap:3px}.rr-detail-metrics{grid-template-columns:1fr}.rr-detail-evidence{grid-template-columns:35px 95px 1fr}}
/* Product Recommendations: reference-matched compact header and table */
.st-key-rr_product_panel{padding:12px 12px 14px!important}
.st-key-rr_product_panel [data-testid="stVerticalBlock"]{gap:6px!important}
.st-key-rr_product_panel .rr-section{display:flex!important;align-items:center!important;gap:9px!important;margin:0 0 7px!important}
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
/* Compact reference-style How the Recommendation Works panel */
.st-key-rr_how_panel{
    padding:12px 13px 30px!important;
}
/* Recommendation Guide — reduce bottom spacing */
.st-key-rr_guide_panel > div,
.st-key-rr_guide_panel [data-testid="stVerticalBlock"],
.st-key-rr_guide_panel [data-testid="stVerticalBlockBorderWrapper"] {
    padding-bottom: 0px !important;
    margin-bottom: 0px !important;
}
/* Recommendation Guide — adjust spacing independently */
.st-key-rr_guide_panel .rr-section{
    margin-bottom:0px!important;
}

/* Reduce vertical spacing inside the panel */
.st-key-rr_guide_panel [data-testid="stVerticalBlock"]{
    gap:4px!important;
}

/* Adjust top and bottom padding of the entire panel */
.st-key-rr_guide_panel{
    padding-top:5px!important;
    padding-bottom:12px!important;
}
.st-key-rr_how_panel [data-testid="stVerticalBlock"]{gap:5px!important}
.st-key-rr_how_panel .rr-section{display:flex!important;gap:10px!important;margin:0 0 6px!important;align-items:center!important}
.st-key-rr_how_panel .rr-section-icon{width:32px!important;flex:0 0 32px!important;align-self:center!important;display:grid!important;place-items:center!important}
.st-key-rr_how_panel .rr-section-copy{display:flex!important;flex-direction:column!important;justify-content:center!important;gap:2px!important}.st-key-rr_how_panel .rr-section h3{font-size:16px!important;line-height:1.2!important;margin:0!important;padding:0!important}
.st-key-rr_how_panel .rr-section p{margin:0!important;padding:0!important;line-height:1.25!important}
.st-key-rr_how_panel .rr-how-items{display:flex;flex-direction:column;gap:3px}
.st-key-rr_how_panel .rr-guide-item{min-height:46px;box-sizing:border-box;gap:10px;padding:3px 7px;margin:0!important;border-radius:10px;background:linear-gradient(90deg,#fffdf9,#fff);border:1px solid #eae5df}
.st-key-rr_how_panel .rr-guide-item-icon{flex:0 0 55px;height:39px;border-radius:8px;background:linear-gradient(90deg,#fff7e8,#fffaf2)}
.st-key-rr_how_panel .rr-guide-item-copy{gap:1px;justify-content:center}
.st-key-rr_how_panel .rr-guide-item-copy strong{font-size:12px;line-height:1.15}
.st-key-rr_how_panel .rr-guide-item-copy span{font-size:11px;line-height:1.2}
.rr-guide-item-icon{display:grid;place-items:center;flex:0 0 40px;height:40px;border-radius:9px;background:#fff7e9;color:#d28a0a}.rr-guide-item-copy{display:flex;flex-direction:column;gap:2px}.rr-guide-item-copy strong{font-size:12px;color:#17243a}.rr-guide-item-copy span{font-size:11px;color:#4c5870}
.st-key-rr_panels [data-testid="stHorizontalBlock"]{align-items:stretch!important}.st-key-rr_panels [data-testid="stColumn"]{display:flex!important;flex-direction:column!important}.st-key-rr_panels [data-testid="stColumn"] > [data-testid="stVerticalBlock"]{flex:1 1 auto!important}.st-key-rr_product_panel{height:100%!important}.st-key-rr_product_panel [data-testid="stDataFrame"]{border-radius:10px}
/* Guide only: prevent inherited flex stretching and collapse the space after the last row. */
.st-key-rr_guide_panel{flex:0 0 auto!important;align-self:stretch!important;height:auto!important;min-height:0!important;padding-bottom:30px!important}
.st-key-rr_guide_panel > [data-testid="stVerticalBlock"],
.st-key-rr_guide_panel > [data-testid="stVerticalBlockBorderWrapper"],
.st-key-rr_guide_panel [data-testid="stVerticalBlock"]{flex:0 0 auto!important;height:auto!important;min-height:0!important;justify-content:flex-start!important;align-content:start!important}
.st-key-rr_guide_panel [data-testid="stElementContainer"]:last-child,
.st-key-rr_guide_panel [data-testid="element-container"]:last-child{margin-bottom:0!important;padding-bottom:0!important}
.st-key-rr_guide_panel .rr-guide-row:last-child{margin-bottom:0!important}

.st-key-rr_pagination{padding:17px 4px 7px!important}
.st-key-rr_pagination [data-testid="stHorizontalBlock"]{align-items:center!important}
.st-key-rr_pagination button{height:32px!important;min-height:32px!important;padding:3px 6px!important;border-radius:12px!important;border:1px solid #e8e7e5!important;background:#fff!important;color:#152039!important;font-size:12px!important;font-weight:800!important;box-shadow:0 2px 6px #1c24300b!important}
.st-key-rr_pagination button[kind="primary"]{background:linear-gradient(145deg,#f5bd43,#d9940b)!important;border-color:#e5aa2a!important;color:#fff!important;box-shadow:0 3px 8px #d9940b30!important}
.st-key-rr_pagination button:hover:not(:disabled){border-color:#dfa124!important;background:#fff9ed!important;color:#a46a04!important}
.st-key-rr_pagination button[kind="primary"]:hover{background:#d9940b!important;color:#fff!important}
.st-key-rr_pagination button:disabled{opacity:.45!important}
[class*="st-key-rr_details_"] button{background:linear-gradient(180deg,#fffdf9,#fff9ef)!important;border:1px solid #e3a53c!important;color:#a66700!important;box-shadow:0 1px 3px #d79a1920!important}
[class*="st-key-rr_details_"] button p{color:#a66700!important;font-weight:750!important}
[class*="st-key-rr_details_"] button:hover{background:#fff0d3!important;border-color:#cc8709!important;color:#925900!important}
.st-key-rr_detail_expander{margin-top:8px}
.rr-small-note{font-size:11px;color:#657083;line-height:1.4;margin:2px 0 0}
@media(max-width:900px){.rr-kpi{padding:12px;gap:8px}.rr-kpi-icon{width:40px;height:40px;flex-basis:40px}.rr-kpi-copy strong{font-size:12px}.rr-kpi-copy b{font-size:24px}.rr-guide-row{grid-template-columns:minmax(130px,58%) 1fr}}
@media(max-width:760px){.rr-hero{min-height:0;gap:12px}.rr-hero-icon{width:56px;height:56px;flex-basis:56px}.rr-hero h1{font-size:1.65rem!important}.rr-hero p{font-size:.86rem!important}.rr-review{padding:12px}}
</style>
""", unsafe_allow_html=True)


guard_protected_page()
with st.spinner("Preparing restock recommendations..."):
    ensure_derived_outputs_for_active_dataset(include_forecast=False, include_prescriptive=True)
prescriptive_status = ensure_prescriptive_results_loaded()
render_page_shell("Restock Recommendations", "Action Planning · Prescriptive")
_rr_styles()

forecasts = get_forecast_results()
if not isinstance(forecasts, dict):
    forecasts = {}
categories = approved_categories(forecasts)
title = coverage_title("Restock Recommendations", "This page shows restock suggestions for products from the 3 selected categories.", categories)


if get_data_status() is not DataStatus.DATA_READY:
    empty_state("No data available", "Upload and process sales and stock records to review restock recommendations.")
    st.stop()

recommendations = get_recommendation_results()
if recommendations is None or recommendations.empty:
    info_message(get_prescriptive_error_message() or "Restock recommendations are not available for the current data.")
    st.stop()

# Keep the backend's recommendation and export validation exactly as provided.
from utils.state import get_prepared_transactions
recommendations = attach_verified_variation(recommendations, get_prepared_transactions(), forecasts.get("sku_mapping"))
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
restock_context = context_for_rows(decision_dates, recommendations)
scoped_recommendations = display_rows(recommendations, category_col, categories) if category_col else recommendations.iloc[0:0]
precomputed_groups = scoped_recommendations.apply(_rr_group, axis=1) if not scoped_recommendations.empty else pd.Series(dtype=str)
available_groups = tuple(sorted(set(precomputed_groups))) if not precomputed_groups.empty else ()


@st.fragment
def _render_restock_interactions():
    from utils.auth import is_authenticated
    if not is_authenticated():
        st.rerun(scope="app")
    header_left, header_right = st.columns((4, 1.25), vertical_alignment="center")
    with header_left:
        st.markdown('<div class="rr-hero"><div class="rr-hero-icon">' + _rr_svg("cart", 35) + '</div>'
                    '<div class="rr-hero-copy"><h1>' + title + '</h1>'
                    '<p>See which products to restock, keep an eye on, or maintain using recorded stock and saved expected demand.</p>'
                    '</div></div>', unsafe_allow_html=True)
    with header_right:
        export_slot = st.empty()
    from utils.inventory_audit_view import validated_snapshot_options
    before_restock(decision_guidance(restock_context))
    snap_options, default_snap_label = validated_snapshot_options(assessment_date)
    st.caption("Available stock snapshot dates reflect validated stock records, including the bundled historical snapshot.")
    selected_date_label, category, status, search = filter_panel("rr", [
        ("Stock snapshot date", "select", default_snap_label, tuple(snap_options.keys()) or ("Unavailable",)),
        ("Category", "select", ALL_CATEGORIES, (ALL_CATEGORIES, *categories)),
        ("Recommendation type", "select", "All Recommendations",
         ("All Recommendations", *available_groups)),
        ("Product / Item Code search", "search", "", ()),
    ])
    selected_date = snap_options.get(selected_date_label, (None, None))[0]
    if not categories or not category_col:
        st.info("The approved category scope is unavailable for these recommendations.")
        return
    if not supports_date(selected_date, assessment_date, "stock snapshot date"):
        return

    filtered = display_rows(scoped_recommendations, category_col, categories, category, search)
    groups = precomputed_groups.loc[filtered.index] if not filtered.empty else pd.Series(dtype=str)
    if status != "All Recommendations":
        filtered = filtered.loc[groups.eq(status)] if not groups.empty else filtered
        groups = groups.loc[filtered.index]
    filtered = exact_product_filter("rr", filtered)
    groups = groups.loc[filtered.index]
    status_counts = groups.value_counts()
    for column, args in zip(st.columns(4, gap="medium"), [
        ("Restock Soon", int(status_counts.get("Restock Soon", 0)), "Review saved stock and demand", "red", "alert"),
        ("Consider Restocking", int(status_counts.get("Consider Restocking", 0)), "Review potential shortfall", "amber", "box"),
        ("Keep Monitoring", int(status_counts.get("Keep Monitoring", 0)), "Watch for changes in demand", "blue", "eye"),
        ("Stock is Enough", int(status_counts.get("Stock is Enough", 0)), "Enough for saved forecast", "green", "check"),
    ]):
        with column:
            _rr_card(*args)

    if not filtered.empty:
        export, provisional, _, misaligned = _prepare_purchase_plan(recommendations, filtered)
        export_slot.download_button("Export Historical Comparison" if misaligned else "Export Restock Plan", data=public_export(export).to_csv(index=False).encode("utf-8-sig"),
                           file_name="historical_restock_comparison.csv" if misaligned else ("purchase_plan_preliminary.csv" if provisional else "purchase_plan_for_review.csv"),
                           mime="text/csv", type="primary", icon=":material/download:",
                           help="Review recorded stock and forecast dates before ordering.", on_click="ignore")

    with st.container(key="rr_panels"):
        left, right = st.columns((1.85, 1), gap="medium", vertical_alignment="top")
        with left:
            with st.container(key="rr_product_panel"):
                st.markdown('<div class="rr-section"><span class="rr-section-icon">' + _rr_svg("list", 29) + '</span>'
                            '<div class="rr-section-copy"><h3>Product Recommendations</h3>'
                            '<p>A list of products with their stock status and restock suggestion.</p></div></div>', unsafe_allow_html=True)
                page_size = 5
                pages = max(1, (len(filtered) + page_size - 1) // page_size)
                page = min(int(st.session_state.get("rr_page", 1)), pages)
                st.session_state["rr_page"] = page
                _rr_table(filtered, page, page_size)
                with st.container(key="rr_pagination"):
                    # Keep pagination compact and aligned to the bottom-right of the table.
                    spacer, controls = st.columns((3.2, 2), gap="small", vertical_alignment="center")
                    with controls:
                        window_start = max(1, min(page - 1, pages - 2))
                        visible_pages = list(range(window_start, min(pages, window_start + 3) + 1))
                        widths = [1] + [1] * len(visible_pages) + [1]
                        nav_cols = st.columns(widths, gap="small", vertical_alignment="center")
                        with nav_cols[0]:
                            if st.button("❮", disabled=page <= 1, key="rr_prev", width="stretch", help="Previous page"):
                                st.session_state["rr_page"] = page - 1
                                st.rerun(scope="fragment")
                        for i, page_number in enumerate(visible_pages):
                            with nav_cols[i + 1]:
                                if st.button(str(page_number), key=f"rr_page_num_{page_number}",
                                             type="primary" if page_number == page else "secondary", width="stretch"):
                                    st.session_state["rr_page"] = page_number
                                    st.rerun(scope="fragment")
                        with nav_cols[-1]:
                            if st.button("❯", disabled=page >= pages, key="rr_next", width="stretch", help="Next page"):
                                st.session_state["rr_page"] = page + 1
                                st.rerun(scope="fragment")
        with right:
            with st.container(key="rr_how_panel"):
                st.markdown('<div class="rr-section"><span class="rr-section-icon">' + _rr_svg("book", 29) + '</span>'
                            '<div class="rr-section-copy"><h3>How the Recommendation Works</h3>'
                            '<p>The system looks at three things to suggest what to do:</p></div></div>', unsafe_allow_html=True)
                how_items = [
                    ("cart", "Recent sales", "How often the product sells"),
                    ("calendar", "Expected demand", "How many may be needed soon"),
                    ("box", "Current stock", "How many are still available"),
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
                for label, detail in [
                    ("Restock Soon", "Saved forecast indicates a potential stock shortfall. Verify dates and stock before ordering."),
                    ("Consider Restocking", "Stock is getting low. Plan to restock."),
                    ("Keep Monitoring", "Monitor demand and verify stock; this status does not establish stock availability."),
                    ("Stock is Enough", "You have enough stock for the expected need."),
                ]:
                    st.markdown('<div class="rr-guide-row"><span class="rr-pill-' + _rr_status_class(label) + '">' +
                                _rr_status_icon(label) + html.escape(label) + '</span><p>' + html.escape(detail) + '</p></div>', unsafe_allow_html=True)



_render_restock_interactions()
