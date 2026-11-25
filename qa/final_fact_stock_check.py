"""Check the prepared/fact values and genuine stock workbook against its recovered CSV."""
import pandas as pd,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from qa.final_source_reconciliation import canonical,summary,COLS
from etl_config import InventoryConfig,CURRENT_INVENTORY_SOURCE
from etl_inventory import load_current_inventory
from sales_processing import completed_sales_quantity
p=pd.read_csv('final_outputs/prepared_transactions.csv',usecols=COLS+['product_key','final_category'],dtype=str,keep_default_na=False)
fcols=['Order ID','product_key','Quantity','Returned quantity','Deal Price','Total Buyer Payment','Grand Total']; f=pd.read_csv('final_outputs/fact_sales.csv',usecols=fcols,dtype=str,keep_default_na=False);pd.testing.assert_frame_equal(canonical(p,fcols),canonical(f,fcols),check_exact=True)
s=load_current_inventory(InventoryConfig(source_path=CURRENT_INVENTORY_SOURCE,stock_as_of=pd.Timestamp('2026-09-09'),stock_definition_confirmed=True)); c=pd.read_csv('raw_data/current_stock/current_stock_inventory_2026-09-09.csv',dtype=str,keep_default_na=False); keys=['Product ID','Variation ID','SKU'];pd.testing.assert_frame_equal(s[keys].astype('string').fillna(''),c[keys].astype('string').fillna(''),check_dtype=False);pd.testing.assert_series_equal(pd.to_numeric(s.Stock).astype(float),pd.to_numeric(c["Current Stock"]).astype(float),check_names=False)
p['sold']=completed_sales_quantity(p['Order Status'],pd.to_numeric(p.Quantity),pd.to_datetime(p['Order Creation Date'],format='mixed'));p['sales']=pd.to_numeric(p['Total Buyer Payment']).where(p.sold.gt(0),0); cats=p.groupby('final_category').agg(rows=('Order ID','size'),sold_units=('sold','sum'),sales=('sales','sum')).reset_index()
report={'fact_comparison':'exact match in seven tested governed fields, same row order','stock_rows':len(s),'stock_total':float(pd.to_numeric(s.Stock).sum()),'stock_zero':int(pd.to_numeric(s.Stock).eq(0).sum()),'stock_missing':int(pd.to_numeric(s.Stock,errors='coerce').isna().sum()),'stock_ids_quantities_match':True,'prepared':summary(canonical(p,COLS)),'categories':cats.to_dict('records')};Path('audit_reports/12_fact_stock_reconciliation.json').write_text(json.dumps(report,indent=2,default=str));print(json.dumps(report,indent=2,default=str),flush=True)
