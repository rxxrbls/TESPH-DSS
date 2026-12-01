"""Stable public variation reference, never a seller SKU or analytical join key."""
from hashlib import sha256
import pandas as pd

def product_reference(key):
    if key is None or pd.isna(key) or not str(key).strip(): return ''
    return 'TESPH-'+sha256(('TESPH-product-reference-v1\0'+str(key)).encode('utf-8')).hexdigest()[:20].upper()

def references(keys):
    keys=pd.Series(keys).dropna().astype(str).drop_duplicates()
    result={k:product_reference(k) for k in keys if k.strip()}
    if len(set(result.values()))!=len(result): raise ValueError('Product reference collision; identity review required.')
    return result

def attach_references(frame, mapping=None):
    result=frame.copy()
    keycol=next((c for c in ('product_key','Product Key') if c in result),None)
    if keycol is not None:
        result['Product Reference']=result[keycol].astype('string').map(references(result[keycol])).fillna('')
    elif isinstance(mapping,pd.DataFrame) and {'SKU','product_key'}.issubset(mapping) and 'SKU' in result:
        pairs=mapping[['SKU','product_key']].dropna().drop_duplicates()
        pairs=pairs.loc[~pairs.SKU.duplicated(False)&~pairs.product_key.duplicated(False)]
        refs=references(pairs.product_key)
        result['Product Reference']=result.SKU.map(dict(zip(pairs.SKU,pairs.product_key.map(refs)))).fillna('')
    return result

def identity_label(record):
    from utils.release_presentation import item_code_label, record_code_verified
    label=item_code_label(record.get('SKU'),verified=record_code_verified(record))
    ref=record.get('Product Reference','')
    missing = label.startswith('Item code ')
    label = {'Item code unavailable':'Item Code: Not provided','Item code not verified':'Item Code: Not verified'}.get(label,label)
    return label + (' · Product Reference: '+str(ref) if pd.notna(ref) and bool(ref) and missing else '')


def attach_stock_identifiers(frame,crosswalk,mapping):
    """Separate verified stock-only Shopee IDs; never substitute as seller codes."""
    result=frame.copy()
    if not isinstance(crosswalk,pd.DataFrame) or not isinstance(mapping,pd.DataFrame) or not {"SKU","product_key"}.issubset(mapping) or "SKU" not in result or not {"match_status","mapping_review_required","stock_valid","product_key"}.issubset(crosswalk):
        return result
    accepted=crosswalk.loc[crosswalk["match_status"].eq("candidate")&crosswalk["mapping_review_required"].eq(False)&crosswalk["stock_valid"].eq(True)].copy()
    key="crosswalk_product_key" if "crosswalk_product_key" in accepted else "product_key"
    accepted=accepted.loc[accepted[key].notna()&~accepted[key].duplicated(False)].set_index(key)
    pairs=mapping[["SKU","product_key"]].dropna().drop_duplicates(); pairs=pairs.loc[~pairs.SKU.duplicated(False)&~pairs.product_key.duplicated(False)].set_index("SKU")
    for col in ("Product ID","Variation ID"):
        if col in accepted:
            lookup=pairs.product_key.map(accepted[col]); result["Stock snapshot Shopee "+col]=result.SKU.map(lookup)
    return result
