"""Compact, visible date/coverage safeguards for normal decision pages."""
from html import escape
import streamlit as st


def before_restock(message):
    st.html('''<style>.tesph-before-restock{display:flex;gap:14px;align-items:center;padding:14px 16px;border:1px solid #e8bd72;border-radius:13px;background:#fffaf1;margin:10px 0 14px;color:#17243b}.tesph-before-restock-icon{display:grid;place-items:center;flex:0 0 46px;height:46px;background:#fff0cf;border-radius:10px;color:#b87806}.tesph-before-restock strong{display:block;font-size:1.04rem}.tesph-before-restock p{margin:3px 0 0;font-size:.86rem;line-height:1.5}</style>''' +
        '<section class="tesph-before-restock" aria-label="Before you restock"><span class="tesph-before-restock-icon" aria-hidden="true"><svg width="27" height="27" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="4" width="14" height="18" rx="2"/><rect x="9" y="2" width="6" height="4" rx="1"/><path d="m8 13 3 3 5-6"/></svg></span><div><strong>Before you restock</strong><p>'+escape(message)+'</p></div></section>')


def decision_guidance(context, *, priorities=False):
    if not context.get('Operational Date Candidate'):
        if priorities:
            return 'These rankings use recorded historical sales and returns, including later-exported evidence. They show catalog focus, not current purchasing urgency. Confirm updated sales and stock before ordering.'
        return ('Historical review only: forecast '+str(context.get('Forecast Start','Unavailable'))+' to '+str(context.get('Forecast End','Unavailable'))+', stock dated '+str(context.get('Stock Snapshot Date','Unavailable'))+'. These dates do not support current purchasing. Update sales and verify actual stock before ordering.')
    return 'Check the recorded stock against actual inventory and confirm recent sales and supplier information before ordering. These results support review, not automatic purchasing.'
