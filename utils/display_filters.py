"""Shared display filters and product-scope help for analytical pages."""

from collections import OrderedDict
from datetime import date, datetime
from hashlib import sha256
from html import escape
from threading import Lock

import pandas as pd
import streamlit as st

from category_scope import selected_categories
from utils.filter_backend import display_rows, sales_filter_rows
from utils.filter_identity import product_choices, exact_product_rows


ALL_CATEGORIES = "All Categories"
_SALES_META_CACHE: OrderedDict[tuple, tuple] = OrderedDict()
_SALES_META_LOCK = Lock()


def _sales_filter_metadata(transactions: pd.DataFrame):
    cols = [c for c in ("order_date", "final_category", "Order Status") if c in transactions.columns]
    cache_key = None
    if len(transactions) >= 5000 and cols:
        digest = sha256(pd.util.hash_pandas_object(transactions[cols], index=True).values.tobytes()).hexdigest()
        cache_key = (tuple(cols), digest)
        with _SALES_META_LOCK:
            cached = _SALES_META_CACHE.get(cache_key)
            if cached is not None:
                _SALES_META_CACHE.move_to_end(cache_key)
                return cached
    dates = pd.to_datetime(transactions["order_date"], errors="coerce")
    has_dates = bool(dates.notna().any())
    bounds = (dates.min().date(), dates.max().date()) if has_dates else None
    categories = tuple(sorted(transactions["final_category"].dropna().astype(str).unique()))
    recorded_statuses = ()
    if "Order Status" in transactions.columns:
        recorded_statuses = tuple(
            s for s in sorted(
                transactions["Order Status"].dropna().astype(str).str.strip().unique()
            )
            if s and s not in {"All", "With Sales", "Zero Sales"}
        )
    meta = (dates, bounds, categories, recorded_statuses)
    if cache_key is not None:
        with _SALES_META_LOCK:
            _SALES_META_CACHE[cache_key] = meta
            _SALES_META_CACHE.move_to_end(cache_key)
            while len(_SALES_META_CACHE) > 4:
                _SALES_META_CACHE.popitem(last=False)
    return meta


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


