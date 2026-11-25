"""Reusable, bounded-layout product/SKU suggestions for analytical pages."""
import pandas as pd
import streamlit as st
from components.product_search import product_search

def frame_options(frame, *, product='Product', sku='SKU'):
    options = []
    columns = [c for c in (product, sku, 'Category') if c in frame]
    for row in frame[columns].drop_duplicates().to_dict('records'):
        name = '' if pd.isna(row.get(product)) else str(row.get(product, ''))
        code = '' if pd.isna(row.get(sku)) else str(row.get(sku, ''))
        category = '' if pd.isna(row.get('Category')) else str(row.get('Category', ''))
        if not name: continue
        label = name + (f' / SKU: {code}' if code else '')
        options.append(dict(key=label, label=label, product=name, category=category,
                            reason='Available in this page', term=code or name, sku=code))
    return sorted(options, key=lambda r: r['label'].casefold())

def suggested_search(options, key):
    value = product_search(options, st.session_state.get(key + '_reset', 0), key=key) or {}
    selected = next((r for r in options if r['key'] == value.get('key')), None)
    st.session_state[key + '_selection'] = selected
    return selected.get('term', selected['product']) if selected else value.get('query', '')

def reset_search(key):
    st.session_state[key + '_reset'] = st.session_state.get(key + '_reset', 0) + 1
    st.session_state.pop(key + '_selection', None)


def available_options(values, all_label, preferred=()):
    """Offer only values present in the data and clear stale selections separately."""
    present = set(values.dropna().astype(str)) - {"", all_label}
    ordered = [value for value in preferred if value in present]
    return [all_label, *ordered, *sorted(present.difference(ordered), key=str.casefold)]


def filter_product_search(frame, query, selection=None):
    """A chosen SKU is exact; free text may match a product name or SKU substring."""
    if selection and selection.get('sku') and 'SKU' in frame:
        return frame.loc[frame['SKU'].astype('string').eq(str(selection['sku'])).fillna(False)].copy()
    query = query.strip()
    if not query:
        return frame.copy()
    matches = pd.Series(False, index=frame.index)
    for column in ('Product', 'SKU'):
        if column in frame:
            matches |= frame[column].astype('string').str.contains(query, case=False, regex=False, na=False)
    return frame.loc[matches].copy()
