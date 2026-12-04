"""Client-facing MCA product-priority page using approved results."""

from __future__ import annotations

import html
from urllib.parse import quote

import numpy as np
import pandas as pd
import streamlit as st
from utils.product_identity_display import identity_markup, IDENTITY_CSS, identity_parts
from utils.display_export import cached_public_csv
from utils.release_presentation import item_code_label, public_export, attach_verified_variation, display_product, record_code_verified
from utils.restock_guidance import before_restock, decision_guidance
from utils.icons import icon_svg
from utils.display_filters import (
    ALL_CATEGORIES, approved_categories, coverage_title, display_rows,
    filter_panel, saved_date, exact_product_filter,
    compact_filter_heading, compact_filter_styles, compact_assessment_dates,
)
from utils.priority_explanation import priority_reason
from utils.dataset_readiness import refund_dataset_status

from three_criterion_mca import CRITERIA as THREE_CRITERIA, RATE as THREE_RATE, SCENARIOS
from utils.components import empty_state, guard_protected_page, info_message, page_eyebrow, render_page_shell, section_header
from utils.state import (
    DataStatus,
    ensure_derived_outputs_for_active_dataset,
    get_analytics_results,
    get_data_status,
    get_forecast_error_message,
    get_forecast_results,
    get_inventory_crosswalk,
    get_mca_audit,
    get_mca_results,
    get_prepared_transactions,
    get_prescriptive_error_message,
    get_recommendation_results,
    get_risk_results,
)


PRIORITY_COLORS = {"High": "#B84F3F", "Medium": "#C99416", "Low": "#3D7A53"}


def _get_active_criteria_and_weights(mca: pd.DataFrame, audit: pd.DataFrame | None) -> tuple[tuple[str, ...], dict[str, float]]:
    return THREE_CRITERIA, SCENARIOS["equal_thirds"]



def _pf_icon(name: str, size: int = 30) -> str:
    """Consistent, scalable line icons used only by this page."""
    paths = {
        "list": '<path d="M9 6h13M9 12h13M9 18h13"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/>',
        "layers": '<path d="m12 2 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5"/><path d="m3 17 9 5 9-5"/>',
        "trophy": '<path d="M8 21h8M12 17v4M7 4h10v7a5 5 0 0 1-10 0V4Z"/><path d="M7 6H4v3a4 4 0 0 0 4 4M17 6h3v3a4 4 0 0 1-4 4"/>',
        "scale": '<path d="M12 3v18M5 21h14M4 7h16M7 7l-4 7h8L7 7ZM17 7l-4 7h8l-4-7Z"/><circle cx="12" cy="4" r="1"/>',
        "chart": '<path d="M3 21h18M6 17v-5h3v5M11 17V8h3v9M16 17V4h3v13"/>',
        "target": '<circle cx="11" cy="13" r="9"/><circle cx="11" cy="13" r="5"/><circle cx="11" cy="13" r="1"/><path d="m12 12 9-9M17 3h4v4"/>',
        "cart": '<circle cx="9" cy="21" r="1"/><circle cx="19" cy="21" r="1"/><path d="M2 3h3l2.5 12h12l2-9H6"/>',
        "returns": '<path d="M3 12a9 9 0 1 0 3-6.7M3 4v6h6"/><path d="M12 7v5l3 2"/>',
        "bulb": '<path d="M9 18h6M10 21h4M9 14a6 6 0 1 1 6 0l-1 2h-4l-1-2Z"/>',
        "info": '<circle cx="12" cy="12" r="10"/><path d="M12 11v6M12 7h.01"/>',
    }
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" '
        'fill="none" stroke="currentColor" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        + paths[name] + '</svg>'
    )


def _pf_badge_icon(name: str, size: int = 20) -> str:
    """Embedded SVG assets; explicit colors avoid inherited or sanitized strokes."""
    paths = {
        "box": ("#DF9200", '<path d="M12 2 22 8v9l-10 5-10-5V8Z M2 8l10 6 10-6 M12 14v8 M7 5l10 6"/>'),
        "tag": ("#526278", '<path d="M3 3h8l10 10-8 8L3 11Z"/><circle cx="7.5" cy="7.5" r="1.3"/>'),
        "high": ("#B32636", '<circle cx="12" cy="12" r="9"/><path d="M12 7v6m0 4h.01"/>'),
        "medium": ("#A86B08", '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>'),
        "low": ("#188044", '<circle cx="12" cy="12" r="9"/><path d="m7.5 12 3 3 6-6"/>'),
        "other": ("#64748B", '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>'),
    }
    color, path = paths[name]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           f'stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{path}</svg>')
    return f'<img class="pf-rank-svg" src="data:image/svg+xml,{quote(svg, safe="")}" width="{size}" height="{size}" alt="" aria-hidden="true">'


def _pf_item_badge(record: pd.Series) -> str:
    return identity_markup(record)


def _pf_page_numbers(current: int, total: int) -> list[int]:
    """Three adjacent page numbers; arrows reach every remaining page."""
    first = max(1, min(current - 1, total - 2))
    return list(range(first, min(first + 3, total + 1)))


def _pf_set_page(page: int, total: int) -> None:
    # Native widget callbacks update state before Streamlit reruns the fragment.
    st.session_state["pf_page"] = max(1, min(page, total))


def _pf_rank_navigation(current: int, total: int, count: int) -> None:
    numbers = _pf_page_numbers(current, total)
    with st.container(key="pf_rank_pagination"):
        nav = st.columns(len(numbers) + 2, gap="small", vertical_alignment="center")
        with nav[0]:
            st.button("‹", key="pf_prev", help="Previous page", type="secondary",
                      disabled=current <= 1, width="stretch", on_click=_pf_set_page, args=(current - 1, total))
        for col, page_num in zip(nav[1:-1], numbers):
            with col:
                st.button(str(page_num), key=f"pf_num_{page_num}", type="primary" if page_num == current else "secondary",
                          help=f"Go to page {page_num} of {total}", width="stretch", on_click=_pf_set_page, args=(page_num, total))
        with nav[-1]:
            st.button("›", key="pf_next", help="Next page", type="secondary",
                      disabled=current >= total, width="stretch", on_click=_pf_set_page, args=(current + 1, total))


