"""Pure display filters shared by analytical pages. No model training or scoring."""
import pandas as pd
from sales_processing import completed_sales_quantity
from utils.release_presentation import item_code, record_code_verified

ALL_CATEGORIES = 'All Categories'


def _searchable_code(value, *, verified: bool = True) -> str:
    code = item_code(value, verified=verified)
    return '' if code.startswith('Item code ') else code


def search_rows(frame, query, selection=None):
    if selection and selection.get('sku') and 'SKU' in frame:
        return frame.loc[frame['SKU'].astype('string').eq(str(selection['sku'])).fillna(False)].copy()
    query = str(query or '').strip()
    if not query:
        return frame.copy()
    has_verify_cols = any(
        c in frame.columns
        for c in ('mapping_review_required', 'Mapping Review Required', 'match_status', 'Mapping Status')
    )
    verified_mask = (
        frame.apply(record_code_verified, axis=1)
        if has_verify_cols and not frame.empty
        else None
    )
    matches = pd.Series(False, index=frame.index)
    for column in ('Product', 'SKU', 'Variation', 'Variation Name', 'Item Code', 'Display Product', 'Seller SKU', 'Source Item Code', 'Product Reference'):
        if column in frame:
            values = frame[column].astype('string')
            if column in ('SKU', 'Item Code', 'Seller SKU', 'Source Item Code'):
                if verified_mask is not None:
                    values = pd.Series(
                        [_searchable_code(v, verified=bool(ok)) for v, ok in zip(values, verified_mask)],
                        index=frame.index,
                        dtype='string',
                    )
                else:
                    values = values.map(_searchable_code).astype('string')
            matches |= values.str.contains(query, case=False, regex=False, na=False)
    return frame.loc[matches].copy()


def display_rows(frame, category_column, categories, category=ALL_CATEGORIES, query=''):
    if not categories or category_column not in frame:
        return frame.iloc[0:0].copy()
    allowed = categories if category == ALL_CATEGORIES else tuple(value for value in categories if value == category)
    return search_rows(frame.loc[frame[category_column].astype(str).isin(allowed)], query)


def sales_filter_rows(transactions, period, categories=(), query='', sales_status='All', *, _dates=None):
    """Date bounds inclusive; status supports sales aggregates and exact Order Status."""
    dates = _dates if _dates is not None else pd.to_datetime(transactions['order_date'], errors='coerce')
    start, end = map(pd.Timestamp, period)
    if start > end:
        return transactions.iloc[0:0].copy()
    has_query = bool(str(query or '').strip())
    if not categories and not has_query and sales_status == 'All' and dates.notna().all():
        d_min = dates.min()
        d_max = dates.max()
        if pd.notna(d_min) and pd.notna(d_max) and d_min >= start and d_max < end + pd.Timedelta(days=1):
            return transactions.copy()
    mask = dates.ge(start) & dates.lt(end + pd.Timedelta(days=1))
    if categories:
        mask &= transactions['final_category'].astype(str).isin(categories)
    if has_query:
        matches = pd.Series(False, index=transactions.index)
        for column in ('SKU Reference No.', 'final_base_product_name', 'Product Name', 'Variation Name', 'standardized_variation_name'):
            if column in transactions:
                values = transactions[column].astype('string')
                if column == 'SKU Reference No.':
                    values = values.map(_searchable_code).astype('string')
                matches |= values.str.contains(query.strip(), case=False, regex=False, na=False)
        from utils.product_reference import references
        if "product_key" in transactions and query.strip().upper().startswith("TESPH-"):
            matches |= transactions["product_key"].astype("string").map(references(transactions["product_key"])).astype("string").str.contains(query.strip(),case=False,regex=False,na=False)
        mask &= matches
    selected = transactions.loc[mask].copy()
    if sales_status in ('With Sales', 'Zero Sales'):
        if not selected.empty:
            sold = completed_sales_quantity(selected['Order Status'], pd.to_numeric(selected['Quantity'], errors='coerce'), dates.loc[mask])
            has_sales = sold.groupby(selected['product_key'], dropna=False).transform('sum').gt(0)
            selected = selected.loc[has_sales if sales_status == 'With Sales' else ~has_sales].copy()
    elif sales_status != 'All':
        if 'Order Status' not in selected.columns or selected.empty:
            return selected.iloc[0:0].copy()
        selected = selected.loc[
            selected['Order Status'].astype('string').str.strip().eq(str(sales_status).strip()).fillna(False)
        ].copy()
    return selected
