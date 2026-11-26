"""Durable, account- and dataset-scoped storage for validated stock snapshots."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import closing
from datetime import date, datetime
from io import StringIO
from pathlib import Path

import pandas as pd

from utils.runtime_paths import OPERATIONAL_DB_PATH


def _connect(db_path=OPERATIONAL_DB_PATH) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS inventory_snapshots (
            snapshot_id TEXT PRIMARY KEY,
            owner_username TEXT NOT NULL,
            dataset_id TEXT NOT NULL,
            original_filename TEXT NOT NULL,
            stock_as_of TEXT NOT NULL,
            uploaded_at TEXT NOT NULL,
            validated_at TEXT NOT NULL,
            validation_status TEXT NOT NULL,
            downstream_status TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 0,
            inventory_json TEXT NOT NULL,
            crosswalk_json TEXT NOT NULL,
            validation_json TEXT NOT NULL,
            inventory_rows INTEGER NOT NULL,
            crosswalk_rows INTEGER NOT NULL,
            max_stock_age_days INTEGER NOT NULL DEFAULT 90
        )
        """
    )
    columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(inventory_snapshots)")
    }
    if "max_stock_age_days" not in columns:
        conn.execute(
            "ALTER TABLE inventory_snapshots ADD COLUMN max_stock_age_days "
            "INTEGER NOT NULL DEFAULT 90"
        )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS inventory_snapshots_scope_idx "
        "ON inventory_snapshots(owner_username, dataset_id, is_active)"
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS inventory_one_active_per_scope_idx "
        "ON inventory_snapshots(owner_username, dataset_id) WHERE is_active = 1"
    )


def _json_default(value):
    if value is pd.NA:
        return None
    if isinstance(value, (date, datetime, pd.Timestamp)):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    return str(value)


def _frame_to_json(frame: pd.DataFrame) -> str:
    return frame.to_json(orient="table", date_format="iso", default_handler=_json_default)


def _frame_from_json(value: str) -> pd.DataFrame:
    return pd.read_json(StringIO(value), orient="table")


def _metadata(row: sqlite3.Row) -> dict:
    return {
        "snapshot_id": row["snapshot_id"],
        "owner_username": row["owner_username"],
        "dataset_id": row["dataset_id"],
        "original_filename": row["original_filename"],
        "stock_as_of": row["stock_as_of"],
        "uploaded_at": row["uploaded_at"],
        "validated_at": row["validated_at"],
        "validation_status": row["validation_status"],
        "downstream_status": row["downstream_status"],
        "is_active": bool(row["is_active"]),
        "inventory_rows": int(row["inventory_rows"]),
        "crosswalk_rows": int(row["crosswalk_rows"]),
        "max_stock_age_days": int(row["max_stock_age_days"]),
        "stock_definition_status": (row["stock_definition_status"] if "stock_definition_status" in row.keys() else json.loads(row["validation_json"]).get("stock_definition_status")),
        "source": "Saved backend snapshot",
    }


def load_active_inventory_metadata(
    owner_username: str, dataset_id: str, *, db_path=OPERATIONAL_DB_PATH
) -> dict | None:
    """Read only the active snapshot's small metadata record."""
    db_path = Path(db_path)
    if not owner_username or not dataset_id or not db_path.is_file():
        return None
    with closing(_connect(db_path)) as conn:
        _ensure_schema(conn)
        row = conn.execute(
            "SELECT snapshot_id, owner_username, dataset_id, original_filename, stock_as_of, "
            "uploaded_at, validated_at, validation_status, downstream_status, is_active, "
            "inventory_rows, crosswalk_rows, max_stock_age_days, "
            "json_extract(validation_json, '$.stock_definition_status') AS stock_definition_status FROM inventory_snapshots "
            "WHERE owner_username = ? AND dataset_id = ? AND is_active = 1",
            (owner_username, dataset_id),
        ).fetchone()
    return _metadata(row) if row else None


