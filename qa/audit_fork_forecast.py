"""Reconcile the supplied fork CSV and screenshot against source-column arithmetic."""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime_data_store import load_active_state
from category_scope import build_category_eligibility, selected_categories
from utils.product_history_forecast import forecast_product_history

tx = load_active_state().transactions
supplied = pd.read_csv(Path(r'C:\B\College\4TH YEAR\CAPSTONE\product_history_forecast.csv'), parse_dates=['Time'])
assert supplied['Product Key'].nunique() == 1
key = supplied['Product Key'].iloc[0]
cutoff = pd.Timestamp('2026-01-01')
dates = pd.to_datetime(tx.order_date).dt.normalize()
past = tx.loc[dates.le(cutoff)]
categories = selected_categories(build_category_eligibility(past, coverage_end=cutoff))
result = forecast_product_history(tx, key, cutoff, categories)
pd.testing.assert_frame_equal(supplied, result['forecast'][supplied.columns], check_dtype=False, check_exact=False)
source = past.loc[past.product_key.eq(key)]
date = pd.to_datetime(source.order_date).dt.normalize()
completed = source.is_completed.astype(str).str.lower().isin(['true', '1'])
returned = source.is_returned.astype(str).str.lower().isin(['true', '1'])
demand = pd.to_numeric(source.Quantity).where(completed | returned, 0)
assert demand.sum() == 2047
assert demand.loc[date.gt(cutoff - pd.Timedelta(days=28))].sum() == 0
daily = demand.groupby(date).sum().reindex(result['history'].Time, fill_value=0)
np.testing.assert_allclose(daily, result['history'].Demand)
# Independent least-squares fit; verify the engine's nonnegative-demand rule.
y = daily.to_numpy(float)
coefficients = np.polyfit(np.arange(len(y)), y, 1)
raw_prediction = np.polyval(coefficients, np.arange(len(y), len(y) + 7))
np.testing.assert_allclose(np.maximum(raw_prediction, 0), result['forecast'].Forecast)
for method, rows in result['validation'].groupby('Method'):
    metric = result['metrics'].set_index('Method').loc[method]
    error = rows.Forecast.to_numpy(float) - rows.Actual.to_numpy(float)
    np.testing.assert_allclose([metric.MAE, metric.RMSE, metric.MAPE],
        [abs(error).mean(), np.sqrt((error**2).mean()),
         100 * (abs(error) / np.maximum(abs(rows.Actual.to_numpy(float)), 1)).mean()], atol=1e-40)
assert result['forecast']['Estimated Sales (PHP)'].eq(0).all()
print(json.dumps({'status': 'passed', 'variation': str(source.standardized_variation_name.iloc[0]),
    'cutoff': str(cutoff.date()), 'historical_units': int(demand.sum()), 'recent_28_day_units': 0,
    'last_positive_demand': str(date.loc[demand.gt(0)].max().date()),
    'forecast_total': float(result['forecast'].Forecast.sum()),
    'method': result['method'], 'raw_regression_prediction': raw_prediction.tolist(),
    'checks': ['all supplied CSV columns', 'source-column units and daily calendar',
               'independent least-squares forecast', 'held-out error arithmetic', 'zero sales estimates']}, indent=2))
