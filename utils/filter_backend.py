"""Pure display filters shared by analytical pages. No model training or scoring."""
import pandas as pd
from sales_processing import completed_sales_quantity
from utils.release_presentation import item_code

ALL_CATEGORIES = 'All Categories'


def search_rows(frame, query, selection=None):
    if selection and selection.get('sku') and 'SKU' in frame:
        return frame.loc[frame['SKU'].astype('string').eq(str(selection['sku'])).fillna(False)].copy()
    query = str(query or '').strip()
    if not query:
        return frame.copy()
    matches = pd.Series(False, index=frame.index)
    for column in ('Product', 'SKU', 'Variation', 'Variation Name', 'Item Code', 'Display Product'):
        if column in frame:
            values = frame[column].astype('string')
            if column in ('SKU','Item Code'):
                values = values.map(item_code).astype('string')
            matches |= values.str.contains(query, case=False, regex=False, na=False)
    return frame.loc[matches].copy()


def display_rows(frame, category_column, categories, category=ALL_CATEGORIES, query=''):
    if not categories or category_column not in frame:
        return frame.iloc[0:0].copy()
    allowed = categories if category == ALL_CATEGORIES else tuple(value for value in categories if value == category)
    return search_rows(frame.loc[frame[category_column].astype(str).isin(allowed)], query)


def sales_filter_rows(transactions, period, categories=(), query='', sales_status='All'):
    """Date bounds inclusive; status is assessed per exact variation in the selection."""
    dates = pd.to_datetime(transactions['order_date'], errors='coerce')
    start, end = map(pd.Timestamp, period)
    if start > end:
        return transactions.iloc[0:0].copy()
    mask = dates.ge(start) & dates.lt(end + pd.Timedelta(days=1))
    if categories:
        mask &= transactions['final_category'].astype(str).isin(categories)
    if str(query or '').strip():
        matches = pd.Series(False, index=transactions.index)
        for column in ('SKU Reference No.', 'final_base_product_name', 'Product Name', 'Variation Name', 'standardized_variation_name'):
            if column in transactions:
                values = transactions[column].astype('string')
                if column == 'SKU Reference No.':
                    values = values.map(item_code).astype('string')
                matches |= values.str.contains(query.strip(), case=False, regex=False, na=False)
        mask &= matches
    selected = transactions.loc[mask].copy()
    if sales_status not in ('All','With Sales','Zero Sales'):
        return selected.iloc[0:0].copy()
    if sales_status != 'All' and not selected.empty:
        sold = completed_sales_quantity(selected['Order Status'], pd.to_numeric(selected['Quantity'],errors='coerce'), dates.loc[mask])
        has_sales = sold.groupby(selected['product_key'],dropna=False).transform('sum').gt(0)
        selected = selected.loc[has_sales if sales_status=='With Sales' else ~has_sales].copy()
    return selected
