"""Consistent descriptive filters and the approved historical movement window."""
from collections import OrderedDict
from hashlib import sha256
from threading import Lock
import pandas as pd
from analytics_pipeline import run_analytics_pipeline, run_product_movement_analysis, _complete_month_end

_MOVEMENT_CACHE: OrderedDict[tuple, dict[str, pd.DataFrame]] = OrderedDict()
_VARIATION_CACHE: OrderedDict[str, dict[str, str]] = OrderedDict()
_VIEW_CACHE_LOCK = Lock()
_VIEW_CACHE_MAX = 4


def _cached_movement(transactions: pd.DataFrame, coverage_end) -> dict[str, pd.DataFrame]:
    if len(transactions) < 500:
        return run_product_movement_analysis(transactions, coverage_end=coverage_end)
    cols = [c for c in ("Order ID", "Order Status", "product_key", "final_base_product_name", "final_category", "order_date", "Quantity", "Returned quantity", "Deal Price", "Total Buyer Payment", "is_completed", "is_cancelled", "is_returned") if c in transactions.columns]
    digest = sha256(pd.util.hash_pandas_object(transactions[cols], index=True).values.tobytes()).hexdigest()
    cutoff_key = pd.Timestamp(coverage_end).normalize().isoformat() if coverage_end is not None else ""
    key = (digest, cutoff_key)
    with _VIEW_CACHE_LOCK:
        cached = _MOVEMENT_CACHE.get(key)
        if cached is not None:
            _MOVEMENT_CACHE.move_to_end(key)
            return {k: v.copy() for k, v in cached.items()}
    computed = run_product_movement_analysis(transactions, coverage_end=coverage_end)
    with _VIEW_CACHE_LOCK:
        _MOVEMENT_CACHE[key] = {k: v.copy() for k, v in computed.items()}
        _MOVEMENT_CACHE.move_to_end(key)
        while len(_MOVEMENT_CACHE) > _VIEW_CACHE_MAX:
            _MOVEMENT_CACHE.popitem(last=False)
    return computed


def _variation_lookup(transactions: pd.DataFrame) -> dict[str, str]:
    if not {"product_key", "Variation Name"}.issubset(transactions):
        return {}
    if len(transactions) >= 500:
        digest = sha256(pd.util.hash_pandas_object(transactions[["product_key", "Variation Name"]], index=False).values.tobytes()).hexdigest()
        with _VIEW_CACHE_LOCK:
            cached = _VARIATION_CACHE.get(digest)
            if cached is not None:
                _VARIATION_CACHE.move_to_end(digest)
                return cached
    else:
        digest = None
    source = transactions[["product_key", "Variation Name"]].drop_duplicates().copy()
    source["Variation Name"] = source["Variation Name"].fillna("").astype(str).str.strip()
    source = source.loc[source["Variation Name"].ne("")]
    if source.empty:
        lookup: dict[str, str] = {}
    else:
        lookup = source.groupby("product_key")["Variation Name"].agg(lambda x: " / ".join(sorted(set(x)))).to_dict()
    if digest is not None:
        with _VIEW_CACHE_LOCK:
            _VARIATION_CACHE[digest] = lookup
            _VARIATION_CACHE.move_to_end(digest)
            while len(_VARIATION_CACHE) > _VIEW_CACHE_MAX:
                _VARIATION_CACHE.popitem(last=False)
    return lookup


def build_sales_view(transactions, filtered, coverage_end):
    result = run_analytics_pipeline(filtered, coverage_end=coverage_end, include_movement=False)
    # Search/date filters select displayed products, not a new category threshold population.
    historical = _cached_movement(transactions, coverage_end)
    keys = set(result['product_performance']['Product Key'])
    for source, target in [('metrics', 'movement_metrics'), ('classified', 'movement_classified'), ('for_review', 'products_for_review')]:
        frame = historical[source]
        result[target] = frame.loc[frame['Product Key'].isin(keys)].copy() if 'Product Key' in frame else frame.copy()
    result['low_sales_thresholds'] = historical['thresholds']
    return result


def movement_window(coverage_end):
    end = _complete_month_end(coverage_end).to_period('M')
    return f"{(end-2).start_time:%b %Y} - {end.end_time:%b %Y}"


def label_variations(frame, transactions):
    result = frame.copy()
    if {'product_key', 'Variation Name'}.issubset(transactions) and 'Product Key' in result:
        lookup = _variation_lookup(transactions)
        result['Variation'] = result['Product Key'].map(lookup).fillna('')
        result['Product'] = result['Product'].astype(str) + result['Variation'].map(lambda x: ' / ' + x if x else '')
    if 'SKU' in result:
        result['SKU'] = result['SKU'].fillna('Not recorded')
    return result

def rate_label(value):
    if pd.isna(value):return 'Not available'
    if 0 < abs(float(value)) < .000005:return '<0.001%'
    return f'{float(value):.3%}' if 0 < abs(float(value)) < .0005 else f'{float(value):.1%}'
