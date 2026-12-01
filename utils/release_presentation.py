"""Display-only identities and historical recommendation selection.

Never modify analytical keys or infer a missing seller code from an internal key.
"""
from collections import OrderedDict
from hashlib import sha256
import re
from threading import Lock
import numpy as np
import pandas as pd

_VARIATION_SOURCE_CACHE: OrderedDict[tuple, dict[str, str]] = OrderedDict()
_VARIATION_CACHE_LOCK = Lock()


def item_code(value, *, verified=True):
    if value is None or pd.isna(value):
        return 'Item code unavailable'
    raw = str(value)
    text = raw.strip()
    if not text or text.casefold() in {'nan','none','<na>','not recorded','unavailable'} or text.upper().startswith('INTERNAL::') or re.fullmatch(r'prd_[a-f0-9]{20,}', text, re.I):
        return 'Item code unavailable'
    return raw if verified else 'Item code not verified'


def item_code_label(value, *, verified=True):
    code = item_code(value, verified=verified)
    return code if code.startswith('Item code ') else 'Item Code: ' + code


def record_code_verified(record):
    review = record.get('mapping_review_required', record.get('Mapping Review Required', False))
    status = record.get('match_status', record.get('Mapping Status', ''))
    return str(review).strip().lower() not in {'true','1','yes'} and str(status).strip().casefold() not in {'review_required','unmatched','conflict','unverified'}


def public_export(frame):
    """Keep actual business fields; remove private grouping keys from public copies."""
    from utils.product_reference import attach_references
    result = attach_references(frame)
    verified = result.apply(record_code_verified, axis=1) if any(c in result for c in ("mapping_review_required", "Mapping Review Required", "match_status", "Mapping Status")) and not result.empty else None
    for col in list(result.columns):
        name = str(col).casefold()
        if name in {'product key','product_key','crosswalk_product_key','internal product identity','display product'} or 'product key' in name or 'product_key' in name:
            result = result.drop(columns=col)
        elif name in {'sku','sku reference no.','seller sku','source sku','item code','parent sku'}:
            result[col] = result[col].map(item_code)
            if verified is not None:
                result[col] = result[col].where(verified | result[col].eq("Item code unavailable"), "Item code not verified")
            if name != 'item code':
                replacement = {'sku':'Item Code','sku reference no.':'Source Item Code','seller sku':'Seller Item Code','source sku':'Source Item Code','parent sku':'Parent Item Code'}[name]
                if replacement not in result.columns:
                    result = result.rename(columns={col:replacement})
    # Some explanatory text contains internal identifiers. Mask only internal tokens.
    for col in result.select_dtypes(include=['object','string']):
        result[col] = result[col].map(lambda x: re.sub(r'INTERNAL::[\w.:-]+', 'Item code unavailable', x) if isinstance(x,str) else x)
    result = result.rename(columns={c: re.sub(r'\bSKU\b', 'Item Code', c) for c in result.columns if isinstance(c,str) and re.search(r'\bSKU\b',c)})
    return result


def recommendation_display_rows(frame, period=None, categories=(), *, today=None):
    """Choose persisted date-valid rows for display, not a new purchase plan.

    A dashboard date filter selects the saved forecast origin, never recomputes
    forecast quantities. No date evidence means no historical fallback.
    """
    from utils.assessment_dates import current_decision_rows, context_from_dates
    if not isinstance(frame,pd.DataFrame):
        return pd.DataFrame(), False
    rows = frame.copy()
    needed = {'Stock Snapshot Date','Forecast Start','Forecast End','Assessment As Of','Date Evidence Consistent','Product','Recommended Quantity'}
    if not needed.issubset(rows):
        return rows.iloc[0:0], False
    quantity = pd.to_numeric(rows['Recommended Quantity'],errors='coerce')
    rows = rows.loc[quantity.notna() & np.isfinite(quantity) & quantity.ge(0) & rows['Date Evidence Consistent'].eq(True)].copy()
    if categories:
        cat = next((c for c in ('Category','Product Category','category') if c in rows),None)
        rows = rows.loc[rows[cat].astype(str).isin(categories)] if cat else rows.iloc[0:0]
    if period is not None:
        origin = pd.to_datetime(rows['Forecast Start'],errors='coerce') - pd.Timedelta(days=1)
        rows = rows.loc[origin.between(pd.Timestamp(period[0]),pd.Timestamp(period[1]))]
    current = current_decision_rows(rows,today=today)
    if not current.empty:
        return current, False
    valid = [context_from_dates(row,today=today)['Date Evidence Consistent'] for row in rows.to_dict('records')]
    historical = rows.loc[valid].copy() if len(rows) else rows
    return historical, not historical.empty


