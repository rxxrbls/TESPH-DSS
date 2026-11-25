"""Expose input dates, identity, and unassessed stock without inventing risk."""
import pandas as pd
import streamlit as st
from utils import state
from utils.release_presentation import item_code_label, public_export
from utils.product_history_forecast import search_catalog

def inventory_options(forecasts, fallback):
    tx = state.get_prepared_transactions()
    required = {'product_key', 'final_base_product_name', 'final_category'}
    if not isinstance(tx, pd.DataFrame) or not required.issubset(tx):
        from utils.search_suggestions import frame_options
        return frame_options(fallback)
    options = search_catalog(tx, forecasts.get('eligibility', pd.DataFrame()))
    mapping = forecasts.get('sku_mapping', pd.DataFrame())
    codes = mapping.dropna(subset=['SKU']).set_index('product_key').SKU.to_dict() if {'SKU', 'product_key'}.issubset(mapping) else {}
    for record in options:
        record['term'] = str(codes.get(record['key'], record['product']))
        record['assessed_sku'] = codes.get(record['key'])
        if record['key'] in codes and str(codes[record['key']]) != record['sku']:
            record['label'] += " / " + item_code_label(codes[record['key']])
    return options

def input_dates(forecasts):
    output = forecasts.get('forecast_output', pd.DataFrame())
    dates = pd.to_datetime(output.get('Time', pd.Series(dtype='datetime64[ns]')), errors='coerce').dropna()
    metadata = state.get_inventory_snapshot_metadata() or {}
    return {'Stock Snapshot Date': metadata.get('stock_as_of', 'Unavailable'),
            'Forecast Start': dates.min().strftime('%Y-%m-%d') if len(dates) else 'Unavailable',
            'Forecast End': dates.max().strftime('%Y-%m-%d') if len(dates) else 'Unavailable'}

def show_input_context(dates):
    from utils.assessment_dates import context_from_dates
    context = context_from_dates(dates)
    st.caption(f"Forecast origin: {context['Forecast Origin']} · Forecast: {context['Forecast Start']} to {context['Forecast End']} · Stock: {context['Stock Snapshot Date']} · Assessment as of: {context['Assessment As Of']}")
    if not context['Operational Date Candidate']:
        st.warning(context['Date Alignment'] + ". Historical values are for research review only, not current stock-out risk or purchasing decisions. Upload complete sales through the stock snapshot date and confirm a current stock balance before acting.")
    return context

def show_unassessed_product(record, forecasts):
    if not record: return
    st.info(f"{record['label']}: {record.get('reason', 'No matching assessed result')}. Missing risk evidence is not zero demand or low risk.")
    review = forecasts.get('inventory_review', pd.DataFrame())
    if 'product_key' in review:
        matched = review.loc[review.product_key.eq(record['key'])]
        if not matched.empty:
            st.caption('Matching uploaded stock rows (unresolved rows are not merged into a stock pool).')
            st.dataframe(public_export(matched), hide_index=True, width='stretch')
        else:
            st.caption('No exact stock-review match is available for this variation.')
    st.page_link('pages/demand_forecast.py', label='Inspect sales history in Sales Forecast')
