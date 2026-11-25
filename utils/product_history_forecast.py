"""On-demand sales estimates by historical product/variation, never stock SKUs.

These outputs are not persisted to the inventory/MCA/replenishment bundle.
The existing daily models, temporal validation and category scope are retained.
"""
import numpy as np
import pandas as pd
from utils.release_presentation import item_code

from methodology_config import ForecastConfig
from sku_forecasting import prepare_sku_history, backtest_sku, sku_metrics, tune_parameters, _predict
from forecasting_calculations import select_best_forecast_method


def search_catalog(transactions, eligibility, *, include_source_skus=False):
    columns = ['product_key', 'final_base_product_name', 'standardized_variation_name', 'final_category']
    catalog = transactions.reindex(columns=columns).drop_duplicates('product_key').copy().fillna('')
    reasons = eligibility.set_index('Product Key')['Reason'].to_dict() if {'Product Key', 'Reason'}.issubset(eligibility) else {}
    sku_columns = [column for column in ('SKU', 'Source SKU') if column in eligibility]
    eligible_skus = (eligibility.drop_duplicates('Product Key').set_index('Product Key')[sku_columns].fillna('').to_dict('index')
                     if sku_columns and 'Product Key' in eligibility else {})
    source_skus = {}
    if include_source_skus and {'product_key', 'SKU Reference No.'}.issubset(transactions):
        references = transactions[['product_key', 'SKU Reference No.']].dropna().drop_duplicates()
        for product_key, sku in references.itertuples(index=False, name=None):
            if str(sku).strip():
                source_skus.setdefault(product_key, []).append(str(sku).strip())
    records = []
    for key, product, variation, category in catalog.itertuples(index=False, name=None):
        if not key or not product:
            continue
        label = str(product) + (f' / {variation}' if variation else '')
        codes = list(dict.fromkeys([
            *(str(code).strip() for code in eligible_skus.get(key, {}).values() if str(code).strip()),
            *source_skus.get(key, []),
        ]))
        visible = list(dict.fromkeys(item_code(code) for code in codes if not item_code(code).startswith("Item code ")))
        label += " / " + ("Item Code: " + ", ".join(visible) if visible else "Item code unavailable")
        records.append(dict(key=str(key), product=str(product), label=label, category=str(category),
                            reason=str(reasons.get(key, 'Available in sales records' if include_source_skus else 'No eligible inventory forecast')),
                            sku=codes[0] if codes else '',
                            inventory_sku=str(eligible_skus.get(key, {}).get('SKU', '')).strip()))
    return sorted(records, key=lambda r: (r['label'].casefold(), r['key']))


def forecast_product_history(transactions, product_key, coverage_end, selected_categories, config=None, *, confirmed_periods=None):
    """Forecast one exact product key; caller supplies the FULL export cutoff.

    The legacy numerical helpers call their grouping column SKU. Here it is a
    local series identifier only; all returned tables explicitly say Product Key.
    No fabricated SKU is added to transactions, mappings, or connected results.
    """
    config = config or ForecastConfig()
    config.validate()
    cutoff = pd.Timestamp(coverage_end).normalize()
    tx = transactions.loc[transactions.product_key.eq(product_key) &
                          pd.to_datetime(transactions.order_date).dt.normalize().le(cutoff)].copy()
    if tx.empty:
        raise ValueError('This product is not present in the uploaded sales history.')
    history = prepare_sku_history(tx, config, coverage_end=coverage_end, confirmed_periods=confirmed_periods)
    result = {'history': history.drop(columns='SKU'), 'forecast': pd.DataFrame(),
              'metrics': pd.DataFrame(), 'validation': pd.DataFrame(), 'reason': '', 'method': None}
    if history.empty:
        result['reason'] = 'No complete observed history is available.'
        return result
    if history.Category.iloc[0] not in selected_categories:
        result['reason'] = 'Outside the configured top-three eligible categories; actual sales are shown below.'
        return result
    history['SKU'] = product_key  # private adapter for the shared single-series numerical helpers
    detail = backtest_sku(history, config)
    if detail.empty:
        result['reason'] = 'Insufficient history for training and a held-out seven-day forecast.'
        return result
    metrics = sku_metrics(detail, config)
    best = select_best_forecast_method(metrics, primary_metric=config.primary_metric,
                                       secondary_metric=config.secondary_metric)
    method = best.Method.iloc[0]
    window, alpha, _ = tune_parameters(history, config)
    forecast = _predict(history, method, config, window, alpha, config.horizon)
    forecast['Forecast'] = forecast.Forecast.where(forecast.Forecast.abs().ge(1e-6), 0.0)
    forecast['Product Key'] = product_key
    forecast['Product'] = history.Product.iloc[0]
    variations = tx.get('standardized_variation_name', pd.Series(dtype='string')).dropna().unique()
    forecast['Variation'] = str(variations[0]) if len(variations) == 1 else ''
    forecast['History Cutoff'] = cutoff.strftime('%Y-%m-%d')
    forecast['Training Calendar Coverage'] = ('Confirmed periods supplied' if confirmed_periods is not None
                                             else 'Assumed continuity; not independently confirmed')
    forecast['Forecast Basis'] = 'Historical product-variation sales; not inventory-linked'
    forecast['Method'] = method
    from sales_processing import recognized_sales_status
    completed = recognized_sales_status(tx["Order Status"])
    qty = pd.to_numeric(tx.Quantity, errors='coerce')
    revenue = pd.to_numeric(tx['Total Buyer Payment'], errors='coerce')
    valid = completed & qty.gt(0) & revenue.ge(0) & np.isfinite(qty) & np.isfinite(revenue)
    price = revenue[valid].sum() / qty[valid].sum() if qty[valid].sum() else np.nan
    forecast['Estimated Sales (PHP)'] = forecast.Forecast * price
    result.update(forecast=forecast, metrics=metrics.rename(columns={'SKU': 'Product Key'}),
                  validation=detail.rename(columns={'SKU': 'Product Key'}), method=method)
    return result
