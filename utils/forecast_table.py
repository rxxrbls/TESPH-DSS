"""Pure presentation helpers for complete, saved SKU-level forecasts."""
import numpy as np
import pandas as pd
from methodology_config import FORECAST_HORIZON
from sku_forecasting import METHODS


def sku_forecast_table(results: dict[str, object]) -> pd.DataFrame:
    forecast = results.get('forecast_output')
    required = {'SKU', 'Time', 'Forecast', 'Method'}
    columns = ['SKU', 'Product', 'Category', 'Method', '7-Day Projected Units',
               'Forecast Days', 'Forecast Detail', 'Forecast Start', 'Forecast End']
    if not isinstance(forecast, pd.DataFrame) or not required.issubset(forecast):
        return pd.DataFrame(columns=columns)
    forecast = forecast.copy()
    eligibility = results.get('category_eligibility')
    if isinstance(eligibility, pd.DataFrame):
        from category_scope import selected_categories
        if 'Category' not in forecast:
            return pd.DataFrame(columns=columns)
        forecast = forecast.loc[forecast['Category'].astype('string').isin(selected_categories(eligibility))]
    forecast['Time'] = pd.to_datetime(forecast['Time'], errors='coerce').dt.normalize()
    forecast['Forecast'] = pd.to_numeric(forecast['Forecast'], errors='coerce')
    product_col = next((c for c in ('Product', 'Product Name') if c in forecast), None)
    rows = []
    one_day = np.timedelta64(1, 'D')
    for sku, group in forecast.groupby('SKU', sort=True, dropna=True):
        if not str(sku).strip() or len(group) != FORECAST_HORIZON:
            continue
        methods = group['Method'].astype('string')
        if methods.isna().any() or methods.nunique() != 1 or methods.iloc[0] not in METHODS:
            continue
        if group['Time'].isna().any() or group['Forecast'].isna().any():
            continue
        forecast_vals = group['Forecast'].to_numpy(dtype=float)
        if not np.isfinite(forecast_vals).all() or (forecast_vals < 0).any():
            continue
        order = np.argsort(group['Time'].to_numpy(), kind='mergesort')
        sorted_times = group['Time'].to_numpy()[order]
        if FORECAST_HORIZON > 1 and not np.all(np.diff(sorted_times.astype('datetime64[D]')) == one_day):
            continue
        sorted_vals = forecast_vals[order]
        metadata = {}
        for source, target in ((product_col, 'Product'), ('Category', 'Category')):
            if source is not None and source in group:
                values = group[source].astype('string')
                if values.isna().any() or values.str.strip().eq('').any() or values.nunique() != 1:
                    break
                metadata[target] = values.iloc[0]
        else:
            start_ts = pd.Timestamp(sorted_times[0])
            end_ts = pd.Timestamp(sorted_times[-1])
            dates = pd.DatetimeIndex(sorted_times)
            rows.append({'SKU': sku, 'Method': methods.iloc[0], **metadata,
                         '7-Day Projected Units': float(sorted_vals.sum()),
                         'Forecast Days': FORECAST_HORIZON, 'Forecast Start': start_ts, 'Forecast End': end_ts,
                         'Forecast Detail': '; '.join(f'{d:%Y-%m-%d}: {v:g}' for d, v in zip(dates, sorted_vals))})
    table = pd.DataFrame(rows)
    if table.empty:
        return pd.DataFrame(columns=columns)
    # The production workflow publishes a single common seven-day horizon.
    # Reject ambiguous mixed snapshots instead of combining unlike dates.
    if len(table[['Forecast Start', 'Forecast End']].drop_duplicates()) != 1:
        return pd.DataFrame(columns=columns)
    return table


def sku_forecast_horizon(results: dict[str, object], table: pd.DataFrame) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    if table.empty:
        return None
    if {'Forecast Start', 'Forecast End'}.issubset(table):
        periods = table[['Forecast Start', 'Forecast End']].drop_duplicates()
        if len(periods) == 1:
            return tuple(pd.Timestamp(value) for value in periods.iloc[0])
    # Compatibility for callers providing a summary without its dates.
    verified = sku_forecast_table(results)
    if verified.empty or not {'SKU', 'Method'}.issubset(table):
        return None
    matched = verified.merge(table[['SKU', 'Method']].drop_duplicates(), on=['SKU', 'Method'])
    if matched.empty:
        return None
    return sku_forecast_horizon(results, matched)


def forecast_period_units(results: dict[str, object], table: pd.DataFrame, start, end) -> pd.Series:
    """Display-only totals from saved daily predictions, indexed by SKU.

    The validated seven-day model output and prescriptive totals are unchanged.
    """
    if table.empty or not {'SKU', 'Method'}.issubset(table):
        return pd.Series(dtype=float)
    horizon = sku_forecast_horizon(results, table)
    start, end = pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize()
    if horizon is None or not horizon[0] <= start <= end <= horizon[1]:
        raise ValueError('Select dates inside the saved forecast horizon')
    source = results['forecast_output']
    keys = ['SKU', 'Method'] + (['Category'] if 'Category' in source and 'Category' in table else [])
    frame = source.merge(table[keys].drop_duplicates(), on=keys, how='inner')
    frame['Time'] = pd.to_datetime(frame['Time'], errors='coerce').dt.normalize()
    frame['Forecast'] = pd.to_numeric(frame['Forecast'], errors='coerce')
    frame = frame.loc[frame['Time'].between(start, end)]
    return frame.groupby('SKU')['Forecast'].sum(min_count=1)