def filter_panel(page, fields, *, scope=(), render_header=None, identity_fields=None,
                 field_labels=None, option_labels=None, compact=False, applied_override=None):
    """Render a form and return its last submitted values.

    Optional presentation labels never replace the underlying filter values or
    their identity. Compact styling is opt-in, so other pages keep their layout.
    """
    field_labels = field_labels or {}
    option_labels = option_labels or {}
    state_key = f"{page}_display_filters"
    identity = (st.session_state.get("authenticated_username"),
                st.session_state.get("active_dataset_id"),
                st.session_state.get("inventory_snapshot_id") if page not in ("dashboard", "sales") else None,
                scope, fields if identity_fields is None else identity_fields)
    defaults = [default for _, _, default, _ in fields]

    def set_widget(index, value):
        key = f"{state_key}_{index}"
        if fields[index][1] == "range":
            st.session_state.pop(key, None)
        else:
            st.session_state[key] = value
    if st.session_state.get(state_key + "_identity") != identity:
        st.session_state[state_key + "_identity"] = identity
        st.session_state[state_key] = list(defaults)
        st.session_state.pop(f"{page}_exact_product", None)
        st.session_state[f"{page}_page"] = 1
        for index, default in enumerate(defaults):
            set_widget(index, default)
    if applied_override is not None:
        if len(applied_override) != len(fields):
            raise ValueError("Invalid shared assessment selection")
        st.session_state[state_key] = list(applied_override)
        st.session_state.pop(f"{page}_exact_product", None)
        st.session_state[f"{page}_page"] = 1
        for index, value in enumerate(applied_override):
            set_widget(index, value)
    applied = list(st.session_state[state_key])
    # Drop incompatible selections from dependent filters when parent options narrow.
    for index, (_, kind, default, options) in enumerate(fields):
        key = f"{state_key}_{index}"
        val = applied[index]
        if kind == "select" and options and val not in options:
            applied[index] = default
            st.session_state[state_key] = applied
            set_widget(index, default)
        elif kind == "multi":
            valid_vals = [v for v in (val or []) if v in options]
            if valid_vals != list(val or []):
                applied[index] = valid_vals
                st.session_state[state_key] = applied
                st.session_state[key] = valid_vals
        elif kind == "range" and options and (
            not isinstance(val, (tuple, list))
            or len(val) != 2
            or not all(isinstance(d, date) and not isinstance(d, datetime) for d in val)
            or val[0] < options[0]
            or val[1] > options[1]
            or val[0] > val[1]
        ):
            applied[index] = default
            st.session_state[state_key] = applied
            set_widget(index, default)
        elif kind == "date" and options:
            if len(options) == 1 and val != options[0]:
                applied[index] = options[0]
                st.session_state[state_key] = applied
                st.session_state[key] = options[0]
            elif len(options) == 2 and (
                not isinstance(val, date)
                or isinstance(val, datetime)
                or val < options[0]
                or val > options[1]
            ):
                applied[index] = default
                st.session_state[state_key] = applied
                set_widget(index, default)

    def reset():
        st.session_state.pop(state_key + "_identity", None)
        st.session_state[state_key] = list(defaults)
        st.session_state.pop(f"{page}_exact_product", None)
        st.session_state[f"{page}_page"] = 1
        for index, default in enumerate(defaults):
            set_widget(index, default)
        if page == "sales":
            st.session_state["sp_review_page"] = 1
        elif page == "ha":
            st.session_state["_ha_explicit_reset"] = True
            st.session_state.pop("_ha_pending_sales_date", None)
            st.session_state.pop("_ha_active_result", None)
            st.session_state.pop("_ha_failed_attempt", None)
        elif page == "sf":
            st.session_state["_sf_explicit_reset"] = True
            st.session_state.pop("sf_active_historical_cutoff", None)
            st.session_state.pop("sf_pending_filter_updates", None)
            st.session_state.pop("_sf_active_forecast_view", None)
            st.session_state.pop("_sf_prior_week", None)
            st.session_state.pop("_sf_failed_request", None)

    st.html("""
    <style>
    [class*="st-key-display_panel_"] {
        box-sizing:border-box;min-width:0;max-width:100%;
        padding:1rem;border:1px solid #e9ddc5;border-radius:14px;background:#fff;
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
            if kind != "range":
                st.session_state.setdefault(key, applied[index])
            with column:
                label = field_labels.get(index, label)
                if kind == "range":
                    value = st.date_input(label, value=tuple(applied[index]), min_value=options[0],
                                          max_value=options[1], key=key)
                elif kind == "date":
                    if len(options) == 1:
                        # Only one valid date — lock the picker without passing a duplicate default value.
                        value = st.date_input(
                            label, value=None,
                            min_value=options[0], max_value=options[0],
                            key=key, disabled=True,
                        )
                    elif len(options) == 2:
                        # Two-element options = (min_date, max_date) range bounds.
                        value = st.date_input(
                            label, value=None,
                            min_value=options[0], max_value=options[1],
                            key=key,
                        )
                    else:
                        value = st.date_input(
                            label, value=None,
                            min_value=date(1900, 1, 1), max_value=date(2100, 12, 31),
                            key=key,
                        )
                elif kind == "search":
                    value = st.text_input(label, key=key, placeholder=(
                        "Name, item code or reference" if compact else "Search product, item code or reference"
                    ))
                elif kind == "multi":
                    value = st.multiselect(label, options, key=key, placeholder=ALL_CATEGORIES)
                else:
                    if index in option_labels:
                        labels = option_labels[index]
                        value = st.selectbox(label, options, key=key, disabled=len(options) == 1,
                                             format_func=lambda value, labels=labels: labels.get(value, str(value)))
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
            elif page == "ha":
                st.session_state["_ha_apply_sequence"] = st.session_state.get("_ha_apply_sequence", 0) + 1
            elif page == "sf":
                st.session_state["_sf_apply_sequence"] = st.session_state.get("_sf_apply_sequence", 0) + 1
            applied = draft
    return applied


def sales_filters(page, transactions, *, search=False, sales_status=False, render_header=None):
    dates, bounds, categories, recorded_statuses = _sales_filter_metadata(transactions)
    if bounds is None:
        st.info("Date filters are unavailable because there are no valid order dates.")
        return transactions, None
    fields = [("Date range", "range", bounds, bounds),
              ("Category", "multi", [], categories)]
    if search:
        fields.append(("Product / Item Code search", "search", "", ()))
    if sales_status:
        fields.append(("Sales status", "select", "All", ("All", "With Sales", "Zero Sales", *recorded_statuses)))
    period, category_filter, *additional = filter_panel(page, fields, render_header=render_header)
    query = additional[0] if search else ""
    selected = sales_filter_rows(transactions, period, category_filter, query,
                                 additional[-1] if sales_status else "All", _dates=dates)
    if search:
        selected = exact_product_filter(page, selected, key_column="product_key",
                                        name_column="final_base_product_name", sku_column="SKU Reference No.")
    return selected, period[1]


def exact_product_filter(page, frame, *, key_column="SKU", name_column="Product", sku_column="SKU",
                         compact=False):
    """Choose a stable identifier from the already scoped, filtered output."""
    choices = product_choices(frame, key_column, name_column, sku_column)
    key = f"{page}_exact_product"
    if key in st.session_state and st.session_state[key] not in (None, "") and st.session_state[key] not in choices:
        st.session_state.pop(key, None)
    def reset_page():
        st.session_state[f"{page}_page"] = 1
        if page == "sales":
            st.session_state["sp_review_page"] = 1
    st.html("""<style>[class*='st-key-select_product_']{border:1px solid #e8bd72;border-radius:13px;background:#fff;padding:12px 15px}[class*='st-key-select_product_'] [data-testid='stHorizontalBlock']{align-items:center}.tesph-select-heading{display:flex;gap:12px;align-items:center;color:#17243b}.tesph-select-heading svg{flex:none;color:#b87806;background:#fff0cf;border-radius:10px;padding:8px;box-sizing:content-box}.tesph-select-heading div{border-left:1px solid #ead5ae;padding-left:12px}.tesph-select-heading strong{display:block}.tesph-select-heading small{font-size:.8rem}</style>""")
    with st.container(key=f"select_product_{page}"):
        label_col, input_col = st.columns((1, 2.2) if compact else (1, 2), vertical_alignment="center")
        with label_col:
            if page in ("sales", "sf", "ir", "rr", "pf"):
                icon = '<span class="tesph-select-cube" aria-hidden="true"></span>'
            else:
                icon = '<svg aria-hidden="true" width="27" height="27" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="m12 2 9 5-9 5-9-5 9-5ZM3 7v10l9 5 9-5V7M12 12v10"/></svg>'
            st.html(
                '<div class="tesph-select-heading">' + icon
                + '<div><strong>Select Product</strong><small>'
                + ('Choose one product or keep all matching products.' if compact else
                   'Select the product, item code or reference to include.')
                + '</small></div></div>' 
            )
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



# Compact presentation for Restock Recommendations and Product Priorities only.
# Inventory Risk and other pages retain their existing styles and widget identities.
def compact_filter_heading(title, description, icon="filter"):
    from urllib.parse import quote
    paths = {
        "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/>',
        "filter": '<path d="M4 4h16l-6 8v7l-4-2v-5Z"/>',
    }
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           'stroke="#b87806" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
           + paths[icon] + '</svg>')
    st.html('<div class="tesph-compact-filter-heading"><span class="tesph-compact-filter-symbol">'
            '<img src="data:image/svg+xml,' + quote(svg, safe="") + '" width="23" height="23" alt="" aria-hidden="true">'
            '</span><strong>' + escape(title) + '</strong><span class="tesph-compact-filter-description">'
            + escape(description) + '</span></div>')


def compact_assessment_dates(context):
    """Show applied dates, not the unsubmitted date picker value."""
    def date_text(key):
        value = saved_date(context.get(key))
        return value.strftime("%b %d, %Y") if value is not None else "Not available"
    historical = not context.get("Operational Date Candidate") or context.get("Historical Comparison Only", False)
    label = "Historical comparison only" if historical else "Selected assessment"
    st.html('<div class="tesph-compact-applied-period"><strong>' + escape(label)
            + '</strong> &nbsp;·&nbsp; Expected sales: ' + escape(date_text("Forecast Start") + ' – ' + date_text("Forecast End"))
            + ' &nbsp;·&nbsp; Stock recorded: ' + escape(date_text("Stock Snapshot Date")) + '</div>')


def compact_filter_styles(page):
    """Scoped CSS for the two new compact layouts; no global filter restyling."""
    if page not in ("rr", "pf"):
        raise ValueError("Unsupported compact filter page")
    css = """
    .stApp :is(.st-key-PAGE_assessment_layout,.st-key-PAGE_combined_filters){
        box-sizing:border-box!important;min-width:0!important;background:#fff!important;
        border:1px solid #ead8bf!important;border-radius:15px!important;
        padding:13px 18px 14px!important;box-shadow:0 3px 10px #6c46100b!important;
    }
    .stApp .st-key-PAGE_assessment_layout .st-key-display_panel_ha,
    .stApp .st-key-PAGE_combined_filters .st-key-display_panel_PAGE{
        border:0!important;padding:0!important;background:transparent!important;box-shadow:none!important;
    }
    .stApp :is(.st-key-PAGE_assessment_layout,.st-key-PAGE_combined_filters) [data-testid="stForm"]{
        padding:0!important;border:0!important;background:transparent!important;
    }
    .stApp :is(.st-key-PAGE_assessment_layout,.st-key-PAGE_combined_filters) [data-testid="stHorizontalBlock"]{
        gap:10px!important;align-items:flex-end!important;flex-wrap:wrap!important;
    }
    .stApp :is(.st-key-PAGE_assessment_layout,.st-key-PAGE_combined_filters) [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]{
        flex:1 1 min(100%,8rem)!important;min-width:0!important;width:auto!important;
    }
    .stApp .st-key-PAGE_assessment_layout [data-testid="stColumn"]:has([data-testid="stSelectbox"]),
    .stApp .st-key-PAGE_assessment_layout [data-testid="stColumn"]:has([data-testid="stDateInput"]){
        flex:1.35 1 min(100%,12rem)!important;
    }
    .stApp .st-key-PAGE_combined_filters [data-testid="stColumn"]:has([data-testid="stTextInput"]){
        flex:1.55 1 min(100%,12rem)!important;
    }
    .stApp :is(.st-key-PAGE_assessment_layout,.st-key-PAGE_combined_filters) [data-testid="stColumn"]:has(button[kind="primaryFormSubmit"]){flex:.85 1 min(100%,8rem)!important;}
    .stApp :is(.st-key-PAGE_assessment_layout,.st-key-PAGE_combined_filters) [data-testid="stColumn"]:has(button[kind="secondaryFormSubmit"]){flex:.55 1 min(100%,5rem)!important;}
    .stApp :is(.st-key-PAGE_assessment_layout,.st-key-PAGE_combined_filters) .tesph-compact-filter-heading{
        display:flex;align-items:center;gap:11px;flex-wrap:wrap;color:#14213b;margin:0 0 3px;line-height:1.3;
    }
    .tesph-compact-filter-heading strong{font-size:18px;font-weight:800;}
    .tesph-compact-filter-symbol{display:grid;place-items:center;width:35px;height:35px;flex:none;border-radius:9px;background:#fff1d6;color:#b87806;}
    .tesph-compact-filter-symbol img{display:block!important;visibility:visible!important;opacity:1!important;width:23px!important;height:23px!important;object-fit:contain;filter:none!important;}
    .tesph-compact-filter-description{border-left:1px solid #ead8bf;padding-left:14px;margin-left:3px;color:#45536b;font-size:12px;}
    .stApp :is(.st-key-PAGE_assessment_layout,.st-key-PAGE_combined_filters) [data-testid="stWidgetLabel"] p{font-size:12px!important;font-weight:700!important;color:#16223a!important;}
    .stApp :is(.st-key-PAGE_assessment_layout,.st-key-PAGE_combined_filters) [data-baseweb="select"] > div,
    .stApp :is(.st-key-PAGE_assessment_layout,.st-key-PAGE_combined_filters) [data-baseweb="input"]{
        box-sizing:border-box!important;min-height:40px!important;border-radius:9px!important;border:1px solid #e5e7eb!important;
        background:#f0f2f4!important;box-shadow:none!important;font-size:13px!important;
    }
    .stApp .st-key-PAGE_combined_filters [data-testid="stTextInput"] [data-baseweb="input"]{background:#fff!important;}
    .stApp :is(.st-key-PAGE_assessment_layout,.st-key-PAGE_combined_filters) [data-baseweb="input"] input{background:transparent!important;}
    .stApp :is(.st-key-PAGE_assessment_layout .st-key-display_panel_ha,.st-key-PAGE_combined_filters .st-key-display_panel_PAGE) [data-testid="stFormSubmitButton"] > button,
    .stApp :is(.st-key-PAGE_assessment_layout .st-key-display_panel_ha,.st-key-PAGE_combined_filters .st-key-display_panel_PAGE) [data-testid="stFormSubmitButton"] > button:is(:hover,:active,:focus,:focus-visible){
        min-height:40px!important;border-radius:9px!important;background:#d99500!important;border:1px solid #d99500!important;
        font-size:12px!important;font-weight:700!important;color:#fff!important;-webkit-text-fill-color:#fff!important;
        white-space:normal!important;padding-inline:8px!important;box-shadow:none!important;text-shadow:none!important;
    }
    .stApp :is(.st-key-PAGE_assessment_layout .st-key-display_panel_ha,.st-key-PAGE_combined_filters .st-key-display_panel_PAGE) [data-testid="stFormSubmitButton"] > button *,
    .stApp :is(.st-key-PAGE_assessment_layout .st-key-display_panel_ha,.st-key-PAGE_combined_filters .st-key-display_panel_PAGE) [data-testid="stFormSubmitButton"] > button:is(:hover,:active,:focus,:focus-visible) *{
        color:#fff!important;-webkit-text-fill-color:#fff!important;text-shadow:none!important;filter:none!important;
    }
    .stApp :is(.st-key-PAGE_assessment_layout .st-key-display_panel_ha,.st-key-PAGE_combined_filters .st-key-display_panel_PAGE) [data-testid="stFormSubmitButton"] button :is(svg[stroke]:not([stroke="none"]),svg [stroke]:not([stroke="none"])){stroke:#fff!important;}
    .stApp :is(.st-key-PAGE_assessment_layout .st-key-display_panel_ha,.st-key-PAGE_combined_filters .st-key-display_panel_PAGE) [data-testid="stFormSubmitButton"] button :is(svg[fill]:not([fill="none"]),svg [fill]:not([fill="none"])){fill:#fff!important;}
    .stApp .st-key-PAGE_combined_filters .st-key-select_product_PAGE{border:0!important;border-top:1px solid #ead8bf!important;border-radius:0!important;padding:10px 0 0!important;background:transparent!important;box-shadow:none!important;}
    .stApp .st-key-PAGE_combined_filters .st-key-select_product_PAGE [data-testid="stHorizontalBlock"]{align-items:center!important;}
    .stApp .st-key-PAGE_combined_filters .st-key-select_product_PAGE [data-testid="stColumn"]:first-child{flex:1 1 min(100%,14rem)!important;}
    .stApp .st-key-PAGE_combined_filters .st-key-select_product_PAGE [data-testid="stColumn"]:last-child{flex:2.2 1 min(100%,15rem)!important;}
    .stApp .st-key-PAGE_combined_filters .tesph-select-heading small{font-size:12px!important;}
    .tesph-compact-applied-period{border:1px solid #d4e3f6;border-radius:8px;background:#e8f1fb;color:#16477e;padding:8px 12px;font-size:12px;line-height:1.45;}
    .tesph-compact-applied-period strong{color:#12447c;}
    @media(max-width:760px){.tesph-compact-filter-description{border:0;padding:0;margin:0;flex-basis:100%;}.stApp :is(.st-key-PAGE_assessment_layout,.st-key-PAGE_combined_filters){padding:12px!important;}}
    """
    st.html('<style>' + css.replace('PAGE', page) + '</style>')
