"""Stable exact product choices, independent of Streamlit widgets."""
import pandas as pd


def product_choices(frame, key_column, name_column, sku_column):
    if key_column not in frame:
        return {}
    fields = list(dict.fromkeys(c for c in (key_column, name_column, sku_column) if c in frame))
    choices = {}
    for row in frame[fields].dropna(subset=[key_column]).drop_duplicates().to_dict('records'):
        key = str(row[key_column])
        if not key.strip():
            continue
        name = row.get(name_column)
        sku = row.get(sku_column)
        name = str(name) if pd.notna(name) and str(name).strip() else 'Unnamed product'
        sku = str(sku) if pd.notna(sku) and str(sku).strip() else 'SKU unavailable'
        choices.setdefault(key, set()).add(f'{name} / SKU: {sku}')
    return {key: ' | '.join(sorted(labels)) + (f' [{key}]' if key_column != sku_column else '')
            for key, labels in sorted(choices.items(), key=lambda pair: (sorted(pair[1])[0].casefold(), pair[0]))}


def exact_product_rows(frame, key_column, selected):
    if selected is None:
        return frame.copy()
    if key_column not in frame:
        return frame.iloc[0:0].copy()
    return frame.loc[frame[key_column].astype('string').eq(selected).fillna(False)].copy()
