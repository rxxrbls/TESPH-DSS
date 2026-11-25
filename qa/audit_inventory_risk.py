"""Reconcile dated inventory-risk output to the supplied stock workbook and forecast."""
from pathlib import Path
import sys
import json
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime_data_store import load_active_state
from utils.inventory_store import load_active_inventory_snapshot
from utils.recommendation_store import load_bundle, dependency_version
from etl_inventory import load_current_inventory

s = load_active_state()
inventory = load_active_inventory_snapshot('admin', s.dataset_id)
bundle = load_bundle('admin', s.dataset_id, inventory['metadata']['snapshot_id'], dependency_version())
risk = bundle['risk_results'].set_index('SKU')
forecast = bundle['forecast_results']['forecast_output']
raw_stock = load_current_inventory()
projected = forecast.groupby('SKU').Forecast.sum()
for sku, row in risk.iterrows():
    raw = raw_stock.loc[raw_stock.SKU.eq(sku)]
    assert len(raw) == 1, sku
    np.testing.assert_allclose(row['Current Stock'], float(raw.Stock.iloc[0]))
    np.testing.assert_allclose(row['Forecast Demand'], projected.loc[sku])
    np.testing.assert_allclose(row['Forecast Daily Demand'], projected.loc[sku]/7)
    np.testing.assert_allclose(row['Stock Gap'], max(0, projected.loc[sku]-row['Current Stock']))
    if projected.loc[sku] == 0:
        assert row['Stock-Out Risk'] == 'No Forecast Demand'
        assert pd.isna(row['Days of Inventory'])
    else:
        np.testing.assert_allclose(row['Days of Inventory'], row['Current Stock']/(projected.loc[sku]/7))
        np.testing.assert_allclose(row['Risk Index'], max(0, projected.loc[sku]-row['Current Stock'])/projected.loc[sku])
download = pd.read_csv('.artifacts/refinement/inventory-search/risk.csv', dtype={'SKU': str}).set_index('SKU')
for column in ('Current Stock', 'Forecast Demand', 'Risk Index', 'Stock Gap', 'Forecast Daily Demand', 'Supplier Lead Time'):
    np.testing.assert_allclose(download[column], risk[column].reindex(download.index), equal_nan=True)
assert download['Stock-Out Risk'].equals(risk['Stock-Out Risk'].reindex(download.index))
assert risk.Category.eq('Toys').sum() == 2
print(json.dumps({'status': 'passed', 'stock_rows_reconciled_to_workbook': len(risk),
    'risk_counts': risk['Stock-Out Risk'].value_counts().to_dict(),
    'toys_rows': 2, 'stock_as_of': inventory['metadata']['stock_as_of'],
    'forecast_start': str(forecast.Time.min()), 'forecast_end': str(forecast.Time.max()),
    'csv_rows_reconciled_by_sku': len(download)}, indent=2))
