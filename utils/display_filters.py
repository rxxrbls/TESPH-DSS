"""Shared display filters and product-scope help for analytical pages."""

from datetime import date, timedelta
from html import escape
from typing import Optional

import pandas as pd
import streamlit as st

from category_scope import selected_categories
from utils.filter_backend import display_rows, sales_filter_rows
from utils.filter_identity import product_choices, exact_product_rows


ALL_CATEGORIES = "All Categories"


def approved_categories(results):
    return sorted(selected_categories(results.get("category_eligibility")))


def coverage_title(title, description, categories=()):
    if categories:
        description += " Eligible categories: " + ", ".join(categories) + "."
    st.html("""
    <style>
    .products-title {display:inline-flex;align-items:center;flex-wrap:wrap;gap:.35rem .85rem}
    .products-help {color:#63522f;font-size:.75rem;font-weight:600;letter-spacing:normal;
        line-height:1.4;cursor:help}
    .products-tooltip {display:none;position:fixed;inset:auto;margin:0;border:0;
        box-sizing:border-box;width:320px;max-width:calc(100vw - 16px);
        padding:.6rem .75rem;border-radius:.5rem;background:#17243b;color:white;
        font-size:.8rem;font-weight:600;line-height:1.4;text-align:left;
        white-space:normal;overflow-wrap:anywhere;overflow:auto;box-shadow:0 4px 12px #17243b33}
    .products-tooltip:popover-open {display:block}
    </style>
    <script>
    (() => {
        if (document.documentElement.dataset.productsTooltip) return;
        document.documentElement.dataset.productsTooltip = "ready";
        let active, closeTimer;

        function close() {
            clearTimeout(closeTimer);
            if (active?.matches(":popover-open")) active.hidePopover();
            active = null;
        }

        function position() {
            if (!active?.isConnected) return close();
            const icon = active.parentElement.querySelector(".products-help-icon");
            const anchor = icon.getBoundingClientRect();
            const gap = 8;
            const viewportWidth = document.documentElement.clientWidth;
            const viewportHeight = document.documentElement.clientHeight;
            const top = anchor.bottom + gap;
            if (anchor.bottom < 0 || top >= viewportHeight) return close();

            // Keep the popover in the top layer to escape the heading's overflow clipping.
            // Shift left only when the icon is too close to the viewport's right edge.
            const width = active.getBoundingClientRect().width;
            active.style.left = Math.max(gap, Math.min(anchor.left, viewportWidth - width - gap)) + "px";
            active.style.top = top + "px";
            active.style.maxHeight = viewportHeight - top + "px";
        }

        function show(event) {
            const trigger = event.target.closest?.(".products-help");
            if (!trigger) return;
            const tooltip = trigger.querySelector(".products-tooltip");
            if (!tooltip?.showPopover) return;
            clearTimeout(closeTimer);
            if (tooltip !== active) {
                close();
                active = tooltip;
                tooltip.setAttribute("popover", "manual");
                tooltip.showPopover();
            }
            position();
        }

        function leave(event) {
            const trigger = event.target.closest?.(".products-help");
            if (!trigger || active?.parentElement !== trigger || trigger.contains(event.relatedTarget)) return;
            closeTimer = setTimeout(() => {
                if (!trigger.matches(":hover, :focus-within")) close();
            }, 150);
        }

        document.addEventListener("pointerover", show);
        document.addEventListener("pointerout", leave);
        document.addEventListener("focusin", show);
        document.addEventListener("focusout", leave);
        document.addEventListener("keydown", event => { if (event.key === "Escape") close(); });
        window.addEventListener("resize", () => { if (active) position(); });
        document.addEventListener("scroll", () => { if (active) position(); }, true);
    })();
    </script>
    """, unsafe_allow_javascript=True)
    return (
        f'<span class="products-title">{escape(title)}'
        '<span class="products-help" tabindex="0" aria-describedby="product-coverage">'
        '<span class="products-help-icon" aria-hidden="true">&#9432;</span> Which products are included?'
        f'<span class="products-tooltip" id="product-coverage" role="tooltip">'
        f'{escape(description)}</span></span></span>'
    )


