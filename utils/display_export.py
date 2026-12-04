"""Bounded session-local reuse of public report serialization."""
from hashlib import sha256
import pandas as pd
from utils.release_presentation import public_export


def cached_public_csv(session, page, frame, *, encoding='utf-8-sig'):
    """Cache only one report per page, keyed by all actual export content.

    No analytical results or source DataFrames are retained. An owner/dataset
    change clears the complete small cache before checking a report.
    """
    scope = (session.get('authenticated_username'), session.get('active_dataset_id'))
    if not all(scope):
        csv = public_export(frame).to_csv(index=False)
        return csv.encode(encoding) if encoding else csv
    if session.get('_display_export_scope') != scope:
        session['_display_export_scope'] = scope
        session['_display_export_cache'] = {}
    cache = session.setdefault('_display_export_cache', {})
    digest = sha256(pd.util.hash_pandas_object(frame, index=True).values.tobytes())
    digest.update(repr((tuple(frame.columns),tuple(map(str,frame.dtypes)),encoding)).encode())
    key = digest.hexdigest()
    cached = cache.get(page)
    if cached and cached[0] == key:
        return cached[1]
    csv = public_export(frame).to_csv(index=False)
    value = csv.encode(encoding) if encoding else csv
    # At most four small reports and 4 MiB of payloads per session.
    cache.pop(page,None)
    if len(value) <= 1024*1024:
        cache[page] = (key,value)
        while len(cache) > 4:
            del cache[next(iter(cache))]
    return value
