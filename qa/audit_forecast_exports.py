"""Audit supplied forecast exports against persisted forecasts and held-out observations."""
from pathlib import Path
import sys,json
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from runtime_data_store import load_active_state
from utils.inventory_store import load_active_inventory_snapshot
from utils.recommendation_store import load_bundle,dependency_version
from utils.forecast_display import accuracy_table
from utils.forecast_view import historical_sku_prices

def audit():
 s=load_active_state(); inventory=load_active_inventory_snapshot('admin',s.dataset_id)
 bundle=load_bundle('admin',s.dataset_id,inventory['metadata']['snapshot_id'],dependency_version());assert bundle is not None
 f=bundle['forecast_results'];base=Path(r'C:\B\College\4TH YEAR\CAPSTONE')
 supplied=pd.read_csv(base/'validation_metrics.csv',dtype={'SKU':str}).set_index(['SKU','Method']).sort_index()
 expected=f['validation_metrics'].set_index(['SKU','Method']).sort_index()
 pd.testing.assert_frame_equal(supplied,expected,check_dtype=False,check_exact=False,rtol=1e-12,atol=1e-40)
 formatted=pd.read_csv(base/'2026-11-17T11-01_export forecast method accuracy.csv',dtype=str,keep_default_na=False)
 rendered=accuracy_table(f['validation_metrics'],f['best_methods'],f['validation_detail']).astype(str)
 pd.testing.assert_frame_equal(formatted,rendered,check_dtype=False)
 for (sku,method), rows in f['validation_detail'].groupby(['SKU','Method']):
  actual=rows.Actual.to_numpy(float);pred=rows.Forecast.to_numpy(float);error=pred-actual;metric=expected.loc[(sku,method)]
  np.testing.assert_allclose([metric.MAE,metric.RMSE,metric.MAPE],[abs(error).mean(),np.sqrt((error**2).mean()),100*(abs(error)/np.maximum(abs(actual),1)).mean()],rtol=1e-12,atol=1e-40)
  assert np.isnan(metric.R2) if np.var(actual)==0 else True
 products=pd.read_csv(base/'tesph_sales_forecast_20261117 product forecast.csv',dtype={'SKU':str})
 forecast=f['forecast_output'].groupby('SKU').Forecast.sum()
 np.testing.assert_allclose(products.set_index('SKU')['Expected Demand (Units)'],forecast.reindex(products.SKU),atol=1e-10)
 assert products['Reliability (%)'].isna().all() and not f['validation_detail'].Actual.gt(0).any()
 prices=historical_sku_prices(f,s.transactions)
 return {'status':'passed','validation_rows':len(expected),'forecast_skus':len(products),'forecast_days':f['forecast_output'].Time.nunique(),
  'start':str(f['forecast_output'].Time.min()),'end':str(f['forecast_output'].Time.max()),'total_forecast':float(forecast.sum()),
  'zero_actual_observations':int(f['validation_detail'].Actual.eq(0).sum()),'priceable_forecast_skus':len(set(products.SKU)&set(prices)),
  'incorrect_missing_sales_values_in_supplied_export':int(products['Expected Sales (PHP)'].isna().sum())}
if __name__=='__main__': print(json.dumps(audit(),indent=2))
