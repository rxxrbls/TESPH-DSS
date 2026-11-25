"""Consistent descriptive filters and the approved historical movement window."""
import pandas as pd
from analytics_pipeline import run_analytics_pipeline, run_product_movement_analysis, _complete_month_end

def build_sales_view(transactions, filtered, coverage_end):
    result=run_analytics_pipeline(filtered, coverage_end=coverage_end)
    # Search/date filters select displayed products, not a new category threshold population.
    historical=run_product_movement_analysis(transactions, coverage_end=coverage_end)
    keys=set(result['product_performance']['Product Key'])
    for source,target in [('metrics','movement_metrics'),('classified','movement_classified'),('for_review','products_for_review')]:
        frame=historical[source]
        result[target]=frame.loc[frame['Product Key'].isin(keys)].copy() if 'Product Key' in frame else frame.copy()
    result['low_sales_thresholds']=historical['thresholds']
    return result

def movement_window(coverage_end):
    end=_complete_month_end(coverage_end).to_period('M')
    return f"{(end-2).start_time:%b %Y} - {end.end_time:%b %Y}"

def label_variations(frame, transactions):
    result=frame.copy()
    if {'product_key','Variation Name'}.issubset(transactions) and 'Product Key' in result:
        source=transactions[['product_key','Variation Name']].copy()
        source['Variation Name']=source['Variation Name'].fillna('').astype(str).str.strip()
        lookup=source.groupby('product_key')['Variation Name'].agg(lambda x:' / '.join(sorted(set(x)-{''})))
        result['Variation']=result['Product Key'].map(lookup).fillna('')
        result['Product']=result['Product'].astype(str)+result['Variation'].map(lambda x:' / '+x if x else '')
    if 'SKU' in result:result['SKU']=result['SKU'].fillna('Not recorded')
    return result

def rate_label(value):
    if pd.isna(value):return 'Not available'
    if 0 < abs(float(value)) < .000005:return '<0.001%'
    return f'{float(value):.3%}' if 0 < abs(float(value)) < .0005 else f'{float(value):.1%}'
