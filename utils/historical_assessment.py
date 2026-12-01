"""Read-only historical prescriptive comparisons, isolated from operational bundles.

Forecast eligibility is the existing fixed Top 3 retrospective sales-only policy.
Stock is joined by unique verified product_key AFTER forecasting. The selected
snapshot is evaluated at its own recorded date, never rebased to the cutoff.
"""
from __future__ import annotations
from contextlib import closing
from dataclasses import asdict, replace
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path
import json
import sqlite3
from time import perf_counter
import pandas as pd
from filelock import FileLock
from analytics_calculations import (REQUIRED_SOURCE_COLUMNS, SERVICE_FEE_SOURCE_COLUMN,
    calculate_sales_velocity, exclude_incomplete_latest_month)
from analytics_pipeline import _complete_month_end
from methodology_config import MOVEMENT_FREQUENCY, MOVEMENT_RECENT_PERIODS, DEMAND_DEFINITION, REPLENISHMENT_CONFIG
from prescriptive_pipeline import _safe_inventory, run_prescriptive_pipeline
from three_criterion_mca import Coverage, REQUIRED
from utils.forecast_execution import forecast_data_revision
from utils.recommendation_store import _encode_frame, _decode_frame, forecast_version
from utils.release_presentation import attach_verified_variation

CACHE_PATH = Path('runtime_data/historical_assessments.db')
MAX_ENTRIES = 24
VERSION = sha256(Path(__file__).read_bytes()).hexdigest()
TABLES = ('risk_results','recommendation_results','mca_results','mca_audit','sku_mapping')
STOCK_COLUMNS = ['product_key','SKU','Stock','stock_as_of','match_status','mapping_review_required','stock_valid','stock_definition_status']

def frame_digest(frame):
    if frame is None: return 'absent'
    h = sha256(repr((tuple(frame.columns), tuple(map(str,frame.dtypes)))).encode())
    h.update(pd.util.hash_pandas_object(frame,index=True).values.tobytes())
    return h.hexdigest()

def evidence_for_cutoff(evidence, cutoff, sales_start):
    """Use only requests through cutoff; later observed status is retrospective.

    A refunded outcome completed after cutoff (or with unknown completion) is
    unresolved for that earlier assessment. No zero-fill of incomplete coverage.
    """
    if evidence is None: return None, None, 'Return/refund coverage unavailable.'
    records, policy = evidence
    coverage = Coverage(**policy) if isinstance(policy,dict) else policy
    coverage.validate()
    if (not coverage.established or pd.Timestamp(coverage.order_start) > sales_start
        or pd.Timestamp(coverage.order_end) < cutoff or pd.Timestamp(coverage.request_end) < cutoff
        or pd.Timestamp(coverage.request_start) > sales_start):
        return None,None,'Return/refund evidence does not cover this sales window.'
    request = pd.to_datetime(records['Return Creation Time'],errors='coerce',format='mixed').dt.normalize()
    subset = records.loc[request.isna() | request.le(cutoff)].copy()
    complete = pd.to_datetime(subset['Refund Completed Time'],errors='coerce',format='mixed').dt.normalize()
    # The supplied export is not a status history. Later completed/undated refunds
    # cannot establish a confirmed earlier rate, even though the request existed.
    invalid = subset['Return / Refund Status'].eq('Request Refunded') & (complete.isna() | complete.gt(cutoff))
    subset.loc[invalid,'Return / Refund Status'] = 'Historical outcome unavailable at cutoff'
    clipped = replace(coverage, order_start=sales_start.date().isoformat(),order_end=cutoff.date().isoformat(),request_end=cutoff.date().isoformat())
    return subset,clipped,('Retrospective request-date evidence from export '+coverage.export_start+'–'+coverage.export_end+
        '; not a point-in-time backtest. Later/undated refund completions excluded from confirmed rates.')

def reconcile_stock(mapping, crosswalk, stock_date, sellability):
    """Retain only the existing safe stock population; translate by product key.

    A duplicate or ambiguous source pool is excluded, never aggregated. A
    historical SKU need not equal the later stock SKU, but its verified product
    key must be identical. No stock-only identity enters forecast training.
    """
    if crosswalk is None or crosswalk.empty or stock_date is None:
        return pd.DataFrame(columns=STOCK_COLUMNS)
    dates = pd.to_datetime(crosswalk['stock_as_of'],errors='coerce').dt.normalize()
    if not dates.notna().all() or not dates.eq(stock_date).all():
        raise ValueError('Selected stock snapshot contains inconsistent dates.')
    safe = _safe_inventory(crosswalk,as_of=stock_date,max_stock_age_days=REPLENISHMENT_CONFIG.max_stock_age_days)
    pairs = mapping[['product_key','SKU']].dropna().drop_duplicates()
    if pairs['product_key'].duplicated().any() or pairs['SKU'].duplicated().any():
        raise ValueError('Historical forecast product mapping is not one-to-one.')
    # Preserve exact stock pools; historical SKU is an analytical join key only.
    safe = safe.rename(columns={'SKU':'Stock Source SKU'}).merge(pairs,on='product_key',how='inner',validate='one_to_one')
    safe['stock_as_of']=stock_date
    safe['match_status']='candidate'; safe['mapping_review_required']=False; safe['stock_valid']=True
    safe['stock_definition_status']=sellability
    return safe

