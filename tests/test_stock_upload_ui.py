"""Regression coverage for the interactive current-stock workflow."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

st = pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

import etl
import etl_inventory
import forecasting_pipeline
import prescriptive_pipeline
import utils.inventory_store as inventory_store
import utils.recommendation_store as recommendation_store
from etl_config import FINAL_OUTPUT_DIR
import utils.components as components
from utils import state
from utils.state import DEFAULT_STATE, DataStatus
from etl_config import FINAL_SCHEMAS
from star_schema_db import INGESTION_BATCH_COLUMNS, LOAD_ORDER, load_runtime_snapshot


PAGE_PATH = Path(__file__).resolve().parents[1] / "pages" / "data_upload.py"


def _validation(*, valid: bool = True) -> dict:
    checks = pd.DataFrame({"valid": [valid, valid], "stock_valid": [valid, valid]})
    return {
        "valid": valid,
        "row_count": len(checks),
        "row_checks": checks,
        "stock_as_of": date.today(),
    }


def _crosswalk() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "product_key": ["P-1", "P-2"],
            "SKU": ["SKU-1", "SKU-2"],
            "Stock": [10, 20],
            "match_status": ["candidate", "review_required"],
            "mapping_review_required": [False, True],
            "stock_valid": [True, True],
            "stock_as_of": [pd.Timestamp("2026-09-09")] * 2,
        }
    )


def _run_stock_page(
    monkeypatch,
    *,
    validation_valid: bool = True,
    missing_star_schema: bool = False,
) -> AppTest:
    """Run the real page with deterministic pipeline boundaries."""
    monkeypatch.setattr(components, "guard_protected_page", lambda: None)
    monkeypatch.setattr(components, "render_page_shell", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(etl_inventory, "load_current_inventory", lambda _config: pd.DataFrame({"SKU": ["SKU-1"]}))
    monkeypatch.setattr(
        etl_inventory,
        "validate_current_inventory",
        lambda _inventory, _config: _validation(valid=validation_valid),
    )
    monkeypatch.setattr(etl_inventory, "build_inventory_crosswalk", lambda *_args: _crosswalk())
    monkeypatch.setattr(
        prescriptive_pipeline,
        "build_sku_mapping_from_stock_upload",
        lambda *_args, **_kwargs: (pd.DataFrame({"SKU": ["SKU-1"], "active": [True]}), pd.DataFrame()),
    )
    def unexpected_pipeline(*_args, **_kwargs):
        pytest.fail("Stock validation must save before running any decision pipeline")

    monkeypatch.setattr(forecasting_pipeline, "run_forecasting_pipeline", unexpected_pipeline)
    monkeypatch.setattr(prescriptive_pipeline, "run_prescriptive_pipeline", unexpected_pipeline)

    saved_snapshots = {}

    def _save_inventory_snapshot(**kwargs):
        metadata = {
            "snapshot_id": "stock-ui-test",
            "owner_username": kwargs["owner_username"],
            "dataset_id": kwargs["dataset_id"],
            "stock_as_of": kwargs["stock_as_of"].isoformat(),
            "inventory_rows": len(kwargs["inventory"]),
            "validation_status": "validated",
            "is_active": True,
            "downstream_status": "pending",
        }
        saved_snapshots[(metadata["owner_username"], metadata["dataset_id"])] = metadata
        return metadata

    monkeypatch.setattr(
        inventory_store,
        "save_active_inventory_snapshot",
        _save_inventory_snapshot,
    )
    monkeypatch.setattr(
        inventory_store,
        "load_active_inventory_metadata",
        lambda owner, dataset: saved_snapshots.get((owner, dataset)),
    )
    monkeypatch.setattr(
        inventory_store,
        "update_active_inventory_downstream_status",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        recommendation_store,
        "save_bundle",
        lambda *_args, **_kwargs: None,
    )

    app = AppTest.from_file(PAGE_PATH, default_timeout=30)
    for key, value in DEFAULT_STATE.items():
        app.session_state[key] = value
    app.session_state["data_status"] = DataStatus.DATA_READY.value
    app.session_state["authenticated"] = True
    app.session_state["authenticated_username"] = "stock-ui-test"
    app.session_state["active_dataset_id"] = "stock-ui-test-dataset"
    if not missing_star_schema:
        app.session_state["star_schema"] = {"dim_product": pd.DataFrame({"product_key": ["P-1"]})}
    app.session_state["prepared_transactions"] = pd.DataFrame({"Order ID": ["O-1"]})
    app.session_state["analytics_results"] = {}
    return app.run()


def _select_and_confirm_stock(app: AppTest) -> AppTest:
    app.file_uploader[1].set_value(("current-stock.xlsx", b"test workbook", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))
    app.run()
    app.date_input[0].set_value(date.today())
    app.checkbox[0].check()
    app.checkbox[1].check()
    return app.run()


def _validate_stock_button(app: AppTest):
    return next(
        button
        for button in app.button
        if button.label.casefold() == "validate stock data"
    )


def test_validate_stock_data_click_publishes_a_persistent_success_outcome(monkeypatch):
    def unexpected_sales_preview(*_args, **_kwargs):
        pytest.fail("A closed sales preview must not load the full processed sales table")

    monkeypatch.setattr(state, "get_processed_sales", unexpected_sales_preview)
    app = _select_and_confirm_stock(_run_stock_page(monkeypatch))

    assert not app.exception
    _validate_stock_button(app).click().run()

    assert not app.exception
    assert any(message.value == "Current-stock snapshot validated and saved." for message in app.success)
    assert app.session_state["inventory_validation"]["row_count"] == 2
    assert app.session_state["inventory_snapshot_metadata"]["downstream_status"] == "pending"
    assert app.session_state["forecast_results"] is None
    assert app.session_state["risk_results"] is None
    app.run()
    assert any(message.value == "Current-stock snapshot validated and saved." for message in app.success)
    assert any(f"Validated Stock Snapshot</span><b>1 row, {date.today():%b %d, %Y}" in item.value for item in app.markdown)


def test_stock_upload_restores_dimension_from_existing_runtime_snapshot(monkeypatch, tmp_path):
    database = tmp_path / "active_transactions.db"
    stars = {
        table: pd.DataFrame(columns=FINAL_SCHEMAS[table])
        for table in LOAD_ORDER
    }
    stars["dim_product"] = pd.DataFrame(
        [{"product_key": "P-1", **{column: None for column in FINAL_SCHEMAS["dim_product"] if column != "product_key"}}],
        columns=FINAL_SCHEMAS["dim_product"],
    )
    prepared = pd.DataFrame(columns=FINAL_SCHEMAS["prepared_transactions"])
    batches = pd.DataFrame(columns=INGESTION_BATCH_COLUMNS)
    load_runtime_snapshot(
        stars,
        prepared,
        batches,
        {"dataset_id": "dataset-1"},
        database,
    )
    monkeypatch.setattr("etl_config.RUNTIME_DB_PATH", database)

    app = _run_stock_page(monkeypatch, missing_star_schema=True)
    assert not app.exception
    app = _select_and_confirm_stock(app)
    assert app.session_state["star_schema"] is None
    assert app.session_state["_active_dim_product_cache"]["frame"].loc[0, "product_key"] == "P-1"
    _validate_stock_button(app).click().run()

    assert not app.exception
    assert any(
        message.value == "Current-stock snapshot validated and saved."
        for message in app.success
    )


def test_manual_stock_upload_loads_governed_product_dimension_without_session_schema(monkeypatch, tmp_path):
    monkeypatch.setattr("etl_config.RUNTIME_DB_PATH", tmp_path / "absent.db")
    app = _select_and_confirm_stock(_run_stock_page(monkeypatch))
    app.session_state["star_schema"] = None

    expected_dim = pd.DataFrame({"product_key": ["GOVERNED-P1"]})
    loaded_tables = []
    crosswalk_dimensions = []

    def _load_final_table(table_name, output_dir):
        loaded_tables.append((table_name, output_dir))
        return expected_dim

    def _build_crosswalk(_inventory, dim_product, _config):
        crosswalk_dimensions.append(dim_product.copy())
        return _crosswalk()

    monkeypatch.setattr(etl, "load_final_table", _load_final_table)
    monkeypatch.setattr(etl_inventory, "build_inventory_crosswalk", _build_crosswalk)

    _validate_stock_button(app).click().run()

    assert not app.exception
    assert loaded_tables == [("dim_product", FINAL_OUTPUT_DIR)]
    assert len(crosswalk_dimensions) == 1
    pd.testing.assert_frame_equal(crosswalk_dimensions[0], expected_dim)
    assert any(
        message.value == "Current-stock snapshot validated and saved."
        for message in app.success
    )


def test_stock_workflow_retains_previous_snapshot_after_persistence_failure(monkeypatch):
    app = _select_and_confirm_stock(_run_stock_page(monkeypatch))
    _validate_stock_button(app).click().run()
    previous = app.session_state["inventory_snapshot_metadata"]

    def failed_save(**_kwargs):
        raise RuntimeError("private test detail")

    monkeypatch.setattr(inventory_store, "save_active_inventory_snapshot", failed_save)
    app.checkbox(key="confirm_stock_replacement").check().run()
    _validate_stock_button(app).click().run()

    assert not app.exception
    assert any("The previously validated stock snapshot remains active." in m.value for m in app.error)
    assert any("Reason: RuntimeError" in m.value for m in app.caption)
    assert all("private test detail" not in m.value for m in app.caption)
    assert app.session_state["inventory_snapshot_metadata"] == previous
    assert app.session_state["forecast_results"] is None


def test_stock_validation_failure_is_visible_without_publishing_stock_or_downstream_results(monkeypatch):
    app = _select_and_confirm_stock(_run_stock_page(monkeypatch, validation_valid=False))

    _validate_stock_button(app).click().run()

    assert not app.exception
    assert any("Current-stock validation failed." in message.value for message in app.error)
    assert app.session_state["inventory_validation"] is None
    assert app.session_state["forecast_results"] is None
    assert app.session_state["risk_results"] is None


def test_future_stock_asof_date_blocks_validation(monkeypatch):
    app = _select_and_confirm_stock(_run_stock_page(monkeypatch))
    app.date_input[0].set_value(date.today() + timedelta(days=1))
    app = app.run()

    assert not app.exception
    assert any("cannot be in the future" in message.value for message in app.error)
    assert _validate_stock_button(app).disabled
    assert app.session_state["inventory_validation"] is None


def test_missing_snapshot_date_requires_explicit_confirmation(monkeypatch):
    app = _run_stock_page(monkeypatch)
    app.session_state["prepared_transactions"] = pd.DataFrame(
        {"order_date": [str(date.today() - timedelta(days=2)), str(date.today() - timedelta(days=1)), "invalid"]}
    )
    app.file_uploader[1].set_value(
        ("current-stock.xlsx", b"test workbook", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    )
    app.run()

    assert not app.exception
    assert app.date_input[0].value is None
    assert any("No reliable snapshot date" in item.value for item in app.caption)


def test_stock_workflow_uses_simple_spinner_without_detailed_progress_messages():
    source = PAGE_PATH.read_text(encoding="utf-8")

    assert 'st.spinner("Processing current-stock data...")' in source
    assert "st.status(" not in source
    assert "Reading the selected workbook and checking stock identifiers and values." not in source
    assert "Crosswalking current stock to the active consolidated transaction history." not in source
    assert "Refreshing the SKU forecast using the active consolidated transaction history." not in source
