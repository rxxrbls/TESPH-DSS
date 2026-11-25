"""Sales-history exploration, separate from the governed inventory forecasts."""
import pandas as pd
import streamlit as st
from utils.product_history_forecast import forecast_product_history
from category_scope import build_category_eligibility, selected_categories as category_selection
from utils.history_chart import history_chart
from utils.release_presentation import public_export

@st.cache_data(show_spinner=False, max_entries=64)
def _estimate(transactions, product_key, cutoff, categories):
    # Sales estimates use the provisional exact Completed/Order Received rule (v3).
    return forecast_product_history(transactions, product_key, cutoff, categories)

@st.cache_data(show_spinner=False, max_entries=16)
def _replay_categories(transactions, cutoff):
    past = transactions.loc[pd.to_datetime(transactions.order_date).dt.normalize().le(pd.Timestamp(cutoff))]
    return category_selection(build_category_eligibility(past, coverage_end=cutoff))

def clear_history_cache():
    _estimate.clear()
    _replay_categories.clear()

def render_product_history(record, transactions, selected_categories):
    latest = pd.to_datetime(transactions.order_date).max().normalize()
    tx = transactions.loc[transactions.product_key.eq(record['key'])].copy()
    st.subheader(record['label'])
    st.caption('Sales-history view by exact product variation. This estimate does not establish a stock/item-code match and is not used for inventory risk, MCA, or restocking.')
    st.caption("Retrospective estimate by order creation date using statuses recorded in the supplied export. These statuses may have become known after the selected cutoff.")
    st.warning("Source calendar continuity is assumed, not independently confirmed. Dates without transaction records are zero-filled for this conditional estimate, not treated as proof of zero actual demand.")
    cutoff = pd.Timestamp(st.date_input('History cutoff (historical replay)', value=latest.date(),
        min_value=pd.to_datetime(tx.order_date).min().date(), max_value=latest.date(),
        key='history_cutoff_' + record['key'],
        help='Choose an earlier date to replay the model using only sales known by that date. This never changes the operational forecast or inventory recommendations.'))
    if cutoff < latest:
        st.warning(f'Retrospective cutoff {cutoff:%b %d, %Y}. Orders created after the cutoff are excluded. Status history at the cutoff is unavailable, so this is not a point-in-time validation.')
        selected_categories = _replay_categories(transactions, cutoff)
    with st.spinner('Checking this product variation against its actual sales history...'):
        result = _estimate(tx, record['key'], cutoff, sorted(selected_categories))
    st.info(f"Inventory forecast eligibility: {record['reason']}.")
    history, forecast = result['history'], result['forecast']
    if history.empty:
        st.warning(result['reason']); return
    cols = st.columns(3)
    cols[0].metric('Recorded gross-demand units', f'{history.Demand.sum():,.0f}')
    recent = history.loc[history.Time.gt(cutoff.normalize() - pd.Timedelta(days=28))]
    cols[1].metric('Actual units in the last 28 days', f'{recent.Demand.sum():,.0f}')
    cols[2].metric('Estimated next 7 days', f'{forecast.Forecast.sum():,.2f} units' if not forecast.empty else 'Unavailable')
    positive = history.loc[history.Demand.gt(0), 'Time']
    last_positive = f'{positive.max():%b %d, %Y}' if not positive.empty else 'None in the supplied history'
    st.caption(f'Last recorded positive demand: {last_positive}. Recent actual window: {recent.Time.min():%b %d, %Y}–{cutoff:%b %d, %Y}. Recorded totals cover history through the selected cutoff.')
    if not forecast.empty:
        st.caption(f"Historical estimate: {forecast.Time.min():%b %d, %Y}–{forecast.Time.max():%b %d, %Y}. Selected method: {result['method']}. Newer sales history is needed for a current-date forecast.")
        st.altair_chart(history_chart(recent, forecast, title=record['label'], cutoff=cutoff), width='stretch')
        if forecast.Forecast.sum() == 0:
            st.warning('The selected model predicts zero for this variation. Recorded sales above are actual history, not a replacement forecast.')
        displayed = forecast[['Time', 'Forecast', 'Estimated Sales (PHP)', 'Method']].rename(
            columns={'Time': 'Date', 'Forecast': 'Expected Demand (Units)'})
        st.dataframe(displayed, hide_index=True, width='stretch', column_config={
            'Date': st.column_config.DateColumn(format='YYYY-MM-DD'),
            'Expected Demand (Units)': st.column_config.NumberColumn(format='%.2f'),
            'Estimated Sales (PHP)': st.column_config.NumberColumn(format='₱%.2f'),
        })
        st.download_button('Export sales-history forecast', forecast.to_csv(index=False).encode('utf-8-sig'),
                           'product_history_forecast.csv', 'text/csv', on_click='ignore')
        with st.expander('Sales-history validation and actual observations'):
            st.caption('Lower errors are better. Adjusted MAPE uses a one-unit denominator floor; raw MAPE and R² may be undefined. This is not a confidence probability.')
            st.dataframe(public_export(result['metrics']), hide_index=True)
            st.download_button('Export sales-history validation', public_export(result['validation']).to_csv(index=False).encode('utf-8-sig'),
                               'product_history_validation.csv', 'text/csv', on_click='ignore')
    else:
        st.warning(result['reason'])
        st.altair_chart(history_chart(recent, title=record['label'], cutoff=cutoff), width='stretch')
    with st.expander('Full recorded daily sales history'):
        st.altair_chart(history_chart(history, title=record['label'], cutoff=cutoff), width='stretch')
        st.dataframe(history[['Time', 'Demand', 'Revenue', 'Observed']], hide_index=True)
