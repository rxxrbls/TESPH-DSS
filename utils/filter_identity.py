"""Stable exact product choices, independent of Streamlit widgets."""
import pandas as pd


from utils.release_presentation import item_code_label, record_code_verified


def product_choices(frame, key_column, name_column, sku_column):
    if key_column not in frame:
        return {}
    variants = ('Variation', 'Variation Name', 'standardized_variation_name', 'Category', 'final_category')
    fields = list(dict.fromkeys(c for c in (key_column, name_column, sku_column, *variants, "mapping_review_required", "match_status") if c in frame))
    choices = {}
    for row in frame[fields].dropna(subset=[key_column]).drop_duplicates().to_dict('records'):
        key = str(row[key_column])
        if not key.strip():
            continue
        name = row.get(name_column)
        name = str(name) if pd.notna(name) and str(name).strip() else 'Unnamed product'
        attributes = list(dict.fromkeys(str(row[c]).strip() for c in variants if c in row and pd.notna(row[c]) and str(row[c]).strip()))
        label = ' / '.join([name, *attributes, item_code_label(row.get(sku_column), verified=record_code_verified(row))])
        choices.setdefault(key, set()).add(label)
    ordered = {key: ' | '.join(sorted(labels)) for key, labels in sorted(choices.items(), key=lambda pair: (sorted(pair[1])[0].casefold(), pair[0]))}
    # Do not expose private hashes. When source attributes are identical, retain
    # distinct choices and explicitly disclose the unresolved distinction.
    counts = {}
    totals = pd.Series(list(ordered.values()), dtype='object').value_counts().to_dict()
    for key, label in ordered.items():
        if totals[label] > 1:
            counts[label] = counts.get(label, 0) + 1
            ordered[key] = f'{label} — distinct record {counts[label]} of {totals[label]} (identity detail unavailable)'
    return ordered


def exact_product_rows(frame, key_column, selected):
    if selected is None:
        return frame.copy()
    if key_column not in frame:
        return frame.iloc[0:0].copy()
    return frame.loc[frame[key_column].astype('string').eq(selected).fillna(False)].copy()
