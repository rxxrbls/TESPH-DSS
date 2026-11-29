"""Compact, visible date/coverage safeguards for normal decision pages."""
from html import escape
import streamlit as st
from utils.state import get_inventory_snapshot_metadata


def before_restock(message):
    st.html(
        """
        <style>
        .tesph-before-restock {
            display:flex; gap:14px; align-items:center; padding:14px 16px;
            border:1px solid #e8bd72; border-radius:13px; background:#fff;
            margin:10px 0 14px; color:#17243b;
        }
        .tesph-before-restock-icon {
            display:block; flex:0 0 46px; height:46px; border-radius:10px;
            background:linear-gradient(#fff8e9, #fbe7bc);
        }
        .tesph-before-restock-icon::before {
            content:""; display:block; width:100%; height:100%;
            background:center / 30px 30px no-repeat
                url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23a66d08' stroke-width='1.7' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M9 5H6a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-3'/%3E%3Cpath d='M9 6V5a3 3 0 0 1 6 0v1Z M8 13l3 3 5-6'/%3E%3C/svg%3E");
        }
        .tesph-before-restock > div { border-left:1px solid #ead5ae; padding-left:14px; min-width:0; }
        .tesph-before-restock strong { display:block; font-size:1.04rem; }
        .tesph-before-restock p { margin:3px 0 0; font-size:.86rem; line-height:1.5; }
        </style>
        <section class="tesph-before-restock" aria-label="Before you restock">
            <span class="tesph-before-restock-icon" aria-hidden="true"></span>
            <div><strong>Before You Restock</strong><p>"""
        + escape(message)
        + "</p></div></section>"
    )


def decision_guidance(context, *, priorities=False):
    stock_note = ""
    if not priorities and (get_inventory_snapshot_metadata() or {}).get("stock_definition_status") == "pending_client_confirmation":
        stock_note = " The recorded quantities still need confirmation as sellable stock."
    if not context.get('Operational Date Candidate'):
        if priorities:
            return 'Historical rankings may include evidence exported later. Use updated sales and stock records for current purchasing decisions.'
        return ('Historical review only: forecast '+str(context.get('Forecast Start','Unavailable'))+' to '+str(context.get('Forecast End','Unavailable'))+', stock dated '+str(context.get('Stock Snapshot Date','Unavailable'))+'. These dates do not support current purchasing. Update sales and verify actual stock before ordering.' + stock_note)
    return 'Confirm supplier information before ordering. Use these results to support your review.' + stock_note
