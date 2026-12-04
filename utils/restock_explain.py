"""Display the existing saved decision evidence, never recalculate a decision."""
import math
import pandas as pd
from methodology_config import FORECAST_HORIZON, REPLENISHMENT_CONFIG


def numeric(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


def display_quantity(value):
    value = numeric(value)
    if value is None:
        return 'Unavailable'
    if value == 0:
        return '0'
    if value.is_integer():
        return f'{value:,.0f}'
    # Never round a positive expected demand to zero. Keep full saved precision
    # in exports; use significant digits for readability in the interface.
    return f'{value:,.6g}'


def recommendation_group(record):
    stock = numeric(record.get('Current Stock'))
    demand = numeric(record.get('Forecast Demand'))
    qty = numeric(record.get('Recommended Quantity'))
    risk = str(record.get('Stock-Out Risk'))
    if stock is None or demand is None or qty is None or risk == 'Insufficient Stock Data':
        return 'Review Needed'
    if demand == 0:
        return 'Keep Monitoring' if qty == 0 else 'Review Needed'
    if qty == 0:
        return 'Stock is Enough' if risk == 'Low' else 'Keep Monitoring'
    if str(record.get('Recommendation Priority')) in ('Immediate', 'High') or risk in ('Critical', 'High'):
        return 'Restock Soon'
    return 'Consider Restocking'


def calculation_evidence(record):
    """Actual saved inputs/outputs with approved configuration, no imputation."""
    cfg = REPLENISHMENT_CONFIG
    demand, daily, stock, lead, safety, target, qty = [numeric(record.get(c)) for c in (
        'Forecast Demand', 'Forecast Daily Demand', 'Current Stock', 'Supplier Lead Time',
        'Safety Stock', 'Target Stock Level', 'Recommended Quantity')]
    fields = [('Recorded stock', stock, 'units'), ('Expected demand (7 days)', demand, 'units'),
              ('Average daily demand', daily, 'units/day'), ('Supplier lead time', lead, 'days'),
              ('Stock review period (configured)', cfg.review_period_days, 'days'),
              ('Safety-stock buffer (configured)', cfg.safety_stock_days, 'days'),
              ('Safety stock', safety, 'units'), ('Target stock level', target, 'units'),
              ('Recommended replenishment', qty, 'units')]
    lead_source = record.get('Supplier Lead Time Source')
    source = str(lead_source) if lead is not None and pd.notna(lead_source) else 'Supplier lead time evidence unavailable'
    if stock is None:
        note = 'No verified stock record: replenishment is unavailable, not zero. Forecast demand can still be reviewed.'
    elif demand == 0:
        note = 'Zero expected demand does not confirm stock availability. No replenishment is calculated for this forecast window.'
    else:
        note = 'Quantities use the saved demand rate without display rounding; verify recorded sellable stock before ordering.'
    equations = [
        f'Average daily demand = expected demand ÷ {FORECAST_HORIZON}.',
        'Safety stock = round up (average daily demand × safety-stock buffer days).',
        'Target stock = round up (average daily demand × (lead time + review period)) + safety stock.',
        'Recommended replenishment = max(0, round up (target stock − recorded stock)).',
    ]
    if all(v is not None for v in (stock, demand, daily, lead, safety, target, qty)):
        # Exact float repr in the substitution avoids a rounded small value
        # appearing to produce a mathematically impossible whole-unit result.
        equations += [f'Saved values: {demand!r} ÷ {FORECAST_HORIZON} = {daily!r}; '
                      f'round up ({daily!r} × {cfg.safety_stock_days}) = {display_quantity(safety)} safety units; '
                      f'round up ({daily!r} × ({lead:g} + {cfg.review_period_days})) + {display_quantity(safety)} = {display_quantity(target)} target units; '
                      f'max(0, round up ({display_quantity(target)} − {display_quantity(stock)})) = {display_quantity(qty)} units.']
    return fields, source, note, equations
