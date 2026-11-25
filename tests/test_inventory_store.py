from datetime import date
import sqlite3

import pandas as pd
import pytest

from utils import inventory_store


def _snapshot(filename: str, as_of: date, db_path, max_stock_age_days: int = 90):
    inventory = pd.DataFrame(
        {
            "Product ID": ["0007"],
            "Product Name": ["Tea"],
            "Variation ID": ["12"],
            "Variation Name": ["Green"],
            "Parent SKU": ["P-1"],
            "SKU": ["00042"],
            "Price": [15.0],
            "Stock": [4],
        },
        dtype=object,
    )
    crosswalk = pd.DataFrame({"Product ID": ["0007"], "match_status": ["candidate"]})
    validation = {
        "valid": True,
        "row_count": 1,
        "stock_as_of": as_of,
        "row_checks": pd.DataFrame({"valid": [True], "source_row": [7]}),
    }
    return inventory_store.save_active_inventory_snapshot(
        owner_username="store-owner",
        dataset_id="dataset-v1",
        filename=filename,
        stock_as_of=as_of,
        uploaded_at="2026-11-10T10:00:00+00:00",
        validated_at="2026-11-10T10:01:00+00:00",
        inventory=inventory,
        crosswalk=crosswalk,
        validation=validation,
        max_stock_age_days=max_stock_age_days,
        db_path=db_path,
    )


def test_snapshot_round_trip_replacement_and_scope(tmp_path):
    db_path = tmp_path / "account.db"
    first = _snapshot("Stock_2026-11-10.xlsx", date(2026, 11, 10), db_path, 45)
    restored = inventory_store.load_active_inventory_snapshot(
        "store-owner", "dataset-v1", db_path=db_path
    )

    assert restored["metadata"]["snapshot_id"] == first["snapshot_id"]
    assert restored["metadata"]["original_filename"] == "Stock_2026-11-10.xlsx"
    assert restored["validation"]["stock_as_of"] == date(2026, 11, 10)
    assert restored["metadata"]["max_stock_age_days"] == 45
    assert restored["inventory"]["SKU"].tolist() == ["00042"]
    assert inventory_store.load_active_inventory_metadata(
        "another-user", "dataset-v1", db_path=db_path
    ) is None
    assert inventory_store.load_active_inventory_metadata(
        "store-owner", "another-dataset", db_path=db_path
    ) is None
    inventory_store.update_active_inventory_downstream_status(
        "store-owner", "dataset-v1", first["snapshot_id"], "ready", db_path=db_path
    )
    assert inventory_store.load_active_inventory_metadata(
        "store-owner", "dataset-v1", db_path=db_path
    )["downstream_status"] == "ready"

    second = inventory_store.save_active_inventory_snapshot(
        owner_username="store-owner",
        dataset_id="dataset-v1",
        filename="Stock_2026-11-11.xlsx",
        stock_as_of=date(2026, 11, 11),
        uploaded_at="2026-11-11T10:00:00+00:00",
        validated_at="2026-11-11T10:01:00+00:00",
        inventory=restored["inventory"],
        crosswalk=restored["crosswalk"],
        validation=restored["validation"],
        db_path=db_path,
    )
    assert second["snapshot_id"] != first["snapshot_id"]
    with sqlite3.connect(db_path) as conn:
        active_count = conn.execute(
            "SELECT COUNT(*) FROM inventory_snapshots WHERE owner_username=? AND dataset_id=? AND is_active=1",
            ("store-owner", "dataset-v1"),
        ).fetchone()[0]
    assert active_count == 1


def test_failed_replacement_keeps_previous_active_snapshot(tmp_path):
    db_path = tmp_path / "account.db"
    original = inventory_store.save_active_inventory_snapshot(
        owner_username="store-owner",
        dataset_id="dataset-v1",
        filename="good.xlsx",
        stock_as_of=date(2026, 11, 10),
        uploaded_at="2026-11-10T10:00:00+00:00",
        validated_at="2026-11-10T10:01:00+00:00",
        inventory=pd.DataFrame({"SKU": ["A"], "Stock": [3]}),
        crosswalk=pd.DataFrame({"SKU": ["A"], "match_status": ["candidate"]}),
        validation={"valid": True, "row_count": 1, "stock_as_of": date(2026, 11, 10), "row_checks": pd.DataFrame({"valid": [True]})},
        db_path=db_path,
    )
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "CREATE TRIGGER fail_bad_replacement BEFORE INSERT ON inventory_snapshots "
            "WHEN NEW.original_filename='bad.xlsx' BEGIN SELECT RAISE(ABORT, 'write failure'); END"
        )

    with pytest.raises(sqlite3.IntegrityError):
        inventory_store.save_active_inventory_snapshot(
            owner_username="store-owner",
            dataset_id="dataset-v1",
            filename="bad.xlsx",
            stock_as_of=date(2026, 11, 11),
            uploaded_at="2026-11-11T10:00:00+00:00",
            validated_at="2026-11-11T10:01:00+00:00",
            inventory=pd.DataFrame({"SKU": ["B"], "Stock": [9]}),
            crosswalk=pd.DataFrame({"SKU": ["B"], "match_status": ["candidate"]}),
            validation={"valid": True, "row_count": 1, "stock_as_of": date(2026, 11, 11), "row_checks": pd.DataFrame({"valid": [True]})},
            db_path=db_path,
        )

    current = inventory_store.load_active_inventory_metadata(
        "store-owner", "dataset-v1", db_path=db_path
    )
    assert current["snapshot_id"] == original["snapshot_id"]
    assert current["original_filename"] == "good.xlsx"