def filter_panel(page, fields, *, scope=(), render_header=None):
    """Render form fields and return their last submitted values."""
    state_key = f"{page}_display_filters"
    identity = (st.session_state.get("authenticated_username"),
                st.session_state.get("active_dataset_id"),
                st.session_state.get("inventory_snapshot_id") if page not in ("dashboard", "sales") else None,
                scope, fields)
    defaults = [default for _, _, default, _ in fields]
    if st.session_state.get(state_key + "_identity") != identity:
        st.session_state[state_key + "_identity"] = identity
        st.session_state[state_key] = defaults
        st.session_state.pop(f"{page}_exact_product", None)
        st.session_state[f"{page}_page"] = 1
        for index, default in enumerate(defaults):
            st.session_state[f"{state_key}_{index}"] = default
    applied = st.session_state[state_key]

    def reset():
        st.session_state[state_key] = defaults
        st.session_state.pop(f"{page}_exact_product", None)
        st.session_state[f"{page}_page"] = 1
        for index, default in enumerate(defaults):
            st.session_state[f"{state_key}_{index}"] = default
        if page == "sales":
            st.session_state["sp_review_page"] = 1

    st.html("""
    <style>
    [class*="st-key-display_panel_"] {
        box-sizing:border-box;min-width:0;max-width:100%;
        padding:1rem;border:1px solid #e9ddc5;border-radius:14px;background:#fffaf0;
    }
    /* Wrap against the form's available width, including when the sidebar is open. */
    [class*="st-key-display_panel_"] [data-testid="stHorizontalBlock"] {
        box-sizing:border-box;width:100%;min-width:0;
        flex-wrap:wrap;align-items:flex-end;gap:.75rem;
    }
    [class*="st-key-display_panel_"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
        --filter-basis:11rem;
        flex:1 1 min(100%, var(--filter-basis));width:auto;min-width:0;max-width:100%;
    }
    [class*="st-key-display_panel_"] [data-testid="stColumn"]:has([data-testid="stDateInput"]) {
        --filter-basis:13rem;
    }
    [class*="st-key-display_panel_"] [data-testid="stColumn"]:has([data-testid="stTextInput"]) {
        --filter-basis:12rem;
    }
    [class*="st-key-display_panel_"] [data-testid="stColumn"]:has(button[kind="primaryFormSubmit"]) {
        --filter-basis:8.5rem;
    }
    [class*="st-key-display_panel_"] [data-testid="stColumn"]:has(button[kind="secondaryFormSubmit"]) {
        --filter-basis:6rem;
    }
    [class*="st-key-display_panel_"] :is([data-testid="stForm"], [data-testid="stVerticalBlock"],
        [data-testid="stElementContainer"], [data-testid="stFormSubmitButton"]) {
        box-sizing:border-box;min-width:0;max-width:100%;
    }
    [class*="st-key-display_panel_"] [data-testid="stWidgetLabel"] {
        white-space:normal;overflow-wrap:anywhere;
    }
    [class*="st-key-display_panel_"] [data-baseweb="input"],
    [class*="st-key-display_panel_"] [data-baseweb="select"] > div {
        box-sizing:border-box;min-width:0;min-height:2.75rem;background:white;border-radius:10px;
    }
    [class*="st-key-display_panel_"] [data-testid="stFormSubmitButton"] > button {
        box-sizing:border-box;width:100%;min-width:0;max-width:100%;min-height:2.75rem;
        padding-inline:.55rem;white-space:normal;overflow-wrap:anywhere;
    }
    [class*="st-key-display_panel_"] button[kind="primaryFormSubmit"] {
        background:#956100!important;color:#fff!important;border-color:#956100!important}
    [class*="st-key-display_panel_"] [data-testid="stFormSubmitButton"] button,
    [class*="st-key-display_panel_"] [data-testid="stFormSubmitButton"] button * {color:#fff!important;fill:currentColor}
    [class*="st-key-display_panel_"] [data-testid="stFormSubmitButton"] button {background:#956100!important;border-color:#956100!important}
    [class*="st-key-display_panel_"] [data-testid="stFormSubmitButton"] button:hover {background:#795000!important}
    [class*="st-key-display_panel_"] [data-testid="stFormSubmitButton"] button:focus-visible {outline:3px solid #17243b!important;outline-offset:2px}
    </style>
    """)
    with st.container(key=f"display_panel_{page}"), st.form(f"{state_key}_form", border=False):
        if render_header is None:
            st.markdown("**:material/filter_alt: Filter Results**")
        else:
            render_header()
        columns = st.columns(len(fields) + 2, gap="small", vertical_alignment="bottom")
        draft = []
        for index, ((label, kind, _, options), column) in enumerate(zip(fields, columns)):
            key = f"{state_key}_{index}"
            st.session_state.setdefault(key, applied[index])
            with column:
                if kind == "range":
                    value = st.date_input(label, min_value=options[0],
                                          max_value=options[1], key=key)
                elif kind == "date":
                    # options may carry (min_date, max_date) bounds; fall back to open range.
                    if isinstance(options, (tuple, list)) and len(options) == 2:
                        try:
                            _dmin, _dmax = options
                        except (TypeError, ValueError):
                            _dmin, _dmax = date(1900, 1, 1), date(2100, 12, 31)
                    else:
                        _dmin, _dmax = date(1900, 1, 1), date(2100, 12, 31)
                    value = st.date_input(label, value=None, min_value=_dmin,
                                          max_value=_dmax, key=key)
                elif kind == "search":
                    value = st.text_input(label, key=key, placeholder="Search product or item code")
                elif kind == "multi":
                    value = st.multiselect(label, options, key=key, placeholder=ALL_CATEGORIES)
                else:
                    value = st.selectbox(label, options, key=key, disabled=len(options) == 1)
                draft.append(value)
        with columns[-2]:
            submitted = st.form_submit_button("Apply Filters", type="primary",
                                              icon=":material/filter_alt:", width="stretch")
        with columns[-1]:
            st.form_submit_button("Reset", icon=":material/refresh:", width="stretch", on_click=reset)

    if submitted:
        if any(kind == "range" and (not isinstance(value, (tuple, list)) or len(value) != 2 or value[0] > value[1])
               for (_, kind, _, _), value in zip(fields, draft)):
            st.warning("Select both dates, then apply the filters.")
        else:
            if draft != applied:
                st.session_state.pop(f"{page}_exact_product", None)
            st.session_state[state_key] = draft
            st.session_state[f"{page}_page"] = 1
            if page == "sales":
                st.session_state["sp_review_page"] = 1
            applied = draft
    return applied


