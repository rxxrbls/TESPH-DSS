
"""Descriptive sales and product analytics from the approved analytics pipeline."""

from html import escape

import pandas as pd
import streamlit as st
from utils.release_presentation import item_code_label
from utils.display_filters import _sales_filter_metadata, coverage_title, sales_filters

from analytics_pipeline import run_analytics_pipeline
from utils.sales_view import build_sales_view, movement_window, label_variations, rate_label
from utils.analytics_display import (
    currency,
    number,
    percent,
    render_product_performance,
    render_sales_trend,
)
from utils.components import (
    empty_state,
    guard_protected_page,
    info_message,
    kpi_card,
    primary_button,
    render_page_shell,
    section_header,
)
from utils.state import (
    DataStatus,
    ensure_derived_outputs_for_active_dataset,
    get_analytics_error_message,
    get_analytics_results,
    get_data_status,
    get_prepared_transactions,
    get_recommendation_results,
    get_risk_results,
)


# ---------------------------------------------------------
# HELPER FUNCTIONS
# ---------------------------------------------------------


# Underperforming products use the existing approved review results; no new scoring.
_SP_ACTIONS = {
    "Improve Listing": ("Make the product details clearer and more appealing to attract more buyers.", [
        "Use clear and high-quality product photos.",
        "Write a short, accurate, and easy-to-understand product description.",
        "Add key details such as size, material, and model.",
        "Highlight relevant features or offers."], "listing"),
    "Check Quality": ("Review the product's condition to ensure it meets customer expectations.", [
        "Inspect a sample of the product's materials, function, and appearance.",
        "Check for customer-reported issues, if records are available.",
        "Confirm that the product details match the actual item.",
        "Contact the supplier if quality concerns are found."], "quality"),
    "Adjust Price": ("Review the product's price to help keep it competitive and attractive.", [
        "Compare the price with similar products on the platform.",
        "Consider a promotion, bundle, or discount when appropriate.",
        "Monitor sales and returns after making a pricing change."], "price"),
    "Boost Visibility": ("Help the product reach more customers and improve its chances of selling.", [
        "Include the product in relevant promotions or campaigns.",
        "Use clear and searchable keywords in its title and description.",
        "Feature the product in your shop's highlights.",
        "Promote the product through available shop channels."], "visibility"),
    "Review Supplier": ("Review the supplier to help maintain reliable product quality and availability.", [
        "Check the supplier's delivery time, quality, and consistency.",
        "Review documented defects, delays, or incomplete orders where records exist.",
        "Discuss improvements with the supplier when concerns are found.",
        "Consider alternative suppliers if problems continue."], "supplier"),
}


def _sp_art(kind: str, size: int = 160) -> str:
    """Original local SVG illustrations, with no external assets or product photos."""
    pieces = {
        "boxes": '<path d="M29 88 71 71l43 16-42 18Z" fill="#f5bd57"/><path d="M29 88v45l43 18v-46Z" fill="#e6a02c"/><path d="M72 105 114 87v45l-42 19Z" fill="#f6cb76"/><path d="m47 80 42 18" stroke="#fff2ce" stroke-width="5"/><path d="M58 33 96 19l39 15-39 17Z" fill="#ffd78d"/><path d="M58 33v44l38 16V51Z" fill="#efb54c"/><path d="m96 51 39-17v44L96 93Z" fill="#f7c973"/><path d="m76 26 39 17" stroke="#fff3d4" stroke-width="5"/><path d="m142 100 18 32h-36Z" fill="#fffdf7" stroke="#d99409" stroke-width="5" stroke-linejoin="round"/><path d="M142 111v10m0 5v1" stroke="#d99409" stroke-width="4" stroke-linecap="round"/>',
        "listing": '<rect x="19" y="25" width="125" height="104" rx="9" fill="#fff6df" stroke="#e7a13c" stroke-width="4"/><path d="M20 45h123" stroke="#edbd6b" stroke-width="5"/><circle cx="33" cy="35" r="3" fill="#e7a13c"/><circle cx="44" cy="35" r="3" fill="#e7a13c"/><rect x="33" y="58" width="51" height="46" rx="5" fill="#f9d38b"/><path d="m36 98 17-21 12 12 8-8 10 17" fill="none" stroke="#d88f13" stroke-width="4"/><path d="M94 66h33M94 78h28M94 90h22" stroke="#e4b35d" stroke-width="5" stroke-linecap="round"/><path d="m120 104 28 20-15 2-4 15Z" fill="#d58c00" stroke="#fff8e9" stroke-width="3"/>',
        "quality": '<path d="m26 61 52-24 51 23-52 25Z" fill="#f6cb7b"/><path d="M26 61v49l51 24V85Z" fill="#e4a23c"/><path d="m77 85 52-25v50l-52 24Z" fill="#f4c16d"/><path d="M52 49 103 74" stroke="#fff0c7" stroke-width="6"/><circle cx="125" cy="112" r="29" fill="#fff7df" stroke="#c8870d" stroke-width="7"/><path d="m112 112 9 9 17-20" fill="none" stroke="#c8870d" stroke-width="6" stroke-linecap="round"/><path d="m145 134 20 22" stroke="#815016" stroke-width="10" stroke-linecap="round"/>',
        "price": '<path d="M48 26h67l32 33-62 91-67-46Z" fill="#f3b741" stroke="#d78d0c" stroke-width="3"/><circle cx="111" cy="49" r="8" fill="#fff7e2"/><text x="76" y="110" font-size="53" text-anchor="middle" font-family="Arial,sans-serif" font-weight="bold" fill="#fff9e8">₱</text><path d="m145 24 8-12m5 35 14-5m-31-21-2-15" stroke="#e9a12c" stroke-width="5" stroke-linecap="round"/>',
        "visibility": '<rect x="19" y="42" width="111" height="93" rx="7" fill="#fff8e9" stroke="#d99618" stroke-width="3"/><path d="M18 45h112l-12-23H30Z" fill="#e9a12a"/><path d="M19 45h111" stroke="#fff0c5" stroke-width="5" stroke-dasharray="12 10"/><rect x="34" y="65" width="38" height="35" rx="3" fill="#f8d68e"/><path d="M82 70h32M82 83h25" stroke="#e6b95f" stroke-width="5" stroke-linecap="round"/><rect x="90" y="115" width="14" height="26" rx="2" fill="#e7a12c"/><rect x="109" y="101" width="14" height="40" rx="2" fill="#f1bb50"/><rect x="128" y="88" width="14" height="53" rx="2" fill="#d58b00"/><path d="m96 95 24-19 20 3 16-20m-13 0h13v13" fill="none" stroke="#d48a06" stroke-width="5" stroke-linecap="round"/>',
        "supplier": '<rect x="28" y="22" width="96" height="125" rx="9" fill="#f5c367" stroke="#d99420" stroke-width="4"/><rect x="49" y="16" width="54" height="16" rx="7" fill="#d9961c"/><rect x="40" y="41" width="72" height="95" rx="4" fill="#fff8e8"/><path d="m48 59 6 6 10-12m-16 31 6 6 10-12m-16 31 6 6 10-12" fill="none" stroke="#d89b2b" stroke-width="4"/><path d="M75 59h26M75 84h26M75 109h18" stroke="#e8bb70" stroke-width="4" stroke-linecap="round"/><path d="m111 103 34-12 31 12-34 15Z" fill="#f9d58b"/><path d="M111 103v37l31 14v-36Z" fill="#e6a438"/><path d="m142 118 34-15v37l-34 14Z" fill="#f1c26d"/>',
    }
    return (f'<svg viewBox="0 0 190 175" width="{size}" height="{round(size*175/190)}" '
            'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
            '<path d="M13 143Q70 105 107 134T190 119V175H0Z" fill="#fff0cf" opacity=".7"/>'
            + pieces.get(kind, pieces["boxes"]) + '</svg>')