def _pf_render_reason_empty() -> None:
    """Custom clipboard illustration based on the supplied reference."""
    illustration = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 148 100" fill="none">
    <path d="M4 65C4 41 24 33 46 29C61 5 102 14 121 29C153 48 151 79 128 89C105 100 38 99 18 87C8 81 4 74 4 65Z" fill="#FCF1D6"/>
    <rect x="46" y="21" width="54" height="66" rx="5" fill="#FFFCF4" stroke="#E39A00" stroke-width="4.5"/>
    <path d="M62 20v-3h7a5 5 0 0 1 10 0h7v8H62Z" fill="#E39A00" stroke="#E39A00" stroke-width="2.5" stroke-linejoin="round"/>
    <circle cx="74" cy="15" r="2.3" fill="#FFFCF4"/>
    <g stroke="#E9A51C" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">
    <path d="m55 40 3 4 5-7m-8 18 3 4 5-7m-8 18 3 4 5-7"/>
    <path d="M69 40h21M69 55h20M69 70h13" stroke="#EDB94F"/>
    </g>
    <circle cx="99" cy="72" r="15" fill="#FFFDF8" stroke="#E39A00" stroke-width="4"/>
    <path d="m110 83 13 13" stroke="#D99100" stroke-width="7" stroke-linecap="round"/>
    <g stroke="#EAA015" stroke-width="2.4" stroke-linecap="round"><path d="M107 8v7m11-6-5 6m11 6-7 2"/></g>
    </svg>"""
    uri = quote(illustration, safe="")
    st.html('<div class="pf-reason-empty-ref"><div class="pf-reason-art">'
            + f'<img src="data:image/svg+xml,{uri}" alt="" aria-hidden="true">'
            + '</div><div class="pf-reason-empty-copy"><strong>Choose a product to view details</strong>'
            '<p>Use Select Product above to see its rating, priority level, and reasons.</p></div></div>')


def _pf_detail_icon(name: str, size: int = 28, color: str = "#DF9200") -> str:
    """Explicit-color SVG images for the two priority panels."""
    paths = {
        "box": '<path d="M12 2 22 8v9l-10 5-10-5V8Z M2 8l10 6 10-6 M12 14v8 M7 5l10 6"/>',
        "tag": '<path d="M3 3h8l10 10-8 8L3 11Z"/><circle cx="7.5" cy="7.5" r="1.3"/>',
        "bag": '<rect x="4" y="8" width="16" height="13" rx="2"/><path d="M8 11V6a4 4 0 0 1 8 0v5"/>',
    }
    if name in paths:
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
               f'stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
               + paths[name] + '</svg>')
    else:
        svg = _pf_icon(name, size).replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" ', 1).replace('stroke="currentColor"', f'stroke="{color}"')
    return f'<img class="pf-detail-icon" src="data:image/svg+xml,{quote(svg, safe="")}" width="{size}" height="{size}" alt="" aria-hidden="true">'


def _pf_identifier_value(value) -> str:
    """Use the recorded identifier exactly; do not invent missing IDs."""
    return "Unavailable" if pd.isna(value) or not str(value).strip() else str(value)


def _pf_selected_product_html(selected, approved_ranked) -> str:
    identity, reference = identity_parts(selected)
    label, separator, value = identity.partition(":")
    if not separator:
        label, value = "Product identifier", identity
    identifiers = [("tag", label.strip(), value.strip(), "Recorded item code")]
    if reference:
        identifiers.append(("tag", "Product Reference", reference, "System product reference"))
    identifiers.extend((
        ("bag", "Shopee Product ID", _pf_identifier_value(selected.get("Stock snapshot Shopee Product ID")), "From recorded stock"),
        ("layers", "Shopee Variation ID", _pf_identifier_value(selected.get("Stock snapshot Shopee Variation ID")), "From recorded stock"),
    ))
    id_cards = ''.join(
        '<div class="pf-id-card" title="' + html.escape(provenance, quote=True) + '">'
        '<span class="pf-id-icon">' + _pf_detail_icon(icon, 24) + '</span>'
        '<div class="pf-id-copy"><small>' + html.escape(label) + '</small><strong>'
        + html.escape(value or "Unavailable") + '</strong></div></div>'
        for icon, label, value, provenance in identifiers
    )
    selected_score = pd.to_numeric(pd.Series([selected.get("SKU Priority Score")]), errors="coerce").iloc[0]
    selected_score_text = f"{selected_score:.3f}" if pd.notna(selected_score) else "Unavailable"
    selected_level = str(selected.get("Priority Level", "Unavailable"))
    selected_class = selected_level.lower() if selected_level.lower() in ("high", "medium", "low") else "other"
    reason = priority_reason(selected, approved_ranked)
    return (
        '<div class="pf-selected-content">'
        '<div class="pf-selected-name"><span class="pf-selected-name-icon">' + _pf_detail_icon("box", 34)
        + '</span><strong>' + html.escape(display_product(selected)) + '</strong></div>'
        '<div class="pf-id-grid' + (' pf-id-grid-four' if reference else '') + '">' + id_cards + '</div>'
        '<div class="pf-rating-card"><span class="pf-rating-icon">' + _pf_detail_icon("trophy", 44)
        + '</span><div class="pf-rating-copy"><small>Overall Priority Rating '
        '<span class="pf-rating-info" title="Weighted priority score, not a customer rating">'
        + _pf_detail_icon("info", 15, "#53617A") + '</span></small><strong>' + selected_score_text
        + '</strong></div><div class="pf-rating-status"><span class="pf-badge pf-badge-'
        + selected_class + '">' + html.escape(selected_level) + ' Priority</span></div></div>'
        '<div><div class="pf-selected-reason-title">' + _pf_detail_icon("chart", 27)
        + 'Key Reason</div><div class="pf-selected-reason-box">' + html.escape(reason) + '</div></div></div>'
    )


def _pf_scoring_factors_html() -> str:
    factors = (
        ("cart", "How Quickly It Sells", "Sales Velocity"),
        ("chart", "Expected Product Demand", "Forecasted Demand"),
        ("returns", "Product Return Rate", "Recorded Returns"),
    )
    return (
        '<div class="pf-section-heading"><span class="pf-heading-icon">' + _pf_detail_icon("scale", 33)
        + '</span><div><h3>How Are Priorities Decided?</h3>'
        '<p>Three business factors contribute equally (one third each). Priority indicates which products deserve attention, not restocking urgency.</p></div></div>'
        '<div class="pf-factors">' + ''.join(
            '<div class="pf-factor"><span>' + _pf_detail_icon(icon, 30) + '</span><strong>'
            + html.escape(title) + '</strong><small>(' + html.escape(subtitle) + ')</small></div>'
            for icon, title, subtitle in factors
        ) + '</div>'
    )


def _inject_priority_styles() -> None:
    st.markdown(
        """
        <style>
        .section-title {
            margin-top:0 !important;
        }
        .priority-ranking-scroll {
            box-sizing:border-box;
            width:100%;
            height:245px;
            margin-bottom:.65rem;
            overflow:auto;
            overscroll-behavior:contain;
        }
        .priority-ranking-table {
            width:max-content;
            min-width:100%;
            border-collapse:separate;
            border-spacing:0;
            color:var(--tesph-text);
            background:#FFFFFF;
            font-size:.78rem;
        }
        .priority-ranking-table th,
        .priority-ranking-table td {
            box-sizing:border-box;
        }
        .priority-ranking-table th {
            position:sticky;
            top:0;
            z-index:1;
            height:35px;
            padding:.45rem .6rem;
            border-bottom:1px solid var(--tesph-border);
            background:#FFFFFF;
            color:var(--tesph-text);
            font-weight:700;
            text-align:left;
            white-space:nowrap;
        }
        .priority-ranking-table td {
            height:35px;
            padding:.45rem .6rem;
            border-bottom:1px solid var(--tesph-border);
            background:#FFFFFF;
            white-space:nowrap;
        }
        .priority-ranking-table tbody tr:last-child td {
            border-bottom:0;
        }
        table.priority-detail-table {
            width:100%;
            table-layout:fixed;
            border-collapse:separate;
            border-spacing:0;
            color:var(--tesph-text);
            background:#FFFFFF;
            font-size:.78rem;
        }
        .priority-detail-table th,
        .priority-detail-table td {
            box-sizing:border-box;
            padding:.5rem .6rem;
            border-bottom:1px solid var(--tesph-border);
            background:#FFFFFF;
            text-align:left;
            vertical-align:top;
            white-space:normal;
            overflow-wrap:anywhere;
        }
        .priority-detail-table th {
            color:var(--tesph-text);
            font-weight:700;
        }
        .priority-detail-table tbody tr:last-child td {
            border-bottom:0;
        }
        .priority-sensitivity-note {
            margin-bottom:.65rem;
            padding:.75rem .85rem;
            border:1px solid #C9DDE8;
            border-left:3px solid #4A89A8;
            border-radius:.5rem;
            background:#F2F8FB;
            color:#34566A;
            font-size:.78rem;
            line-height:1.5;
        }
        .priority-analysis-heading {
            margin:.5rem 0 .35rem !important;
            font-size:.9rem !important;
            font-weight:700 !important;
            line-height:1.3 !important;
        }
        .priority-card-title {
            margin:0;
            color:var(--tesph-text);
            font-size:1rem;
            font-weight:800;
        }
        .priority-card-copy {
            margin:.15rem 0 1rem;
            color:var(--tesph-text-muted);
            font-size:.82rem !important;
            line-height:1.45 !important;
        }
        .priority-weight-row {
            margin:.75rem 0;
        }
        .priority-weight-header {
            display:flex;
            align-items:flex-start;
            justify-content:space-between;
            gap:.75rem;
            color:var(--tesph-text);
            font-size:.82rem;
            font-weight:800;
        }
        .priority-weight-criterion {
            font-weight:400;
        }
        .priority-progress {
            height:.45rem;
            border-radius:999px;
            background:#F1ECE3;
            overflow:hidden;
        }
        .priority-progress > span {
            display:block;
            height:100%;
            border-radius:999px;
            background:#D9980F;
        }
        .priority-total {
            margin:1rem 0 .75rem;
            padding:.75rem .85rem;
            border:1px solid var(--tesph-border);
            border-radius:var(--tesph-radius);
            background:#FFFFFF;
            color:var(--tesph-text);
            font-weight:800;
            display:flex;
            justify-content:space-between;
        }
        .priority-note {
            margin:.8rem 0 0;
            color:var(--tesph-text-muted);
            font-size:.78rem;
            line-height:1.45;
        }
        .priority-badge {
            display:inline-flex;
            align-items:center;
            justify-content:center;
            padding:.2rem .65rem;
            border-radius:999px;
            color:#FFFFFF;
            font-size:.75rem;
            font-weight:700;
            text-transform:capitalize;
        }