def calculate_assessment(transactions, forecasts, cutoff, crosswalk, metadata, evidence):
    cutoff = pd.Timestamp(cutoff).normalize()
    dates = pd.to_datetime(transactions['order_date'],errors='coerce').dt.normalize()
    columns = list(dict.fromkeys([*REQUIRED_SOURCE_COLUMNS,'Variation Name','standardized_variation_name',SERVICE_FEE_SOURCE_COLUMN]))
    past = transactions.loc[dates.le(cutoff),[c for c in columns if c in transactions]]
    if past.empty: raise ValueError('No recorded sales history through the selected cutoff.')
    fc = forecasts['forecast_output']; mapping = forecasts['sku_mapping']
    bounds = pd.to_datetime(fc['Time'],errors='coerce').dt.normalize()
    if fc.empty or bounds.min()!=cutoff+pd.Timedelta(days=1) or bounds.max()!=cutoff+pd.Timedelta(days=7):
        raise ValueError('Forecast does not match the requested seven-day period.')
    stock_date = pd.to_datetime((metadata or {}).get('stock_as_of'),errors='coerce')
    stock_date = stock_date.normalize() if pd.notna(stock_date) else None
    sellability = (metadata or {}).get('stock_definition_status') or 'unconfirmed'
    if (metadata or {}).get('validation_status') != 'validated': crosswalk = None
    safe = reconcile_stock(mapping,crosswalk,stock_date,sellability)
    if stock_date is None or safe.empty:
        # Empty safe stock is a genuine unavailable stock state. The unchanged
        # risk function still retains forecast demand for each eligible product.
        safe = pd.DataFrame(columns=STOCK_COLUMNS)
    complete_end = _complete_month_end(cutoff)
    velocity = calculate_sales_velocity(exclude_incomplete_latest_month(past,coverage_end=cutoff),frequency=MOVEMENT_FREQUENCY,
        recent_periods=MOVEMENT_RECENT_PERIODS,demand_definition=DEMAND_DEFINITION,as_of=complete_end)
    snapshot, coverage, note = evidence_for_cutoff(evidence,cutoff,dates.min())
    outputs = run_prescriptive_pipeline(past,{'sales_velocity':velocity},forecasts,safe,
        as_of=stock_date if stock_date is not None else cutoff,mca_return_snapshot=snapshot,mca_coverage=coverage)
    # A historical exploration must never be promoted to an ordering plan,
    # even if the selected snapshot happens to have the same calendar date.
    aligned = stock_date is not None and stock_date == cutoff
    context = {'Assessment Mode':'Historical Assessment','Forecast Origin':cutoff.date().isoformat(),
        'Forecast Start':(cutoff+pd.Timedelta(days=1)).date().isoformat(), 'Forecast End':(cutoff+pd.Timedelta(days=7)).date().isoformat(),
        'Stock Snapshot Date':stock_date.date().isoformat() if stock_date is not None else 'Unavailable',
        'Assessment As Of':stock_date.date().isoformat() if stock_date is not None else 'Unavailable',
        'Date Alignment':('Date-aligned historical assessment — review only' if aligned else 'Historical comparison — stock and forecast dates differ') if stock_date is not None else 'Stock evidence unavailable — demand-only view',
        'Date Evidence Consistent':bool(stock_date is not None), 'Operational Date Candidate':False,
        'Historical Comparison Only':True,'Stock Sellability Status':'Confirmed net sellable' if sellability=='confirmed_net_sellable' else 'Unconfirmed — historical evidence only',
        'Velocity Window Start':str((complete_end.to_period('M')-(MOVEMENT_RECENT_PERIODS-1)).start_time.date()),'Velocity Window End':str(complete_end.date()),
        'Return Evidence Interpretation':note,'Return Coverage End':coverage.order_end if coverage else 'Unavailable',
        'Return Coverage Start':coverage.order_start if coverage else 'Unavailable',
        'Category Scope':'Fixed official Top 3, retrospective; not a point-in-time backtest'}
    # Supply recent velocity for the risk/detail view without changing ranking.
    velocity_map = velocity.set_index('Product Key')['Sales Velocity']
    key_map = mapping.set_index('SKU')['product_key']
    risk=outputs['risk_results']; risk['Sales Velocity']=risk['SKU'].map(key_map).map(velocity_map)
    rec=outputs['recommendation_results']; rec['Sales Velocity']=rec['SKU'].map(key_map).map(velocity_map)
    # Preserve unavailable rows in restock display, without inventing quantities.
    missing=risk.loc[risk['Current Stock'].isna()].copy()
    if len(missing):
        missing['Recommendation']='Unavailable: insufficient stock data'
        missing['Recommendation Priority']=pd.NA
        missing['Recommended Quantity']=float('nan')
        rec=pd.concat([rec,missing],ignore_index=True,sort=False)
    outputs['recommendation_results']=rec
    # MCA audit gives reasons for stock-unmatched products too.
    audit=outputs['mca_audit']
    audit.loc[audit['SKU'].isin(missing['SKU']),'MCA Status']='Unavailable: no verified stock-linked product mapping'
    audit.loc[audit['SKU'].isin(missing['SKU']),'Return Review Status']='Unavailable: no verified stock-linked product mapping'
    if coverage is None:
        audit['Return Review Status']=note
    for name in TABLES[:-1]:
        frame=outputs[name]
        # MCA results have no product label; enrich from the historical mapping.
        if 'Product' not in frame: frame=frame.merge(mapping[['SKU','Product','Category']],on='SKU',how='left',validate='one_to_one')
        for col,val in context.items(): frame[col]=val
        outputs[name]=attach_verified_variation(frame,past,mapping)
    return {'context':context,'tables':{**{k:outputs[k] for k in TABLES[:-1]},'sku_mapping':mapping}}

