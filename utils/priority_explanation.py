"""Explain approved MCA scores without treating neutral constant inputs as evidence."""
import math
import pandas as pd
from three_criterion_mca import CRITERIA

def priority_reason(row, population):
    variable = [c for c in CRITERIA if c in population and pd.to_numeric(population[c], errors='coerce').dropna().nunique() > 1]
    names = {'Sales Velocity': 'sales activity', 'Forecasted Demand': 'forecast demand', CRITERIA[2]: 'recorded return/refund rate'}
    if not variable:
        return 'All evaluated criteria are constant across these products. The score does not distinguish business performance; equal scores are ordered by SKU analysis identity (not necessarily a verified seller Item Code).'
    values = [(c, pd.to_numeric(row.get('Weighted ' + c), errors='coerce')) for c in variable]
    values = [(c,v) for c,v in values if pd.notna(v)]
    if not values:
        return 'Scoring evidence is unavailable for this product.'
    top = max(v for _,v in values)
    leaders = [names[c] for c,v in values if math.isclose(v,top,rel_tol=1e-9,abs_tol=1e-12)]
    result = ('This product has no positive normalized contribution from the criteria that vary across products.' if top <= 0
              else 'Its largest contribution among criteria that vary across products comes from ' + ' and '.join(leaders) + '.')
    if len(variable) < len(CRITERIA):
        result += ' Constant criteria receive neutral 0.5 normalization for every product; they do not distinguish this product or imply positive demand.'
    return result
