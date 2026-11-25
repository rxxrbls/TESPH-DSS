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
    for sku, group in forecast.groupby('SKU', sort=True, dropna=True):
        if not str(sku).strip() or len(group) != FORECAST_HORIZON:
            continue
        methods = group['Method'].astype('string')
        if methods.isna().any() or methods.nunique() != 1 or methods.iloc[0] not in METHODS:
            continue
        if group['Time'].isna().any() or group['Forecast'].isna().any():
            continue
        if not np.isfinite(group['Forecast'].to_numpy(dtype=float)).all() or group['Forecast'].lt(0).any():
            continue
        group = group.sort_values('Time')
        dates = pd.DatetimeIndex(group['Time'])
        if not dates.equals(pd.date_range(dates[0], periods=FORECAST_HORIZON, freq='D')):
            continue
        metadata = {}
        for source, target in ((product_col, 'Product'), ('Category', 'Category')):
            if source is not None and source in group:
                values = group[source].astype('string')
                if values.isna().any() or values.str.strip().eq('').any() or values.nunique() != 1:
                    break
                metadata[target] = values.iloc[0]
        else:
            rows.append({'SKU': sku, 'Method': methods.iloc[0], **metadata,
                         '7-Day Projected Units': group['Forecast'].sum(),
                         'Forecast Days': len(group), 'Forecast Start': dates[0], 'Forecast End': dates[-1],
                         'Forecast Detail': '; '.join(f'{d:%Y-%m-%d}: {v:g}' for d, v in zip(dates, group['Forecast']))})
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
