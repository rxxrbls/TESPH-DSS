"""Presentation-only product identity components. Never change product matching."""
from html import escape
import pandas as pd
from utils.release_presentation import item_code_label, record_code_verified


def identity_parts(record):
    """Preserve the existing rule: show the reference only if the item code is missing or unverified."""
    label = item_code_label(record.get("SKU"), verified=record_code_verified(record))
    missing = label.startswith("Item code ")
    label = {"Item code unavailable": "Item Code: Not provided",
             "Item code not verified": "Item Code: Not verified"}.get(label, label)
    ref = record.get("Product Reference", "")
    reference = str(ref) if missing and pd.notna(ref) and str(ref).strip() else None
    return label, reference


def _icon(path):
    return ('<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            + path + '</svg>')


def identity_markup(record):
    label, ref = identity_parts(record)
    tag = _icon('<path d="M3 3h8l10 10-8 8L3 11Z"/><circle cx="7.5" cy="7.5" r="1.3"/>')
    fingerprint = _icon('<path d="M4 12a8 8 0 0 1 16 0M7 14v-2a5 5 0 0 1 10 0v3M10 19v-7a2 2 0 0 1 4 0v5m-7 0v2m10-1v3m-4-1v2"/>')
    code = '<span class="tesph-id-code">' + tag + '<span>' + escape(label) + '</span></span>'
    reference = ('<span class="tesph-id-ref">' + fingerprint + '<span class="tesph-id-ref-copy">'
                 '<span class="tesph-id-ref-label">Product Reference</span><span class="tesph-id-ref-value">'
                 + escape(ref) + '</span></span></span>') if ref else ''
    return '<span class="tesph-id-stack">' + code + reference + '</span>'


IDENTITY_CSS = """<style>
.tesph-id-stack{display:flex;flex-direction:column;align-items:flex-start;gap:5px;min-width:0;max-width:100%;margin-top:3px;font-size:11px;line-height:1.3;font-weight:400;}
.tesph-id-stack .tesph-id-code,.tesph-id-stack .tesph-id-ref{display:inline-flex;align-items:center;gap:5px;max-width:100%;min-width:0;box-sizing:border-box;text-align:left;white-space:normal;overflow-wrap:anywhere;}
.tesph-id-stack .tesph-id-code{background:#eef0f2;color:#526178;border-radius:999px;padding:4px 8px;font-weight:500;}
.tesph-id-stack .tesph-id-ref{background:#fff7e8;color:#805b20;border:1px solid #efdfbf;border-radius:8px;padding:5px 8px;align-items:flex-start;}
.tesph-id-stack svg{flex:0 0 14px;width:14px;height:14px;display:block;color:inherit;}
.tesph-id-stack .tesph-id-ref svg{color:#c28a19;margin-top:1px;}
.tesph-id-stack .tesph-id-code>span,.tesph-id-stack .tesph-id-ref-copy{min-width:0;max-width:100%;overflow-wrap:anywhere;}
.tesph-id-stack .tesph-id-ref-copy{display:flex;flex-direction:column;gap:2px;}
.tesph-id-stack .tesph-id-ref-label{font-size:10px;font-weight:600;color:#986a17;}
.tesph-id-stack .tesph-id-ref-value{font-size:10.5px;font-weight:400;color:#735a30;overflow-wrap:anywhere;word-break:normal;}
</style>"""

