"""Portable, content-verified preprocessing for genuine baseline month ends.

Only exact authorized inputs may reuse bundled calculated results. No account,
password, session state, or operational database is packaged. Updated datasets,
stock, evidence or code automatically miss and use the normal isolated service.
"""
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import gzip, json, inspect
from functools import lru_cache
from time import perf_counter
import pandas as pd
from three_criterion_mca import Coverage
from utils.historical_assessment import VERSION, TABLES, frame_digest, get_assessment
from utils.historical_forecast_cache import _HISTORICAL_IMPLEMENTATION
from utils.recommendation_store import forecast_version, _decode_frame
from utils.forecast_execution import forecast_data_revision
from utils.release_presentation import attach_verified_variation
from utils.product_reference import attach_references, references, product_reference

SEED_DIR=Path(__file__).resolve().parents[1]/'precomputed_assessments'

def _signature_parts(*,dataset_id,revision,categories,crosswalk,metadata,evidence):
    policy=asdict(evidence[1]) if evidence and isinstance(evidence[1],Coverage) else evidence[1] if evidence else None
    identity_version=sha256(''.join(inspect.getsource(f) for f in (attach_verified_variation,attach_references,references,product_reference)).encode()).hexdigest()
    return [str(dataset_id),revision,None,sorted(categories),
        frame_digest(crosswalk),(metadata or {}).get('stock_as_of'),(metadata or {}).get('stock_definition_status'),(metadata or {}).get('validation_status'),
        frame_digest(evidence[0]) if evidence else 'absent',policy,forecast_version(),_HISTORICAL_IMPLEMENTATION,VERSION,identity_version]


def _signature_for_cutoff(parts, cutoff):
    values=list(parts)
    values[2]=str(pd.Timestamp(cutoff).date())
    return sha256(json.dumps(values,sort_keys=True,default=str).encode()).hexdigest()


def input_signature(*,cutoff,**inputs):
    return _signature_for_cutoff(_signature_parts(**inputs),cutoff)


class SavedPeriodUnavailable(ValueError):
    """A quick period must never silently enter the cold forecasting path."""


def _read_seed(path):
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        seed = json.load(f)
    payload = seed['payload']
    if sha256(payload.encode()).hexdigest() != seed['payload_sha256']:
        raise ValueError('Assessment payload checksum mismatch')
    forecast = seed.get('historical_forecast_display_payload')
    if not isinstance(forecast, str) or sha256(forecast.encode()).hexdigest() != seed.get('forecast_payload_sha256'):
        raise ValueError('Forecast payload checksum mismatch')
    return seed


@lru_cache(maxsize=12)
def _catalog_signature(path, stamp, size):
    # Only a short signature is retained; never cache decompressed seed bundles.
    try:
        return _read_seed(path)['input_signature']
    except (ValueError, KeyError, TypeError, OSError, EOFError):
        return None


def compatible_periods(*, seed_dir=SEED_DIR, **inputs):
    """Enumerate only checksum-valid seeds matching the current authorized inputs."""
    compatible = []
    parts = _signature_parts(**inputs)
    for path in sorted(Path(seed_dir).glob('*.json.gz'), reverse=True):
        try:
            cutoff = pd.Timestamp(path.name.removesuffix('.json.gz')).date()
            stat = path.stat()
            actual = _catalog_signature(str(path), stat.st_mtime_ns, stat.st_size)
            expected = _signature_for_cutoff(parts, cutoff)
            if actual is not None and actual == expected:
                compatible.append(cutoff)
        except (ValueError, KeyError, TypeError, OSError):
            continue
    return tuple(compatible)


def _compatible_seed(cutoff, *, seed_dir=SEED_DIR, **inputs):
    path = Path(seed_dir)/(pd.Timestamp(cutoff).date().isoformat()+'.json.gz')
    if not path.is_file():
        return None
    try:
        expected = input_signature(cutoff=cutoff, **inputs)
        seed = _read_seed(path)
        return seed if seed['input_signature'] == expected else None
    except (ValueError, KeyError, TypeError, OSError, EOFError):
        return None


def get_precomputed_forecast(cutoff, *, owner, seed_dir=SEED_DIR, **inputs):
    """Read only the saved display forecast; never substitute for full audit evidence.

    Require the same strict input signature as the prescriptive seed. This is
    deliberately conservative for Sales Forecast: changed stock/refunds may
    cause a cache miss even though sales-only forecasting would still be valid.
    """
    if not owner or not inputs.get('dataset_id') or not inputs.get('categories'):
        return None
    from utils.historical_forecast_cache import _decode_results
    seed = _compatible_seed(cutoff, seed_dir=seed_dir, **inputs)
    if seed is None:
        return None
    try:
        results = _decode_results(seed['historical_forecast_display_payload'], display_only=True)
        date = pd.Timestamp(cutoff).normalize()
        fc = results['forecast_output']
        dates = pd.to_datetime(fc['Time'], errors='coerce').dt.normalize()
        if (not results.get('_historical_exploration') or
            pd.Timestamp(results['_historical_cutoff']).normalize() != date or
            set(results['_retrospective_categories']) != set(inputs['categories']) or
            fc.empty or not dates.notna().all() or
            dates.min() != date + pd.Timedelta(days=1) or dates.max() != date + pd.Timedelta(days=7)):
            return None
        return {'status':'ready', 'reason':'', 'results':results, 'cache':'precomputed'}
    except (ValueError, KeyError, TypeError, OSError, EOFError):
        return None


def get_prepared_assessment(transactions,cutoff,*,owner,dataset_id,categories,crosswalk,metadata,evidence,revision=None,seed_dir=SEED_DIR,saved_only=False,**kwargs):
    """Use a verified baseline seed, or compute only if explicitly permitted."""
    if not owner or not dataset_id or not categories: raise ValueError('Authorized dataset scope required.')
    t=perf_counter(); revision=revision or forecast_data_revision(transactions)
    cutoff=pd.Timestamp(cutoff).date()
    inputs=dict(dataset_id=dataset_id,revision=revision,categories=categories,crosswalk=crosswalk,metadata=metadata,evidence=evidence)
    seed=_compatible_seed(cutoff,seed_dir=seed_dir,**inputs)
    if seed is not None:
        try:
            data=json.loads(seed['payload'])
            tables={name:_decode_frame(value) for name,value in data['tables'].items()}
            if set(tables)!=set(TABLES) or data['context']['Forecast Origin']!=cutoff.isoformat() or data['context']['Operational Date Candidate'] is not False:
                raise ValueError('Invalid preprocessing payload')
            if any(not table['Operational Date Candidate'].eq(False).all() for name,table in tables.items() if name!='sku_mapping'):
                raise ValueError('Preprocessed comparisons cannot be operational')
            return {'tables':tables,'context':data['context'],'cache':'precomputed','seconds':perf_counter()-t,
                'key':sha256(json.dumps([owner,dataset_id,(metadata or {}).get('snapshot_id'),seed['input_signature']]).encode()).hexdigest()}
        except (ValueError,KeyError,TypeError,OSError,EOFError):
            pass
    if saved_only:
        raise SavedPeriodUnavailable('This saved period is incompatible or unavailable. Select Custom Assessment and apply to calculate it, or regenerate the saved periods.')
    return get_assessment(transactions,cutoff,owner=owner,dataset_id=dataset_id,categories=categories,crosswalk=crosswalk,metadata=metadata,evidence=evidence,revision=revision,**kwargs)
