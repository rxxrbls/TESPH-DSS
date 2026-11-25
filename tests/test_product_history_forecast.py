import numpy as np
import pandas as pd
import pytest
from forecasting_calculations import forecast_values
from methodology_config import ForecastConfig
from sku_forecasting import backtest_sku, prepare_sku_history
from utils.product_history_forecast import forecast_product_history, search_catalog

def transactions():
    dates = pd.date_range('2026-01-01', periods=100)
    return pd.DataFrame({'order_date': dates, 'Order ID': [str(i) for i in range(100)],
        'Order Status': 'Completed', 'SKU Reference No.': None, 'Product Name': 'Food Cover',
        'product_key': 'exact-variation', 'final_base_product_name': 'Food Cover',
        'standardized_variation_name': 'Large', 'final_category': 'Kitchenware',
        'Quantity': 2, 'Total Buyer Payment': 20, 'Returned quantity': 0, 'Deal Price': 10,
        'is_completed': True, 'is_cancelled': False, 'is_returned': False})

def test_unmapped_history_forecast_is_real_and_does_not_create_a_seller_sku():
    tx = transactions(); original = tx.copy(deep=True)
    result = forecast_product_history(tx, 'exact-variation', tx.order_date.max(), {'Kitchenware'})
    assert result['forecast'].Forecast.sum() == 14
    assert result['forecast']['Estimated Sales (PHP)'].sum() == 140
    assert result['forecast'].Time.min() == tx.order_date.max() + pd.Timedelta(days=1)
    assert result['forecast'].Variation.eq('Large').all()
    assert result['forecast']['History Cutoff'].eq(tx.order_date.max().strftime('%Y-%m-%d')).all()
    for name in ('forecast', 'metrics', 'validation', 'history'):
        assert 'SKU' not in result[name]
    pd.testing.assert_frame_equal(tx, original)
    for method, detail in result['validation'].groupby('Method'):
        error = detail.Forecast - detail.Actual
        metric = result['metrics'].set_index('Method').loc[method]
        np.testing.assert_allclose([metric.MAE, metric.RMSE], [error.abs().mean(), np.sqrt((error**2).mean())])

def test_uses_full_export_cutoff_not_last_sale_of_product():
    tx = transactions()
    cutoff = tx.order_date.max() + pd.Timedelta(days=90)
    result = forecast_product_history(tx, 'exact-variation', cutoff, {'Kitchenware'})
    assert result['history'].Time.max() == cutoff
    assert result['forecast'].Time.min() == cutoff + pd.Timedelta(days=1)
    assert result['forecast'].Forecast.sum() == 0  # never move the cutoff to force demand

def test_category_scope_and_short_history_are_not_bypassed():
    tx = transactions()
    result = forecast_product_history(tx, 'exact-variation', tx.order_date.max(), {'Toys'})
    assert result['forecast'].empty and not result['history'].empty
    assert 'top-three' in result['reason']
    result = forecast_product_history(tx.head(10), 'exact-variation', tx.order_date.iloc[9], {'Kitchenware'})
    assert result['forecast'].empty and 'Insufficient history' in result['reason']

def test_search_catalog_retains_variations_and_exclusion_reasons():
    tx = transactions()
    other = tx.assign(product_key='other-variation', standardized_variation_name='Small')
    eligibility = pd.DataFrame({'Product Key': ['exact-variation'], 'Reason': ['Missing SKU mapping']})
    options = search_catalog(pd.concat([tx, other]), eligibility)
    assert len(options) == 2 and options[0]['label'] == 'Food Cover / Large / Item code unavailable'
    assert options[0]['reason'] == 'Missing SKU mapping'

def test_historical_replay_excludes_future_sales_and_prices():
    tx = transactions()
    cutoff = tx.order_date.iloc[60]
    baseline = forecast_product_history(tx, 'exact-variation', cutoff, {'Kitchenware'})
    tx.loc[tx.order_date.gt(cutoff), ['Quantity', 'Total Buyer Payment']] = [9000, 900000]
    changed = forecast_product_history(tx, 'exact-variation', cutoff, {'Kitchenware'})
    for name in ('forecast', 'metrics', 'validation', 'history'):
        pd.testing.assert_frame_equal(baseline[name], changed[name])


def test_no_sale_period_requires_coverage_when_source_calendar_is_provided():
    tx = transactions().head(5)
    no_sale_day = tx.iloc[2].order_date
    covered = pd.period_range(tx.order_date.min(), tx.order_date.max(), freq="D")
    tx = tx.loc[tx.order_date.ne(no_sale_day)]
    history = prepare_sku_history(tx, ForecastConfig(), confirmed_periods=covered)
    assert history.Demand.tolist() == [2, 2, 0, 2, 2]
    assert history.Observed.tolist() == [True, True, False, True, True]
    with pytest.raises(ValueError, match="Unconfirmed source coverage"):
        prepare_sku_history(tx, ForecastConfig(), confirmed_periods=covered.delete(2))
    with pytest.raises(ValueError, match="Unconfirmed source coverage"):
        prepare_sku_history(tx, ForecastConfig(), confirmed_periods=covered, coverage_end="2026-01-06")


def test_sku_backtest_rejects_gap_inside_training_before_first_holdout():
    history = prepare_sku_history(transactions(), ForecastConfig())
    with pytest.raises(ValueError, match="complete, ordered calendar"):
        backtest_sku(history.drop(index=4), ForecastConfig())


def test_history_excludes_non_sales_and_preserves_small_intermittent_predictions():
    tx = transactions().head(7).copy()
    tx["Order Status"] = ["Completed", "Delivered", "Order Received", "Unknown",
                          "Shipping", None, "Cancelled"]
    tx["is_returned"] = True
    history = prepare_sku_history(tx, ForecastConfig())
    assert history.Demand.tolist() == [2, 0, 2, 0, 0, 0, 0]
    values = history.Demand.to_numpy()
    assert forecast_values(values, "Moving Average", horizon=7, window=3).sum() == 0
    np.testing.assert_allclose(
        forecast_values(values, "Exponential Smoothing", horizon=7, alpha=.5),
        np.repeat(2 * .5**6 + 2 * .5**5, 7),
    )
    assert not forecast_values(values, "Linear Regression", horizon=7).any()


def test_product_estimate_discloses_assumed_coverage_and_rejects_known_gaps():
    tx = transactions()
    cutoff = tx.order_date.max()
    assumed = forecast_product_history(tx, 'exact-variation', cutoff, {'Kitchenware'})
    assert assumed['forecast']['Training Calendar Coverage'].eq('Assumed continuity; not independently confirmed').all()
    periods = pd.period_range(tx.order_date.min(), cutoff, freq='D')
    confirmed = forecast_product_history(tx, 'exact-variation', cutoff, {'Kitchenware'}, confirmed_periods=periods)
    assert confirmed['forecast']['Training Calendar Coverage'].eq('Confirmed periods supplied').all()
    pd.testing.assert_series_equal(assumed['forecast'].Forecast, confirmed['forecast'].Forecast)
    with pytest.raises(ValueError, match='Unconfirmed source coverage'):
        forecast_product_history(tx, 'exact-variation', cutoff, {'Kitchenware'}, confirmed_periods=periods.delete(10))
