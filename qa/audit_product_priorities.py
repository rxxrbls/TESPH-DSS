"""Independent reconciliation of supplied MCA exports, criteria and ranking rules."""
from pathlib import Path
import sys, json, math
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from runtime_data_store import load_active_state
from utils.inventory_store import load_active_inventory_snapshot
from utils.recommendation_store import load_bundle, dependency_version
from three_criterion_mca import CRITERIA, RATE

base=Path(sys.argv[1])
s=load_active_state(); inv=load_active_inventory_snapshot('admin',s.dataset_id)
b=load_bundle('admin',s.dataset_id,inv['metadata']['snapshot_id'],dependency_version())
audit=b['mca_audit'].set_index('SKU'); ranked=b['mca_results'].set_index('SKU')
comparison=b.get('mca_sensitivity')
if comparison is None: raise AssertionError('Missing sensitivity comparison')
comparisons=[('mca_rankings.csv',ranked,1e-9),('mca_readiness.csv',audit,1e-9),
 ('2026-11-18T11-35_export 1.csv',ranked,1e-9),('2026-11-18T11-35_export 2.csv',audit,1e-5),
 ('2026-11-18T11-35_export.csv',comparison.set_index('SKU'),1e-9)]
for filename, expected, tolerance in comparisons:
    actual=pd.read_csv(base/filename,dtype={'SKU':str}).set_index('SKU')
    assert set(actual.index)==set(expected.index) and actual.index.is_unique
    expected=expected.reindex(actual.index)
    assert set(actual.columns)==set(expected.columns),filename
    for col in actual:
        if 'Period Start' in col or 'Period End' in col:
            assert pd.to_datetime(actual[col]).dt.strftime('%Y-%m-%d').equals(pd.to_datetime(expected[col]).dt.strftime('%Y-%m-%d'))
        elif pd.api.types.is_numeric_dtype(expected[col]) and not pd.api.types.is_bool_dtype(expected[col]):
            np.testing.assert_allclose(actual[col],expected[col],rtol=tolerance,atol=1e-10,equal_nan=True)
        else:
            assert actual[col].fillna('').astype(str).str.lower().equals(expected[col].fillna('').astype(str).str.lower()),(filename,col)
# Independently count recent gross demand from source rows, not analytics velocity.
tx=s.transactions; dates=pd.to_datetime(tx.order_date)
last=dates.max(); end=last.to_period('M')-1 if last.normalize()!=last.to_period('M').end_time.normalize() else last.to_period('M')
start=end-2
eligible=tx.is_completed.astype(str).str.lower().isin(['true','1'])|tx.is_returned.astype(str).str.lower().isin(['true','1'])
units=pd.to_numeric(tx.Quantity).where(eligible & dates.dt.to_period('M').between(start,end),0)
velocity=units.groupby(tx.product_key).sum()/3
mapping=b['forecast_results']['sku_mapping'].set_index('SKU').product_key
for sku in audit.index:
    np.testing.assert_allclose(audit.loc[sku,'Sales Velocity'],velocity[mapping[sku]])
    np.testing.assert_allclose(audit.loc[sku,RATE],100*audit.loc[sku,'Recorded Refunded Units']/audit.loc[sku,'Eligible Ordered Units'])
# Both scenarios use identical normalized criteria; constant dimensions are neutral.
normalized={}
for c in CRITERIA:
    v=audit[c]; span=v.max()-v.min()
    n=pd.Series(.5,index=v.index) if span==0 else (v-v.min())/span
    if c==RATE and span!=0:n=1-n
    normalized[c]=n
    np.testing.assert_allclose(ranked['Normalized '+c],n.reindex(ranked.index))
for scenario,weights in [('Equal',[1/3]*3),('Quality',[.25,.25,.5])]:
    score=sum(normalized[c]*w for c,w in zip(CRITERIA,weights))
    order=score.rename('score').reset_index().sort_values(['score','SKU'],ascending=[False,True]).SKU.tolist()
    n=len(order)
    for pos,sku in enumerate(order,1):
        level='High' if pos<=math.ceil(n*.25) else 'Medium' if pos<=math.ceil(n*.75) else 'Low'
        row=comparison.set_index('SKU').loc[sku]
        assert row['Priority Rank '+scenario]==pos and row['Priority Level '+scenario]==level
    if scenario=='Equal':np.testing.assert_allclose(ranked['SKU Priority Score'],score.reindex(ranked.index))
print(json.dumps({'status':'passed','files':len(comparisons),'skus':len(ranked),'velocity_window':[str(start),str(end)],
 'priority_counts':ranked['Priority Level'].value_counts().to_dict(),
 'score_counts':ranked['SKU Priority Score'].round(9).value_counts().to_dict(),
 'sensitivity_rank_changes':int(comparison['Rank Change'].ne(0).sum())},indent=2))