def sales_filters(page, transactions, *, search=False, sales_status=False, render_header=None):
    dates = pd.to_datetime(transactions["order_date"], errors="coerce")
    if not dates.notna().any():
        st.info("Date filters are unavailable because there are no valid order dates.")
        return transactions, None
    bounds = (dates.min().date(), dates.max().date())
    categories = tuple(sorted(transactions["final_category"].dropna().astype(str).unique()))
    fields = [("Date range", "range", bounds, bounds),
              ("Category", "multi", [], categories)]
    if search:
        fields.append(("Product / Item Code search", "search", "", ()))
    if sales_status:
        fields.append(("Sales status", "select", "All", ("All", "With Sales", "Zero Sales")))
    period, category_filter, *additional = filter_panel(page, fields, render_header=render_header)
    query = additional[0] if search else ""
    selected = sales_filter_rows(transactions, period, category_filter, query,
                                 additional[-1] if sales_status else "All")
    if search:
        selected = exact_product_filter(page, selected, key_column="product_key",
                                        name_column="final_base_product_name", sku_column="SKU Reference No.")
    return selected, period[1]


def exact_product_filter(page, frame, *, key_column="SKU", name_column="Product", sku_column="SKU"):
    """Choose a stable identifier from the already scoped, filtered output."""
    choices = product_choices(frame, key_column, name_column, sku_column)
    key = f"{page}_exact_product"
    if key in st.session_state and st.session_state[key] not in (None, "") and st.session_state[key] not in choices:
        st.session_state.pop(key, None)
    def reset_page():
        st.session_state[f"{page}_page"] = 1
        if page == "sales":
            st.session_state["sp_review_page"] = 1
    st.html("""<style>[class*='st-key-select_product_']{border:1px solid #e8bd72;border-radius:13px;background:#fffaf1;padding:12px 15px}[class*='st-key-select_product_'] [data-testid='stHorizontalBlock']{align-items:center}.tesph-select-heading{display:flex;gap:12px;align-items:center;color:#17243b}.tesph-select-heading svg{flex:none;color:#b87806;background:#fff0cf;border-radius:10px;padding:8px;box-sizing:content-box}.tesph-select-heading strong{display:block}.tesph-select-heading small{font-size:.8rem}</style>""")
    with st.container(key=f"select_product_{page}"):
        label_col, input_col = st.columns((1, 2), vertical_alignment="center")
        with label_col:
            st.html('<div class="tesph-select-heading"><svg width="27" height="27" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="m12 2 9 5-9 5-9-5 9-5ZM3 7v10l9 5 9-5V7M12 12v10"/></svg><div><strong>Select Product</strong><small>Select the product or item code to include.</small></div></div>')
        with input_col:
            selected = st.selectbox("Select Product", ["", *choices], key=key, label_visibility="collapsed",
                                    format_func=lambda value: "All matching products" if not value else choices[value],
                                    disabled=not choices, on_change=reset_page)
    return exact_product_rows(frame, key_column, selected or None)