def attach_verified_variation(frame, transactions, mapping):
    """Enrich display copies only using unique accepted SKU ↔ product-key links.

    Existing item codes are not guessed or promoted from ambiguous matches.
    Missing mapping evidence leaves the original label unchanged.
    """
    from utils.product_reference import attach_references
    result = attach_references(frame, mapping)
    if isinstance(mapping, pd.DataFrame) and "SKU" in mapping and "SKU" in result:
        unique = mapping.loc[mapping["SKU"].notna() & ~mapping["SKU"].duplicated(False)].set_index("SKU")
        for field in ("mapping_review_required", "match_status"):
            if field in unique and field not in result:
                result[field] = result["SKU"].map(unique[field])
    if not isinstance(transactions,pd.DataFrame) or not isinstance(mapping,pd.DataFrame) or not {'SKU','product_key'}.issubset(mapping) or 'SKU' not in result or 'product_key' not in transactions:
        return result
    accepted = mapping.loc[mapping['active'].eq(True)] if 'active' in mapping else mapping.iloc[0:0]
    pairs = accepted[['SKU','product_key']].dropna().drop_duplicates()
    pairs = pairs.loc[~pairs['SKU'].duplicated(False) & ~pairs['product_key'].duplicated(False)]
    variation = next((c for c in ('standardized_variation_name','Variation Name') if c in transactions),None)
    if variation is None or pairs.empty:
        return result
    if len(transactions) >= 500:
        digest = sha256(pd.util.hash_pandas_object(transactions[['product_key', variation]], index=False).values.tobytes()).hexdigest()
        cache_key = (variation, digest)
        with _VARIATION_CACHE_LOCK:
            source_map = _VARIATION_SOURCE_CACHE.get(cache_key)
            if source_map is not None:
                _VARIATION_SOURCE_CACHE.move_to_end(cache_key)
    else:
        cache_key = None
        source_map = None
    if source_map is None:
        source = transactions[['product_key',variation]].dropna().drop_duplicates().copy()
        source[variation] = source[variation].astype(str).str.strip()
        source = source.loc[source[variation].ne('') & ~source['product_key'].duplicated(False)]
        source_map = dict(zip(source['product_key'], source[variation]))
        if cache_key is not None:
            with _VARIATION_CACHE_LOCK:
                _VARIATION_SOURCE_CACHE[cache_key] = source_map
                _VARIATION_SOURCE_CACHE.move_to_end(cache_key)
                while len(_VARIATION_SOURCE_CACHE) > 4:
                    _VARIATION_SOURCE_CACHE.popitem(last=False)
    mapped_var = pairs['product_key'].map(source_map)
    valid_pairs = pairs.assign(_var=mapped_var).dropna(subset=['_var'])
    lookup = dict(zip(valid_pairs['SKU'], valid_pairs['_var']))
    result['Variation'] = result['SKU'].map(lookup).fillna('')
    if 'Product' in result:
        result['Display Product'] = result['Product'].fillna('Unnamed product').astype(str) + result['Variation'].map(lambda v: ' / '+v if v else '')
    return result


def display_product(record):
    value = record.get('Display Product',record.get('Product'))
    if value is None or pd.isna(value) or str(value).upper().startswith('INTERNAL::') or re.fullmatch(r'prd_[a-f0-9]{20,}',str(value),re.I):
        return 'Unnamed product'
    return str(value)
