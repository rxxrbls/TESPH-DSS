"""Reconcile a restock CSV against saved results and independent target arithmetic."""
from pathlib import Path
import sys, math, json
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime_data_store import load_active_state
from utils.inventory_store import load_active_inventory_snapshot
from utils.recommendation_store import load_bundle, dependency_version
from etl_inventory import load_current_inventory

def audit(path):
    state = load_active_state()
    inventory = load_active_inventory_snapshot('admin', state.dataset_id)
    bundle = load_bundle('admin', state.dataset_id, inventory['metadata']['snapshot_id'], dependency_version())
    plan = pd.read_csv(path, dtype={'SKU': str}).set_index('SKU')
    rec = bundle['recommendation_results'].set_index('SKU')
    assert plan.index.is_unique and set(plan.index) == set(rec.index)
    aliases = {'Product Name': 'Product', 'Product Priority': 'Priority Level',
               'Product Priority Score': 'SKU Priority Score', 'Recommended Action': 'Recommendation',
               'Recommended Replenishment Quantity': 'Recommended Quantity'}
    compared = []
    for col in plan:
        source = aliases.get(col, col)
        if source not in rec: continue
        actual, expected = plan[col], rec[source].reindex(plan.index)
        if pd.api.types.is_numeric_dtype(expected):
            np.testing.assert_allclose(actual, expected, rtol=1e-9, atol=1e-10, equal_nan=True)
        else:
            # CSV readers interpret the literal priority "None" as missing.
            assert actual.fillna('None').astype(str).equals(expected.fillna('None').astype(str)), col
        compared.append(col)
    demand = bundle['forecast_results']['forecast_output'].groupby('SKU').Forecast.sum()
    stock = pd.to_numeric(load_current_inventory().set_index('SKU').Stock)
    for sku, row in plan.iterrows():
        daily = demand[sku] / 7
        target = math.ceil(daily * (row['Supplier Lead Time'] + 7)) + math.ceil(daily)
        np.testing.assert_allclose(row['Current Stock'], stock[sku])
        np.testing.assert_allclose(row['Forecast Demand'], demand[sku])
        assert row['Safety Stock'] == math.ceil(daily)
        assert row['Target Stock Level'] == target
        assert row['Recommended Replenishment Quantity'] == max(0, math.ceil(target - stock[sku]))
    print(json.dumps({'rows': len(plan), 'columns_reconciled': compared,
                      'forecast_units': float(demand.sum()),
                      'recommended_units': float(plan['Recommended Replenishment Quantity'].sum()),
                      'stock_date': inventory['metadata']['stock_as_of'], 'status': 'passed'}, indent=2))
if __name__ == '__main__': audit(sys.argv[1])