/* Products to Focus On — reference-aligned presentation */
.pf-hero{display:flex;align-items:center;gap:16px;padding:7px 0 17px;margin-bottom:4px}.pf-hero-icon{display:grid;place-items:center;flex:0 0 66px;width:66px;height:66px;border-radius:14px;background:linear-gradient(145deg,#f9d785,#e7a51c);color:white;font-size:45px;line-height:1}.pf-hero h1{font-size:32px!important;font-weight:850!important;line-height:1.1!important;margin:3px 0 4px!important;color:#111c33!important}.pf-hero p{font-size:13px!important;line-height:1.35!important;margin:0!important;color:#34435b!important}
.pf-kpi{min-height:118px;border:1px solid #eadfda;border-radius:15px;display:flex;align-items:center;gap:18px;padding:15px 18px;margin:0 0 20px;box-shadow:0 3px 9px #3e2c1710}.pf-red{background:linear-gradient(110deg,#fff,#fff0f2);border-color:#f3d8db}.pf-gold{background:linear-gradient(110deg,#fff,#fff6e3);border-color:#f0e0c2}.pf-slate{background:linear-gradient(110deg,#fff,#fafafa);border-color:#e5e1df}.pf-kpi-icon{width:75px;height:75px;flex:0 0 75px;border-radius:16px;display:grid;place-items:center;font-size:37px;background:#ffffff9c;color:#e6a00b}.pf-kpi-copy{display:flex;flex-direction:column;gap:2px;min-width:0}.pf-kpi-copy strong{font-size:16px;line-height:1.25;color:#152039}.pf-red .pf-kpi-copy strong,.pf-red .pf-kpi-copy b{color:#ae1421}.pf-gold .pf-kpi-copy b{color:#85500d}.pf-kpi-copy b{font-size:35px;line-height:1.12;color:#101a2e}.pf-kpi-copy span{font-size:12px;color:#34435b;line-height:1.3}
.st-key-pf_ranking_panel,.st-key-pf_reason_panel,.st-key-pf_factors_panel{border:1px solid #ebe4dc;border-radius:15px;background:#fff;box-shadow:0 4px 13px #4830110a;padding:14px 15px!important}.st-key-pf_reason_panel{margin-bottom:14px}.st-key-pf_ranking_panel [data-testid="stVerticalBlock"],.st-key-pf_reason_panel [data-testid="stVerticalBlock"],.st-key-pf_factors_panel [data-testid="stVerticalBlock"]{gap:9px!important}.pf-section-heading{display:flex;align-items:flex-start;gap:12px;margin:0 0 8px}.pf-heading-icon{flex:0 0 48px;width:48px;text-align:center;color:#df9405;font-size:35px;line-height:1.05}.pf-section-heading h3{font-size:19px!important;line-height:1.2!important;color:#101b31!important;margin:0 0 4px!important;font-weight:800!important}.pf-section-heading p{font-size:12px!important;line-height:1.36!important;color:#34435b!important;margin:0!important}.st-key-pf_ranking_panel [data-baseweb="input"],.st-key-pf_ranking_panel [data-baseweb="select"],.st-key-pf_reason_panel [data-baseweb="select"]{border-radius:10px!important;min-height:40px!important}
.pf-table-wrap{border:1px solid #e8e1d9;border-radius:10px;overflow:hidden;width:100%}.pf-table{border-collapse:collapse;width:100%;table-layout:fixed;font-size:12px;color:#142037}.pf-table th{background:linear-gradient(90deg,#fff9ed,#fff4e5);font-size:11px;font-weight:800;text-align:left;padding:11px 10px;line-height:1.25}.pf-table td{border-top:1px solid #ece9e5;border-right:1px solid #f0ede9;padding:10px;line-height:1.35;vertical-align:middle;overflow-wrap:anywhere}.pf-table td:last-child{border-right:0}.pf-table th:nth-child(1){width:12%;text-align:center}.pf-table th:nth-child(2){width:47%}.pf-table th:nth-child(3){width:22%;text-align:center}.pf-table th:nth-child(4){width:19%;text-align:center}.pf-table .pf-rank,.pf-table .pf-score{text-align:center;font-weight:650}.pf-table .pf-product{font-weight:550}.pf-table td:last-child{text-align:center}.pf-badge{display:inline-flex;align-items:center;justify-content:center;min-width:78px;max-width:100%;border-radius:30px;padding:6px 9px;font-size:11px;font-weight:750;white-space:nowrap}.pf-badge-high{color:#a20f18;background:#fce7e7}.pf-badge-medium{color:#975100;background:#fff1d5}.pf-badge-low{color:#14703a;background:#e9f8ee}.pf-badge-other{color:#475569;background:#eef0f3}.pf-no-results{text-align:center!important;padding:26px!important;color:#64748b}.st-key-pf_footer{width:100%!important;margin-top:8px!important}.st-key-pf_footer [data-testid="stHorizontalBlock"]{align-items:center!important}.st-key-pf_footer [data-testid="stColumn"]{display:flex!important;align-items:center!important;justify-content:center!important;min-height:38px!important}.st-key-pf_footer [data-testid="stColumn"]:first-child{flex-direction:column!important;align-items:flex-start!important;justify-content:center!important}.st-key-pf_footer [data-testid="stColumn"]:first-child [data-testid="stDownloadButton"]{width:auto!important;align-self:flex-start!important;margin:0!important}.st-key-pf_footer [data-testid="stColumn"]:first-child [data-testid="stCaptionContainer"]{width:auto!important;align-self:flex-start!important;text-align:left!important;margin:0!important;padding:0!important}.st-key-pf_footer [data-testid="stCaptionContainer"] p{font-size:11px!important;white-space:nowrap!important;margin:0!important}.st-key-pf_pagination{width:100%!important;padding:0!important}.st-key-pf_pagination [data-testid="stHorizontalBlock"]{width:fit-content!important;align-items:center!important;justify-content:flex-end!important;flex-wrap:nowrap!important;gap:5px!important;margin-left:auto!important}.st-key-pf_pagination [data-testid="stColumn"]{flex:0 0 32px!important;width:32px!important;min-width:32px!important;padding:0!important;align-items:center!important;justify-content:center!important}.st-key-pf_pagination button{width:100%!important;min-height:31px!important;padding:3px!important;border-radius:9px!important;font-size:11px!important}.st-key-pf_pagination button[kind="primary"]{background:linear-gradient(145deg,#f4bb3d,#d99008)!important;color:white!important;border-color:#d99008!important}
.pf-overall{display:flex;align-items:center;gap:15px;border:1px solid #f0e1c9;background:linear-gradient(110deg,#fff,#fffaf1);border-radius:13px;padding:10px 13px;min-height:81px}.pf-overall-icon{display:grid;place-items:center;flex:0 0 66px;height:66px;border-radius:14px;background:#fff3dc;font-size:32px}.pf-overall>div:nth-child(2){display:flex;flex-direction:column;gap:2px;min-width:0;flex:1}.pf-overall small{font-size:11px;color:#5a3616;font-weight:750}.pf-overall strong{font-size:28px;color:#151d30;line-height:1.2}.pf-overall>.pf-badge{min-width:106px}.pf-reason-title{font-weight:800;color:#142039;font-size:14px;display:flex;align-items:center;gap:9px;margin:14px 0 8px}.pf-reason-title span{color:#e29b0d;font-size:24px}.pf-reason-box{background:linear-gradient(105deg,#fff9ee,#fff2dd);border-radius:10px;padding:12px 15px 12px 36px;font-size:12px;line-height:1.5;color:#142039;min-height:60px}.pf-factors{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}.pf-factor{min-height:118px;padding:12px 8px;border:1px solid #f1e3ca;border-radius:12px;background:linear-gradient(145deg,#fff,#fffaf2);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;text-align:center}.pf-factor>span{font-size:30px;color:#e19804;line-height:1.1;margin-bottom:5px}.pf-factor strong{font-size:12px;line-height:1.25;font-weight:650;color:#121d32}.pf-factor small{font-size:11px;line-height:1.2;color:#334155}
@media(max-width:900px){.pf-kpi{gap:8px;padding:10px}.pf-kpi-icon{width:46px;height:55px;flex-basis:46px;font-size:27px}.pf-kpi-copy b{font-size:27px}.pf-factors{gap:5px}.pf-factor{padding:8px 4px}.pf-table th,.pf-table td{padding:8px 5px}.pf-badge{min-width:0;padding:5px 6px}.st-key-pf_footer [data-testid="stHorizontalBlock"]{flex-wrap:wrap!important;row-gap:8px!important}.st-key-pf_footer [data-testid="stColumn"]{flex:1 1 100%!important;width:100%!important;min-width:100%!important}.st-key-pf_footer [data-testid="stColumn"]:first-child{align-items:center!important}.st-key-pf_footer [data-testid="stColumn"]:nth-child(2){justify-content:center!important}.st-key-pf_footer [data-testid="stCaptionContainer"] p{white-space:normal!important}.st-key-pf_pagination [data-testid="stHorizontalBlock"]{justify-content:center!important}}


/* Precise shared alignment for every heading and subtitle */
.pf-hero{align-items:center!important;gap:17px!important;padding:7px 0 17px!important}
.pf-hero-icon{flex:0 0 66px!important;width:66px!important;height:66px!important}
.pf-hero>div:last-child{display:flex;flex-direction:column;justify-content:center;align-items:flex-start;gap:3px;min-width:0}
.pf-hero h1{margin:0!important;padding:0!important;line-height:1.17!important}
.pf-hero p{margin:0!important;padding:0!important;line-height:1.4!important}
.pf-section-heading{display:flex!important;align-items:center!important;gap:12px!important;margin:0 0 9px!important}
.pf-heading-icon{display:flex!important;align-items:center!important;justify-content:center!important;flex:0 0 43px!important;width:43px!important;height:45px!important;line-height:1!important}
.pf-section-heading>div{display:flex;flex-direction:column;justify-content:center;gap:4px;min-width:0;flex:1}
.pf-section-heading h3{margin:0!important;padding:0!important;line-height:1.22!important}
.pf-section-heading p{margin:0!important;padding:0!important;line-height:1.4!important}
.pf-kpi-icon,.pf-overall-icon{display:flex!important;align-items:center!important;justify-content:center!important}
.pf-kpi-icon svg,.pf-overall-icon svg,.pf-heading-icon svg,.pf-factor svg,.pf-reason-title svg{display:block;flex-shrink:0}
.pf-reason-title span{display:flex;align-items:center;justify-content:center}
.pf-factor>span{display:flex;align-items:center;justify-content:center;height:37px;margin-bottom:5px}
.pf-factor strong{min-height:30px;display:flex;align-items:center;justify-content:center}
@media(max-width:900px){.pf-heading-icon{flex-basis:36px!important;width:36px!important}.pf-heading-icon svg{width:29px;height:29px}.pf-hero-icon svg{width:39px;height:39px}}


/* KPI cards — matched to the second supplied screenshot */
.pf-kpi{
  box-sizing:border-box!important;
  height:119px!important;
  min-height:119px!important;
  padding:15px 17px!important;
  gap:21px!important;
  align-items:center!important;
  border-radius:15px!important;
  margin:0 0 20px!important;
  box-shadow:0 3px 7px rgba(45,35,22,.09)!important;
}
.pf-red{background:linear-gradient(110deg,#fffdfd 0%,#fff0f1 100%)!important;border-color:#f3d8db!important}
.pf-gold{background:linear-gradient(110deg,#fffefd 0%,#fff5df 100%)!important;border-color:#f1dfbc!important}
.pf-slate{background:linear-gradient(110deg,#ffffff 0%,#fafafa 100%)!important;border-color:#e5e1df!important}
.pf-kpi-icon{
  width:80px!important;height:80px!important;flex:0 0 80px!important;
  border-radius:16px!important;display:flex!important;align-items:center!important;
  justify-content:center!important;background:#fff0f0!important;color:#df9505!important;
}
.pf-red .pf-kpi-icon{background:linear-gradient(145deg,#fff0f0,#fde9e9)!important;color:#df9505!important}
.pf-gold .pf-kpi-icon{background:linear-gradient(145deg,#fff7e7,#fff0d2)!important;color:#df9505!important}
.pf-slate .pf-kpi-icon{background:linear-gradient(145deg,#f7f7f8,#ededee)!important;color:#686c75!important}
.pf-kpi-icon svg{width:48px!important;height:48px!important;stroke-width:1.9!important}
.pf-kpi-copy{gap:1px!important;justify-content:center!important;align-items:flex-start!important}
.pf-kpi-copy strong{font-size:16px!important;line-height:1.22!important;font-weight:800!important}
.pf-kpi-copy b{font-size:36px!important;line-height:1.14!important;font-weight:800!important}
.pf-kpi-copy span{font-size:12px!important;line-height:1.32!important;white-space:normal!important}
@media(max-width:900px){
 .pf-kpi{gap:10px!important;padding:11px!important}
 .pf-kpi-icon{width:58px!important;height:64px!important;flex-basis:58px!important}
 .pf-kpi-icon svg{width:37px!important;height:37px!important}
 .pf-kpi-copy strong{font-size:13px!important}
 .pf-kpi-copy b{font-size:30px!important}
 .pf-kpi-copy span{font-size:11px!important}
}

        
/* Inventory Risk-inspired advisory notice, scoped to this page only. */
.pf-order-review{display:flex;align-items:flex-start;gap:15px;background:#fffbf4;border:1px solid #f0d9ae;border-left:3px solid #df9411;border-radius:14px;padding:16px 19px;margin:2px 0 19px;box-sizing:border-box;width:100%}
.pf-order-review-icon{display:flex;align-items:center;justify-content:center;flex:0 0 27px;color:#d68a06;margin-top:1px}
.pf-order-review-copy{display:flex;flex-direction:column;gap:7px;min-width:0}
.pf-order-review-copy strong{font-size:14px;line-height:1.3;font-weight:750;color:#563400}
.pf-order-review-copy p{font-size:12px;line-height:1.5;color:#47536b;margin:0!important;padding:0!important}
@media(max-width:650px){.pf-order-review{padding:13px 12px;gap:10px}}

/* WHY IS THIS PRODUCT A PRIORITY? */
.st-key-pf_reason_panel {
    padding-bottom: 30px !important;
}

/* HOW ARE PRIORITIES DECIDED? */
.st-key-pf_factors_panel {
    padding-bottom: 30px !important;
}


/* Product Priorities: reference-matched advisory blocks and header position */
.pf-hero{margin-top:-6rem!important}
.pf-order-review{position:relative!important;overflow:hidden!important;align-items:center!important;gap:15px!important;min-height:76px!important;margin:0 0 14px!important;padding:12px 18px!important;border:1px solid #f1d9b1!important;border-left:3px solid #e99c12!important;border-radius:16px!important;background:linear-gradient(108deg,#fffdfb 0%,#fffaf4 70%,#fff0d6 100%)!important;box-shadow:0 4px 14px #8c58121a!important}
.pf-order-review:after{content:"";position:absolute;right:-16px;bottom:-36px;width:245px;height:94px;border-radius:65% 0 0 0;background:linear-gradient(150deg,transparent 25%,#ffe3a3 64%,#ffc866 100%);opacity:.65;pointer-events:none}
.pf-order-review-icon{flex:0 0 32px!important;color:#e79700!important;margin:0!important;position:relative;z-index:1}
.pf-order-review-copy{gap:3px!important;position:relative;z-index:1}
.pf-order-review-copy strong{font-size:15px!important;line-height:1.2!important;color:#201a19!important;font-weight:800!important}
.pf-order-review-copy p{font-size:12px!important;line-height:1.4!important;color:#253047!important}
.pf-how-priorities{border-left:3px solid #eba11b;padding:0 0 0 18px;margin:12px 0 15px}
.pf-how-priorities strong{display:block;font-size:17px;font-weight:800;color:#1b1b2a;line-height:1.25;margin-bottom:3px}
.pf-how-priorities p{font-size:12px;color:#273148;line-height:1.4;margin:0}
 .st-key-pf_footer [data-testid="stColumn"]:first-child{align-items:center!important;flex-direction:column!important}
 .st-key-pf_footer [data-testid="stColumn"]:first-child [data-testid="stVerticalBlock"]{gap:4px!important}
 .st-key-pf_footer [data-testid="stColumn"]:first-child [data-testid="stDownloadButton"]{width:fit-content!important;align-self:center!important;margin:0 auto!important}
 .st-key-pf_footer [data-testid="stColumn"]:first-child [data-testid="stDownloadButton"] button{width:auto!important;margin:0 auto!important;margin-top:10px!important}
 .st-key-pf_footer [data-testid="stColumn"]:first-child [data-testid="stCaptionContainer"]{width:100%!important;align-self:stretch!important;text-align:left!important;margin:0!important;padding:0!important;margin-left:32px!important}
 .st-key-pf_footer [data-testid="stColumn"]:first-child [data-testid="stCaptionContainer"] p{margin:0!important}
 .st-key-pf_pagination [data-testid="stHorizontalBlock"]{width:fit-content!important;align-items:center!important;flex-wrap:nowrap!important;gap:5px!important;margin-left:auto!important}
 .st-key-pf_pagination [data-testid="stColumn"]{flex:0 0 32px!important;width:32px!important;min-width:32px!important;align-items:center!important;justify-content:center!important;padding:0!important}
 .st-key-pf_pagination [data-testid="stColumn"]:first-child{margin-right:5px!important;margin-top:5px!important}
 .st-key-pf_pagination [data-testid="stColumn"]:last-child{margin-left:5px!important;margin-top:1px!important}
 .st-key-pf_pagination button{width:100%!important;min-height:32px!important}
@media(max-width:900px){.st-key-pf_pagination [data-testid="stHorizontalBlock"]{margin-left:auto!important;margin-right:auto!important}}


/* Product Priorities: reference-matched ranking and empty-state only. */
.stApp .st-key-pf_ranking_panel{background:#fff!important;border:1px solid #ece1d8!important;border-radius:19px!important;padding:clamp(12px,1.6vw,23px)!important;box-shadow:0 3px 12px #50301a08!important;min-width:0!important;container-type:inline-size}
.stApp .st-key-pf_ranking_panel .pf-section-heading{gap:12px!important;margin:0 0 17px!important}
.stApp .st-key-pf_ranking_panel .pf-section-heading h3{font-size:clamp(18px,2vw,24px)!important;color:#101a31!important;font-weight:800!important}
.stApp .st-key-pf_ranking_panel .pf-table-wrap{border:0!important;border-radius:13px 13px 0 0!important;overflow-x:auto!important}
.stApp .st-key-pf_ranking_panel .pf-table{width:100%;min-width:390px;table-layout:fixed;color:#111d34;font-size:12px!important}
.stApp .st-key-pf_ranking_panel .pf-table th{background:#fcf3e6!important;border:0!important;padding:13px 7px!important;font-size:11.5px!important;color:#101a31!important;line-height:1.3!important}
.stApp .st-key-pf_ranking_panel .pf-table th:first-child{width:10%}
.stApp .st-key-pf_ranking_panel .pf-table th:nth-child(2){width:49%}
.stApp .st-key-pf_ranking_panel .pf-table th:nth-child(3){width:21%}
.stApp .st-key-pf_ranking_panel .pf-table th:nth-child(4){width:20%}
.stApp .st-key-pf_ranking_panel .pf-table td{background:#fff!important;border-right:0!important;border-top:0!important;border-bottom:1px solid #e9e6e3!important;padding:12px 7px!important;vertical-align:middle!important;line-height:1.4!important}
.stApp .st-key-pf_ranking_panel .pf-table tr:hover td{background:#fffdfa!important}
.stApp .st-key-pf_ranking_panel .pf-product-line{display:flex;align-items:center;gap:9px;min-width:0}
.stApp .st-key-pf_ranking_panel .pf-rank-box{display:inline-flex;align-items:center;justify-content:center;flex:0 0 31px;width:31px;height:33px;background:#fff5e5;border:1px solid #efd0a2;border-radius:9px;color:#df9200;box-sizing:border-box}
.stApp .st-key-pf_ranking_panel .pf-rank-svg{display:block!important;visibility:visible!important;opacity:1!important;object-fit:contain;flex-shrink:0;filter:none!important;max-width:none!important}
.stApp .st-key-pf_ranking_panel .pf-product-copy{display:flex;flex-direction:column;gap:4px;align-items:flex-start;min-width:0;overflow-wrap:anywhere;font-weight:550}
.stApp .st-key-pf_ranking_panel .pf-rank-code{display:inline-flex;align-items:center;gap:4px;max-width:100%;box-sizing:border-box;padding:3px 7px;border-radius:999px;background:#e9eaec;color:#34445b;font-size:10px;font-weight:500;line-height:1.3;overflow-wrap:anywhere}
.stApp .st-key-pf_ranking_panel .pf-badge{min-width:0!important;padding:6px 8px!important;gap:5px;font-size:11px!important;white-space:normal!important;line-height:1.2;text-align:center}
.stApp .st-key-pf_ranking_panel .pf-badge-high{background:#fce3e6!important;color:#b32636!important}
.stApp .st-key-pf_ranking_panel .pf-badge-medium{background:#fff0ce!important;color:#a86b08!important}
.stApp .st-key-pf_ranking_panel .pf-badge-low{background:#e0f5e5!important;color:#188044!important}
.stApp .st-key-pf_ranking_panel .pf-badge-other{background:#edf0f3!important;color:#64748b!important}
/* Compact ranking footer: download and page controls on the same baseline. */
.stApp .st-key-pf_rank_footer{width:100%!important;margin-top:8px!important;min-width:0!important}
.stApp .st-key-pf_rank_footer > [data-testid="stVerticalBlock"]{gap:6px!important}
.stApp .st-key-pf_rank_footer [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-pf_rank_pagination){display:grid!important;grid-template-columns:minmax(0,1fr) auto;align-items:center!important;gap:12px!important;width:100%!important}
.stApp .st-key-pf_rank_footer [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-pf_rank_pagination) > [data-testid="stColumn"]{width:auto!important;min-width:0!important;max-width:none!important;flex:none!important;align-self:center!important}
.stApp .st-key-pf_rank_footer [data-testid="stCaptionContainer"] p{font-size:11px!important;color:#526079!important;margin:0!important}
.stApp .st-key-pf_ranking_panel .st-key-pf_rank_footer .st-key-pf_ranking_export [data-testid="stDownloadButton"] button{background:linear-gradient(180deg,#f0b844 0%,#dc9a1c 46%,#bf7908 100%)!important;border:1px solid #d39727!important;border-radius:9px!important;height:38px!important;min-height:38px!important;padding:6px 13px!important;box-shadow:0 2px 5px rgba(172,113,28,.15)!important;color:#fff!important;font-size:12px!important;font-weight:750!important;white-space:nowrap!important}
.stApp .st-key-pf_ranking_panel .st-key-pf_rank_footer .st-key-pf_ranking_export [data-testid="stDownloadButton"] button:is(:hover,:active,:focus-visible){background:linear-gradient(180deg,#f0b844 0%,#dc9a1c 46%,#bf7908 100%)!important}
.stApp .st-key-pf_ranking_panel .st-key-pf_rank_footer .st-key-pf_ranking_export button *{color:#fff!important;-webkit-text-fill-color:#fff!important;text-shadow:none!important;filter:none!important;-webkit-text-stroke:0!important;font-weight:750!important}
.stApp .st-key-pf_rank_footer .st-key-pf_rank_pagination{box-sizing:border-box;border:0!important;border-radius:0!important;background:transparent!important;padding:0!important;margin:0!important;min-width:0!important;width:auto!important;overflow:visible!important}
.stApp .st-key-pf_rank_footer .st-key-pf_rank_pagination [data-testid="stHorizontalBlock"]{display:grid!important;grid-auto-flow:column;grid-auto-columns:36px;justify-content:end!important;align-items:center!important;gap:6px!important;min-width:0!important;width:max-content!important;margin-left:auto!important}
.stApp .st-key-pf_rank_footer .st-key-pf_rank_pagination [data-testid="stColumn"]{width:36px!important;min-width:36px!important;max-width:36px!important;flex:none!important;padding:0!important;margin:0!important}
.stApp .st-key-pf_rank_footer .st-key-pf_rank_pagination button{width:36px!important;height:36px!important;min-height:36px!important;padding:0!important;border:1px solid #e6dfd8!important;border-radius:9px!important;background:#fffdfb!important;color:#24334b!important;box-shadow:0 1px 2px #48301108!important;font-size:12px!important;font-weight:650!important}
.stApp .st-key-pf_rank_footer .st-key-pf_rank_pagination button *{color:inherit!important;-webkit-text-fill-color:currentColor!important;text-shadow:none!important;filter:none!important;-webkit-text-stroke:0!important;font-size:inherit!important}
.stApp .st-key-pf_rank_footer .st-key-pf_rank_pagination button[kind="primary"]:not(:disabled){background:linear-gradient(180deg,#efa92c,#c98208)!important;color:#fff!important;border-color:#de991c!important}
.stApp .st-key-pf_rank_footer .st-key-pf_rank_pagination button[kind="primary"]:not(:disabled) *{color:#fff!important;-webkit-text-fill-color:#fff!important}
.stApp .st-key-pf_rank_footer .st-key-pf_rank_pagination button:disabled{background:#efe9e2!important;color:#7c8797!important;border-color:#e6ddd3!important;opacity:1!important}
.stApp .st-key-pf_rank_footer .st-key-pf_rank_pagination button:disabled *{color:#7c8797!important;-webkit-text-fill-color:#7c8797!important}
.stApp .st-key-pf_rank_footer .st-key-pf_rank_pagination :is(.st-key-pf_prev,.st-key-pf_next) button{font-size:24px!important;font-weight:500!important;line-height:1!important}
/* Only stack on genuinely narrow ranking panels, not on desktop. */
@container (max-width:440px){
 .stApp .st-key-pf_rank_footer [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-pf_rank_pagination){grid-template-columns:1fr!important;justify-items:start!important;gap:8px!important}
 .stApp .st-key-pf_rank_footer .st-key-pf_rank_pagination [data-testid="stHorizontalBlock"]{margin-left:0!important;justify-content:start!important}
}
/* Only the two native shared form submit controls; preserve button surface shadows. */
.stApp .st-key-display_panel_pf [data-testid="stFormSubmitButton"] button,
.stApp .st-key-display_panel_pf [data-testid="stFormSubmitButton"] button:is(:hover,:active,:focus,:focus-visible),
.stApp .st-key-display_panel_pf [data-testid="stFormSubmitButton"] button *,
.stApp .st-key-display_panel_pf [data-testid="stFormSubmitButton"] button:is(:hover,:active,:focus,:focus-visible) *{color:#fff!important;-webkit-text-fill-color:#fff!important;text-shadow:none!important;filter:none!important;-webkit-filter:none!important;-webkit-text-stroke:0!important}
.stApp .st-key-display_panel_pf [data-testid="stFormSubmitButton"] button *,
.stApp .st-key-display_panel_pf [data-testid="stFormSubmitButton"] button *::before,
.stApp .st-key-display_panel_pf [data-testid="stFormSubmitButton"] button *::after{box-shadow:none!important;text-shadow:none!important;filter:none!important;-webkit-filter:none!important}
.stApp .st-key-display_panel_pf [data-testid="stFormSubmitButton"] button::before,
.stApp .st-key-display_panel_pf [data-testid="stFormSubmitButton"] button::after{text-shadow:none!important;filter:none!important;-webkit-filter:none!important}
.stApp .st-key-display_panel_pf [data-testid="stFormSubmitButton"] button svg [stroke]:not([stroke="none"]),
.stApp .st-key-display_panel_pf [data-testid="stFormSubmitButton"] button svg[stroke]:not([stroke="none"]){stroke:#fff!important}
.stApp .st-key-display_panel_pf [data-testid="stFormSubmitButton"] button svg [fill]:not([fill="none"]),
.stApp .st-key-display_panel_pf [data-testid="stFormSubmitButton"] button svg[fill]:not([fill="none"]){fill:#fff!important}
/* Only the unselected-product empty state, not the populated reason panel. */
.stApp .st-key-pf_reason_panel .pf-reason-empty-ref{display:grid;grid-template-columns:minmax(78px,29%) minmax(0,1fr);align-items:center;gap:17px;box-sizing:border-box;padding:13px 16px;min-height:112px;border:1px solid #f4dfb5;border-radius:16px;background:linear-gradient(110deg,#fffaf2,#fcf6ea);box-shadow:0 3px 7px #88621b12;color:#111d34}
.stApp .st-key-pf_reason_panel .pf-reason-art{display:flex;align-items:center;justify-content:center;min-width:0;padding-right:12px;border-right:1px solid #eec675;align-self:stretch}
.stApp .st-key-pf_reason_panel .pf-reason-art img{width:100%;max-width:148px;height:auto;display:block!important;object-fit:contain;filter:none!important}
.stApp .st-key-pf_reason_panel .pf-reason-empty-copy{min-width:0;overflow-wrap:anywhere}
.stApp .st-key-pf_reason_panel .pf-reason-empty-copy strong{display:block;font-size:16px;font-weight:800;line-height:1.3;color:#101a31;margin:0 0 6px}
.stApp .st-key-pf_reason_panel .pf-reason-empty-copy p{font-size:12px;line-height:1.5;color:#34445b;margin:0!important}
@media(max-width:600px){.stApp .st-key-pf_reason_panel .pf-reason-empty-ref{gap:10px;padding:12px;grid-template-columns:minmax(65px,27%) minmax(0,1fr)}.stApp .st-key-pf_reason_panel .pf-reason-art{padding-right:8px}.stApp .st-key-pf_reason_panel .pf-reason-empty-copy strong{font-size:14px}}


/* Compact reference proportions; preserve the native ranking export and paging. */
.pf-kpi{height:auto!important;min-height:104px!important;margin:0 0 4px!important;padding:13px 16px!important;gap:17px!important;}
.pf-kpi-icon{width:66px!important;height:66px!important;flex-basis:66px!important;}
.pf-kpi-icon svg{width:42px!important;height:42px!important;}
.pf-kpi-copy b{font-size:32px!important;}
.stApp .st-key-pf_ranking_panel,.stApp .st-key-pf_reason_panel{border:1px solid #ead8bf!important;border-radius:15px!important;padding:16px 16px 26px!important;min-width:0!important;height:auto!important;}
.stApp .st-key-pf_ranking_panel .pf-section-heading{margin:0 0 10px!important;}
.stApp .st-key-pf_ranking_panel .pf-section-heading h3{font-size:20px!important;}
.stApp .st-key-pf_ranking_panel .pf-table th{padding:9px 7px!important;}
.stApp .st-key-pf_ranking_panel .pf-table td{padding:8px 7px!important;}
.stApp .st-key-pf_reason_panel .pf-reason-empty-ref{margin-top:8px!important;min-height:120px!important;}
.stApp .st-key-pf_reason_panel{margin-bottom:0!important;}
@media(max-width:900px){.pf-kpi{gap:9px!important;padding:10px!important;}.pf-kpi-icon{width:48px!important;height:52px!important;flex-basis:48px!important;}.pf-kpi-icon svg{width:32px!important;height:32px!important;}.pf-kpi-copy b{font-size:28px!important;}}

/* Selected-product and scoring-factor cards — page-local reference styling. */
.stApp .st-key-pf_reason_panel,.stApp .st-key-pf_factors_panel{
    container-type:inline-size;box-sizing:border-box;min-width:0!important;
    border:1px solid #ead8bf!important;border-radius:17px!important;
    padding:16px 16px 20px!important;
    background:#fff!important;box-shadow:0 3px 12px #50301a08!important;
}
.stApp .st-key-pf_reason_panel{background:radial-gradient(ellipse at 100% 0%,#fff5e4 0%,transparent 36%),#fff!important;margin-bottom:0!important;}
.stApp .st-key-pf_factors_panel{margin-top:4px!important;}
.stApp :is(.st-key-pf_reason_panel,.st-key-pf_factors_panel) .pf-section-heading{gap:12px!important;align-items:center!important;margin:0 0 12px!important;}
.stApp :is(.st-key-pf_reason_panel,.st-key-pf_factors_panel) .pf-section-heading h3{font-size:clamp(16px,3.5cqi,24px)!important;line-height:1.2!important;}
.stApp :is(.st-key-pf_reason_panel,.st-key-pf_factors_panel) .pf-section-heading p{font-size:clamp(11px,2.35cqi,15px)!important;line-height:1.4!important;}
.pf-detail-icon{display:block!important;flex-shrink:0;object-fit:contain;filter:none!important;opacity:1!important;max-width:100%;}
.pf-selected-content{display:flex;flex-direction:column;gap:clamp(12px,3.5cqi,25px);color:#111b34;min-width:0;}
.pf-selected-name{display:flex;align-items:center;gap:12px;min-width:0;background:linear-gradient(110deg,#fffaf1,#f8f2e9);border-radius:12px;padding:6px 10px 6px 6px;}
.pf-selected-name strong{font-size:clamp(13px,3cqi,20px);line-height:1.32;font-weight:800;overflow-wrap:anywhere;}
.pf-selected-name-icon,.pf-id-icon,.pf-rating-icon{display:grid;place-items:center;flex-shrink:0;background:linear-gradient(145deg,#fffaf1,#ffedc7);color:#df9200;}
.pf-selected-name-icon{width:clamp(34px,8cqi,52px);aspect-ratio:1;border-radius:11px;box-shadow:0 2px 4px #ae7b1620;}
.pf-selected-name-icon img{width:70%;height:70%;}
.pf-id-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;align-items:stretch;}
.pf-id-card{position:relative;display:flex;align-items:center;gap:7px;min-width:0;border-radius:999px;padding:5px 8px 5px 4px;background:linear-gradient(115deg,#faf9f7,#f1f2f5);}
.pf-id-card + .pf-id-card::before{content:"";position:absolute;left:-7px;top:15%;height:70%;border-left:1px solid #edd9bd;}
.pf-id-icon{width:clamp(25px,6cqi,43px);aspect-ratio:1;border-radius:50%;background:linear-gradient(145deg,#fff,#fff3df);box-shadow:0 1px 3px #6c4b1210;}
.pf-id-icon img{width:65%;height:65%;}
.pf-id-copy{display:flex;flex-direction:column;gap:3px;min-width:0;}
.pf-id-copy small{font-size:clamp(9px,2.15cqi,13px);line-height:1.2;color:#34435b;}
.pf-id-copy strong{font-size:clamp(10px,2.45cqi,16px);font-weight:800;line-height:1.25;overflow-wrap:anywhere;}
.pf-rating-card{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:clamp(8px,2.4cqi,20px);padding:clamp(10px,2.7cqi,20px);border:1px solid #efd9b8;border-radius:13px;background:linear-gradient(115deg,#fffdf8,#fbf6ed);}
.pf-rating-icon{width:clamp(44px,12cqi,82px);aspect-ratio:1;border-radius:13px;background:linear-gradient(145deg,#fff2d7,#ffeac0);}
.pf-rating-icon img{width:61%;height:61%;}
.pf-rating-copy{display:flex;flex-direction:column;gap:5px;min-width:0;}
.pf-rating-copy small{font-size:clamp(11px,2.5cqi,16px);font-weight:800;color:#111b34;line-height:1.3;}
.pf-rating-info{display:inline-flex;vertical-align:middle;margin-left:3px;}
.pf-rating-info img{width:15px;height:15px;}
.pf-rating-copy strong{font-size:clamp(25px,6cqi,42px);font-weight:850;line-height:1.15;font-variant-numeric:tabular-nums;color:#0c1835;overflow-wrap:anywhere;}
.pf-rating-status{border-left:1px solid #edd7b5;padding:9px 0 9px clamp(8px,2cqi,16px);display:flex;justify-content:center;align-items:center;min-width:0;}
.pf-rating-status .pf-badge{min-width:0!important;max-width:100%;box-sizing:border-box;padding:9px 13px!important;font-size:clamp(10px,2.35cqi,15px)!important;white-space:normal!important;text-align:center;font-weight:800!important;}
.pf-selected-reason-title{display:flex;align-items:center;gap:10px;font-size:clamp(14px,3cqi,20px);font-weight:800;color:#111b34;margin:0 0 9px;}
.pf-selected-reason-box{background:linear-gradient(115deg,#fff5e2,#fcf4e6);border-radius:12px;padding:clamp(12px,3cqi,22px);font-size:clamp(12px,2.55cqi,16px);line-height:1.55;color:#18243c;overflow-wrap:anywhere;}
.stApp .st-key-pf_factors_panel .pf-factors{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px!important;}
.stApp .st-key-pf_factors_panel .pf-factor{box-sizing:border-box;min-height:114px!important;padding:12px 5px!important;gap:6px!important;justify-content:center!important;border:1px solid #efdfc3!important;border-radius:11px!important;background:linear-gradient(145deg,#fff,#fffbf3)!important;}
.stApp .st-key-pf_factors_panel .pf-factor>span{height:30px!important;margin:0 0 3px!important;}
.stApp .st-key-pf_factors_panel .pf-factor strong{min-height:0!important;font-size:clamp(10px,2.2cqi,13px)!important;line-height:1.3!important;overflow-wrap:anywhere;}
.stApp .st-key-pf_factors_panel .pf-factor small{font-size:clamp(9px,1.9cqi,12px)!important;line-height:1.25!important;color:#526079!important;}
@container (max-width:420px){.pf-id-grid{gap:6px;}.pf-id-card{flex-direction:column;align-items:center;text-align:center;border-radius:12px;padding:7px 4px;}.pf-id-card + .pf-id-card::before{left:-4px;}.pf-id-copy{align-items:center;width:100%;}.pf-id-copy strong{font-size:10px;}.pf-rating-card{grid-template-columns:auto minmax(0,1fr) auto;gap:8px;}.pf-rating-status .pf-badge{padding:6px 7px!important;}}
@container (max-width:280px){.pf-id-grid,.stApp .st-key-pf_factors_panel .pf-factors{grid-template-columns:1fr;}.pf-id-card{flex-direction:row;text-align:left;}.pf-id-copy{align-items:flex-start;}.pf-id-card + .pf-id-card::before{display:none;}.pf-rating-card{grid-template-columns:auto minmax(0,1fr);}.pf-rating-status{grid-column:1/-1;border-left:0;border-top:1px solid #edd7b5;padding:8px 0 0;}}

/* Right-side priority panels — lighter typography, consistent with the page. */
.stApp :is(.st-key-pf_reason_panel,.st-key-pf_factors_panel) .pf-section-heading h3{
    font-weight:700!important;font-size:clamp(16px,3.2cqi,20px)!important;letter-spacing:normal!important;
}
.stApp :is(.st-key-pf_reason_panel,.st-key-pf_factors_panel) .pf-section-heading p{
    font-weight:400!important;font-size:clamp(11px,2.2cqi,13px)!important;
}
.stApp .st-key-pf_reason_panel .pf-selected-name strong{
    font-weight:600!important;font-size:clamp(13px,2.65cqi,17px)!important;letter-spacing:normal!important;
}
.stApp .st-key-pf_reason_panel .pf-id-copy small{font-weight:400!important;}
.stApp .st-key-pf_reason_panel .pf-id-copy strong{font-weight:600!important;letter-spacing:normal!important;}
.stApp .st-key-pf_reason_panel .pf-rating-copy small{font-weight:600!important;font-size:clamp(11px,2.3cqi,14px)!important;}
.stApp .st-key-pf_reason_panel .pf-rating-copy strong{font-weight:700!important;font-size:clamp(25px,5.4cqi,36px)!important;letter-spacing:normal!important;}
.stApp .st-key-pf_reason_panel .pf-rating-status .pf-badge{font-weight:600!important;}
.stApp .st-key-pf_reason_panel .pf-selected-reason-title{font-weight:600!important;font-size:clamp(14px,2.7cqi,18px)!important;}
.stApp .st-key-pf_reason_panel .pf-selected-reason-box{font-weight:400!important;}
.stApp .st-key-pf_reason_panel .pf-reason-empty-copy strong{font-weight:600!important;}
.stApp .st-key-pf_reason_panel .pf-reason-empty-copy p{font-weight:400!important;}
.stApp .st-key-pf_factors_panel .pf-factor strong{font-weight:600!important;}
.stApp .st-key-pf_factors_panel .pf-factor small{font-weight:400!important;}


.pf-id-grid.pf-id-grid-four{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;}
.pf-id-grid-four .pf-id-card::before{display:none!important;}
.pf-id-grid-four .pf-id-card{min-width:0;}
@container(max-width:280px){.pf-id-grid.pf-id-grid-four{grid-template-columns:1fr;}}
</style>
        """,
        unsafe_allow_html=True,
    )


def _frame(value: object) -> pd.DataFrame:
    if isinstance(value, pd.DataFrame):
        return value.copy()
    return pd.DataFrame()


def _weight_percent(weight: float) -> str:
    return f"{weight * 100:.2f}".rstrip("0").rstrip(".") + "%"


def _product_lookup(recommendations: pd.DataFrame, risk: pd.DataFrame) -> dict[str, dict[str, str]]:
    lookup: dict[str, dict[str, str]] = {}
    for frame in (recommendations, risk):
        if frame.empty or "SKU" not in frame.columns:
            continue
        for _, row in frame.iterrows():
            sku = str(row["SKU"])
            lookup.setdefault(
                sku,
                {
                    "Product": str(row.get("Product", "Unnamed product")),
                    "Category": str(row.get("Category", "Uncategorized")),
                },
            )
    return lookup


def _approved_with_products(mca: pd.DataFrame, lookup: dict[str, dict[str, str]]) -> pd.DataFrame:
    if mca.empty:
        return mca
    frame = mca.copy()
    if "Product" not in frame.columns:
        frame["Product"] = frame["SKU"].astype(str).map(lambda sku: lookup.get(sku, {}).get("Product", "Unnamed product"))
    if "Category" not in frame.columns:
        frame["Category"] = frame["SKU"].astype(str).map(
            lambda sku: lookup.get(sku, {}).get("Category", "Uncategorized")
        )
    return frame


def _render_weights_panel(criteria: tuple[str, ...], weights: dict[str, float]) -> None:
    st.markdown('<p class="priority-card-title">Priority Scoring Criteria</p>', unsafe_allow_html=True)
    st.markdown(
        '<p class="priority-card-copy">Shows how much each factor contributes to the overall priority score.</p>',
        unsafe_allow_html=True,
    )
    total_weight = 0.0
    for criterion in criteria:
        weight = float(weights.get(criterion, 0.0))
        total_weight += weight
        percent_label = _weight_percent(weight)
        progress_width = min(max(weight * 100.0, 0.0), 100.0)
        st.markdown(
            f"""
            <div class="priority-weight-row">
                <div class="priority-weight-header">
                    <span class="priority-weight-criterion">{html.escape(criterion)}</span>
                    <span>{percent_label}</span>
                </div>
                <div class="priority-progress">
                    <span style="width:{progress_width:.2f}%;"></span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    st.markdown(
        f'<div class="priority-total"><span>Total Criteria Weight</span><span>{_weight_percent(total_weight)}</span></div>',
        unsafe_allow_html=True,
    )


def _render_details(frame: pd.DataFrame, criteria: tuple[str, ...], weights: dict[str, float]) -> None:
    if frame.empty:
        return
    options = frame["SKU"].astype(str).tolist()
    labels = {
        str(row["SKU"]): f"{row['Product']} ({row['SKU']})"
        for _, row in frame.iterrows()
    }
    selected_sku = st.selectbox(
        "Review product details",
        options,
        format_func=lambda sku: labels.get(str(sku), str(sku)),
        key="priority_product_detail",
        label_visibility="collapsed",
    )
    row = frame.loc[frame["SKU"].astype(str).eq(str(selected_sku))].iloc[0]
    st.info(
        f"{row['Product']} is classified as {row.get('Priority Level', 'N/A')} Priority based on its sales performance, expected demand, and return rate."
    )

    detail_rows = []
    for criterion in criteria:
        weight = float(weights.get(criterion, 0.0))
        raw_val = row.get(criterion)
        norm_val = row.get(f"Normalized {criterion}")
        contrib_val = row.get(f"Weighted {criterion}")
        if norm_val is None and pd.notna(raw_val):
            norm_val = raw_val
        if contrib_val is None and pd.notna(norm_val) and pd.notna(weight):
            try:
                contrib_val = float(norm_val) * weight
            except (ValueError, TypeError):
                contrib_val = None
        detail_rows.append(
            {
                "Criterion": criterion,
                "Approved Weight": _weight_percent(weight),
                "Actual Value": raw_val,
                "Normalized Score": norm_val,
                "Weighted Contribution": contrib_val,
            }
        )

    detail_table = pd.DataFrame(detail_rows)
    st.markdown(
        detail_table.to_html(
            index=False,
            escape=True,
            border=0,
            classes="priority-detail-table",
        ),
        unsafe_allow_html=True,
    )


def _why_text(row: pd.Series) -> str:
    leaders = []
    for criterion in THREE_CRITERIA:
        col = f"Weighted {criterion}"
        if col in row and pd.notna(row[col]):
            leaders.append((criterion, float(row[col])))
    leaders.sort(key=lambda x: x[1], reverse=True)
    if leaders:
        return "Strongest contributions: " + ", ".join([c for c, _ in leaders[:2]])
    return "Details available from the approved priority score."


def _ranking_table(frame: pd.DataFrame) -> pd.DataFrame:
    table = frame.rename(
        columns={
            "Priority Rank": "Rank",
            "SKU Priority Score": "Priority Score",
            "Priority Level": "Priority",
        }
    ).copy()
    table["Why Prioritized"] = table.apply(_why_text, axis=1)
    columns = ["Rank", "Product", "SKU", "Priority Score", "Priority", "Why Prioritized"]
    return table[[column for column in columns if column in table.columns]]


def _render_ranking_table(frame: pd.DataFrame) -> None:
    display = frame.copy()
    if "Rank" in display.columns:
        display["Rank"] = pd.to_numeric(
            display["Rank"], errors="coerce"
        ).map(lambda value: "" if pd.isna(value) else f"{value:.0f}")
    if "Priority Score" in display.columns:
        display["Priority Score"] = pd.to_numeric(
            display["Priority Score"], errors="coerce"
        ).map(lambda value: "" if pd.isna(value) else f"{value:.3f}")

    table_html = display.to_html(
        index=False,
        escape=True,
        border=0,
        classes="priority-ranking-table",
    )
    st.markdown(
        '<div class="priority-ranking-scroll" role="region" '
        'aria-label="Product priority ranking" tabindex="0">'
        f"{table_html}</div>",
        unsafe_allow_html=True,
    )


def _render_empty_state_diagnostics(
    *,
    has_txns: bool,
    txns_count: int,
    has_stock: bool,
    stock_count: int,
    has_forecast: bool,
    forecast_count: int,
    has_returns: bool,
    refund_status: str,
    error_message: str | None,
) -> None:
    st.markdown('<div style="height: 0.5rem;"></div>', unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown(
            '<p class="priority-card-title">Product priorities: data readiness and guidance</p>',
            unsafe_allow_html=True,
        )
        st.markdown(
            '<p class="priority-card-copy">Product rankings require four connected inputs. Review the checklist to see what is available and what action is needed.</p>',
            unsafe_allow_html=True,
        )

        badge_ready = '<span style="background-color:#E6F4EA;color:#137333;font-weight:700;padding:2px 8px;border-radius:12px;font-size:0.75rem;">Ready</span>'
        badge_missing = '<span style="background-color:#FCE8E6;color:#C5221F;font-weight:700;padding:2px 8px;border-radius:12px;font-size:0.75rem;">Action Needed</span>'

        badge_review = '<span style="background-color:#EDF6FD;color:#28679A;font-weight:700;padding:2px 8px;border-radius:12px;font-size:0.75rem;">Needs Review</span>'
        refund_badge = badge_ready if refund_status == "Ready" else badge_review if refund_status == "Needs Review" else badge_missing
        refund_description = (
            "Evidence is loaded; review outstanding coverage or evidence issues in Upload &amp; Manage Data."
            if refund_status == "Needs Review" else
            "Coverage confirmed and recorded return rates ready." if refund_status == "Ready" and has_returns else
            "Evidence is validated; connected return rates are not available for this assessment." if refund_status == "Ready" else
            "Action needed: Upload the actual cleaned return/refund CSV and confirm its coverage in Upload &amp; Manage Data. Dates alone do not establish zero refunds."
        )
        c1, c2 = st.columns(2, gap="small")
        with c1:
            st.markdown(
                f"""
                <div style="border:1px solid #E5E7EB; border-radius:8px; padding:12px; margin-bottom:10px; background:#FAFAFA;">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                        <strong style="font-size:0.88rem;">1. Historical Sales Transactions</strong>
                        {badge_ready if has_txns else badge_missing}
                    </div>
                    <p style="margin:0; font-size:0.8rem; color:#6B7280;">
                        {f'Connected with {txns_count:,} orders to evaluate sales velocity.' if has_txns else 'Missing: Upload monthly sales workbooks in Upload & Manage Data.'}
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.markdown(
                f"""
                <div style="border:1px solid #E5E7EB; border-radius:8px; padding:12px; margin-bottom:10px; background:#FAFAFA;">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                        <strong style="font-size:0.88rem;">2. Current Stock Snapshot & Crosswalk</strong>
                        {badge_ready if has_stock else badge_missing}
                    </div>
                    <p style="margin:0; font-size:0.8rem; color:#6B7280;">
                        {f'Connected with {stock_count:,} active SKU mappings.' if has_stock else 'Missing: Validate a Shopee stock export in Upload & Manage Data to map active SKUs.'}
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                f"""
                <div style="border:1px solid #E5E7EB; border-radius:8px; padding:12px; margin-bottom:10px; background:#FAFAFA;">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                        <strong style="font-size:0.88rem;">3. SKU Demand Forecasts</strong>
                        {badge_ready if has_forecast else badge_missing}
                    </div>
                    <p style="margin:0; font-size:0.8rem; color:#6B7280;">
                        {f'Prepared for {forecast_count:,} SKUs to evaluate forecasted demand.' if has_forecast else 'Pending: Requires valid sales history and mapped active SKUs.'}
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.markdown(
                f"""
                <div style="border:1px solid #E5E7EB; border-radius:8px; padding:12px; margin-bottom:10px; background:#FAFAFA;">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                        <strong style="font-size:0.88rem;">4. Return/Refund Evidence</strong>
                        {refund_badge}
                    </div>
                    <p style="margin:0; font-size:0.8rem; color:#6B7280;">
                        {refund_description}
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown(
            """
            <div style="background:#F9FAFB; border-left:4px solid #1D4ED8; border-radius:4px; padding:12px 16px; margin-top:8px;">
                <strong style="color:#1E3A8A; font-size:0.88rem;">Next Steps for the Business Owner:</strong>
                <ol style="margin:6px 0 0; padding-left:20px; font-size:0.82rem; color:#374151; line-height:1.6;">
                    <li>Navigate to <strong>Upload &amp; Manage Data</strong> from the navigation menu.</li>
                    <li>Ensure your sales dataset and stock inventory snapshot are validated and connected.</li>
                    <li>Expand the <strong>Return/refund data — three-criterion priority score</strong> section to review existing evidence and coverage, or upload a replacement if needed.</li>
                    <li>Return here to view prioritized product rankings with balanced equal-third weights.</li>
                </ol>
                <p style="margin:8px 0 0; font-size:0.78rem; color:#6B7280; font-style:italic;">
                    Note: Under the approved three-criterion method (sales velocity, forecasted demand, recorded return/refund quantity rate), product costs and supplier lead times are not required.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if error_message:
            st.markdown(f'<p style="margin-top:10px; color:#B91C1C; font-size:0.82rem;">{html.escape(error_message)}</p>', unsafe_allow_html=True)


guard_protected_page()
with st.spinner("Preparing product priorities..."):
    ensure_derived_outputs_for_active_dataset(include_prescriptive=True)
render_page_shell("Product Priorities", "Action Planning · Prescriptive")
_inject_priority_styles()
st.html(IDENTITY_CSS)
compact_filter_styles("pf")

forecast_results = get_forecast_results() or {}
from utils.inventory_audit_view import input_dates
from utils.assessment_dates import context_for_rows
categories = approved_categories(forecast_results)
title = coverage_title("Product Priorities", "This page ranks products from the 3 selected categories to help you decide what needs attention.", categories)
st.markdown(f'''<div class="pf-hero"><div class="pf-hero-icon">{_pf_icon("layers", 46)}</div><div>{page_eyebrow(__file__)}<h1>{title}</h1><p>Discover which products deserve attention based on sales, expected demand, and recorded returns.</p></div></div>''', unsafe_allow_html=True)

if get_data_status() is not DataStatus.DATA_READY:
    empty_state("No data available", "Upload and process a Shopee export before reviewing product priority.")
    st.stop()

analytics = get_analytics_results() or {}
forecast = forecast_results.get("forecast_output")
if forecast is None or forecast.empty:
    info_message("Forecasted demand is not available for product priority scoring because this dataset has no eligible saved product forecast. Review data and mapping eligibility in Upload & Manage Data.")
    if get_forecast_error_message():
        info_message(get_forecast_error_message())


from utils.historical_assessment_ui import render_assessment_controls, check_assessment_authority
from utils.product_reference import identity_label
_pf_guidance_slot = st.empty()
with st.container(key="pf_assessment_layout"):
    _historical = render_assessment_controls(forecast_results, compact_page="pf")
    _pf_period_slot = st.empty()
if _historical is not None:
    categories = sorted(_historical["tables"]["risk_results"]["Category"].dropna().astype(str).unique())
audit = _historical["tables"]["mca_audit"] if _historical is not None else get_mca_audit()
mca_date_context = _historical["context"] if _historical is not None else context_for_rows(input_dates(forecast_results), audit)
with _pf_guidance_slot.container():
    if not mca_date_context.get("Operational Date Candidate") or mca_date_context.get("Historical Comparison Only", False):
        before_restock("Rankings use past sales, expected demand and recorded returns. Review only, not a current purchase plan. Update sales and confirm actual sellable stock before ordering.")
    else:
        before_restock("Review current stock before restocking. " + decision_guidance(mca_date_context, priorities=True))
with _pf_period_slot.container():
    compact_assessment_dates(mca_date_context)
is_three = audit is not None and THREE_RATE in audit.columns if audit is not None else False

mca = _historical["tables"]["mca_results"] if _historical is not None else _frame(get_mca_results())
excluded = pd.DataFrame()
if _historical is not None:
    excluded = audit.loc[~audit["MCA Eligible"].fillna(False)]

def _pf_excluded_products():
    if not excluded.empty:
        with st.expander(f"Products not ranked ({len(excluded):,})"):
            st.caption("These products could not be ranked because some required records were missing or invalid.")
            public_excluded = public_export(excluded)
            st.dataframe(public_excluded[[c for c in ("Item Code", "Product", "Product Reference", "MCA Status", "Return Review Status") if c in public_excluded]], hide_index=True)

if _historical is not None and mca.empty:
    _pf_excluded_products()
    st.info("No products have enough information to rank for this date. Choose another date or review the missing records.")
    st.stop()
if mca.empty:
    error_message = get_prescriptive_error_message()
    txns = get_prepared_transactions()
    has_txns = txns is not None and not getattr(txns, "empty", True)
    txns_count = len(txns) if has_txns else 0

    crosswalk = get_inventory_crosswalk()
    has_stock = crosswalk is not None and not getattr(crosswalk, "empty", True)
    stock_count = len(crosswalk) if has_stock else 0

    has_forecast = forecast is not None and not getattr(forecast, "empty", True)
    forecast_count = len(forecast["SKU"].unique()) if has_forecast and "SKU" in forecast.columns else 0

    has_returns = (
        audit is not None and THREE_RATE in audit.columns and audit[THREE_RATE].notna().any()
    )

    from mca_refresh import review_path
    from return_refund_store import load_upload_summary
    refund_status = refund_dataset_status(load_upload_summary(review_path()))

    _render_empty_state_diagnostics(
        has_txns=has_txns,
        txns_count=txns_count,
        has_stock=has_stock,
        stock_count=stock_count,
        has_forecast=has_forecast,
        forecast_count=forecast_count,
        has_returns=has_returns,
        refund_status=refund_status,
        error_message=error_message,
    )
    st.stop()

active_criteria, active_weights = _get_active_criteria_and_weights(mca, audit)

risk = _historical["tables"]["risk_results"] if _historical is not None else _frame(get_risk_results())
recommendations = _historical["tables"]["recommendation_results"] if _historical is not None else _frame(get_recommendation_results())
lookup = _product_lookup(recommendations, risk)
approved_ranked = _approved_with_products(mca, lookup)
if _historical is None:
    approved_ranked = attach_verified_variation(approved_ranked, get_prepared_transactions(), forecast_results.get("sku_mapping"))
    from utils.product_reference import attach_stock_identifiers
    approved_ranked = attach_stock_identifiers(approved_ranked, get_inventory_crosswalk(), forecast_results.get("sku_mapping"))

saved_ranks = pd.to_numeric(approved_ranked.get("Priority Rank", pd.Series(index=approved_ranked.index, dtype=float)), errors="coerce")
if saved_ranks.isna().any() or not np.isfinite(saved_ranks).all() or saved_ranks.lt(1).any() or saved_ranks.mod(1).ne(0).any():
    st.info("Saved priority ranks are unavailable. Regenerate the assessment from validated inputs.")
    st.stop()
approved_ranked = approved_ranked.assign(**{"Priority Rank": saved_ranks}).sort_values("Priority Rank", kind="stable")


approved_ranked = display_rows(approved_ranked, "Category", categories)
if not categories or approved_ranked.empty:
    st.info("Rankings within the approved category scope are unavailable.")
    st.stop()

period_by_sku = pd.Series(dtype=object)
if isinstance(audit, pd.DataFrame) and {"SKU", "MCA Period Start", "MCA Period End"}.issubset(audit):
    valid_audit = audit.loc[audit["SKU"].astype(str).isin(approved_ranked["SKU"].astype(str))]
    if "MCA Eligible" in valid_audit.columns:
        valid_audit = valid_audit.loc[valid_audit["MCA Eligible"].eq(True)]
    if "Date Evidence Consistent" in valid_audit.columns:
        valid_audit = valid_audit.loc[valid_audit["Date Evidence Consistent"].eq(True)]
    periods = valid_audit[["SKU", "MCA Period Start", "MCA Period End"]].dropna().drop_duplicates()
    periods = periods.loc[~periods["SKU"].duplicated(keep=False)]
    for _, row in periods.iterrows():
        start, end = saved_date(row["MCA Period Start"]), saved_date(row["MCA Period End"])
        if start and end:
            period_by_sku.loc[str(row["SKU"])] = f"{start:%b %d, %Y} – {end:%b %d, %Y}"

available_periods = tuple(sorted(period_by_sku.unique()))
all_periods = "All saved periods" if available_periods else "Period unavailable"
single_period = len(available_periods) == 1 and approved_ranked["SKU"].astype(str).isin(period_by_sku.index).all()
period_options = available_periods if single_period else (all_periods, *available_periods)


@st.fragment
def _render_priority_interactions():
    from utils.auth import is_authenticated
    if not is_authenticated():
        st.rerun(scope="app")
    check_assessment_authority(_historical)
    present_levels = set(
        approved_ranked.get("Priority Level", pd.Series(dtype=str))
        .dropna()
        .astype(str)
        .str.strip()
    ) - {""}
    priority_options = ("All Priorities",) + tuple(
        lvl for lvl in ("High", "Medium", "Low") if lvl in present_levels
    ) + tuple(sorted(present_levels - {"High", "Medium", "Low"}))
    with st.container(key="pf_combined_filters"):
        period, priority, search, category = filter_panel("pf", [
            ("Analysis period", "select", period_options[0], period_options),
            ("Priority level", "select", "All Priorities", priority_options),
            ("Product / Item Code search", "search", "", ()),
            ("Category", "select", ALL_CATEGORIES, (ALL_CATEGORIES, *categories)),
        ], scope=(_historical["key"] if _historical is not None else "latest",), compact=True,
           render_header=lambda: compact_filter_heading("Filter Results", "Narrow down products by sales period, priority, or category."),
           field_labels={0: "Sales period", 2: "Find a product"},
           option_labels={0: {"All saved periods": "All Available Periods", "Period unavailable": "Date Unavailable"},
                          1: {"High": "High Priority", "Medium": "Medium Priority", "Low": "Low Priority"}})
        ranked = display_rows(approved_ranked, "Category", categories, category, search)
        if period != all_periods and not single_period:
            ranked = ranked.loc[ranked["SKU"].astype(str).map(period_by_sku).eq(period)]
        levels = ranked.get("Priority Level", pd.Series("", index=ranked.index)).astype(str).str.casefold()
        if priority != "All Priorities":
            ranked = ranked.loc[levels.eq(priority.casefold())]
            levels = levels.loc[ranked.index]

        ranked = exact_product_filter("pf", ranked, compact=True)
        levels = levels.loc[ranked.index]

    for col, title, value, subtitle, kind, symbol in zip(
        st.columns(3, gap="medium"),
        ("High Priority", "Medium Priority", "Products Reviewed"),
        (int(levels.eq("high").sum()), int(levels.eq("medium").sum()), len(ranked)),
        ("Focus on these products first.", "Review and plan as needed.", "Based on available records."),
        ("red", "gold", "slate"), ("trophy", "scale", "layers"),
    ):
        with col:
            st.markdown(f'<div class="pf-kpi pf-{kind}"><div class="pf-kpi-icon">{_pf_icon(symbol, 42)}</div><div class="pf-kpi-copy"><strong>{title}</strong><b>{value:,}</b><span>{subtitle}</span></div></div>', unsafe_allow_html=True)

    left, right = st.columns((1.17, 1), gap="medium", vertical_alignment="top")
    with left:
        with st.container(key="pf_ranking_panel"):
            st.markdown(f'''<div class="pf-section-heading"><span class="pf-heading-icon">{_pf_icon("list", 36)}</span><div><h3>Product Ranking</h3><p>Products are ranked by recent sales, expected demand, and recorded returns.</p></div></div>''', unsafe_allow_html=True)
            per_page = 6
            page_count = max(1, (len(ranked) + per_page - 1) // per_page)
            current_page = min(max(1, int(st.session_state.get("pf_page", 1))), page_count)
            st.session_state["pf_page"] = current_page
            shown = ranked.iloc[(current_page - 1) * per_page:current_page * per_page]
            rows_html = []
            for pos, (_, record) in enumerate(shown.iterrows(), start=(current_page - 1) * per_page + 1):
                rank_value = record["Priority Rank"]
                try:
                    rank_text = str(int(float(rank_value)))
                except (ValueError, TypeError):
                    rank_text = "Unavailable"
                score_value = pd.to_numeric(pd.Series([record.get("SKU Priority Score")]), errors="coerce").iloc[0]
                score_text = f"{score_value:.3f}" if pd.notna(score_value) else "Unavailable"
                level = str(record.get("Priority Level", "Unavailable"))
                level_class = level.lower() if level.lower() in ("high", "medium", "low") else "other"
                rows_html.append(
                    f'<tr><td class="pf-rank">{html.escape(rank_text)}</td><td class="pf-product">'
                    '<div class="pf-product-line"><span class="pf-rank-box">' + _pf_badge_icon("box", 22)
                    + '</span><div class="pf-product-copy"><span>' + html.escape(display_product(record))
                    + '</span>' + _pf_item_badge(record) + '</div></div></td>'
                    + f'<td class="pf-score">{score_text}</td><td><span class="pf-badge pf-badge-{level_class}">'
                    + _pf_badge_icon(level_class, 14) + html.escape(level) + '</span></td></tr>'
                )
            if not rows_html:
                rows_html.append('<tr><td colspan="4" class="pf-no-results">No products match the selected filters.</td></tr>')
            st.html('<div class="pf-table-wrap"><table class="pf-table"><thead><tr><th>Rank</th><th>Product</th><th>Overall Rating <span title="Approved weighted priority score">ⓘ</span></th><th>Priority</th></tr></thead><tbody>' + ''.join(rows_html) + '</tbody></table></div>')
            with st.container(key="pf_rank_footer"):
                download_col, nav_col = st.columns((1.2, 1), gap="small", vertical_alignment="center")
                with download_col:
                    if not ranked.empty:
                        export = ranked.copy()
                        if isinstance(audit, pd.DataFrame) and {"SKU", "MCA Period Start", "MCA Period End"}.issubset(audit) and "MCA Period Start" not in export:
                            export = export.merge(audit[["SKU", "MCA Period Start", "MCA Period End"]], on="SKU", how="left", validate="one_to_one")
                        export = export.assign(**mca_date_context)
                        st.download_button(
                            "Download Product Rankings", cached_public_csv(st.session_state,"pf",export,encoding=None), ("historical_product_rankings.csv" if _historical is not None else "mca_rankings.csv"), "text/csv",
                            key="pf_ranking_export", type="primary", icon=":material/download:", on_click="ignore", width="content",
                        )
                with nav_col:
                    _pf_rank_navigation(current_page, page_count, len(ranked))
                if len(ranked):
                    st.caption(f"Showing {(current_page-1)*per_page+1}–{min(current_page*per_page,len(ranked))} of {len(ranked)} products")
                else:
                    st.caption("Showing 0 products")
    with right:
        with st.container(key="pf_reason_panel"):
            st.markdown(f'''<div class="pf-section-heading"><span class="pf-heading-icon">{_pf_detail_icon("target", 36)}</span><div><h3>Why Is This Product a Priority?</h3><p>Select a product to see the main reasons for its ranking.</p></div></div>''', unsafe_allow_html=True)
            # The main exact product filter is the sole selection control.
            selected = ranked.iloc[0] if len(ranked) == 1 else None
            if ranked.empty:
                st.info("No matching products are available for the breakdown.")
            elif selected is None:
                _pf_render_reason_empty()
            else:
                st.html(_pf_selected_product_html(selected, approved_ranked))
        with st.container(key="pf_factors_panel"):
            st.html(_pf_scoring_factors_html())



_render_priority_interactions()
_pf_excluded_products()

