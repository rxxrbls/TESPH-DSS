"""Review-only mapping evidence. No uncertain matches or source quantities changed."""
import sys,json
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))
from etl import load_final_table
from etl_config import InventoryConfig,CURRENT_INVENTORY_SOURCE
from etl_inventory import load_current_inventory,build_inventory_crosswalk,standardize_product_value

def main():
    cfg=InventoryConfig(source_path=CURRENT_INVENTORY_SOURCE,stock_as_of=pd.Timestamp('2026-09-09'),stock_definition_confirmed=True)
    stock=load_current_inventory(cfg); dim=load_final_table('dim_product'); cross=build_inventory_crosswalk(stock,dim,cfg)
    # Order exports lack Shopee Product ID/Variation ID; these are not join keys
    # between the original two datasets. Name-only evidence is not a mapping.
    def pname(x):
        value=standardize_product_value(x); return None if pd.isna(value) or not str(value).strip() else value
    history_names={pname(x) for x in dim['standardized Product Name']}; history_names.discard(None)
    candidates=cross.loc[cross.match_status.eq('candidate')].copy(); peers=set(candidates['Product ID'])
    exceptions=cross.loc[~cross.match_status.eq('candidate')].copy()
    exceptions['Same catalog product has matched variation']=exceptions['Product ID'].isin(peers)
    exceptions['Historical normalized product name exists']=exceptions['Product Name'].map(pname).isin(history_names)
    exceptions['Review evidence']=exceptions.apply(lambda r: 'Ambiguous source match; keep in review' if r.match_status=='review_required' else ('Unmatched variation of catalog product with matched peer' if r['Same catalog product has matched variation'] else ('Product name appears in history; variation identity unverified' if r['Historical normalized product name exists'] else 'No exact historical name/SKU evidence; new, renamed or never sold cannot be distinguished')),axis=1)
    cats=dim.set_index('product_key').final_category; exceptions['Candidate categories']=exceptions.candidate_product_keys.map(lambda v:' | '.join(sorted({str(cats.get(k)) for k in str(v).split(' | ') if k in cats.index})))
    columns=['source_row','Product ID','Variation ID','Product Name','Variation Name','SKU','Stock','match_status','review_reasons','Review evidence','Same catalog product has matched variation','Historical normalized product name exists','Candidate categories']
    exceptions[columns].to_csv(ROOT/'audit_reports/34_mapping_exceptions.csv',index=False)
    summary={'exception_counts':exceptions['Review evidence'].value_counts().to_dict(),'unmatched_with_historical_name':int((exceptions.match_status.eq('unmatched') & exceptions['Historical normalized product name exists']).sum()),'unmatched_with_matched_catalog_product':int((exceptions.match_status.eq('unmatched') & exceptions['Same catalog product has matched variation']).sum()),'unmatched_missing_seller_sku':int((exceptions.match_status.eq('unmatched') & exceptions.SKU.astype('string').fillna('').str.strip().eq('')).sum()),'stock_max':int(pd.to_numeric(stock.Stock).max()),'large_stock_rows':int(pd.to_numeric(stock.Stock).ge(9999).sum()),'stock_20000_rows':int(pd.to_numeric(stock.Stock).eq(20000).sum())}
    (ROOT/'audit_reports/35_mapping_summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
if __name__=='__main__': main()
