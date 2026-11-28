"""Forecast display values and explicit regeneration from governed stock mapping."""
import numpy as np
import pandas as pd

def historical_sku_prices(results, transactions):
    mapping=results.get('sku_mapping',pd.DataFrame())
    required={'product_key','Quantity','Total Buyer Payment','Order Status','order_date'}
    if not required.issubset(transactions) or not {'SKU','product_key'}.issubset(mapping):return {}
    mapping=mapping[['SKU','product_key']].dropna().drop_duplicates()
    if mapping.SKU.duplicated().any() or mapping.product_key.duplicated().any():return {}
    tx=transactions.loc[:, list(sorted(required))].copy()
    status=results.get('selection_status',pd.DataFrame())
    if isinstance(status,pd.DataFrame) and 'History Coverage End' in status:
        cutoffs=pd.to_datetime(status['History Coverage End'],errors='coerce').dropna().dt.normalize().unique()
        if len(cutoffs)!=1:return {}
        dates=pd.to_datetime(tx.order_date,errors='coerce').dt.normalize()
        tx=tx.loc[dates.le(cutoffs[0])].copy()
    from sales_processing import completed_sales_quantity
    tx['units']=pd.to_numeric(tx.Quantity,errors='coerce')
    tx['revenue']=pd.to_numeric(tx['Total Buyer Payment'],errors='coerce')
    sold=completed_sales_quantity(tx["Order Status"],tx.units,pd.to_datetime(tx.order_date,errors="coerce"))
    valid=sold.gt(0) & tx.revenue.ge(0) & np.isfinite(tx.revenue)
    totals=tx.loc[valid].groupby('product_key')[['units','revenue']].sum()
    prices=totals.revenue/totals.units
    mapped=mapping.assign(price=mapping.product_key.map(prices)).dropna(subset=['price'])
    return dict(zip(mapped.SKU.astype(str),mapped.price.astype(float)))

def reliability_by_sku(results):
    """Selected-model MAPE score; MAPE is already in percentage points."""
    metrics=results.get('validation_metrics',pd.DataFrame())
    best=results.get('best_methods',pd.DataFrame())
    detail=results.get('validation_detail',pd.DataFrame())
    positive=results.get('validation_positive_pairs')
    if not {'SKU','Method','MAPE'}.issubset(metrics) or not {'SKU','Method'}.issubset(best):return {}
    if positive is None:
        if not {'SKU','Method','Actual'}.issubset(detail):return {}
        positive=detail.loc[pd.to_numeric(detail.Actual,errors='coerce').gt(0),['SKU','Method']].drop_duplicates()
    if not {'SKU','Method'}.issubset(positive):return {}
    scores=metrics.merge(best[['SKU','Method']].drop_duplicates(),on=['SKU','Method'],validate='one_to_one')
    scores=scores.merge(positive,on=['SKU','Method'],validate='one_to_one')
    scores['MAPE']=pd.to_numeric(scores.MAPE,errors='coerce')
    scores=scores.loc[np.isfinite(scores.MAPE) & scores.MAPE.ge(0)]
    return dict(zip(scores.SKU.astype(str),(100-scores.MAPE).clip(lower=0,upper=100)))

def regenerate_forecast():
    from utils import state
    from forecasting_pipeline import run_forecasting_pipeline
    from prescriptive_pipeline import build_sku_mapping_from_stock_upload
    from mca_refresh import refresh_connected
    from methodology_config import REPLENISHMENT_CONFIG
    tx=state.get_prepared_transactions()
    crosswalk=state.get_inventory_crosswalk()
    metadata=state.get_inventory_snapshot_metadata() or {}
    if not metadata and state.st.session_state.get('_using_bundled_baseline', False):
        state._ensure_default_prescriptive_outputs(tx)
        if not state.has_valid_prescriptive_for_active_dataset():
            raise ValueError(state.get_prescriptive_error_message() or 'Bundled stock calculations could not be prepared.')
        return state.get_forecast_results()
    stock_date=pd.to_datetime(metadata.get('stock_as_of'),errors='coerce')
    if pd.isna(stock_date) or crosswalk is None or crosswalk.empty:
        raise ValueError('Validate current stock before generating connected forecasts.')
    max_age=int(metadata.get('max_stock_age_days') or REPLENISHMENT_CONFIG.max_stock_age_days)
    mapping,review=build_sku_mapping_from_stock_upload(tx,crosswalk,stock_as_of=stock_date,as_of=stock_date,max_stock_age_days=max_age)
    forecasts=run_forecasting_pipeline(tx,mapping=mapping)
    if forecasts.get('forecast_output',pd.DataFrame()).empty:raise ValueError('No mapped SKUs are eligible for this forecast.')
    forecasts['sku_mapping']=mapping;forecasts['inventory_review']=review
    derived=refresh_connected(tx,state.get_analytics_results() or {},forecasts,crosswalk,as_of=stock_date,max_stock_age_days=max_age)
    state.set_forecast_results(forecasts)
    state.set_prescriptive_results(derived['risk_results'],derived['mca_results'],derived['recommendation_results'],
        mca_audit=derived.get('mca_audit'),mca_sensitivity=derived.get('mca_sensitivity'))
    return forecasts
