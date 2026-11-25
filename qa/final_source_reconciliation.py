"""Reconcile workbook and prepared/fact records without exporting personal fields."""
import sys,json,hashlib
from pathlib import Path
from collections import Counter
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))
from etl import extract_file, product_key, standardize_product_value, parse_datetime_values
from etl_config import SOURCE_COLUMNS,MEASURE_COLUMNS,DATE_SOURCE_COLUMNS,InventoryConfig
from etl_inventory import load_current_inventory
from sales_processing import completed_sales_quantity
COLS=['Order ID','Product Name','Variation Name','SKU Reference No.','Parent SKU Reference No.','Order Status','Return / Refund Status','Quantity','Returned quantity','Deal Price','Total Buyer Payment','Grand Total','Order Creation Date']
NUM=[c for c in COLS if c in MEASURE_COLUMNS]

def canonical(f, cols):
 f=f[cols].copy()
 for c in cols:
  if c in MEASURE_COLUMNS: f[c]=pd.to_numeric(f[c],errors='coerce').astype('Float64')
  elif c in DATE_SOURCE_COLUMNS: f[c]=parse_datetime_values(f[c],errors='coerce').astype('string')
  else: f[c]=f[c].astype('string').fillna('')
 return f

def hashes(f): return pd.util.hash_pandas_object(f,index=False).tolist()
def summary(f):
 d=pd.to_datetime(f['Order Creation Date'],errors='coerce'); q=pd.to_numeric(f.Quantity,errors='coerce'); sold=completed_sales_quantity(f['Order Status'],q,d); pay=pd.to_numeric(f['Total Buyer Payment'],errors='coerce'); ret=pd.to_numeric(f['Returned quantity'],errors='coerce')
 return {'rows':len(f),'quantity':float(q.sum()),'gross_source_payment':float(pay.sum()),'recognized_sold_quantity':float(sold.sum()),'recognized_sales_payment':float(pay.where(sold.gt(0),0).sum()),'returned_quantity':float(ret.sum()),'missing_return_quantity':int(ret.isna().sum()),'cancelled_lines':int(f['Order Status'].astype('string').str.contains('cancel',case=False,na=False).sum()),'orders':int(f['Order ID'].nunique()),'sku_nonblank':int(f['SKU Reference No.'].replace('',pd.NA).nunique()),'date_range':[str(d.min().date()),str(d.max().date())]}

def main():
 cols=COLS+['product_key','final_category','source_file','order_date']; p=pd.read_csv(ROOT/'final_outputs/prepared_transactions.csv',usecols=cols,dtype=str,keep_default_na=False); source=[]; seen=set(); duplicate=0; empty=[]; n=0
 for path in sorted((ROOT/'raw_data').glob('*/*.xlsx')):
  if not path.parent.name.isdigit():continue
  raw=extract_file(path,allow_empty=True); n+=len(raw)
  if raw.empty: empty.append(path.name);continue
  h=hashes(canonical(raw,list(SOURCE_COLUMNS))); keep=[]
  for value in h:
   keep.append(value not in seen); duplicate+=int(value in seen);seen.add(value)
  f=canonical(raw.loc[keep],COLS);f['source_file']=path.name
  f['product_key']=[product_key(standardize_product_value(a),standardize_product_value(b)) for a,b in zip(raw.loc[keep,'Product Name'],raw.loc[keep,'Variation Name'])]
  source.append(f)
  if len(source)%15==0:print('workbooks processed',len(source),flush=True)
 raw=pd.concat(source,ignore_index=True); del source
 actual=canonical(p,COLS);actual['source_file']=p.source_file;actual['product_key']=p.product_key
 compare_cols=COLS+['source_file','product_key']; a=Counter(hashes(raw[compare_cols]));b=Counter(hashes(actual[compare_cols])); missing=sum((a-b).values()); extra=sum((b-a).values())
 s1=summary(raw);s2=summary(actual); print('raw reconciliation',missing,extra,s1,s2,flush=True)
 dim=pd.read_csv(ROOT/'final_outputs/dim_product.csv',dtype=str,keep_default_na=False,usecols=['product_key','final_category']); assert dim.product_key.is_unique
 raw=raw.merge(dim,on='product_key',how='left',validate='many_to_one'); assert raw.final_category.notna().all()
 def cats(f):
  f=f.copy(); f['payment']=pd.to_numeric(f['Total Buyer Payment']);f['sold']=completed_sales_quantity(f['Order Status'],pd.to_numeric(f.Quantity),pd.to_datetime(f['Order Creation Date']));f['sales']=f.payment.where(f.sold.gt(0),0);return f.groupby('final_category').agg(rows=('Order ID','size'),sold_units=('sold','sum'),sales=('sales','sum')).sort_index()
 actual['final_category']=p.final_category; c1,c2=cats(raw),cats(actual); pd.testing.assert_frame_equal(c1,c2,check_exact=False,atol=0.000001)
 fact_cols=['Order ID','product_key','Quantity','Returned quantity','Deal Price','Total Buyer Payment','Grand Total']; fact=pd.read_csv(ROOT/'final_outputs/fact_sales.csv',usecols=fact_cols,dtype=str,keep_default_na=False); pd.testing.assert_frame_equal(canonical(p,fact_cols),canonical(fact,fact_cols),check_exact=True)
 cfg=InventoryConfig(source_path=ROOT/'raw_data/current_stock/shopee_current_stock_raw_2026-09-09.xlsx',stock_as_of=pd.Timestamp('2026-09-09'),stock_definition_confirmed=True); stock=load_current_inventory(cfg); csv=pd.read_csv(ROOT/'raw_data/current_stock/current_stock_inventory_2026-09-09.csv',dtype=str,keep_default_na=False); fields=['Product ID','Variation ID','SKU']; pd.testing.assert_frame_equal(stock[fields].astype('string').fillna(''),csv[fields].astype('string').fillna(''),check_dtype=False); pd.testing.assert_series_equal(pd.to_numeric(stock.Stock).astype(float),pd.to_numeric(csv["Current Stock"]).astype(float),check_names=False)
 report={'raw_rows':n,'unique_rows':len(raw),'duplicates_removed':duplicate,'empty_workbooks':empty,'row_fingerprint_source_only':missing,'row_fingerprint_prepared_only':extra,'source':s1,'prepared':s2,'categories':c2.reset_index().to_dict('records'),'stock_rows':len(stock),'stock_total':float(pd.to_numeric(stock.Stock).sum()),'zero_stock':int(pd.to_numeric(stock.Stock).eq(0).sum()),'stock_missing':int(pd.to_numeric(stock.Stock,errors='coerce').isna().sum()),'fact_row_values_match':True,'stock_ids_quantities_match':True}; (ROOT/'audit_reports/11_source_reconciliation.json').write_text(json.dumps(report,indent=2,default=str)); assert missing==extra==0; print('SOURCE_RECONCILIATION_OK',flush=True)
if __name__=='__main__':main()