def saved_date(value):
    timestamp = pd.to_datetime(value, errors="coerce")
    return timestamp.date() if pd.notna(timestamp) else None


def supports_date(selection, available, label):
    if selection == available and available is not None:
        return True
    if available is None:
        st.info(f"The saved results have no recorded {label.lower()}.")
    else:
        st.info(f"Saved results are available only for the {label.lower()} of {available:%B %d, %Y}.")
    return False


def forecast_cutoff_selector(
    page: str,
    baseline_cutoff: "date | None",
    transactions: "pd.DataFrame | None" = None,
) -> "tuple[date | None, bool]":
    """Render the Historical Cutoff Date filter for the Sales Forecast page.

    Returns (selected_cutoff, is_baseline) where:
      • selected_cutoff – the date the user chose, or None if none chosen yet
      • is_baseline     – True when the selection exactly equals the official
                          April 24 2026 baseline (use saved results directly)

    The widget is bounded to the confirmed historical coverage window so users
    cannot choose arbitrary future or pre-data dates.  When no transactions are
    available the bounds fall back to the full historical range constants.
    """
    from utils.dynamic_forecast import eligible_cutoff_range, HISTORICAL_COVERAGE_END

    if isinstance(transactions, pd.DataFrame) and not transactions.empty:
        min_cut, max_cut = eligible_cutoff_range(transactions)
    else:
        from utils.dynamic_forecast import HISTORICAL_COVERAGE_START
        min_cut, max_cut = HISTORICAL_COVERAGE_START, HISTORICAL_COVERAGE_END

    # Use the same filter_panel machinery so Apply/Reset and session state work correctly.
    effective_default = baseline_cutoff if baseline_cutoff is not None else max_cut
    (selected,) = filter_panel(
        page + "_cutoff",
        [("Historical cutoff date", "date", effective_default, (min_cut, max_cut))],
    )
    is_baseline = (selected is not None and baseline_cutoff is not None
                   and selected == baseline_cutoff)
    return selected, is_baseline