def _sp_action_icon(kind: str) -> str:
    """Small inline icon for the recommendation heading (local, no network)."""
    paths = {
        "listing": '<rect x="5" y="5" width="30" height="30" rx="3"/><path d="M5 12h30M10 18h9v11h-9zM23 19h7M23 24h7M23 29h5"/>',
        "quality": '<path d="m20 4 15 8v17l-15 8-15-8V12zM5 12l15 9 15-9M20 21v16"/>',
        "price": '<path d="M6 8h20l10 11-17 17L4 21z"/><circle cx="25" cy="15" r="2.5"/><path d="M15 17v13m5-10c-3-4-9-2-9 1s10 2 10 6-9 5-11 1"/>',
        "visibility": '<path d="M6 18h7l15-9v23l-15-9H6zM13 23l3 11h6l-4-10M31 14l5-5M33 20h6M31 26l5 5"/>',
        "supplier": '<circle cx="15" cy="14" r="6"/><circle cx="29" cy="16" r="5"/><path d="M3 35v-5c0-8 24-8 24 0v5M25 28c7-3 13 1 13 7"/>',
    }
    return ('<svg viewBox="0 0 40 40" width="31" height="31" fill="none" stroke="currentColor" '
            'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            + paths.get(kind, paths["listing"]) + '</svg>')


def _sp_review_data(review: pd.DataFrame) -> pd.DataFrame:
    result = review.copy().reset_index(drop=True)
    if result.empty:
        return result
    result["_sp_product"] = result.get("Product", result.get("SKU", pd.Series(["Unnamed product"]*len(result)))).fillna("Unnamed product").astype(str)
    result["_sp_sku"] = result["SKU"].fillna("").astype(str) if "SKU" in result else ""
    def concern(row):
        label = str(row.get("Movement Classification", ""))
        if label == "No Movement": return "No Movement"
        if label == "Slow Moving": return "Slow Moving"
        if bool(row.get("Low Sales Flag", False)): return "Low Sales"
        return "Needs Review"
    result["_sp_concern"] = result.apply(concern, axis=1)
    # Recommendations are general actions to consider, not diagnosed problems.
    result["_sp_action"] = result["_sp_concern"].map({
        "Low Sales": "Improve Listing", "Slow Moving": "Boost Visibility",
        "No Movement": "Improve Listing", "Needs Review": "Improve Listing",
    })
    result["_sp_return"] = "Not Available"  # No product-level return evidence in this result.
    return result


def _sp_status_icon(status: str) -> str:
    """Small, decorative SVG icon; status meaning remains data-driven."""
    paths = {
        "Low Sales": '<path d="M4 6v12m0 0 5-5m-5 5-5-5" transform="translate(5 0)"/>',
        "Slow Moving": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l4 2"/>',
        "No Movement": '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>',
        "Not Available": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8v.5"/>',
    }
    return '<svg class="sp-pill-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + paths.get(status, '<circle cx="12" cy="12" r="9"/>') + '</svg>'


# Separate native dialog sizes: the product drawer remains large, while
# recommendation actions use a compact dialog instead of a large native shell.
@st.dialog(" ", width="medium", dismissible=False)
def _sp_recommendation_dialog(review: pd.DataFrame) -> None:
    _sp_products_dialog_content(review)

@st.dialog(" ", width="large", dismissible=False)
def _sp_products_dialog(review: pd.DataFrame) -> None:
    _sp_products_dialog_content(review)

def _sp_products_dialog_content(review: pd.DataFrame) -> None:
    action = st.session_state.get("sp_review_action")
    if action in _SP_ACTIONS:
        description, steps, art = _SP_ACTIONS[action]
        st.markdown('<div class="sp-rec-marker"></div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="sp-rec-head">'
            '<div class="sp-rec-leading">' + _sp_action_icon(art) + '</div>'
            '<div class="sp-rec-text"><span class="sp-rec-pill">◎ Recommendation</span>'
            '<h2>' + escape(action) + '</h2><p>' + escape(description) + '</p></div>'
            '<div class="sp-rec-symbol">' + _sp_art(art, 160) + '</div></div>'
            '<div class="sp-rec-todo"><strong>What You Can Do:</strong>' +
            ''.join('<div class="sp-rec-step"><span>✓</span><div>' + escape(step) + '</div></div>' for step in steps) +
            '</div>', unsafe_allow_html=True)
        c1, c2 = st.columns([1, 1.55], gap="small")
        with c1:
            if st.button("Close", key="sp_rec_close", width="stretch"):
                st.session_state["sp_review_action"] = None
                st.session_state["sp_show_review_products"] = False
                st.rerun()
        with c2:
            if st.button("← Back to Products", key="sp_rec_back", type="primary", width="stretch",
                         help="Return to the product list without changing inventory data."):
                st.session_state["sp_review_action"] = None
                st.rerun(scope="fragment")
        return

    st.markdown('<div class="sp-drawer-marker"></div>', unsafe_allow_html=True)
    h1,h2 = st.columns([10,1], vertical_alignment="center")
    with h1:
        st.markdown('<div class="sp-drawer-title"><span>' + _sp_icon("flag",32) + '</span><div class="sp-hero-copy">'
                    '<h2>Underperforming Products Requiring Attention</h2>'
                    '<p>Products with low sales, slow movement, or no recent sales that need attention.</p>'
                    '</div></div>',unsafe_allow_html=True)
    with h2:
        if st.button("✕", key="sp_drawer_close", help="Close products panel"):
            st.session_state["sp_show_review_products"] = False
            st.rerun()
    a,b,c=st.columns([1.55,1,1],gap="small")
    with a:
        search=st.text_input("Search product",key="sp_review_search",placeholder="Search product",label_visibility="collapsed")
    options=["All Concerns", *sorted(review["_sp_concern"].dropna().unique().tolist())] if not review.empty else ["All Concerns"]
    with b: concern=st.selectbox("Concern",options,key="sp_review_concern",label_visibility="collapsed")
    actions=["All Actions",*sorted(review["_sp_action"].dropna().unique().tolist())] if not review.empty else ["All Actions"]
    with c: selected_action=st.selectbox("Action",actions,key="sp_review_action_filter",label_visibility="collapsed")
    filtered=review
    if search.strip() and not filtered.empty:
        mask=(filtered["_sp_product"].str.contains(search.strip(),case=False,regex=False,na=False) |
              filtered["_sp_sku"].str.contains(search.strip(),case=False,regex=False,na=False))
        filtered=filtered.loc[mask]
    if concern!="All Concerns":filtered=filtered.loc[filtered["_sp_concern"].eq(concern)]
    if selected_action!="All Actions":filtered=filtered.loc[filtered["_sp_action"].eq(selected_action)]
    st.markdown('<div class="sp-drawer-summary">' + _sp_icon("box",25) +
                '<strong><em>' + f'{len(filtered):,}' + '</em> products need attention</strong>' +
                '<svg class="sp-summary-waves" viewBox="0 0 260 75" preserveAspectRatio="none" aria-hidden="true"><path d="M0 75Q78 28 135 48T260 12V75Z" fill="#f9dfa2"/><path d="M0 75Q85 51 148 60T260 34V75Z" fill="#f3ca78" opacity=".65"/></svg></div>',unsafe_allow_html=True)
    per_page=5
    pages=max(1,(len(filtered)+per_page-1)//per_page)
    page=min(max(1,st.session_state.get("sp_review_page",1)),pages)
    st.session_state["sp_review_page"]=page
    current=filtered.iloc[(page-1)*per_page:page*per_page]
    st.markdown('<div class="sp-review-table-head"><span>Product</span><span>Sales Status</span><span>Return Concern</span><span>Action</span></div>',unsafe_allow_html=True)
    if current.empty: st.info("No matching products. Try changing your search or filters.")
    for ix, row in current.iterrows():
        cols=st.columns([2.05,1.22,1.25,1.28],gap="small",vertical_alignment="center")
        with cols[0]:
            st.markdown('<div class="sp-review-product"><span class="sp-review-placeholder">' + _sp_icon("box",22) + '</span><div><strong>' + escape(str(row["_sp_product"])) + '</strong>' +
                        ('<small>' + escape(item_code_label(row["_sp_sku"])) + '</small>' if str(row["_sp_sku"]).strip() else '') + '</div></div>',unsafe_allow_html=True)
        with cols[1]:
            status=str(row["_sp_concern"])
            color="red" if status in {"Low Sales","No Movement"} else "amber"
            st.markdown(f'<span class="sp-review-pill {color}">{"" if status == "No Movement" else _sp_status_icon(status)}{escape(status)}</span>',unsafe_allow_html=True)
        with cols[2]: st.markdown('<span class="sp-review-pill neutral">' + _sp_status_icon('Not Available') + 'Not Available</span>',unsafe_allow_html=True)
        with cols[3]:
            label=str(row["_sp_action"])
            if st.button(label + "  ›",key=f"sp_review_open_{ix}",width="stretch"):
                st.session_state["sp_review_action"] = label
                st.session_state["sp_review_selected_product"] = str(row["_sp_product"])
                st.rerun(scope="fragment")
    # Numbered pagination; only five page buttons are rendered at a time.
    start = min(max(1, page - 2), max(1, pages - 4))
    visible_pages = list(range(start, min(pages, start + 4) + 1))
    with st.container(key="sp_review_pagination"):
        pagination_cols = st.columns([1, *([1] * len(visible_pages)), 1], gap="small", vertical_alignment="center")
        with pagination_cols[0]:
            if st.button("‹", disabled=page <= 1, key="sp_review_prev", width="stretch"):
                st.session_state["sp_review_page"] = page - 1
                st.rerun(scope="fragment")
        for col, page_number in zip(pagination_cols[1:-1], visible_pages):
            with col:
                if st.button(str(page_number), key=f"sp_review_page_{page_number}", type="primary" if page_number == page else "secondary", width="stretch"):
                    st.session_state["sp_review_page"] = page_number
                    st.rerun(scope="fragment")
        with pagination_cols[-1]:
            if st.button("›", disabled=page >= pages, key="sp_review_next", width="stretch"):
                st.session_state["sp_review_page"] = page + 1
                st.rerun(scope="fragment")


@st.fragment
def _render_review_products(review: pd.DataFrame) -> None:
    st.markdown('<div class="sp-review-art">' + _sp_art("boxes",155) + '</div>',unsafe_allow_html=True)
    if st.button("View Products  →",key="sp_view_products"):
        st.session_state["sp_show_review_products"] = True
        st.session_state["sp_review_action"] = None
        _sp_products_dialog(review)


def _movement_label(value: object) -> str:
    label = str(value or "").strip()
    return {
        "Fast Moving": "Fast",
        "Regular Moving": "Steady",
        "Slow Moving": "Slow",
        "No Movement": "No Movement",
    }.get(label, label or "Not available")


def _badge_class(value: object) -> str:
    label = str(value or "").strip().lower()

    if label in {"fast", "high", "critical"}:
        return "badge-warm"
    if label in {"steady", "regular moving", "medium"}:
        return "badge-gold"
    if label in {"slow", "low"}:
        return "badge-green"

    return "badge-muted"


def _first_existing(
    frame: pd.DataFrame,
    candidates: tuple[str, ...],
) -> str | None:
    return next(
        (column for column in candidates if column in frame.columns),
        None,
    )


# ---------------------------------------------------------
# PRODUCT MOVEMENT DATA
# ---------------------------------------------------------

def _enrich_movement_table(
    movement: pd.DataFrame,
) -> pd.DataFrame:
    table = movement.copy()

    table["Movement"] = table[
        "Movement Classification"
    ].map(_movement_label)

    table["Units Sold"] = pd.to_numeric(
        table.get("Recent Demand", table.get("Gross Demand")),
        errors="coerce",
    )

    stock_source = get_recommendation_results()
    risk_source = get_risk_results()

    if stock_source is None or stock_source.empty:
        stock_source = risk_source

    if stock_source is not None and not stock_source.empty:
        lookup = stock_source.copy()
        join_key = None

        for candidate in ("Product Key", "SKU", "Product"):
            if (
                candidate in table.columns
                and candidate in lookup.columns
            ):
                join_key = candidate
                break

        if join_key:
            value_columns = [join_key]

            current_stock = _first_existing(
                lookup,
                ("Current Stock", "Stock", "current_stock"),
            )

            risk_level = _first_existing(
                lookup,
                (
                    "Stock-Out Risk",
                    "stock_out_risk_level",
                    "Risk Level",
                ),
            )

            if current_stock:
                value_columns.append(current_stock)

            if risk_level:
                value_columns.append(risk_level)

            lookup = lookup[value_columns].drop_duplicates(
                subset=[join_key]
            )

            table = table.merge(
                lookup,
                on=join_key,
                how="left",
                suffixes=("", "_risk"),
            )

            if current_stock and current_stock != "Current Stock":
                table = table.rename(
                    columns={current_stock: "Current Stock"}
                )

            if risk_level and risk_level != "Stock-Out Risk":
                table = table.rename(
                    columns={risk_level: "Stock-Out Risk"}
                )

    for column in ("Current Stock", "Stock-Out Risk"):
        if column not in table.columns:
            table[column] = pd.NA

    return table


# ---------------------------------------------------------
# PRODUCT MOVEMENT TABLE
# ---------------------------------------------------------

def _render_product_movement_table(
    movement: pd.DataFrame,
) -> None:

    display = _enrich_movement_table(movement)

    movement_priority = {
        "Fast": 1,
        "Steady": 2,
        "Slow": 3,
        "No Movement": 4,
    }

    display["_movement_priority"] = (
        display["Movement"]
        .map(movement_priority)
        .fillna(5)
    )

    display = (
        display.sort_values(
            ["_movement_priority", "Units Sold", "Product"],
            ascending=[True, False, True],
            na_position="last",
        )
        .drop(columns="_movement_priority")
    )

    def render_html_table(
        rows_frame: pd.DataFrame,
    ) -> None:
        rows = []

        for _, row in rows_frame.iterrows():
            product = escape(
                str(row.get("Product", "Not available"))
            )
            category = escape(
                str(row.get("Category", "Not available"))
            )
            units = number(row.get("Units Sold"))

            stock = (
                "Not available"
                if pd.isna(row.get("Current Stock"))
                else number(row.get("Current Stock"))
            )

            movement_label = escape(
                str(row.get("Movement", "Not available"))
            )

            risk_value = row.get("Stock-Out Risk")
            risk_label = (
                "Not available"
                if pd.isna(risk_value)
                else escape(str(risk_value))
            )

            rows.append(
                "<tr>"
                f"<td class='movement-product'>{product}</td>"
                f"<td>{category}</td>"
                f"<td class='numeric'>{units}</td>"
                f"<td class='numeric'>{stock}</td>"
                f"<td><span class='movement-badge {_badge_class(movement_label)}'>{movement_label}</span></td>"
                f"<td><span class='movement-badge {_badge_class(risk_label)}'>{risk_label}</span></td>"
                "</tr>"
            )

        st.markdown(
            "<div class='movement-table-wrap'>"
            "<table class='movement-table'>"
            "<thead><tr>"
            "<th>Product</th>"
            "<th>Category</th>"
            "<th>Units sold</th>"
            "<th>Current stock</th>"
            "<th>Movement</th>"
            "<th>Stock-out risk</th>"
            "</tr></thead>"
            f"<tbody>{''.join(rows)}</tbody>"
            "</table></div>",
            unsafe_allow_html=True,
        )

    st.markdown(
        """
        <style>
        .movement-table-wrap {
            height: 32rem;
            min-height: 14.5rem;
            max-height: 85vh;
            margin-bottom: 1rem;
            overflow: auto;
            resize: vertical;
            border: 1px solid #E4DDD2;
            border-radius: .45rem;
            background: #FFFFFF;
        }

        .movement-table {
            width: 100%;
            border-collapse: collapse;
            font-size: .88rem;
            color: #3A3835;
        }

        .movement-table th {
            position: sticky;
            top: 0;
            z-index: 1;
            padding: .55rem .8rem;
            border-bottom: 1px solid #E4DDD2;
            background: #FFFFFF;
            color: #8A8379;
            font-size: .72rem;
            font-weight: 800;
            text-transform: uppercase;
            text-align: left;
            white-space: nowrap;
        }

        .movement-table td {
            height: 2.4rem;
            padding: .3rem .8rem;
            border-bottom: 1px solid #EDE7DC;
            vertical-align: middle;
            white-space: nowrap;
        }

        .movement-table tr:last-child td {
            border-bottom: 0;
        }

        .movement-table .numeric {
            text-align: right;
            font-variant-numeric: tabular-nums;
        }

        .movement-product {
            color: #2E2C29;
            font-weight: 400;
        }

        .movement-badge {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            min-width: 2.65rem;
            padding: .18rem .5rem;
            border-radius: .38rem;
            font-size: .72rem;
            font-weight: 500;
            line-height: 1.1;
        }

        .movement-badge.badge-warm {
            border: 1px solid #E9C9AA;
            background: #F7DEC5;
            color: #805127;
        }

        .movement-badge.badge-gold {
            border: 1px solid #E6D37E;
            background: #F8ECA8;
            color: #7A610B;
        }

        .movement-badge.badge-green {
            border: 1px solid #BFDCCB;
            background: #E6F3EA;
            color: #3D7452;
        }

        .movement-badge.badge-muted {
            border: 1px solid #DDD6CB;
            background: #F5F1EA;
            color: #6B6259;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    if display.empty:
        info_message(
            "No product movement records are available "
            "for the selected filters."
        )
        return

    render_html_table(display)


def _sp_icon(name: str, size: int = 24) -> str:
    paths={
        "filter":'<path d="M3 5h18l-7 8v6l-4 2v-8Z"/>',
        "briefcase":'<rect x="3" y="7" width="18" height="14" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 12l9 4 9-4"/>',
        "coins":'<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v5c0 4 16 4 16 0V5M4 10v5c0 4 16 4 16 0v-5M4 15v4c0 4 16 4 16 0v-4"/>',
        "box":'<path d="m12 2 9 5-9 5-9-5 9-5ZM3 7v10l9 5 9-5V7M12 12v10"/>',
        "cart":'<circle cx="9" cy="20" r="1"/><circle cx="19" cy="20" r="1"/><path d="M2 3h3l3 13h12l2-9H6"/>',
        "return":'<path d="M9 7 4 12l5 5M4 12h11a5 5 0 0 1 0 10"/>',
        "cancel":'<circle cx="12" cy="12" r="10"/><path d="m8 8 8 8M16 8l-8 8"/>',
        "trophy":'<path d="M7 3h10v7a5 5 0 0 1-10 0V3ZM7 5H3v3a4 4 0 0 0 4 4m10-7h4v3a4 4 0 0 1-4 4M12 15v4m-5 2h10"/>',
        "trend":'<path d="m3 17 7-7 4 4 7-9M16 5h5v5"/>',
        "percent":'<circle cx="7" cy="7" r="3"/><circle cx="17" cy="17" r="3"/><path d="M20 4 4 20"/>',
        "file":'<path d="M6 2h9l5 5v15H6Z M15 2v5h5M9 12l8 7m0-7-8 7"/>',
        "bars":'<path d="M4 20V11h4v9M10 20V6h4v14M16 20V3h4v17"/>',
        "hourglass":'<path d="M5 3h14M5 21h14M7 3c0 6 10 6 10 9S7 15 7 21m10-18c0 6-10 6-10 9s10 3 10 9"/>',
        "flag":'<path d="M5 22V3m0 1c5-4 9 4 15 0v12c-6 4-10-4-15 0"/>',
        "bulb":'<path d="M9 18h6m-6 3h6M9 16c0-3-5-4-5-9a8 8 0 0 1 16 0c0 5-5 6-5 9Z"/>',
        "bolt":'<path d="m13 2-9 12h7l-1 8 10-13h-7Z"/>',
    }
    return f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{paths.get(name,paths["box"])}</svg>'


def _sp_heading(icon: str, title: str, subtitle: str) -> None:
    st.markdown(
        f'<div class="sp-heading"><span class="sp-heading-icon">{_sp_icon(icon,24)}</span>'
        f'<div class="sp-heading-copy"><h3>{escape(title)}</h3><p>{escape(subtitle)}</p></div></div>',
        unsafe_allow_html=True,
    )


def _sp_stat(icon: str, label: str, value: str, note: str) -> None:
    explanations = {
        "Qualifying-order sales": "Revenue from orders qualifying under the sales-status rules, before deducting recorded returned units.",
        "Sales after deducting returned units": "Estimated sales revenue after subtracting the value of returned units recorded in the sales export; not the separate refund-request total.",
        "Qualifying sales units before returns": "Units from orders qualifying as sales under the recorded status rules, before deducting returned units. Cancelled and other nonqualifying orders are excluded.",
        "Returned units / qualifying sales units": "Returned units recorded on qualifying sales lines divided by qualifying sales units before returns.",
        "Share of orders cancelled": "Distinct cancelled orders divided by distinct orders in the selection.",
    }
    explanation = explanations.get(note, note)
    st.markdown(f'<div class="sp-stat"><div class="sp-stat-top"><span class="sp-stat-icon">{_sp_icon(icon,23)}</span><span class="sp-stat-label">{label}</span></div><div class="sp-stat-value">{escape(str(value))}</div><details class="sp-stat-note"><summary title="{escape(explanation, quote=True)}">ⓘ {escape(note)}</summary><p>{escape(explanation)}</p></details></div>',unsafe_allow_html=True)


def _sp_mini(icon: str, label: str, value: str) -> None:
    st.markdown(f'<div class="sp-mini"><span class="sp-mini-icon">{_sp_icon(icon,25)}</span><div><div class="sp-mini-label">{escape(label)}</div><div class="sp-mini-value">{escape(str(value))}</div></div></div>',unsafe_allow_html=True)


def _sp_insight(icon: str, label: str, value_html: str) -> None:
    st.markdown(f'<div class="sp-insight"><span class="sp-insight-icon">{_sp_icon(icon,25)}</span><div><div class="sp-insight-label">{escape(label)}</div><div class="sp-insight-value">{value_html}</div></div></div>',unsafe_allow_html=True)


# ---------------------------------------------------------
# PAGE INITIALIZATION
# ---------------------------------------------------------

guard_protected_page()

render_page_shell(
    "Sales Performance",
    "Business Insights · Descriptive",
)

st.markdown("""
<style>
/* Sales Performance — page-local visual language. */
.sp-hero{display:flex;align-items:center;gap:15px;margin:0 0 17px;padding:3px 2px 0}
.sp-hero-icon{width:52px;height:52px;flex:0 0 52px;display:grid;place-items:center;border-radius:12px;background:linear-gradient(145deg,#f7d58b,#cb8a14);box-shadow:0 5px 13px #b47b2630;color:white}
.sp-hero h1{font-size:29px!important;font-weight:800!important;letter-spacing:-.8px!important;line-height:1.13!important;color:#151923!important;margin:0!important}
.sp-hero p{font-size:13px!important;color:#303848!important;margin:5px 0 0!important}
.sp-panel{border:1px solid #e7ded3;border-radius:14px;background:linear-gradient(120deg,#fff,#fffdf9);box-shadow:0 3px 10px #5439170b;padding:13px 14px;margin:0 0 13px}
.sp-heading{display:flex;align-items:flex-start;gap:11px;margin:0 0 10px}
.sp-heading-icon{flex:0 0 27px;width:27px;display:grid;place-items:center;color:#c78a12}
.sp-heading h3{margin:0!important;color:#171b24!important;font-size:17px!important;line-height:1.18!important;font-weight:780!important}
.sp-heading p{margin:3px 0 0!important;font-size:11px!important;line-height:1.35!important;color:#3e4654!important}
.sp-filter-head{display:flex;gap:9px;align-items:center;font-weight:750;font-size:15px;margin-bottom:9px;color:#171b24}
.sp-filter-head svg{color:#bc840e}
.st-key-sp_filter_panel{background:linear-gradient(105deg,#fff,#fffaf3)!important;border:1px solid #e5d9ca!important;border-radius:13px!important;padding:12px 14px 11px!important;box-shadow:0 3px 12px #573f1b0b!important;margin-bottom:13px!important}
.st-key-sp_filter_panel [data-testid="stHorizontalBlock"]{align-items:flex-end!important;gap:12px!important}
.st-key-sp_filter_panel [data-testid="stWidgetLabel"] p{font-size:12px!important;font-weight:650!important;color:#242b37!important}
.st-key-sp_filter_panel [data-testid="stDateInput"] [data-baseweb="input"],.st-key-sp_filter_panel [data-testid="stMultiSelect"] [data-baseweb="select"],.st-key-sp_filter_panel [data-testid="stTextInput"] [data-baseweb="input"]{background:#fff!important;border:1px solid #cdd1d7!important;border-radius:8px!important;min-height:37px!important;box-shadow:none!important}
.st-key-sp_filter_panel [data-testid="stTextInput"] input{background:transparent!important;font-size:12px!important}
.st-key-sp_filter_panel button{min-height:37px!important;border-radius:8px!important;font-size:12px!important;white-space:nowrap!important}
.st-key-analytics_apply_filters button{background:linear-gradient(180deg,#d8a533,#a97709)!important;border:1px solid #a97709!important;color:#fff!important}
.st-key-analytics_apply_filters button p{color:#fff!important;font-weight:700!important}
.st-key-analytics_reset_filters button{background:#fff!important;border:1px solid #d9c3a4!important;color:#84570b!important}
.st-key-analytics_reset_filters button p{color:#84570b!important}
.sp-stat{min-height:91px;border:1px solid #e6dcd0;border-radius:10px;padding:11px 10px;background:linear-gradient(130deg,#fff,#fffaf1);box-shadow:0 2px 6px #432c1208;box-sizing:border-box}
.sp-stat-top{display:flex;align-items:center;gap:9px;min-height:28px}
.sp-stat-icon{color:#c48710;flex-shrink:0;display:grid;place-items:center}
.sp-stat-label{font-size:11px;color:#202632;line-height:1.23}
.sp-stat-value{font-size:clamp(15px,1.5vw,21px);font-weight:790;color:#111827;letter-spacing:-.4px;line-height:1.3;margin:6px 0 0;overflow-wrap:anywhere}
.sp-stat-note{font-size:10px;color:#596273;margin:5px 0 0;line-height:1.25}
.sp-mini{border:1px solid #e6dcd0;border-radius:10px;padding:10px 12px;min-height:65px;background:linear-gradient(125deg,#fff,#fffaf1);display:flex;align-items:center;gap:10px;box-sizing:border-box}
.sp-mini-icon{color:#c88a12;flex:0 0 31px}
.sp-mini-label{font-size:11px;color:#323b49;line-height:1.2}
.sp-mini-value{font-size:20px;color:#111827;font-weight:800;line-height:1.2;margin-top:3px}
.sp-insight{min-height:77px;border:1px solid #e7ded3;border-radius:10px;padding:11px 12px;background:linear-gradient(125deg,#fff,#fffaf3);display:flex;gap:10px;box-sizing:border-box}
.sp-insight-icon{color:#c58b17;flex:0 0 29px}
.sp-insight-label{font-size:11px;font-weight:750;color:#202632;margin-bottom:6px}
.sp-insight-value{font-size:12px;font-weight:650;line-height:1.4;color:#171c27;overflow-wrap:anywhere}
.st-key-sp_summary_panel,.st-key-sp_chart_product,.st-key-sp_chart_trends,.st-key-sp_returns,.st-key-sp_cancellations,.st-key-sp_movement,.st-key-sp_review,.st-key-sp_insights{border:1px solid #e7ded3!important;border-radius:13px!important;background:linear-gradient(110deg,#fff,#fffdfa)!important;box-shadow:0 3px 11px #51371a0a!important;padding:12px 13px!important;margin-bottom:12px!important}
.st-key-sp_chart_product,.st-key-sp_chart_trends{height:100%!important}
.st-key-sp_chart_row [data-testid="stHorizontalBlock"]{align-items:stretch!important}
.st-key-sp_chart_row [data-testid="stColumn"]{display:flex!important;flex-direction:column!important}
.st-key-sp_chart_row [data-testid="stColumn"] > [data-testid="stVerticalBlock"]{flex:1!important}
.st-key-sp_review .st-key-sp_view_products button{display:inline-flex!important;align-items:center!important;justify-content:center!important;background:linear-gradient(180deg,#cba032,#9e6c08)!important;border-radius:8px!important;padding:9px 14px!important;color:white!important;text-decoration:none!important}
.st-key-sp_review .st-key-sp_view_products button p{color:white!important;font-size:12px!important;font-weight:700!important}
.st-key-sp_summary_panel [data-testid="stHorizontalBlock"],.st-key-sp_movement [data-testid="stHorizontalBlock"]{gap:8px!important}
@media(max-width:900px){.sp-hero h1{font-size:25px!important}.sp-stat{min-height:88px}.sp-stat-value{font-size:16px}}

/* V2 reference geometry: compact, aligned headings and content fully within cards. */
/* Header only: match the actual Sales Forecast header geometry. */
.sp-hero {
    display:flex!important;
    align-items:center!important;
    gap:1.15rem!important;
    min-height:88px!important;
    padding:0.35rem 0.15rem 0.55rem!important;
    margin:0 0 0.6rem!important;
    background:transparent!important;
    border:0!important;
    box-shadow:none!important;
}
.sp-hero-icon {
    display:flex!important;
    align-items:center!important;
    justify-content:center!important;
    width:64px!important;
    height:64px!important;
    flex:0 0 64px!important;
    border-radius:14px!important;
    background:linear-gradient(145deg,#F4C44E 0%,#D99612 100%)!important;
    box-shadow:0 6px 14px rgba(217,150,18,.25)!important;
    transform:none!important;
}
.sp-hero-icon svg {width:35px!important;height:35px!important}
.sp-hero-copy {display:flex!important;flex-direction:column!important;justify-content:center!important;gap:4px!important;min-width:0!important}
.sp-hero h1 {
    margin:0!important;padding:0!important;
    font-size:2rem!important;font-weight:800!important;
    letter-spacing:-.02em!important;line-height:1.18!important;
    color:#162033!important;
}
.sp-hero p {
    margin:0!important;padding:0!important;
    font-size:.92rem!important;font-weight:450!important;
    line-height:1.4!important;color:#4A5568!important;
}
@media(max-width:760px){
    .sp-hero{gap:12px!important;min-height:0!important}
    .sp-hero-icon{width:56px!important;height:56px!important;flex-basis:56px!important}
    .sp-hero h1{font-size:1.75rem!important}
    .sp-hero p{font-size:.86rem!important}
}
.sp-heading{display:grid!important;grid-template-columns:27px minmax(0,1fr)!important;align-items:start!important;column-gap:10px!important;margin:0 0 9px!important;padding:0!important;min-height:0!important}
.sp-heading-icon{width:27px!important;height:27px!important;display:grid!important;place-items:start center!important;padding-top:1px!important}
.sp-heading-copy{display:flex!important;flex-direction:column!important;gap:2px!important;min-width:0!important}
.sp-heading h3{margin:0!important;padding:0!important;font-size:16px!important;line-height:1.2!important}
.sp-heading p{margin:0!important;padding:0!important;font-size:11px!important;line-height:1.3!important}
:is(.st-key-sp_summary_panel,.st-key-sp_chart_product,.st-key-sp_chart_trends,.st-key-sp_returns,.st-key-sp_cancellations,.st-key-sp_movement,.st-key-sp_review,.st-key-sp_insights){padding:12px 13px!important;margin:0 0 12px!important;box-sizing:border-box!important;min-width:0!important}
:is(.st-key-sp_summary_panel,.st-key-sp_chart_product,.st-key-sp_chart_trends,.st-key-sp_returns,.st-key-sp_cancellations,.st-key-sp_movement,.st-key-sp_review,.st-key-sp_insights) > [data-testid="stVerticalBlock"]{gap:8px!important}
:is(.st-key-sp_summary_panel,.st-key-sp_chart_product,.st-key-sp_chart_trends,.st-key-sp_returns,.st-key-sp_cancellations,.st-key-sp_movement,.st-key-sp_review,.st-key-sp_insights) [data-testid="stElementContainer"]:has(> .sp-heading){margin:0!important}
.st-key-sp_summary_panel [data-testid="stHorizontalBlock"]{align-items:stretch!important;gap:8px!important}
.st-key-sp_summary_panel [data-testid="stColumn"]{min-width:0!important;display:flex!important}
.st-key-sp_summary_panel .sp-stat{height:100%!important;min-height:101px!important;width:100%!important;padding:10px 9px!important;display:flex!important;flex-direction:column!important;justify-content:flex-start!important}
.sp-stat-top{align-items:center!important;gap:7px!important;min-height:26px!important}
.sp-stat-label{font-size:10.5px!important;line-height:1.18!important}
.sp-stat-value{margin-top:5px!important;line-height:1.12!important;font-size:clamp(14px,1.35vw,20px)!important;white-space:normal!important}
.sp-stat-note{font-size:10px!important;line-height:1.2!important;margin:5px 0 0!important}
:is(.st-key-sp_returns,.st-key-sp_cancellations,.st-key-sp_movement,.st-key-sp_review) [data-testid="stHorizontalBlock"]{align-items:stretch!important}
:is(.st-key-sp_returns,.st-key-sp_cancellations,.st-key-sp_movement) .sp-mini{height:100%!important;min-height:59px!important;padding:9px 10px!important;gap:9px!important}
.sp-mini-label{line-height:1.15!important}
.sp-mini-value{line-height:1.12!important;margin-top:3px!important}
.st-key-sp_insights [data-testid="stHorizontalBlock"]{align-items:stretch!important}
.st-key-sp_insights .sp-insight{height:100%!important;min-height:77px!important;align-items:flex-start!important}
.sp-insight-label{margin:0 0 4px!important;line-height:1.2!important}
.sp-insight-value{line-height:1.28!important}
.st-key-sp_filter_panel{padding:12px 14px!important;margin-bottom:12px!important}
.st-key-sp_filter_panel > [data-testid="stVerticalBlock"]{gap:7px!important}
.sp-filter-head{margin:0!important;line-height:1.25!important}
.st-key-sp_filter_panel [data-testid="stHorizontalBlock"]{align-items:flex-end!important;gap:10px!important}
.st-key-sp_filter_panel [data-testid="stWidgetLabel"]{margin-bottom:3px!important}
.st-key-sp_filter_panel [data-testid="stWidgetLabel"] p{line-height:1.2!important}
.st-key-analytics_apply_filters button{display:flex!important;align-items:center!important;justify-content:center!important;gap:6px!important}
/* FORCE WHITE APPLY FILTERS ICON */
.st-key-analytics_apply_filters button [data-testid="stIconMaterial"],
.st-key-analytics_apply_filters button .stIconMaterial,
.st-key-analytics_apply_filters button span[class*="material"],
.st-key-analytics_apply_filters button span[class*="Icon"] {
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
}
.st-key-sp_review .st-key-sp_view_products button{min-height:36px!important}
@media(max-width:1000px){.st-key-sp_summary_panel .sp-stat{min-height:112px!important}.sp-stat-value{font-size:15px!important}}

/* RETURNS */
.st-key-sp_returns {
    padding-bottom: 30px !important;
}

/* CANCELLATIONS */
.st-key-sp_cancellations {
    padding-bottom: 30px !important;
}

/* PRODUCT MOVEMENT */
.st-key-sp_movement {
    padding-bottom: 30px !important;
}

/* UNDERPERFORMING PRODUCTS */
.st-key-sp_review {
    padding-bottom: 15px !important;
}

/* KEY BUSINESS INSIGHTS */
.st-key-sp_insights {
    padding-bottom: 30px !important;
}

/* SALES SUMMARY */
.st-key-sp_summary_panel {
    padding-bottom: 30px !important;
}

/* PRODUCT PERFORMANCE CHART */
.st-key-sp_chart_product {
    padding-bottom: 25px !important;
}

/* SALES TRENDS CHART */
.st-key-sp_chart_trends {
    padding-bottom: 25px !important;
}



/* Reference-aligned Sales Performance header and underperforming-products card. */
.sp-hero{margin-top:-6rem!important}
.st-key-sp_review{position:relative!important;overflow:hidden!important;min-height:185px!important;background:linear-gradient(120deg,#fff 35%,#fff8eb 100%)!important;border:1px solid #e9a022!important;border-radius:17px!important;box-shadow:0 5px 18px #7c4b1115!important;padding:16px 18px!important}
.st-key-sp_review .sp-heading{position:relative;z-index:1;max-width:76%}
.st-key-sp_review .sp-heading-icon{width:48px!important;flex:0 0 48px!important;height:48px;background:linear-gradient(145deg,#fff8e9,#ffedc7);border-radius:12px;place-items:center!important;color:#d89500!important}
.st-key-sp_review .sp-heading-icon svg{width:30px;height:30px}
.st-key-sp_review .sp-heading h3{font-size:17px!important;color:#0b1d42!important}
.st-key-sp_review .sp-heading p{font-size:12px!important;line-height:1.4!important}
.sp-review-art{position:absolute;right:8px;bottom:2px;opacity:.98;pointer-events:none}
.st-key-sp_review .st-key-sp_view_products button{position:relative;z-index:1;background:linear-gradient(180deg,#edae1b,#bf7b00)!important;border:0!important;border-radius:12px!important;min-width:175px!important;min-height:45px!important;box-shadow:0 4px 12px #b7782036!important;transition:transform .2s,filter .2s!important}
.st-key-sp_review .st-key-sp_view_products button:hover{transform:translateY(-2px);filter:brightness(1.04)}
/* V2: precise card alignment; no changes to data or interaction behavior. */
.st-key-sp_review{min-height:205px!important;padding:17px 18px 16px!important;isolation:isolate}
.st-key-sp_review > [data-testid="stVerticalBlock"]{position:relative!important;gap:12px!important;min-height:170px!important}
.st-key-sp_review .sp-heading{display:grid!important;grid-template-columns:64px minmax(0,1fr)!important;column-gap:13px!important;align-items:start!important;width:100%!important;max-width:none!important;margin:0!important;position:relative!important;z-index:2!important}
.st-key-sp_review .sp-heading-icon{width:64px!important;height:64px!important;display:grid!important;place-items:center!important;padding:0!important;border-radius:14px!important}
.st-key-sp_review .sp-heading-icon svg{width:35px!important;height:35px!important}
.st-key-sp_review .sp-heading-copy{min-width:0!important;width:100%!important}
.st-key-sp_review .sp-heading h3{font-size:18px!important;line-height:1.24!important;letter-spacing:-.25px!important;max-width:none!important}
.st-key-sp_review .sp-heading p{font-size:12.5px!important;line-height:1.42!important;max-width:470px!important;margin-top:5px!important}
.st-key-sp_review [data-testid="stElementContainer"]:has(.sp-review-art){position:absolute!important;right:0!important;bottom:0!important;width:200px!important;height:140px!important;margin:0!important;z-index:0!important;pointer-events:none!important}
.st-key-sp_review .sp-review-art{position:absolute!important;right:-4px!important;bottom:-5px!important;width:190px!important;height:140px!important;display:flex!important;align-items:flex-end!important;justify-content:flex-end!important}
.st-key-sp_review .sp-review-art svg{width:190px!important;height:175px!important;max-width:none!important;display:block!important}
.st-key-sp_review [data-testid="stElementContainer"]:has(.st-key-sp_view_products){position:relative!important;z-index:3!important;width:max-content!important;max-width:100%!important;margin-top:7px!important}
.st-key-sp_review .st-key-sp_view_products{width:max-content!important;max-width:100%!important;position:relative!important;z-index:3!important}
.st-key-sp_review .st-key-sp_view_products button{width:220px!important;max-width:100%!important;height:51px!important;min-height:51px!important;border-radius:13px!important;font-size:15px!important;font-weight:750!important}
.st-key-sp_review .st-key-sp_view_products button p{font-size:15px!important;font-weight:750!important}
@media(max-width:1200px){.st-key-sp_review .sp-heading{grid-template-columns:54px minmax(0,1fr)!important;column-gap:10px!important}.st-key-sp_review .sp-heading-icon{width:54px!important;height:54px!important}.st-key-sp_review .sp-heading h3{font-size:16px!important}.st-key-sp_review .sp-heading p{max-width:340px!important}.st-key-sp_review .sp-review-art{opacity:.8!important}.st-key-sp_review .st-key-sp_view_products button{width:190px!important}}
@media(max-width:650px){.st-key-sp_review{min-height:220px!important}.st-key-sp_review .sp-heading p{max-width:100%!important}.st-key-sp_review [data-testid="stElementContainer"]:has(.sp-review-art){opacity:.35!important}.st-key-sp_review .st-key-sp_view_products button{width:185px!important}}

/* V3: compact review card sized to match adjacent Product Movement card. */
.st-key-sp_review{
  min-height:0!important;height:100%!important;
  padding:12px 13px!important;border-radius:13px!important;
}
.st-key-sp_review > [data-testid="stVerticalBlock"]{
  min-height:0!important;height:100%!important;
  gap:9px!important;align-content:start!important;
}
.st-key-sp_review .sp-heading{
  grid-template-columns:42px minmax(0,1fr)!important;
  column-gap:9px!important;max-width:100%!important;
  width:100%!important;align-items:start!important;
}
.st-key-sp_review .sp-heading-icon{
  width:42px!important;height:42px!important;
  border-radius:10px!important;padding:0!important;
}
.st-key-sp_review .sp-heading-icon svg{width:25px!important;height:25px!important}
.st-key-sp_review .sp-heading h3{
  font-size:16px!important;line-height:1.2!important;
  letter-spacing:0!important;font-weight:800!important;
}
.st-key-sp_review .sp-heading p{
  font-size:11px!important;line-height:1.3!important;
  margin-top:2px!important;max-width:calc(100% - 105px)!important;
}
.st-key-sp_review [data-testid="stElementContainer"]:has(.sp-review-art){
  right:0!important;bottom:0!important;
  width:148px!important;height:113px!important;
}
.st-key-sp_review .sp-review-art{
  right:-5px!important;bottom:-5px!important;
  width:145px!important;height:110px!important;
}
.st-key-sp_review .sp-review-art svg{
  width:145px!important;height:133px!important;
}
.st-key-sp_review [data-testid="stElementContainer"]:has(.st-key-sp_view_products){
  margin-top:12px!important;margin-left:9px!important;
  width:max-content!important;max-width:calc(100% - 155px)!important;
}
.st-key-sp_review .st-key-sp_view_products button{
  width:175px!important;min-width:0!important;
  height:40px!important;min-height:40px!important;
  padding:8px 12px!important;border-radius:11px!important;
  font-size:12px!important;
}
.st-key-sp_review .st-key-sp_view_products button p{
  font-size:12px!important;line-height:1.2!important;
}
@media(max-width:1200px){
  .st-key-sp_review .sp-heading{grid-template-columns:39px minmax(0,1fr)!important}
  .st-key-sp_review .sp-heading-icon{width:39px!important;height:39px!important}
  .st-key-sp_review .sp-heading h3{font-size:15px!important}
  .st-key-sp_review .sp-heading p{max-width:calc(100% - 95px)!important}
  .st-key-sp_review .sp-review-art{width:125px!important;height:100px!important}
  .st-key-sp_review .sp-review-art svg{width:125px!important;height:115px!important}
  .st-key-sp_review .st-key-sp_view_products button{width:158px!important}
}
@media(max-width:650px){
  .st-key-sp_review{min-height:160px!important;height:auto!important}
  .st-key-sp_review .sp-heading p{max-width:calc(100% - 65px)!important}
  .st-key-sp_review [data-testid="stElementContainer"]:has(.sp-review-art){opacity:.5!important}
  .st-key-sp_review [data-testid="stElementContainer"]:has(.st-key-sp_view_products){max-width:calc(100% - 100px)!important}
}

/* V4: Match the height of the two adjacent movement/review cards. */
.st-key-sp_movement,.st-key-sp_review{
  min-height:185px!important;
  height:185px!important;
  box-sizing:border-box!important;
  margin-bottom:12px!important;
}
.st-key-sp_movement{padding:12px 13px!important}
.st-key-sp_review{
  padding:12px 13px!important;
  overflow:hidden!important;
}
.st-key-sp_review > [data-testid="stVerticalBlock"]{
  min-height:0!important;height:100%!important;
  gap:10px!important;
}
.st-key-sp_review .sp-heading{
  grid-template-columns:40px minmax(0,1fr)!important;
  column-gap:9px!important;
}
.st-key-sp_review .sp-heading-icon{
  width:40px!important;height:40px!important;
  border-radius:10px!important;
}
.st-key-sp_review .sp-heading-icon svg{width:23px!important;height:23px!important}
.st-key-sp_review .sp-heading h3{font-size:16px!important;line-height:1.2!important}
.st-key-sp_review .sp-heading p{font-size:11px!important;line-height:1.3!important;max-width:calc(100% - 125px)!important}
.st-key-sp_review [data-testid="stElementContainer"]:has(.sp-review-art){
  right:0!important;bottom:0!important;
  width:125px!important;height:99px!important;
}
.st-key-sp_review .sp-review-art{
  right:0!important;bottom:-3px!important;
  width:125px!important;height:98px!important;
}
.st-key-sp_review .sp-review-art svg{
  width:125px!important;height:113px!important;
}
.st-key-sp_review [data-testid="stElementContainer"]:has(.st-key-sp_view_products){
  margin-top:16px!important;margin-left:11px!important;
  max-width:calc(100% - 130px)!important;
}
.st-key-sp_review .st-key-sp_view_products button{
  width:172px!important;height:39px!important;
  min-height:39px!important;min-width:0!important;
  padding:7px 12px!important;
  border-radius:11px!important;
}
.st-key-sp_review .st-key-sp_view_products button p{font-size:12px!important}
@media(max-width:1050px){
  .st-key-sp_movement,.st-key-sp_review{height:auto!important;min-height:185px!important}
  .st-key-sp_review .sp-heading p{max-width:calc(100% - 85px)!important}
}
@media(max-width:650px){
  .st-key-sp_movement,.st-key-sp_review{height:auto!important;min-height:180px!important}
  .st-key-sp_review [data-testid="stElementContainer"]:has(.sp-review-art){opacity:.55!important}
}

/* V5: eliminate empty card bottoms; align both cards with compact upper-row cards. */
.st-key-sp_movement,.st-key-sp_review{
  height:156px!important;min-height:156px!important;max-height:156px!important;
  padding:11px 13px 10px!important;margin-bottom:12px!important;
  box-sizing:border-box!important;overflow:hidden!important;
}
.st-key-sp_movement > [data-testid="stVerticalBlock"],
.st-key-sp_review > [data-testid="stVerticalBlock"]{
  min-height:0!important;height:auto!important;gap:7px!important;
}
.st-key-sp_movement .sp-heading{margin-bottom:2px!important}
.st-key-sp_movement .sp-mini{min-height:56px!important;padding:7px 9px!important}
.st-key-sp_review .sp-heading{margin-bottom:0!important}
.st-key-sp_review .sp-heading p{line-height:1.25!important}
.st-key-sp_review [data-testid="stElementContainer"]:has(.st-key-sp_view_products){
  margin-top:21px!important;margin-left:10px!important;
}
.st-key-sp_review .st-key-sp_view_products button{
  height:38px!important;min-height:38px!important;width:172px!important;
}
.st-key-sp_review [data-testid="stElementContainer"]:has(.sp-review-art){
  bottom:0!important;height:95px!important;width:125px!important;
}
.st-key-sp_review .sp-review-art{bottom:-2px!important;height:95px!important}
@media(max-width:1100px){
  .st-key-sp_movement,.st-key-sp_review{height:auto!important;min-height:156px!important;max-height:none!important;overflow:visible!important}
}
@media(max-width:650px){
  .st-key-sp_review [data-testid="stElementContainer"]:has(.st-key-sp_view_products){margin-top:16px!important}
}

/* V6: tighter shared card bottom edge; lower action button toward the illustration. */
.st-key-sp_movement,.st-key-sp_review{
  height:140px!important;min-height:135px!important;max-height:140px!important;
  padding-bottom:5px!important;
}

/* V6: tighter shared card bottom edge; lower action button toward the illustration. */
.st-key-sp_movement,.st-key-sp_review{
  height:140px!important;
  min-height:135px!important;
  max-height:140px!important;
  padding-bottom:4px!important;
}

/* MOVE VIEW PRODUCTS BUTTON DOWN */
.st-key-sp_review .st-key-sp_view_products button {
  transform: translateY(15px) !important;
}
.st-key-sp_review [data-testid="stElementContainer"]:has(.st-key-sp_view_products){
  margin-top:45px!important;
}
.st-key-sp_review [data-testid="stElementContainer"]:has(.sp-review-art){
  bottom:0!important;
}
@media(max-width:1100px){
  .st-key-sp_movement,.st-key-sp_review{height:auto!important;min-height:140px!important;max-height:none!important;overflow:visible!important}
}
@media(max-width:650px){
  .st-key-sp_review [data-testid="stElementContainer"]:has(.st-key-sp_view_products){margin-top:18px!important}
}

/* Streamlit native dialog restyled as a right-hand overlay; all controls remain native. */
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{position:fixed!important;right:0!important;top:59px!important;bottom:0!important;left:auto!important;transform:none!important;margin:0!important;width:min(960px,82vw)!important;max-width:none!important;height:calc(100dvh - 59px)!important;max-height:none!important;overflow-y:auto!important;border-radius:25px 0 0 0!important;padding:24px!important;background:linear-gradient(130deg,#fff,#fffdfa)!important;box-shadow:-15px 0 42px #1723412b!important;animation:sp-slide-in .25s ease-out}
@keyframes sp-slide-in{from{translate:100% 0;opacity:.5}to{translate:0 0;opacity:1}}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stDialogHeader"]{display:none!important}
[data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"]{border:1px solid #eedcc3!important;border-radius:19px!important;background:#fffdfb!important;max-width:620px!important;box-shadow:0 12px 40px #29201430!important}
[data-testid="stDialog"]:has(.sp-rec-marker) [data-testid="stDialogHeader"]{display:none!important}
.sp-drawer-title{display:flex;align-items:flex-start;gap:14px;margin:0 0 18px}
.sp-drawer-title>span{color:#dc9200;flex:0 0 38px}
.sp-drawer-title h2{font-size:20px!important;line-height:1.2!important;font-weight:800!important;color:#0b1d42!important;margin:0!important}
.sp-drawer-title p{font-size:12px!important;color:#58677f!important;margin:4px 0 0!important}
.sp-drawer-summary{display:flex;align-items:center;gap:12px;padding:13px 17px;margin:15px 0 16px;border-radius:12px;background:linear-gradient(110deg,#fff8e9,#ffefcf);color:#cc8500}
.sp-drawer-summary strong{color:#0b1d42;font-size:15px}
.sp-review-table-head{display:grid;grid-template-columns:2.3fr 1.15fr 1.3fr 1.5fr;gap:10px;padding:13px 12px;border-radius:12px 12px 0 0;background:#edf4f8;color:#0b1d42;font-size:12px;font-weight:750}
.sp-review-product{display:flex;align-items:center;gap:9px;min-width:0;padding:9px 0}
.sp-review-product strong{display:block;color:#0b1d42;font-size:12px;line-height:1.35;overflow-wrap:anywhere}
.sp-review-product small{display:block;color:#66758b;font-size:10px}
.sp-review-placeholder{width:39px;height:39px;flex:0 0 39px;border-radius:9px;display:grid;place-items:center;background:#fff5df;color:#d68c06}
.sp-review-pill{display:inline-block;padding:6px 9px;border-radius:20px;font-size:11px;font-weight:700;white-space:normal}
.sp-review-pill.red{background:#fde8e8;color:#b42335}.sp-review-pill.amber{background:#fff2d8;color:#ad6c00}.sp-review-pill.neutral{background:#eef1f5;color:#566175}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-review-product){border-bottom:1px solid #edf0f3;padding:4px 7px}
[data-testid="stDialog"]:has(.sp-drawer-marker) button{border-radius:10px}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stButton"] button[kind="secondary"]{font-size:12px}
.sp-review-page{text-align:center;font-size:12px;color:#65718a;padding:12px}.sp-review-page strong{color:#bf7b00}
.sp-rec-head{display:flex;align-items:center;gap:12px;margin:6px 0 15px}
.sp-rec-symbol{flex:0 0 165px;order:2}.sp-rec-text{flex:1;min-width:0}
.sp-rec-pill{display:inline-block;border-radius:20px;background:#fff1d3;color:#a66000;font-size:11px;font-weight:700;padding:5px 12px;margin-bottom:8px}
.sp-rec-text h2{font-size:23px!important;color:#0b1d42!important;margin:0 0 7px!important}.sp-rec-text p{font-size:12px!important;line-height:1.5!important;color:#263552!important;margin:0!important}
.sp-rec-todo{border:1px solid #f1e2c8;border-radius:13px;padding:17px 18px;background:linear-gradient(125deg,#fff9ef,#fffdfa);margin:12px 0 18px}
.sp-rec-todo>strong{display:block;color:#9d5900;font-size:15px;margin-bottom:11px}
.sp-rec-step{display:flex;align-items:flex-start;gap:11px;font-size:12px;line-height:1.45;color:#132442;margin:10px 0}
.sp-rec-step span{flex:0 0 17px;width:17px;height:17px;display:grid;place-items:center;background:#e5a11b;color:#fff;border-radius:50%;font-size:11px}
[data-testid="stDialog"]:has(.sp-rec-marker) button[kind="primary"]{background:linear-gradient(180deg,#eeb02b,#bf7c00)!important;border:0!important;color:#fff!important}
@media(max-width:900px){[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{width:100vw!important;top:55px!important;height:calc(100dvh - 55px)!important;border-radius:14px 14px 0 0!important;padding:15px!important}.sp-hero{margin-top:-2rem!important}}
@media(max-width:600px){.sp-review-table-head{font-size:10px;gap:4px}.sp-review-product strong,.sp-review-pill{font-size:10px}.sp-rec-symbol{flex-basis:115px}.sp-rec-symbol svg{width:110px;height:auto}}


/* V7: Reference-matched compact product drawer, without altering analytics. */
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{
 width:min(700px,43vw)!important;max-width:none!important;top:46px!important;
 height:calc(100dvh - 46px)!important;padding:18px 18px 22px!important;
 border-radius:18px 0 0 0!important;background:#fff!important;
 box-shadow:-12px 0 35px #17234124!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stDialogHeader"]{display:none!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] > div:first-child{padding-top:0!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stVerticalBlock"]{gap:9px!important}
.sp-drawer-title{gap:10px!important;margin:0 0 10px!important;align-items:center!important}
.sp-drawer-title>span{flex:0 0 31px!important}
.sp-drawer-title>span svg{width:29px!important;height:29px!important}
.sp-drawer-title h2{font-size:16px!important;line-height:1.25!important;letter-spacing:-.2px!important}
.sp-drawer-title p{font-size:10.5px!important;line-height:1.3!important;margin:3px 0 0!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_drawer_close button,
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_drawer_close button:hover{border:0!important;box-shadow:none!important;background:transparent!important;font-size:19px!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.st-key-sp_review_search){align-items:center!important;gap:8px!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stTextInput"] input,
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stSelectbox"] [data-baseweb="select"]{font-size:11px!important;min-height:35px!important;background:#fff!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_search [data-baseweb="input"]{padding-left:29px!important;background:#fff!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_search{position:relative!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_search:before{content:"⌕";position:absolute;left:11px;top:6px;z-index:2;font-size:23px;color:#8190a4;pointer-events:none}
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_concern,
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_action_filter{position:relative!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_concern:before{content:"⚲";position:absolute;left:9px;top:9px;z-index:2;font-size:14px;color:#a46a09;pointer-events:none}
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_action_filter:before{content:"◇";position:absolute;left:9px;top:7px;z-index:2;font-size:19px;color:#a46a09;pointer-events:none}
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_concern [data-baseweb="select"]>div,
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_action_filter [data-baseweb="select"]>div{padding-left:22px!important}
.sp-drawer-summary{position:relative!important;overflow:hidden!important;min-height:52px!important;margin:8px 0 12px!important;padding:11px 13px!important;gap:10px!important;background:linear-gradient(95deg,#fff8e8,#fff1d2)!important}
.sp-drawer-summary>svg:not(.sp-summary-waves){position:relative;z-index:1;width:23px;height:23px}
.sp-drawer-summary strong{position:relative;z-index:1;font-size:12px!important}
.sp-drawer-summary strong em{font-style:normal;font-size:18px;color:#b76c00;margin-right:3px}
.sp-summary-waves{position:absolute;right:0;bottom:0;width:38%;height:100%;pointer-events:none;opacity:.9}
.sp-review-table-head{grid-template-columns:2.3fr 1.15fr 1.3fr 1.5fr!important;gap:7px!important;padding:11px 9px!important;border-radius:10px 10px 0 0!important;font-size:10px!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-review-product){gap:7px!important;padding:3px 4px!important;align-items:center!important}
.sp-review-product{gap:7px!important;padding:5px 0!important}
.sp-review-placeholder{width:34px!important;height:34px!important;flex-basis:34px!important;border-radius:8px!important}
.sp-review-product strong{font-size:10px!important;line-height:1.28!important}
.sp-review-product small{font-size:9px!important}
.sp-review-pill{display:inline-flex!important;align-items:center!important;gap:4px!important;padding:5px 7px!important;font-size:9px!important;line-height:1.2!important;white-space:nowrap!important}
.sp-pill-icon{flex-shrink:0;width:13px;height:13px}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-review-product) button{min-height:29px!important;height:auto!important;padding:5px 5px!important;border:1px solid #e8c895!important;background:#fffdfa!important;color:#965800!important;border-radius:8px!important;font-size:10px!important;font-weight:700!important;white-space:normal!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-review-product) button:hover{background:#fff2d8!important;border-color:#cf901e!important}
[data-testid="stDialog"]:has(.sp-drawer-marker)  .st-key-sp_review_pagination [data-testid="stHorizontalBlock"]{max-width:310px!important;margin:15px auto 0!important;gap:5px!important}
[data-testid="stDialog"]:has(.sp-drawer-marker)  .st-key-sp_review_pagination [data-testid="stHorizontalBlock"] button{height:31px!important;min-height:31px!important;padding:2px!important;border-radius:7px!important;font-size:11px!important}
[data-testid="stDialog"]:has(.sp-drawer-marker)  .st-key-sp_review_pagination [data-testid="stHorizontalBlock"] button[kind="primary"]{background:linear-gradient(180deg,#f0b32d,#c48608)!important;border-color:#c48608!important;color:white!important}
@media(max-width:1150px){[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{width:min(720px,65vw)!important}}
@media(max-width:760px){[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{width:100vw!important;top:50px!important;height:calc(100dvh - 50px)!important;padding:13px!important}.sp-review-pill{white-space:normal!important}}


/* V8 — eliminate Streamlit's duplicate dialog title, preserve the custom title. */
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stDialogHeader"],
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stDialogTitle"],
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] > header,
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] > div > header,
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] > div:first-child:has(> h2),
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] > div:first-child:has(> [data-testid="stDialogTitle"]){display:none!important;height:0!important;min-height:0!important;padding:0!important;margin:0!important}
/* Some Streamlit versions use a title heading in the dialog's first direct container. */
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] > div:first-child > h2,
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] > div:first-child > div > h2:not(.sp-drawer-title h2){display:none!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{padding:14px 15px 20px!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title{margin:0!important;gap:10px!important;align-items:flex-start!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title>span{flex:0 0 32px!important;margin-top:0!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title h2{font-size:15px!important;font-weight:800!important;line-height:1.2!important;margin:0!important;color:#102348!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title p{font-size:10px!important;line-height:1.3!important;margin:3px 0 0!important;color:#54647c!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-drawer-title){align-items:flex-start!important;margin:0 0 10px!important;gap:4px!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-drawer-title) [data-testid="stColumn"]:last-child{flex:0 0 28px!important;width:28px!important;min-width:28px!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_drawer_close button{min-height:26px!important;height:26px!important;width:26px!important;padding:0!important}
/* A single four-column grid shared by the header and each Streamlit table row. */
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-review-table-head{display:grid!important;grid-template-columns:minmax(0,2.05fr) minmax(0,1.22fr) minmax(0,1.25fr) minmax(0,1.28fr)!important;column-gap:8px!important;padding:9px 8px!important;align-items:center!important;font-size:10px!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-review-product){display:grid!important;grid-template-columns:minmax(0,2.05fr) minmax(0,1.22fr) minmax(0,1.25fr) minmax(0,1.28fr)!important;column-gap:8px!important;align-items:center!important;min-height:54px!important;padding:4px 8px!important;margin:0!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-review-product)>[data-testid="stColumn"]{width:100%!important;min-width:0!important;flex:none!important;padding:0!important;margin:0!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-review-product)>[data-testid="stColumn"]>[data-testid="stVerticalBlock"]{gap:0!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-review-product{display:flex!important;align-items:center!important;gap:7px!important;padding:0!important;min-width:0!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-review-placeholder{width:33px!important;height:33px!important;flex:0 0 33px!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-review-product>div{min-width:0!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-review-product strong{font-size:10px!important;line-height:1.25!important;overflow-wrap:anywhere!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-review-pill{font-size:9px!important;padding:5px 6px!important;gap:3px!important;max-width:100%!important;white-space:normal!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-pill-icon{width:12px!important;height:12px!important;flex:0 0 12px!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-review-product) button{width:100%!important;min-height:30px!important;padding:5px 3px!important;white-space:nowrap!important;font-size:9px!important;border-radius:9px!important}
@media(max-width:760px){[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{padding:12px 9px!important}[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-review-table-head,[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-review-product){column-gap:4px!important;padding-left:4px!important;padding-right:4px!important}}


/* V9: single native dialog heading (blank in Python), compact reference alignment. */
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{
  width:min(850px,76vw)!important;
  padding:16px 17px 22px!important;
  border-radius:21px 0 0 0!important;
}
/* Streamlit versions vary in their native dialog header structure. */
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] [data-testid="stDialogHeader"],
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] [data-testid="stDialogTitle"],
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] [data-testid="stDialogHeaderContainer"]{
  display:none!important;height:0!important;min-height:0!important;margin:0!important;padding:0!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] > div:first-child:has(> h2){display:none!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] > div:first-child:has(> div > h2):not(:has(.sp-drawer-marker)){display:none!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title{
  display:grid!important;grid-template-columns:34px minmax(0,1fr)!important;
  align-items:start!important;column-gap:10px!important;margin:0!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title>span{width:30px!important;flex:none!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title>span svg{width:30px!important;height:30px!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title h2{
  font-size:16px!important;line-height:1.18!important;letter-spacing:-.25px!important;margin:0!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title p{
  font-size:10.5px!important;line-height:1.35!important;margin:3px 0 0!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-drawer-title){
  align-items:start!important;gap:7px!important;margin-bottom:13px!important;
}
/* Header and rows share the exact same grid tracks, padding and gap. */
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-review-table-head,
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-review-product){
  grid-template-columns:minmax(0,2.15fr) minmax(0,1.22fr) minmax(0,1.20fr) minmax(0,1.23fr)!important;
  column-gap:7px!important;padding-left:9px!important;padding-right:9px!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-review-table-head{
  min-height:34px!important;padding-top:8px!important;padding-bottom:8px!important;
  font-size:10px!important;line-height:1.1!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-review-product){
  min-height:57px!important;padding-top:4px!important;padding-bottom:4px!important;
  border-bottom:1px solid #e9edf1!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-review-product{gap:7px!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-review-product strong{font-size:10px!important;line-height:1.23!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-review-product small{font-size:9px!important;line-height:1.2!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-review-pill{
  display:inline-flex!important;align-items:center!important;justify-content:flex-start!important;
  width:max-content!important;max-width:100%!important;min-height:22px!important;
  padding:4px 6px!important;font-size:9px!important;line-height:1.1!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-review-product) button{
  width:100%!important;min-height:30px!important;height:30px!important;
  font-size:10px!important;padding:4px 5px!important;border-radius:9px!important;
  border:1px solid #e9c58c!important;background:#fffdfa!important;color:#965800!important;
  white-space:nowrap!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-review-product) button:hover{
  background:#fff2db!important;border-color:#d69a32!important;
}
@media(max-width:760px){
  [data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{width:100vw!important;padding:12px 10px!important}
  [data-testid="stDialog"]:has(.sp-drawer-marker) .sp-review-table-head,
  [data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-review-product){column-gap:4px!important;padding-left:4px!important;padding-right:4px!important}
}


/* V11: no decorative icon in Concern filter; use native dropdown chevron. */
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_concern::before{
  content:none!important;display:none!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_concern [data-baseweb="select"]>div{
  padding-left:10px!important;
}
/* V10: remove requested decorative icons and align drawer header to Sales Performance hero. */
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_search::before,
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_action_filter::before{content:none!important;display:none!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_search [data-baseweb="input"]{padding-left:10px!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_action_filter [data-baseweb="select"]>div{padding-left:9px!important}
/* V14: slightly smaller drawer heading and flag, retaining hero-aligned spacing. */
/* V15: remove the excessive blank space ABOVE the custom drawer header.
   Move the entire header row up in document flow, not just its text. */
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-drawer-title){
  margin-top:-58px!important;
}
@media(max-width:760px){
  [data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-drawer-title){
    margin-top:-35px!important;
  }
}

[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stHorizontalBlock"]:has(.sp-drawer-title){
  align-items:center!important;gap:12px!important;margin:0 0 12px!important;margin-top:-58px!important;
  min-height:76px!important;padding:0!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title{
  display:flex!important;align-items:center!important;gap:1.15rem!important;
  min-height:76px!important;margin:0!important;padding:0!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title>span{
  display:flex!important;align-items:center!important;justify-content:center!important;
  width:56px!important;height:56px!important;flex:0 0 56px!important;
  border-radius:14px!important;background:linear-gradient(145deg,#fff7e4,#ffe9b8)!important;
  color:#d99712!important;margin:0!important;padding:0!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title>span svg{width:30px!important;height:30px!important}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title .sp-hero-copy{
  display:flex!important;flex-direction:column!important;justify-content:center!important;
  gap:4px!important;min-width:0!important;margin:0!important;padding:0!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title .sp-hero-copy h2{
  margin:0!important;padding:0!important;font-size:1.65rem!important;font-weight:800!important;
  letter-spacing:-.02em!important;line-height:1.18!important;color:#162033!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title .sp-hero-copy p{
  margin:0!important;padding:0!important;font-size:.84rem!important;
  font-weight:450!important;line-height:1.4!important;color:#4a5568!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_drawer_close button{align-self:center!important}
@media(max-width:760px){
  [data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title{gap:12px!important;min-height:68px!important}
  [data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title>span{width:48px!important;height:48px!important;flex-basis:48px!important}
  [data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title>span svg{width:26px!important;height:26px!important}
  [data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title .sp-hero-copy h2{font-size:1.4rem!important}
  [data-testid="stDialog"]:has(.sp-drawer-marker) .sp-drawer-title .sp-hero-copy p{font-size:.8rem!important}
}
/* V17: narrower desktop drawer; preserve flush top/bottom viewport alignment. */
@media(min-width:1151px){
  [data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{
    width:min(850px,55vw)!important;
    max-width:min(850px,55vw)!important;
  }
}
/* V16: drawer reaches the top and bottom edges of the viewport. */
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{
  top:0!important;
  bottom:0!important;
  height:100dvh!important;
  max-height:100dvh!important;
  border-radius:0!important;
}
@media(max-width:900px){
  [data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{
    top:0!important;height:100dvh!important;max-height:100dvh!important;
    border-radius:0!important;
  }
}

/* V19: recommendation modals match the warm dashboard action-card reference. */
[data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"]{
  width:min(540px,calc(100vw - 28px))!important;
  max-width:540px!important;
  min-width:0!important;
  height:auto!important;max-height:calc(100dvh - 34px)!important;
  overflow-y:auto!important;
  padding:24px 22px 22px!important;
  background:#fff!important;
  border:1px solid #ead8bd!important;
  border-radius:19px!important;
  box-shadow:0 12px 32px rgba(64,43,20,.19)!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) [data-testid="stDialogHeader"]{
  display:none!important;height:0!important;min-height:0!important;padding:0!important;margin:0!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"] > div:has(.sp-rec-marker){
  width:100%!important;max-width:100%!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) [data-testid="stVerticalBlock"]{
  gap:0!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-marker{display:none!important}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-head{
  display:grid!important;
  grid-template-columns:66px minmax(0,1fr) 142px!important;
  align-items:center!important;column-gap:12px!important;
  margin:0 0 15px!important;min-height:126px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-leading{
  width:66px;height:66px;display:grid;place-items:center;
  border-radius:50%;background:linear-gradient(145deg,#fff7e8,#fffdfa);
  color:#b96e04;align-self:center;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text{
  order:initial!important;min-width:0!important;align-self:center!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-pill{
  display:inline-flex!important;align-items:center!important;
  margin:0 0 10px!important;padding:6px 12px!important;
  border-radius:100px!important;background:#fff0d3!important;
  font-size:10.5px!important;line-height:1!important;font-weight:750!important;color:#9e5600!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text h2{
  font-size:23px!important;line-height:1.16!important;font-weight:800!important;
  margin:0 0 9px!important;letter-spacing:-.02em!important;color:#0b1c3d!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text p{
  font-size:12px!important;line-height:1.48!important;margin:0!important;color:#152644!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol{
  order:initial!important;flex:none!important;width:142px!important;
  align-self:end!important;justify-self:end!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol svg{
  display:block!important;width:142px!important;height:auto!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-todo{
  padding:16px 19px!important;margin:0 0 18px!important;
  border:1px solid #f1dfbf!important;border-radius:13px!important;
  background:linear-gradient(120deg,#fff9ee 0%,#fffdf9 85%)!important;
  min-height:190px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-todo>strong{
  display:block!important;font-size:15px!important;line-height:1.2!important;
  margin:0 0 13px!important;color:#9a5100!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-step{
  display:flex!important;align-items:flex-start!important;gap:10px!important;
  font-size:12px!important;line-height:1.4!important;margin:0 0 11px!important;color:#102144!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-step:last-child{margin-bottom:0!important}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-step span{
  flex:0 0 17px!important;width:17px!important;height:17px!important;
  background:#e7a018!important;color:#fff!important;border-radius:50%!important;
  font-size:11px!important;line-height:17px!important;text-align:center!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) [data-testid="stHorizontalBlock"]{
  width:min(360px,100%)!important;margin:0 auto!important;
  gap:12px!important;align-items:center!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) [data-testid="stHorizontalBlock"] button{
  height:44px!important;min-height:44px!important;border-radius:11px!important;
  font-size:13px!important;font-weight:700!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) [data-testid="stHorizontalBlock"] button[kind="secondary"]{
  background:#fff!important;border:1px solid #9a9a9a!important;color:#15223c!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) [data-testid="stHorizontalBlock"] button[kind="primary"]{
  background:linear-gradient(180deg,#d9980c,#bd7900)!important;
  border:1px solid #bd7900!important;color:#fff!important;
}
@media(max-width:550px){
 [data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"]{padding:17px 14px!important}
 [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-head{grid-template-columns:46px minmax(0,1fr) 86px!important;gap:7px!important}
 [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-leading{width:46px;height:46px}
 [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-leading svg{width:25px;height:25px}
 [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol{width:86px!important}
 [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol svg{width:86px!important}
 [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text h2{font-size:19px!important}
 [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text p{font-size:11px!important}
}

/* V20 — scoped dialog geometry refinements; preserve all page logic. */
/* Products drawer: narrower and vertically balance the list within the full-height panel. */
@media(min-width:1151px){
  [data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{
    width:min(790px,53vw)!important;max-width:min(790px,53vw)!important;
  }
}
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{
  box-sizing:border-box!important;padding-top:22px!important;padding-bottom:22px!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] > div:has(.sp-drawer-marker){
  min-height:100%!important;display:flex!important;flex-direction:column!important;justify-content:center!important;
}
/* Recommendation: one centered, compact surface, not a wide nested modal. */
[data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"]{
  position:relative!important;inset:auto!important;transform:none!important;
  margin:auto!important;width:min(570px,calc(100vw - 32px))!important;
  min-width:0!important;max-width:570px!important;
  height:auto!important;min-height:0!important;max-height:calc(100dvh - 36px)!important;
  padding:24px 24px 27px!important;box-sizing:border-box!important;
  border:1px solid #ead8bd!important;border-radius:18px!important;
  background:#fff!important;box-shadow:0 12px 32px rgba(64,43,20,.19)!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"] > div:has(.sp-rec-marker){
  border:0!important;box-shadow:none!important;background:transparent!important;
  width:100%!important;max-width:100%!important;padding:0!important;margin:0!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-head{
  grid-template-columns:64px minmax(0,1fr) 132px!important;
  column-gap:14px!important;min-height:126px!important;
  margin:0 0 19px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-leading{
  width:64px!important;height:64px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-pill{
  margin-bottom:8px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text h2{
  margin:0 0 8px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol,
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol svg{
  width:132px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-todo{
  min-height:0!important;margin:0 0 20px!important;padding:17px 19px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) [data-testid="stHorizontalBlock"]{
  margin:7px auto 0!important;
}
@media(max-width:600px){
  [data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"]{
    width:calc(100vw - 24px)!important;padding:18px 15px 20px!important;
  }
  [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-head{
    grid-template-columns:46px minmax(0,1fr) 82px!important;gap:8px!important;
  }
  [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-leading{width:46px!important;height:46px!important}
  [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol,
  [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol svg{width:82px!important}
  [data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] > div:has(.sp-drawer-marker){
    justify-content:flex-start!important;
  }
}

/* V22: ONLY the native dialog is a panel. No nested card and no full-height shell. */
[data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"]{
  position:relative!important;inset:auto!important;transform:none!important;
  display:block!important;align-self:center!important;
  box-sizing:border-box!important;
  width:min(650px,calc(100vw - 32px))!important;
  min-width:0!important;max-width:650px!important;
  height:fit-content!important;min-height:0!important;
  max-height:calc(100dvh - 36px)!important;
  margin:auto!important;padding:25px 28px 30px!important;
  overflow-y:auto!important;overflow-x:hidden!important;
  background:#fff!important;border:1px solid #ead8bd!important;
  border-radius:19px!important;box-shadow:0 14px 38px rgba(38,36,29,.18)!important;
}
/* Streamlit content wrappers must not become a second surface or stretch to viewport height. */
[data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"] > div,
[data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"] > div:has(.sp-rec-marker),
[data-testid="stDialog"]:has(.sp-rec-marker) [data-testid="stVerticalBlock"]{
  box-sizing:border-box!important;height:auto!important;min-height:0!important;
  max-height:none!important;background:transparent!important;
  border:0!important;border-radius:0!important;box-shadow:none!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"] > div:has(.sp-rec-marker){
  display:block!important;width:100%!important;max-width:100%!important;
  margin:0!important;padding:0!important;flex:none!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-head{
  grid-template-columns:52px minmax(0,1fr) 108px!important;
  column-gap:16px!important;align-items:center!important;
  min-height:108px!important;margin:0 0 19px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-leading{
  width:52px!important;height:52px!important;border-radius:12px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-leading svg{width:29px!important;height:29px!important}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text{
  display:flex!important;flex-direction:column!important;justify-content:center!important;
  gap:4px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-pill{
  width:max-content!important;margin:0 0 3px!important;
  padding:5px 10px!important;font-size:10px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text h2{
  margin:0!important;font-size:21px!important;line-height:1.2!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text p{
  margin:0!important;font-size:11.5px!important;line-height:1.45!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol,
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol svg{width:108px!important}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-todo{
  min-height:0!important;margin:0 0 18px!important;padding:17px 19px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) [data-testid="stHorizontalBlock"]{
  margin:16px auto 0!important;
}
@media(max-width:600px){
 [data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"]{
   width:calc(100vw - 24px)!important;padding:18px 16px 23px!important;
 }
 [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-head{
   grid-template-columns:44px minmax(0,1fr) 76px!important;gap:9px!important;
 }
 [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-leading{width:44px!important;height:44px!important}
 [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-leading svg{width:25px!important;height:25px!important}
 [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol,
 [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol svg{width:76px!important}
 [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text h2{font-size:19px!important}
}
/* V23: compact recommendation-only native shell and consistent header.
   Do not alter the separate large product drawer or other Streamlit dialogs. */
[data-testid="stDialog"]:has(.sp-rec-marker){
  background:transparent!important;border:0!important;
  box-shadow:none!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"]{
  box-sizing:border-box!important;
  width:min(610px,calc(100vw - 32px))!important;
  max-width:610px!important;min-width:0!important;
  height:fit-content!important;min-height:0!important;
  max-height:calc(100dvh - 32px)!important;
  margin:auto!important;padding:24px 26px 26px!important;
  background:#fff!important;border:1px solid #ead8bd!important;
  border-radius:18px!important;
  box-shadow:0 14px 36px rgba(40,34,25,.19)!important;
  overflow-x:hidden!important;overflow-y:auto!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-head{
  grid-template-columns:44px minmax(0,1fr) 100px!important;
  align-items:center!important;column-gap:14px!important;
  min-height:0!important;margin:0 0 18px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-leading{
  width:44px!important;height:44px!important;border-radius:12px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-leading svg{
  width:22px!important;height:22px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text{
  gap:2px!important;justify-content:center!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-pill{
  margin:0!important;font-size:10px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text h2{
  font-size:22px!important;line-height:1.2!important;margin:0!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text p{
  font-size:13px!important;line-height:1.45!important;margin:0!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol,
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol svg{
  width:100px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) [data-testid="stHorizontalBlock"]{
  margin:15px auto 0!important;
}
@media(max-width:600px){
  [data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"]{
    width:calc(100vw - 24px)!important;padding:18px 16px 22px!important;
  }
  [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-head{
    grid-template-columns:44px minmax(0,1fr) 68px!important;
    column-gap:9px!important;
  }
  [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol,
  [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-symbol svg{width:68px!important}
  [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text h2{font-size:19px!important}
  [data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text p{font-size:12px!important}
}
/* V25: direct, visible header spacing correction for both recommendation actions.
   Keep typography, icons and all other layout properties unchanged. */
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text{
  display:flex!important;
  flex-direction:column!important;
  justify-content:center!important;
  row-gap:0!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-pill{
  margin-top:0!important;
  margin-bottom:-7px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text h2{
  margin-top:0!important;
  margin-bottom:0!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) .sp-rec-text p{
  margin-top:-7px!important;
  margin-bottom:0!important;
}
/* V27: remove only the oversized Streamlit recommendation dialog shell.
   The existing compact [role="dialog"] is the sole visible white card. */
[data-testid="stDialog"]:has(.sp-rec-marker){
  background:rgba(14,24,41,.32)!important;
  border:0!important;border-radius:0!important;
  box-shadow:none!important;padding:0!important;
}
/* Streamlit's outer portal wrappers must never paint a second white panel. */
[data-testid="stDialog"]:has(.sp-rec-marker) > div:not([role="dialog"]),
[data-testid="stDialog"]:has(.sp-rec-marker) > div:not([role="dialog"]) > div:not([role="dialog"]){
  background:transparent!important;
  border:0!important;border-radius:0!important;
  box-shadow:none!important;padding:0!important;
}
/* Preserve the existing compact modal and center it in the viewport. */
[data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"]{
  position:relative!important;
  margin:auto!important;
  align-self:center!important;
  flex-shrink:0!important;
}
/* V28: center recommendation dialogs vertically and horizontally only.
   Keep the existing compact card dimensions and all inner spacing untouched. */
[data-testid="stDialog"]:has(.sp-rec-marker){
  display:flex!important;
  align-items:center!important;
  justify-content:center!important;
  min-height:100dvh!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"]{
  margin:auto!important;
  align-self:center!important;
  flex-shrink:0!important;
}
/* V32: reduce top inset further and add a little more bottom breathing room. */
[data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"]{
  padding-top:2px!important;
  padding-bottom:17px!important;
}
[data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"] > [data-testid="stDialogContent"],
[data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"] > div:has(.sp-rec-marker),
[data-testid="stDialog"]:has(.sp-rec-marker) [data-testid="stDialogContent"]{
  padding-top:0!important;
  padding-bottom:0!important;
  margin-top:0!important;
  margin-bottom:0!important;
}
@media(max-width:640px){
  [data-testid="stDialog"]:has(.sp-rec-marker) [role="dialog"]{
    padding-top:2px!important;
    padding-bottom:14px!important;
  }
}
/* V34 — Underperforming Products drawer only: equal edge spacing,
   keep the full-height drawer and anchor pagination at the bottom. */
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{
  padding-top:22px!important;
  padding-bottom:22px!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] > div:has(.sp-drawer-marker){
  justify-content:flex-start!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stVerticalBlock"]:has(.st-key-sp_review_pagination){
  display:flex!important;
  flex-direction:column!important;
  min-height:100%!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_pagination{
  margin-top:auto!important;
  padding-bottom:0!important;
}
@media(max-width:760px){
  [data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{
    padding-top:12px!important;
    padding-bottom:12px!important;
  }
}
/* V35 — place pagination at the bottom of the actual Streamlit drawer content
   rather than changing padding on the full-height outer shell. */
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"]{
  display:flex!important;
  flex-direction:column!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] > [data-testid="stDialogContent"],
[data-testid="stDialog"]:has(.sp-drawer-marker) [role="dialog"] > div:has(.sp-drawer-marker){
  flex:1 1 auto!important;
  min-height:0!important;
  display:flex!important;
  flex-direction:column!important;
  justify-content:flex-start!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) [data-testid="stVerticalBlock"]:has(.st-key-sp_review_pagination){
  flex:1 1 auto!important;
  min-height:100%!important;
  display:flex!important;
  flex-direction:column!important;
  justify-content:flex-start!important;
}
[data-testid="stDialog"]:has(.sp-drawer-marker) .st-key-sp_review_pagination{
  margin-top:50px!important;
  margin-bottom:0!important;
  padding-bottom:0!important;
}
</style>
<div class="sp-hero"><div class="sp-hero-icon"><svg width="29" height="29" viewBox="0 0 24 24" fill="white"><rect x="3" y="12" width="4" height="9" rx="1"/><rect x="10" y="8" width="4" height="13" rx="1"/><rect x="17" y="3" width="4" height="18" rx="1"/></svg></div><div class="sp-hero-copy"><h1>__sales_title__</h1><p>Analyze sales performance, product movement, and key business insights.</p></div></div>
""".replace("__sales_title__", coverage_title("Sales Performance", "This page shows sales and product performance across all categories.")),unsafe_allow_html=True)

with st.spinner("Preparing sales and product analytics..."):
    ensure_derived_outputs_for_active_dataset(
        include_forecast=False
    )


# ---------------------------------------------------------
# DATA AVAILABILITY CHECK
# ---------------------------------------------------------

if get_data_status() is not DataStatus.DATA_READY:
    empty_state(
        "No data available yet",
        "Upload and process a Shopee transaction file "
        "to view sales and product analytics.",
        "Data",
    )

    if primary_button(
        "Upload data",
        key="analytics_go_to_upload",
    ):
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
        "The processed dataset is present, but descriptive "
        "analytics could not be prepared for this session.",
        "Data",
    )

    if get_analytics_error_message():
        info_message(get_analytics_error_message())

    st.stop()


# ---------------------------------------------------------
# DATE RANGE, CATEGORY, AND PRODUCT FILTERS
transactions = get_prepared_transactions()
if not isinstance(transactions, pd.DataFrame) or not {"order_date", "final_category"}.issubset(transactions):
    info_message("Date and category filters are unavailable because cleaned transaction fields are missing.")
    st.stop()

filtered_transactions, coverage_end = sales_filters("sales", transactions, search=True, sales_status=True)
if coverage_end is None:
    st.stop()

# FILTERED ANALYTICS
# ---------------------------------------------------------

if filtered_transactions.empty:
    st.markdown(
        '<h2 class="section-title analytics-sales-summary-title">Sales Summary</h2>'
        '<p class="section-description">No transaction rows match the selected filters.</p>',
        unsafe_allow_html=True,
    )

    st.info(
        "Adjust or reset the filters to view analytics."
    )

    st.stop()


# Cache by the actual transaction frames and selected cutoff; no stale session-only shortcuts.
# This keeps the approved analytics logic unchanged while avoiding repeat calculations
# when the user navigates or opens controls with unchanged data and filters.
@st.cache_data(show_spinner=False, max_entries=8)
def _sp_cached_sales_view_keyed(cache_key: tuple, _all_transactions: pd.DataFrame, _selected_transactions: pd.DataFrame, cutoff):
    return build_sales_view(_all_transactions, _selected_transactions, cutoff)


@st.cache_data(show_spinner=False, max_entries=4)
def _sp_cached_sales_view(all_transactions: pd.DataFrame, selected_transactions: pd.DataFrame, cutoff):
    return build_sales_view(all_transactions, selected_transactions, cutoff)


def _sp_is_default_selection(transactions: pd.DataFrame) -> bool:
    applied = st.session_state.get("sales_display_filters")
    if st.session_state.get("sales_exact_product"):
        return False
    if not isinstance(applied, (list, tuple)) or len(applied) < 4:
        return False
    _, bounds, _, _ = _sales_filter_metadata(transactions)
    if bounds is None:
        return False
    period = tuple(applied[0]) if isinstance(applied[0], (tuple, list)) else applied[0]
    return (
        period == bounds
        and not list(applied[1] or [])
        and not str(applied[2] or "").strip()
        and applied[3] == "All"
    )


if _sp_is_default_selection(transactions) and analytics:
    filtered_analytics = analytics
else:
    _ds_id = st.session_state.get("active_dataset_id")
    _applied = st.session_state.get("sales_display_filters")
    _exact = st.session_state.get("sales_exact_product")
    if _ds_id and isinstance(_applied, (list, tuple)) and len(_applied) >= 4:
        _cache_key = (
            str(_ds_id),
            tuple(_applied[0]) if isinstance(_applied[0], (list, tuple)) else _applied[0],
            tuple(_applied[1] or []),
            str(_applied[2] or ""),
            str(_applied[3]),
            str(_exact or ""),
            len(transactions),
            len(filtered_transactions),
            str(coverage_end),
        )
        filtered_analytics = _sp_cached_sales_view_keyed(_cache_key, transactions, filtered_transactions, coverage_end)
    else:
        filtered_analytics = _sp_cached_sales_view(transactions, filtered_transactions, coverage_end)
window_label = movement_window(coverage_end)


# ---------------------------------------------------------
# REFERENCE-MATCHED SALES PERFORMANCE DISPLAY
# ---------------------------------------------------------
summary = filtered_analytics["sales_summary"].iloc[0]
performance = filtered_analytics.get("product_performance", pd.DataFrame())
movement = filtered_analytics.get("movement_classified")
from utils.sales_view import _variation_lookup
_sp_var_map = _variation_lookup(transactions) if isinstance(transactions, pd.DataFrame) else {}


def _sp_apply_variation_labels(frame: pd.DataFrame, var_map: dict[str, str]) -> pd.DataFrame:
    result = frame.copy()
    if var_map and "Product Key" in result:
        result["Variation"] = result["Product Key"].map(var_map).fillna("")
        result["Product"] = result["Product"].astype(str) + result["Variation"].map(lambda x: " / " + x if x else "")
    if "SKU" in result:
        result["SKU"] = result["SKU"].fillna("Not recorded")
    return result


labelled_performance = _sp_apply_variation_labels(performance, _sp_var_map)
labelled_movement = _sp_apply_variation_labels(movement, _sp_var_map) if movement is not None else pd.DataFrame()

with st.container(key="sp_summary_panel"):
    _sp_heading("briefcase", "Sales Summary", "Key sales, return, and order indicators for the selected period.")
    cards = [
        ("coins", "Gross Revenue", currency(summary["Gross Revenue"]), "Qualifying-order sales"),
        ("box", "Estimated Net Sales<br>(after Returned Units)", currency(summary["Net Revenue After Returns"]), "Sales after deducting returned units"),
        ("cart", "Qualifying Sales Units", number(summary["Gross Demand"]), "Qualifying sales units before returns"),
        ("return", "Return Rate", rate_label(summary["Return Quantity Rate"]), "Returned units / qualifying sales units"),
        ("cancel", "Cancellation Rate", percent(summary["Cancellation Order Rate"]), "Share of orders cancelled"),
    ]
    for col,(icon,label,value,note) in zip(st.columns(5,gap="small"),cards):
        with col: _sp_stat(icon,label,value,note)

with st.container(key="sp_chart_row"):
    product_col,trend_col = st.columns(2,gap="medium")
    with product_col:
        with st.container(key="sp_chart_product"):
            _sp_heading("trophy","Product Performance","Top products ranked by gross revenue.")
            if not render_product_performance(performance,height=265,transactions=transactions):
                info_message("Product performance data is unavailable for this dataset.")
    with trend_col:
        with st.container(key="sp_chart_trends"):
            _sp_heading("trend","Sales Trends","Monthly category trends using net revenue after returns.")
            if not render_sales_trend(filtered_analytics.get("sales_trends"),height=265):
                info_message("Sales trend data is unavailable for this dataset.")

return_col,cancel_col=st.columns(2,gap="medium")
with return_col:
    with st.container(key="sp_returns"):
        _sp_heading("return","Order Returns","Returns recorded in your Shopee sales export. (Separately uploaded return/refund request files are tracked under Data Upload.)")
        returns=filtered_analytics.get("return_indicators")
        if returns is not None and not returns.empty:
            row=returns.iloc[0]
            for col,(ico,label,val) in zip(st.columns(2,gap="small"),[("box","Returned Quantity",number(row["Returned Quantity"])),("percent","Return Order Rate",percent(row["Return Order Rate"]))]):
                with col:_sp_mini(ico,label,val)
        else: info_message("Return indicators are unavailable for this dataset.")
with cancel_col:
    with st.container(key="sp_cancellations"):
        _sp_heading("cancel","Order Cancellations","Cancelled orders and quantities from your Shopee sales export.")
        for col,(ico,label,val) in zip(st.columns(2,gap="small"),[("file","Cancelled Orders",number(summary["Cancelled Order Count"])),("box","Cancelled Quantity",number(summary["Cancelled Quantity"]))]):
            with col:_sp_mini(ico,label,val)

movement_col,review_col=st.columns((1.25,1),gap="medium")
with movement_col:
    with st.container(key="sp_movement"):
        _sp_heading("bars","Product Movement",f"Based on sales activity over the last 3 complete months ({window_label}). Products with consistent sales are your most reliable revenue sources.")
        if movement is not None and not movement.empty:
            counts=movement["Movement Classification"].value_counts(dropna=False)
            for col,(ico,label,key) in zip(st.columns(4,gap="small"),[("trend","Fast Moving","Fast Moving"),("return","Regular Moving","Regular Moving"),("hourglass","Slow Moving","Slow Moving"),("cancel","No Movement","No Movement")]):
                with col:_sp_mini(ico,label,number(counts.get(key,0)))
        else: info_message("Movement classifications are unavailable for this selection.")
with review_col:
    with st.container(key="sp_review"):
        _sp_heading("flag","Underperforming Products Requiring Attention","Products with low sales, slow movement, or no movement that may need inventory review or business attention.")
        review = filtered_analytics.get("products_for_review")
        _sp_review = _sp_review_data(_sp_apply_variation_labels(review, _sp_var_map) if review is not None else pd.DataFrame())
        _render_review_products(_sp_review)

with st.container(key="sp_insights"):
    _sp_heading("bulb","Key Business Insights","Actionable highlights based on your sales, return rates, and product movement.")
    insights=[]
    if performance is not None and not performance.empty and "Gross Revenue" in performance:
        row=labelled_performance.sort_values("Gross Revenue",ascending=False).iloc[0]
        insights.append(("trophy","Top Gross Revenue Product",escape(str(row.get("Product",row.get("SKU","Unavailable")))) + "<br>" + escape(currency(row["Gross Revenue"]))))
    by_category=filtered_analytics.get("return_indicators_by_category",pd.DataFrame())
    if by_category is not None and not by_category.empty and "Return Quantity Rate" in by_category:
        ranked=by_category.dropna(subset=["Return Quantity Rate"]).sort_values("Return Quantity Rate",ascending=False)
        if not ranked.empty:
            row=ranked.iloc[0]
            value=escape(str(row.get("Category","Unavailable")))+"<br>"+escape(rate_label(row["Return Quantity Rate"]))+" ("+escape(number(row.get("Returned Quantity")))+" / "+escape(number(row.get("Gross Demand")))+" units)"
            insights.append(("return","Highest Return Quantity Rate",value))
    if movement is not None and not movement.empty and "Movement Classification" in movement:
        fast=labelled_movement.loc[labelled_movement["Movement Classification"].eq("Fast Moving")]
        name_field="Product" if "Product" in fast else "SKU"
        names=", ".join(escape(x) for x in fast[name_field].dropna().astype(str).head(3)) if name_field in fast else ""
        insights.append(("bolt","Fast-Moving Products",names or "None classified"))
    if insights:
        for col,(ico,label,value) in zip(st.columns(len(insights),gap="small"),insights):
            with col:_sp_insight(ico,label,value)
    else: info_message("No key business insights are available for the filtered results.")

# Keep the review overlay open across reruns; search, filters and page persist.
if st.session_state.get("sp_show_review_products", False):
    (_sp_recommendation_dialog if st.session_state.get("sp_review_action") in _SP_ACTIONS else _sp_products_dialog)(_sp_review)
