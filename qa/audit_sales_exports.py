"""Reconcile Sales Performance exports and movement classifications to source rows."""
from pathlib import Path
import sys,json,argparse
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from qa.audit_dashboard_exports import audit as audit_charts, read, close
from runtime_data_store import load_active_state
from analytics_pipeline import run_analytics_pipeline
from utils.sales_view import label_variations

def audit(sales,products,review,categories):
    result=audit_charts(sales,categories,products)
    tx=load_active_state().transactions
    analytics=run_analytics_pipeline(tx)
    actual=read(review).set_index('Product Key').sort_index()
    expected=analytics['products_for_review'].set_index('Product Key').sort_index()
    assert actual.index.equals(expected.index)
    for col in expected:
        if pd.api.types.is_numeric_dtype(expected[col]): close(pd.to_numeric(actual[col]),expected[col])
        elif col=='Last Sale Time': assert pd.to_datetime(actual[col]).equals(pd.to_datetime(expected[col]))
        elif col=='Product':
            labelled=label_variations(expected.reset_index(),tx).set_index('Product Key')['Product']
            assert ((actual[col]==expected[col]) | (actual[col]==labelled)).all()
        elif col!='SKU': assert actual[col].fillna('').astype(str).equals(expected[col].fillna('').astype(str)), col
    dates=pd.to_datetime(tx.order_date)
    endpoint=dates.max().normalize(); last=endpoint.to_period('M')-int(endpoint.day!=endpoint.days_in_month)
    first=last-2; previous=first-3
    valid=(tx.is_completed.astype(str).str.lower().isin(['true','1']) | tx.is_returned.astype(str).str.lower().isin(['true','1']))
    raw=pd.DataFrame({'Product Key':tx.product_key,'Category':tx.final_category,'Period':dates.dt.to_period('M'),'Demand':pd.to_numeric(tx.Quantity).where(valid,0)})
    raw=raw.loc[raw.Period.le(last)]
    monthly=raw.groupby(['Product Key','Category','Period']).Demand.sum().reset_index()
    rows=[]
    for (key,category), group in monthly.groupby(['Product Key','Category']):
        recent=group.loc[group.Period.between(first,last),'Demand']
        before=group.loc[group.Period.between(previous,first-1),'Demand']
        positive=group.loc[group.Demand.gt(0),'Period']
        rows.append({'Product Key':key,'Category':category,'Recent Demand':recent.sum(),'Previous Demand':before.sum(),
            'Recent Positive-Demand Periods':int(recent.gt(0).sum()),'Last Sale Time':positive.max().to_timestamp() if not positive.empty else pd.NaT})
    independent=pd.DataFrame(rows).set_index('Product Key')
    classified=analytics['movement_classified'].set_index('Product Key')
    for col in ('Recent Demand','Previous Demand','Recent Positive-Demand Periods'):close(classified[col],independent[col].reindex(classified.index))
    independent['Movement Classification']=independent['Recent Positive-Demand Periods'].map({0:'No Movement',1:'Slow Moving',2:'Regular Moving',3:'Fast Moving'})
    assert classified['Movement Classification'].equals(independent['Movement Classification'].reindex(classified.index))
    thresholds=independent.loc[independent['Recent Demand'].gt(0)].groupby('Category')['Recent Demand'].quantile(.25)
    independent['review']=independent['Movement Classification'].isin(['Slow Moving','No Movement']) | (independent['Recent Demand'].gt(0) & independent['Recent Demand'].le(independent.Category.map(thresholds)))
    assert set(actual.index)==set(independent.index[independent.review])
    returned=pd.to_numeric(tx['Returned quantity'],errors='coerce').fillna(0).where(valid,0).sum()
    gross=pd.to_numeric(tx.Quantity).where(valid,0).sum()
    result.update(review_rows=len(actual),movement_window=f'{first} to {last}',movement_counts=classified['Movement Classification'].value_counts().to_dict(),
        unclassified_products=int(tx.product_key.nunique()-len(classified)),returned_units=float(returned),gross_demand=float(gross),return_quantity_rate_percent=float(100*returned/gross),
        cancellation_indicators=analytics['cancellations'].to_dict('records'),return_indicators=analytics['return_indicators'].to_dict('records'))
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in ('sales','products','review','categories'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args(); print(json.dumps(audit(**vars(args)),indent=2,default=str))
