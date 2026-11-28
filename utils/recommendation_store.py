"""Atomic, input-scoped analytical bundles in the operational database."""
from base64 import b64decode, b64encode
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from zlib import compress, decompress

import numpy as np
import pandas as pd
from utils.inventory_store import _connect, _frame_from_json
from utils.runtime_paths import OPERATIONAL_DB_PATH
from utils.stock_diagnostics import stock_stage


_FRAME_CHUNK_ROWS = 50_000


def _encode_frame(frame: pd.DataFrame) -> str:
    """Keep JSON-table compatibility and round-trip native float32/64 exactly.

    pandas' JSON writer caps floating point decimal precision at 15 places.
    Store the native IEEE float columns separately in a compressed, non-executable
    encoding; the JSON table carries schema, text identifiers and dates.
    Older cache rows remain readable. No float downcasting is performed.
    """
    binary = []
    table = frame.copy(deep=False)
    for position, dtype in enumerate(frame.dtypes):
        if isinstance(dtype, np.dtype) and dtype.kind == "f" and dtype.itemsize in (4, 8):
            values = frame.iloc[:, position].to_numpy(copy=False)
            binary.append([position, dtype.str, b64encode(compress(values.tobytes(), level=1)).decode("ascii")])
            # Replacing an entire column on the shallow table does not mutate
            # the source; avoid serializing a second decimal representation.
            table.isetitem(position, np.full(len(table), np.nan, dtype=dtype))
    raw = table.to_json(orient="table", date_format="iso", double_precision=15).encode("utf-8")
    encoded = b64encode(compress(raw, level=1)).decode("ascii")
    return "f64v1:" + json.dumps([encoded, binary], separators=(",", ":")) if binary else encoded


def _decode_frame(payload: str) -> pd.DataFrame:
    if payload.startswith("f64v1:"):
        encoded, binary = json.loads(payload[6:])
    else:
        encoded, binary = payload, []
    frame = _frame_from_json(decompress(b64decode(encoded)).decode("utf-8"))
    for position, dtype, data in binary:
        values = np.frombuffer(decompress(b64decode(data)), dtype=np.dtype(dtype)).copy()
        if len(values) != len(frame):
            raise ValueError("Invalid saved forecast float column length")
        frame.isetitem(position, values)
    return frame


_FORECAST_VERSION_CACHE: tuple[tuple[tuple[str, int | None, int | None], ...], str] | None = None


def _path_stat(path: Path) -> tuple[str, int | None, int | None]:
    try:
        st_info = path.stat()
        return (str(path), st_info.st_mtime_ns, st_info.st_size)
    except OSError:
        return (str(path), None, None)


def forecast_version() -> str:
    """Fingerprint implementation inputs without refund evidence."""
    global _FORECAST_VERSION_CACHE
    root = Path(__file__).resolve().parents[1]
    names = ("methodology_config.py", "category_scope.py", "three_criterion_mca.py", "mca_refresh.py",
             "prescriptive_pipeline.py", "prescriptive_calculations.py",
             "forecasting_pipeline.py", "forecasting_calculations.py", "sku_forecasting.py", "mca_inputs.py",
             "sales_processing.py", "utils/forecast_view.py", "analytics_calculations.py", "analytics_pipeline.py", "active_inventory.py",
             "etl_inventory.py", "return_refund_store.py", "utils/loading_cache.py", "utils/forecast_execution.py", "utils/state.py", "utils/recommendation_store.py", "utils/assessment_dates.py",
             "src/prescriptive/mca.py",
             "src/prescriptive/recommendation_rules.py")
    stats = tuple(_path_stat(root / name) for name in names)
    if _FORECAST_VERSION_CACHE is not None and _FORECAST_VERSION_CACHE[0] == stats:
        return _FORECAST_VERSION_CACHE[1]
    digest = hashlib.sha256()
    for name in names:
        digest.update((root / name).read_bytes())
    result = digest.hexdigest()
    _FORECAST_VERSION_CACHE = (stats, result)
    return result