def load_active_inventory_snapshot(
    owner_username: str, dataset_id: str, *, db_path=OPERATIONAL_DB_PATH
) -> dict | None:
    """Load the validated inventory payload for one authorized user/dataset."""
    db_path = Path(db_path)
    if not owner_username or not dataset_id or not db_path.is_file():
        return None
    with closing(_connect(db_path)) as conn:
        _ensure_schema(conn)
        row = conn.execute(
            "SELECT * FROM inventory_snapshots WHERE owner_username = ? "
            "AND dataset_id = ? AND is_active = 1",
            (owner_username, dataset_id),
        ).fetchone()
    if row is None:
        return None
    validation = json.loads(row["validation_json"])
    validation["row_checks"] = _frame_from_json(validation.pop("row_checks_json"))
    if validation.get("stock_as_of"):
        validation["stock_as_of"] = date.fromisoformat(validation["stock_as_of"])
    return {
        "metadata": _metadata(row),
        "inventory": _frame_from_json(row["inventory_json"]),
        "crosswalk": _frame_from_json(row["crosswalk_json"]),
        "validation": validation,
    }


def _save_inventory_snapshot(
    *,
    owner_username: str,
    dataset_id: str,
    filename: str,
    stock_as_of: date,
    uploaded_at: str,
    validated_at: str,
    inventory: pd.DataFrame,
    crosswalk: pd.DataFrame,
    validation: dict,
    max_stock_age_days: int | None = None,
    db_path=OPERATIONAL_DB_PATH,
    only_if_absent: bool = False,
    _historical_baseline: bool = False,
) -> dict | None:
    """Atomically save and activate a fully validated replacement snapshot."""
    if not owner_username or not dataset_id:
        raise ValueError("A signed-in account and active transaction dataset are required to save inventory.")
    if not isinstance(stock_as_of, date) or not validation.get("valid"):
        raise ValueError("Only inventory with a valid, confirmed snapshot date can be saved.")
    if validation.get("stock_definition_status") not in (None, "confirmed_net_sellable") and not (
        _historical_baseline and only_if_absent
        and validation.get("stock_definition_status") == "pending_client_confirmation"
    ):
        raise ValueError("Confirm the net sellable stock quantities before saving inventory.")
    if not isinstance(inventory, pd.DataFrame) or inventory.empty:
        raise ValueError("A non-empty validated inventory is required.")
    if not isinstance(crosswalk, pd.DataFrame):
        raise ValueError("A validated inventory crosswalk is required.")
    if max_stock_age_days is None:
        from methodology_config import REPLENISHMENT_CONFIG

        max_stock_age_days = REPLENISHMENT_CONFIG.max_stock_age_days
    if isinstance(max_stock_age_days, bool) or not isinstance(max_stock_age_days, int) or max_stock_age_days < 1:
        raise ValueError("Maximum acceptable stock age must be a positive integer.")

    snapshot_id = f"stock-{uuid.uuid4().hex}"
    validation_payload = {
        key: value for key, value in validation.items() if key != "row_checks"
    }
    validation_payload["row_checks_json"] = _frame_to_json(validation["row_checks"])
    encoded_validation = json.dumps(validation_payload, default=_json_default)
    encoded_inventory = _frame_to_json(inventory)
    encoded_crosswalk = _frame_to_json(crosswalk)

    with closing(_connect(db_path)) as conn:
        conn.execute("PRAGMA busy_timeout = 30000")
        _ensure_schema(conn)
        conn.commit()
        try:
            conn.execute("BEGIN IMMEDIATE")
            if only_if_absent and conn.execute(
                "SELECT 1 FROM inventory_snapshots WHERE owner_username=? AND dataset_id=? LIMIT 1",
                (owner_username, dataset_id),
            ).fetchone():
                # Never replace active or previously removed inventory on bootstrap.
                conn.rollback()
                return None
            conn.execute(
                "INSERT INTO inventory_snapshots (snapshot_id, owner_username, dataset_id, "
                "original_filename, stock_as_of, uploaded_at, validated_at, validation_status, "
                "downstream_status, is_active, inventory_json, crosswalk_json, validation_json, "
                "inventory_rows, crosswalk_rows, max_stock_age_days) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'validated', 'pending', 0, ?, ?, ?, ?, ?, ?)",
                (
                    snapshot_id, owner_username, dataset_id, filename, stock_as_of.isoformat(),
                    uploaded_at, validated_at, encoded_inventory, encoded_crosswalk,
                    encoded_validation, len(inventory), len(crosswalk), max_stock_age_days,
                ),
            )
            conn.execute(
                "UPDATE inventory_snapshots SET is_active = 0 "
                "WHERE owner_username = ? AND dataset_id = ? AND is_active = 1",
                (owner_username, dataset_id),
            )
            conn.execute(
                "UPDATE inventory_snapshots SET is_active = 1 WHERE snapshot_id = ?",
                (snapshot_id,),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    # Return the committed snapshot details directly. A follow-up read must not
    # turn a successful atomic replacement into an apparent failed save.
    return {
        "snapshot_id": snapshot_id,
        "owner_username": owner_username,
        "dataset_id": dataset_id,
        "original_filename": filename,
        "stock_as_of": stock_as_of.isoformat(),
        "uploaded_at": uploaded_at,
        "validated_at": validated_at,
        "validation_status": "validated",
        "downstream_status": "pending",
        "is_active": True,
        "inventory_rows": len(inventory),
        "crosswalk_rows": len(crosswalk),
        "max_stock_age_days": max_stock_age_days,
        "stock_definition_status": validation.get("stock_definition_status"),
        "source": "Saved backend snapshot",
    }


def save_active_inventory_snapshot(**kwargs) -> dict | None:
    """Manual replacement: never admit explicitly unconfirmed quantities."""
    return _save_inventory_snapshot(_historical_baseline=False, **kwargs)


def initialize_bundled_stock(owner_username, dataset_id, *, using_bundled_baseline, db_path=OPERATIONAL_DB_PATH):
    """Restore or provision the exact governed stock workbook as historical evidence.

    No client confirmation is inferred. Never replace a saved or removed snapshot,
    and never combine the bundled stock with replacement sales datasets.
    """
    if not owner_username or not dataset_id:
        return None
    existing = load_active_inventory_metadata(owner_username, dataset_id, db_path=db_path)
    if existing is not None or not using_bundled_baseline:
        return existing
    # Avoid re-reading the original workbook after an intentional removal.
    if Path(db_path).is_file():
        with closing(_connect(db_path)) as conn:
            _ensure_schema(conn)
            if conn.execute("SELECT 1 FROM inventory_snapshots WHERE owner_username=? AND dataset_id=? LIMIT 1",
                            (owner_username, dataset_id)).fetchone():
                return None
    from baseline_integrity import STOCK, verify_payload
    from etl_config import InventoryConfig
    from etl_inventory import load_current_inventory, validate_current_inventory, build_inventory_crosswalk
    from etl import load_final_table
    source = verify_payload(STOCK)
    verify_payload("final_outputs/dim_product.csv")
    config = InventoryConfig(source_path=source, stock_as_of=date(2026, 9, 9), stock_definition_confirmed=False)
    inventory = load_current_inventory(config)
    validation = validate_current_inventory(inventory, config)
    if not validation.get("valid"):
        raise ValueError("Bundled stock failed structural validation.")
    crosswalk = build_inventory_crosswalk(inventory, load_final_table("dim_product"), config)
    now = datetime.now().astimezone().isoformat()
    saved = _save_inventory_snapshot(owner_username=owner_username, dataset_id=dataset_id,
        filename=source.name, stock_as_of=config.stock_as_of, uploaded_at=now, validated_at=now,
        inventory=inventory, crosswalk=crosswalk, validation=validation, db_path=db_path,
        only_if_absent=True, _historical_baseline=True)
    return saved or load_active_inventory_metadata(owner_username, dataset_id, db_path=db_path)


def update_active_inventory_downstream_status(
    owner_username: str,
    dataset_id: str,
    snapshot_id: str,
    status: str,
    *,
    db_path=OPERATIONAL_DB_PATH,
) -> None:
    if status not in {"pending", "ready", "failed"}:
        raise ValueError("Unsupported downstream status.")
    with closing(_connect(db_path)) as conn:
        _ensure_schema(conn)
        cursor = conn.execute(
            "UPDATE inventory_snapshots SET downstream_status = ? "
            "WHERE snapshot_id = ? AND owner_username = ? AND dataset_id = ? AND is_active = 1",
            (status, snapshot_id, owner_username, dataset_id),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("The active stock snapshot changed before its status could be updated.")
        conn.commit()