def get_assessment(transactions, cutoff, *, owner, dataset_id, categories, crosswalk, metadata, evidence,
                   revision=None, cache_path=CACHE_PATH, forecast_provider=None):
    """Single bounded persistent assessment for all three pages; no official writes."""
    if not owner or not dataset_id or not categories: raise ValueError('Authorized sales and category scope required.')
    cutoff=pd.Timestamp(cutoff).date()
    dates=pd.to_datetime(transactions['order_date'],errors='coerce')
    if dates.empty or pd.isna(dates.min()) or not dates.min().date()<=cutoff<=dates.max().date():
        raise ValueError('Cutoff is outside recorded sales coverage.')
    revision=revision or forecast_data_revision(transactions)
    evidence_id=(frame_digest(evidence[0]),asdict(evidence[1]) if isinstance(evidence[1],Coverage) else evidence[1]) if evidence else None
    key=sha256(json.dumps([owner,dataset_id,revision,cutoff.isoformat(),(cutoff+timedelta(days=7)).isoformat(),sorted(categories),
        (metadata or {}).get('snapshot_id'),(metadata or {}).get('stock_as_of'),(metadata or {}).get('stock_definition_status'),
        (metadata or {}).get('validation_status'),frame_digest(crosswalk),evidence_id,forecast_version(),VERSION,'historical-v1'],sort_keys=True,default=str).encode()).hexdigest()
    path=Path(cache_path); path.parent.mkdir(parents=True,exist_ok=True)
    started=perf_counter()
    with FileLock(str(path)+'.lock',timeout=300):
        with closing(sqlite3.connect(path,timeout=30)) as conn:
            conn.execute('CREATE TABLE IF NOT EXISTS assessments (key TEXT PRIMARY KEY, touched REAL NOT NULL, payload TEXT NOT NULL)')
            row=conn.execute('SELECT payload FROM assessments WHERE key=?',(key,)).fetchone()
            if row:
                try:
                    payload=json.loads(row[0]); result={'context':payload['context'],'tables':{n:_decode_frame(v) for n,v in payload['tables'].items()}}
                    if set(result['tables'])!=set(TABLES): raise ValueError('Incomplete cache')
                    conn.execute('UPDATE assessments SET touched=julianday(\'now\') WHERE key=?',(key,));conn.commit()
                    return dict(result,cache='hit',seconds=perf_counter()-started,key=key)
                except (ValueError,KeyError,TypeError):
                    conn.execute('DELETE FROM assessments WHERE key=?',(key,));conn.commit()
            if forecast_provider is None:
                from utils.historical_forecast_cache import get_historical_cutoff_forecast
                forecast_provider=get_historical_cutoff_forecast
            entry=forecast_provider(transactions,cutoff,dataset_id=dataset_id,official_categories=frozenset(categories),display_only=True,dataset_revision=revision)
            if entry.get('status')!='ready': raise ValueError(entry.get('reason') or 'Historical forecast is unavailable.')
            result=calculate_assessment(transactions,entry['results'],cutoff,crosswalk,metadata,evidence)
            encoded=json.dumps({'context':result['context'],'tables':{n:_encode_frame(v.reset_index(drop=True)) for n,v in result['tables'].items()}},separators=(',',':'))
            with conn:
                conn.execute('INSERT OR REPLACE INTO assessments VALUES (?,julianday(\'now\'),?)',(key,encoded))
                conn.execute('DELETE FROM assessments WHERE key IN (SELECT key FROM assessments ORDER BY touched DESC,key LIMIT -1 OFFSET ?)',(MAX_ENTRIES,))
            return dict(result,cache='miss',seconds=perf_counter()-started,key=key)
