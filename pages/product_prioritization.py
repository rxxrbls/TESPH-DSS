"""Client-facing MCA product-priority page using approved results."""

from __future__ import annotations

import html
from urllib.parse import quote

import numpy as np
import pandas as pd
import streamlit as st
from utils.release_presentation import item_code_label, public_export, attach_verified_variation, display_product
from utils.restock_guidance import before_restock, decision_guidance
from utils.icons import icon_svg
from utils.display_filters import (
    ALL_CATEGORIES, approved_categories, coverage_title, display_rows,
    filter_panel, saved_date, exact_product_filter,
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

forecast_results = get_forecast_results() or {}
from utils.inventory_audit_view import input_dates
from utils.assessment_dates import context_for_rows
categories = approved_categories(forecast_results)
title = coverage_title("Products to Focus On", "This page ranks products from the 3 selected categories to help you decide what needs attention.", categories)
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


audit = get_mca_audit()
mca_date_context = context_for_rows(input_dates(forecast_results), audit)
is_three = audit is not None and THREE_RATE in audit.columns if audit is not None else False

mca = _frame(get_mca_results())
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

risk = _frame(get_risk_results())
recommendations = _frame(get_recommendation_results())
lookup = _product_lookup(recommendations, risk)
approved_ranked = _approved_with_products(mca, lookup)
approved_ranked = attach_verified_variation(approved_ranked, get_prepared_transactions(), forecast_results.get("sku_mapping"))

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
    before_restock(
        "These rankings highlight products based on past sales, expected demand, and recorded returns. Review current stock before restocking. "
        + decision_guidance(mca_date_context, priorities=True)
    )
    present_levels = set(
        approved_ranked.get("Priority Level", pd.Series(dtype=str))
        .dropna()
        .astype(str)
        .str.strip()
    ) - {""}
    priority_options = ("All Priorities",) + tuple(
        lvl for lvl in ("High", "Medium", "Low") if lvl in present_levels
    ) + tuple(sorted(present_levels - {"High", "Medium", "Low"}))
    period, priority, search, category = filter_panel("pf", [
        ("Analysis period", "select", period_options[0], period_options),
        ("Priority level", "select", "All Priorities", priority_options),
        ("Product / Item Code search", "search", "", ()),
        ("Category", "select", ALL_CATEGORIES, (ALL_CATEGORIES, *categories)),
    ])
    ranked = display_rows(approved_ranked, "Category", categories, category, search)
    if period != all_periods and not single_period:
        ranked = ranked.loc[ranked["SKU"].astype(str).map(period_by_sku).eq(period)]
    levels = ranked.get("Priority Level", pd.Series("", index=ranked.index)).astype(str).str.casefold()
    if priority != "All Priorities":
        ranked = ranked.loc[levels.eq(priority.casefold())]
        levels = levels.loc[ranked.index]

    ranked = exact_product_filter("pf", ranked)
    levels = levels.loc[ranked.index]

    st.markdown(
        '<div class="pf-how-priorities"><strong>How Product Priorities Work</strong>'
        '<p>Products are ranked based on sales, expected demand, and returns. '
        'Review your sales, stock, and customer returns before deciding what to restock.</p></div>',
        unsafe_allow_html=True,
    )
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
            st.markdown(f'''<div class="pf-section-heading"><span class="pf-heading-icon">{_pf_icon("chart", 36)}</span><div><h3>Product Ranking</h3><p>Products are ranked using the implemented weighted method that considers sales activity, expected demand, and product returns.</p></div></div>''', unsafe_allow_html=True)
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
                rows_html.append(f'<tr><td class="pf-rank">{html.escape(rank_text)}</td><td class="pf-product">{html.escape(display_product(record))}<br><small>{html.escape(item_code_label(record.get("SKU")))}</small></td><td class="pf-score">{score_text}</td><td><span class="pf-badge pf-badge-{level_class}">{html.escape(level)}</span></td></tr>')
            if not rows_html:
                rows_html.append('<tr><td colspan="4" class="pf-no-results">No products match the selected filters.</td></tr>')
            st.markdown('<div class="pf-table-wrap"><table class="pf-table"><thead><tr><th>Rank</th><th>Product</th><th>Overall Rating <span title="Approved weighted priority score">ⓘ</span></th><th>Priority</th></tr></thead><tbody>' + ''.join(rows_html) + '</tbody></table></div>', unsafe_allow_html=True)
            with st.container(key="pf_footer"):
                download_col, nav_col = st.columns((1.8, 1), gap="small", vertical_alignment="center")
                with download_col:
                    if not ranked.empty:
                        export = mca.loc[mca["SKU"].astype(str).isin(ranked["SKU"].astype(str))].copy()
                        if isinstance(audit, pd.DataFrame) and {"SKU", "MCA Period Start", "MCA Period End"}.issubset(audit):
                            export = export.merge(audit[["SKU", "MCA Period Start", "MCA Period End"]], on="SKU", how="left", validate="one_to_one")
                        export = export.assign(**mca_date_context)
                        st.download_button(
                            "Download MCA Rankings", public_export(export).to_csv(index=False), "mca_rankings.csv", "text/csv",
                            key="pf_ranking_export", type="primary", icon=":material/download:", on_click="ignore", width="content",
                        )
                    if len(ranked):
                        st.caption(f"Showing {(current_page-1)*per_page+1}–{min(current_page*per_page,len(ranked))} of {len(ranked)} products")
                    else:
                        st.caption("Showing 0 products")
                with nav_col:
                    with st.container(key="pf_pagination"):
                        first_page = max(1, min(current_page - 1, max(1, page_count - 2)))
                        page_numbers = list(range(first_page, min(first_page + 3, page_count + 1)))
                        nav = st.columns(len(page_numbers) + 2, gap="small")
                        with nav[0]:
                            if st.button("❮", key="pf_prev", disabled=current_page == 1, width="stretch"):
                                st.session_state["pf_page"] = current_page - 1
                                st.rerun(scope="fragment")
                        for idx, page_num in enumerate(page_numbers):
                            with nav[idx+1]:
                                if st.button(str(page_num), key=f"pf_num_{idx}_{page_num}", type="primary" if page_num == current_page else "secondary", width="stretch"):
                                    st.session_state["pf_page"] = page_num
                                    st.rerun(scope="fragment")
                        with nav[-1]:
                            if st.button("❯", key="pf_next", disabled=current_page >= page_count, width="stretch"):
                                st.session_state["pf_page"] = current_page + 1
                                st.rerun(scope="fragment")
    with right:
        with st.container(key="pf_reason_panel"):
            st.markdown(f'''<div class="pf-section-heading"><span class="pf-heading-icon">{_pf_icon("target", 36)}</span><div><h3>Why Is This Product a Priority?</h3><p>Select a product to see the main reasons for its ranking.</p></div></div>''', unsafe_allow_html=True)
            if ranked.empty:
                st.info("No matching products are available for the breakdown.")
                return
            # The main exact product filter is the sole selection control.
            selected = ranked.iloc[0] if len(ranked) == 1 else None
            if selected is None:
                illustration = quote(icon_svg("clipboard_search", size=52, color="#d99100"), safe="")
                st.html(
                    '<div class="tesph-priority-empty"><span aria-hidden="true">'
                    + f'<img src="data:image/svg+xml,{illustration}" width="52" height="52" alt="">'
                    + '</span><strong>Choose a product to view details</strong>'
                    '<p>Select a product from the ranking table to see its score, priority level, and reasons.</p>'
                    '<small>Use Select Product above to choose a ranked product.</small></div>'
                )
            else:
                st.markdown("**" + html.escape(display_product(selected)) + "**")
                st.caption(item_code_label(selected.get("SKU")))
                selected_score = pd.to_numeric(pd.Series([selected.get("SKU Priority Score")]), errors="coerce").iloc[0]
                selected_score_text = f"{selected_score:.3f}" if pd.notna(selected_score) else "Unavailable"
                selected_level = str(selected.get("Priority Level", "Unavailable"))
                selected_class = selected_level.lower() if selected_level.lower() in ("high", "medium", "low") else "other"
                st.markdown(f'<div class="pf-overall"><div class="pf-overall-icon">{_pf_icon("trophy", 37)}</div><div><small>Overall Priority Rating</small><strong>{selected_score_text}</strong></div><span class="pf-badge pf-badge-{selected_class}">{html.escape(selected_level)} Priority</span></div>', unsafe_allow_html=True)
                reason = priority_reason(selected, approved_ranked)
                st.markdown(f'<div class="pf-reason-title"><span>{_pf_icon("chart", 24)}</span> Key Reason</div><div class="pf-reason-box">' + html.escape(reason) + '</div>', unsafe_allow_html=True)
        with st.container(key="pf_factors_panel"):
            st.markdown(f'''<div class="pf-section-heading"><span class="pf-heading-icon">{_pf_icon("scale", 36)}</span><div><h3>How Are Priorities Decided?</h3><p>The system evaluates three business factors to determine relative catalog priority (each weighted equally at 33.33%). Relative priority indicates strategic catalog focus, not restocking urgency.</p></div></div>''', unsafe_allow_html=True)
            st.markdown(f'''<div class="pf-factors"><div class="pf-factor"><span>{_pf_icon("cart", 34)}</span><strong>How Quickly It Sells</strong><small>(Sales Velocity)</small></div><div class="pf-factor"><span>{_pf_icon("chart", 34)}</span><strong>Expected Product Demand</strong><small>(Forecasted Demand)</small></div><div class="pf-factor"><span>{_pf_icon("returns", 34)}</span><strong>Product Return Rate</strong><small>(Recorded Returns)</small></div></div>''', unsafe_allow_html=True)



_render_priority_interactions()