def dependency_version():
    """Fingerprint implementation and the refund evidence used by decisions."""
    from mca_refresh import review_path
    from return_refund_store import load_evidence
    # Read the committed evidence and coverage from the same SQLite snapshot.
    # File timestamps/size are not authoritative revision identifiers (WAL,
    # restored DBs and in-memory providers can change without a new stat).
    digest = hashlib.sha256(forecast_version().encode("ascii"))
    evidence = load_evidence(review_path())
    if evidence is not None:
        frame, coverage = evidence
        digest.update(b"evidence-v2\0")
        digest.update(json.dumps([list(frame.columns), list(map(str, frame.dtypes))], default=str).encode())
        digest.update(pd.util.hash_pandas_object(frame, index=True).values.tobytes())
        digest.update(json.dumps(coverage, sort_keys=True, default=str).encode())
    return digest.hexdigest()


def _schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS recommendation_bundles (
        owner_username TEXT NOT NULL, dataset_id TEXT NOT NULL,
        snapshot_id TEXT NOT NULL, dependency_version TEXT NOT NULL,
        generated_at TEXT NOT NULL, status TEXT NOT NULL, payload TEXT NOT NULL,
        PRIMARY KEY(owner_username, dataset_id, snapshot_id, dependency_version))""")


def _active(conn, owner, dataset, snapshot):
    return conn.execute(
        "SELECT 1 FROM inventory_snapshots WHERE owner_username=? AND dataset_id=? "
        "AND snapshot_id=? AND is_active=1 AND validation_status='validated'",
        (owner, dataset, snapshot)).fetchone()


def save_bundle(owner, dataset, snapshot, version, outputs, *, db_path=OPERATIONAL_DB_PATH):
    if not all((owner, dataset, snapshot, version)):
        raise ValueError("Recommendation persistence requires an authenticated input scope.")
    for key in ("risk_results", "mca_results", "recommendation_results"):
        if not isinstance(outputs.get(key), pd.DataFrame):
            raise ValueError("Incomplete analytical results cannot be saved.")

    def encode(value):
        if isinstance(value, pd.DataFrame):
            # Bound both the JSON writer and pandas' reader working set. Keep
            # every row and the JSON table schema for each contiguous slice.
            if len(value) > _FRAME_CHUNK_ROWS:
                return {"frame_chunks": [_encode_frame(value.iloc[start:start + _FRAME_CHUNK_ROWS])
                                         for start in range(0, len(value), _FRAME_CHUNK_ROWS)]}
            return {"compressed_frame": _encode_frame(value)}
        if isinstance(value, dict):
            return {"mapping": {key: encode(item) for key, item in value.items()}}
        return {"value": value}

    payload = json.dumps(encode(outputs))
    with closing(_connect(db_path)) as conn, conn:
        _schema(conn)
        conn.execute("BEGIN IMMEDIATE")
        if not _active(conn, owner, dataset, snapshot):
            raise RuntimeError("The active stock snapshot changed before recommendations could be saved.")
        conn.execute("INSERT OR REPLACE INTO recommendation_bundles VALUES (?,?,?,?,?,?,?)",
                     (owner, dataset, snapshot, version, datetime.now(timezone.utc).isoformat(), "complete", payload))


def load_bundle(owner, dataset, snapshot, version, *, db_path=OPERATIONAL_DB_PATH):
    if not Path(db_path).is_file():
        return None
    with closing(_connect(db_path)) as conn:
        _schema(conn)
        if not _active(conn, owner, dataset, snapshot):
            return None
        row = conn.execute("SELECT payload FROM recommendation_bundles WHERE owner_username=? "
                           "AND dataset_id=? AND snapshot_id=? AND dependency_version=? AND status='complete'",
                           (owner, dataset, snapshot, version)).fetchone()

    def decode(value):
        if "frame_chunks" in value:
            return pd.concat([_decode_frame(chunk) for chunk in value["frame_chunks"]])
        if "compressed_frame" in value:
            return _decode_frame(value["compressed_frame"])
        if "frame" in value:
            return _frame_from_json(value["frame"])
        if "mapping" in value:
            return {key: decode(item) for key, item in value["mapping"].items()}
        return value["value"]

    if row is None:
        return None
    with stock_stage("restore_decision_bundle", payload_bytes=len(row[0])):
        return decode(json.loads(row[0]))
