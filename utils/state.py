"""Centralized session state for the application foundation."""

from enum import Enum
from threading import Lock
from typing import Any

import pandas as pd
import streamlit as st
from utils.stock_diagnostics import stock_stage


_stock_bundle_restore_lock = Lock()
_login_initialization_lock = Lock()


class DataStatus(str, Enum):
    """Lifecycle states for the future ETL-to-analytics workflow."""

    NO_DATA = "NO DATA"
    PROCESSING = "PROCESSING"
    DATA_READY = "DATA READY"


DEFAULT_STATE: dict[str, Any] = {
    "authenticated": False,
    "data_status": DataStatus.NO_DATA.value,
    "selected_upload_name": None,
    "processed_dataset": None,
    "data_contract_version": "0.1",
    "etl_active_step": None,
    "star_schema": None,
    "prepared_transactions": None,
    "processed_sales": None,
    "active_dataset_id": None,
    "reconciliation_summary": None,
    "etl_validation_report": None,
    "etl_error_message": None,
    "analytics_results": None,
    "analytics_dataset_id": None,
    "analytics_error_message": None,
    "forecast_results": None,
    "forecast_dataset_id": None,
    "forecast_error_message": None,
    # Reserved for approved predictive/risk outputs; the UI does not derive risk levels.
    "prescriptive_dataset_id": None,
    "risk_results": None,
    "mca_results": None,
    "mca_audit": None,
    "recommendation_results": None,
    "prescriptive_error_message": None,
    "inventory_data": None,
    "inventory_crosswalk": None,
    "inventory_validation": None,
    "inventory_snapshot_metadata": None,
    "inventory_snapshot_id": None,
    "forecast_inventory_snapshot_id": None,
    "prescriptive_inventory_snapshot_id": None,
    # A durable, user-facing outcome for the current-stock interaction.  This
    # survives the rerun used to publish the refreshed shared results.
    "stock_upload_feedback": None,
    "return_refund_upload_feedback": None,
}


def initialize_app_state() -> None:
    """Set predictable defaults once per Streamlit session."""
    for key, value in DEFAULT_STATE.items():
        st.session_state.setdefault(key, value)
    obsolete_criteria = {"Gross Revenue", "Projected Stock-Out Risk", "Stock-Out Frequency", "Profit Margin", "Return Rate"}
    outdated = any(
        frame is not None and obsolete_criteria.intersection(frame.columns)
        for frame in (st.session_state.get(key) for key in
                      ("mca_results", "mca_audit", "recommendation_results"))
    )
    if outdated:
        # A live session may retain scores computed before the approved criteria changed.
        st.session_state["mca_results"] = None
        st.session_state["mca_audit"] = None
        st.session_state["mca_sensitivity"] = None
        st.session_state["recommendation_results"] = None
        st.session_state.pop("_recommendation_scope", None)
        st.session_state["prescriptive_error_message"] = "MCA methodology was updated. Refresh connected stock outputs to replace the previous criteria."
    if st.session_state.get("three_criterion_active"):
        audit = st.session_state.get("mca_audit")
        if audit is not None and "Return Rate" in audit:
            st.session_state["mca_results"] = None
            st.session_state["mca_audit"] = None
            st.session_state["recommendation_results"] = None
            st.session_state["prescriptive_error_message"] = "Refresh stock outputs to replace legacy MCA results."

def restore_runtime_authority() -> None:
    """Load the active runtime snapshot without computing derived outputs.

    Authentication and the protected shell must remain fast. Anything that needs
    analytics or forecasting is resolved lazily in the page that needs it.
    """
    import os
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return

    from utils.loading_cache import runtime_source_version
    version = runtime_source_version()
    already_loaded = st.session_state.get("_runtime_authority_loaded")
    previous_version = st.session_state.get("_runtime_authority_version")
    if already_loaded and previous_version == version:
        return

    import logging
    _log = logging.getLogger(__name__)

    try:
        from utils.loading_cache import load_runtime_for_ui
        runtime = load_runtime_for_ui()
        if runtime_source_version() != version:
            # Publication can replace the authority while a load is in flight.
            # Do not publish the earlier snapshot under the newer revision.
            raise RuntimeError("Sales authority changed while loading; retry saved datasets.")
        if already_loaded:
            clear_stock_dependent_results()
            set_analytics_results(None)
            st.session_state["star_schema"] = None
            st.session_state.pop("_login_outputs_initialized", None)
        st.session_state["_runtime_authority_version"] = version
        txns = runtime.transactions
        st.session_state["_using_bundled_baseline"] = runtime.bootstrapped_from_baseline
        st.session_state["active_dataset_id"] = runtime.dataset_id
        st.session_state["prepared_transactions"] = txns
        st.session_state["processed_dataset"] = txns
        st.session_state["processed_sales"] = None
        st.session_state["data_status"] = DataStatus.DATA_READY.value if txns is not None and not txns.empty else DataStatus.NO_DATA.value
        st.session_state["_runtime_authority_loaded"] = True
        st.session_state["_bootstrapped"] = True
        from mca_refresh import review_path
        from return_refund_store import load_evidence
        r_path = review_path()
        if runtime.bootstrapped_from_baseline and load_evidence(r_path) is None:
            try:
                from mca_refresh import bundled_refund_inputs, save_return_evidence
                inputs = bundled_refund_inputs(using_bundled_baseline=True)
                if inputs:
                    save_return_evidence(txns, **inputs, only_if_absent=True)
            except Exception:
                _log.exception("Bundled refund initialization failed; sales remain available")
        st.session_state["three_criterion_active"] = load_evidence(r_path) is not None
        try:
            from utils.inventory_store import initialize_bundled_stock
            metadata = initialize_bundled_stock(
                str(st.session_state.get("authenticated_username") or "").strip(), runtime.dataset_id,
                using_bundled_baseline=runtime.bootstrapped_from_baseline,
            )
            st.session_state["inventory_snapshot_metadata"] = metadata
            st.session_state["inventory_snapshot_id"] = (metadata or {}).get("snapshot_id")
            st.session_state.pop("_inventory_metadata_scope", None)
            st.session_state.pop("_inventory_payload_scope", None)
            st.session_state.pop("_baseline_stock_error", None)
        except Exception:
            _log.exception("Bundled stock initialization failed; sales remain available")
            st.session_state["_baseline_stock_error"] = "Bundled stock could not be loaded. Existing saved data has not been replaced. Check server logs."
        st.session_state.pop("_runtime_restore_error", None)
    except Exception as exc:
        from baseline_integrity import BaselineUnavailableError
        st.session_state["_runtime_restore_error"] = (str(exc) if isinstance(exc, BaselineUnavailableError)
            else "Saved sales data could not be restored. Check the server logs and runtime storage.")
        _log.exception("Runtime authority restore failed; app will show an empty state until the user requests data.")
        # Do not display the previous authority as if it were current after a
        # successful replacement that cannot yet be loaded by this session.
        clear_stock_dependent_results()
        set_analytics_results(None)
        for key in ("prepared_transactions", "processed_dataset", "processed_sales", "star_schema", "active_dataset_id"):
            st.session_state[key] = None
        st.session_state["data_status"] = DataStatus.NO_DATA.value
        st.session_state["_runtime_authority_version"] = version
        st.session_state["_runtime_authority_loaded"] = True
        st.session_state["_bootstrapped"] = True


def forecast_authority_changed() -> bool:
    """A fragment must not render captured data after another session publishes."""
    version = st.session_state.get("_runtime_authority_version")
    if version is None:
        return False  # standalone fixture or pre-initialization state
    from utils.loading_cache import runtime_source_version
    if runtime_source_version() != version:
        return True
    owner = st.session_state.get("authenticated_username")
    dataset = st.session_state.get("active_dataset_id")
    if owner and dataset:
        from utils.inventory_store import load_active_inventory_metadata
        latest = load_active_inventory_metadata(owner, dataset)
        return (latest or {}).get("snapshot_id") != st.session_state.get("inventory_snapshot_id")
    return False


def initialize_authenticated_results() -> None:
    """Initialize once per authenticated session; concurrent logins reuse saved bundles."""
    if not st.session_state.get("authenticated") or not st.session_state.get("authenticated_username"):
        return
    with _login_initialization_lock:
        restore_runtime_authority()
        if st.session_state.get("_runtime_restore_error"):
            return
        scope = (st.session_state.get("authenticated_username"), st.session_state.get("active_dataset_id"))
        if st.session_state.get("_login_outputs_initialized") == scope:
            return
        ensure_derived_outputs_for_active_dataset(include_analytics=True, include_forecast=True, include_prescriptive=True)
        st.session_state["_login_outputs_initialized"] = scope


def ensure_derived_outputs_for_active_dataset(
    *,
    include_analytics: bool = True,
    include_forecast: bool = True,
    include_prescriptive: bool = False,
) -> None:
    """Compute only the missing output families requested by the current page."""
    restore_runtime_authority()
    inventory_metadata = _restore_persisted_inventory(load_payload=False)
    if include_forecast or include_prescriptive:
        ensure_prescriptive_results_loaded()
        inventory_metadata = st.session_state.get("inventory_snapshot_metadata")
    txns = st.session_state.get("prepared_transactions")
    if txns is None or getattr(txns, "empty", True):
        return

    if (include_analytics or include_prescriptive) and not has_valid_analytics_for_active_dataset():
        from utils.loading_cache import load_analytics_for_ui
        if inventory_metadata is not None and (include_forecast or include_prescriptive):
            try:
                with stock_stage("prepare_analytics", transactions_shape=txns.shape):
                    set_analytics_results(load_analytics_for_ui(txns))
            except Exception:
                message = "Saved stock is available, but sales analytics could not be prepared."
                set_analytics_results(None, message)
                st.session_state["prescriptive_error_message"] = message
                return
        else:
            set_analytics_results(load_analytics_for_ui(txns))

    if inventory_metadata is not None:
        # A validated snapshot is authoritative for stock-linked work.  Restore
        # its payload and calculate only the output family requested by this
        # page when a matching persisted recommendation bundle is unavailable.
        # Without this call, authenticated sessions could restore metadata then
        # remain permanently "pending" despite having valid stock and history.
        needs_forecast = (include_forecast or include_prescriptive) and not has_valid_forecast_for_active_dataset()
        needs_decisions = include_prescriptive and not has_valid_prescriptive_for_active_dataset()
        if needs_forecast or needs_decisions:
            _ensure_persisted_stock_outputs(
                txns,
                inventory_metadata,
                include_forecast=include_forecast,
                include_prescriptive=include_prescriptive,
            )
        return

    if st.session_state.get("authenticated_username") and not st.session_state.get("_using_bundled_baseline", False):
        st.session_state["prescriptive_error_message"] = (
            "Priority Recommendations are pending generation for the current dataset.")
        return

    if st.session_state.get("authenticated_username"):
        message = "No compatible historical stock snapshot is available. Check Upload & Manage Data for details."
        if include_forecast:
            st.session_state["forecast_error_message"] = message
        if include_prescriptive:
            st.session_state["prescriptive_error_message"] = message
        return

    if include_forecast and not has_valid_forecast_for_active_dataset():
        try:
            set_forecast_results(run_active_forecasting_pipeline(txns))
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Forecast generation for the active dataset failed; analytics remain available")
            st.session_state["forecast_results"] = None
            st.session_state["forecast_error_message"] = "Forecasting could not be prepared for this dataset."

    if include_prescriptive and not has_valid_prescriptive_for_active_dataset():
        _ensure_default_prescriptive_outputs(txns)


def _ensure_persisted_stock_outputs(
    txns: pd.DataFrame,
    metadata: dict,
    *,
    include_forecast: bool,
    include_prescriptive: bool,
) -> None:
    """Build only requested outputs from the restored, active stock snapshot."""
    import logging

    log = logging.getLogger(__name__)
    snapshot_id = metadata.get("snapshot_id")
    if not snapshot_id:
        message = "The saved stock snapshot has no active identifier. Revalidate stock data before using stock-linked analytics."
        if include_forecast:
            st.session_state["forecast_error_message"] = message
        if include_prescriptive:
            st.session_state["prescriptive_error_message"] = message
        return

    inventory = get_inventory_data()
    crosswalk = get_inventory_crosswalk()
    validation = get_inventory_validation()
    if (
        not isinstance(inventory, pd.DataFrame)
        or inventory.empty
        or not isinstance(crosswalk, pd.DataFrame)
        or not isinstance(validation, dict)
        or not validation.get("valid")
    ):
        message = "The active stock snapshot metadata was found, but its validated inventory or SKU crosswalk could not be restored."
        if include_forecast:
            st.session_state["forecast_error_message"] = message
        if include_prescriptive:
            st.session_state["prescriptive_error_message"] = message
        try:
            update_inventory_downstream_status("failed")
        except Exception:
            log.exception("Could not persist stock restoration failure status")
        return

    stock_as_of = pd.to_datetime(metadata.get("stock_as_of"), errors="coerce")
    if pd.isna(stock_as_of):
        message = "The active stock snapshot has no valid as-of date. Revalidate the stock data before using stock-linked analytics."
        if include_forecast:
            st.session_state["forecast_error_message"] = message
        if include_prescriptive:
            st.session_state["prescriptive_error_message"] = message
        return
    stock_as_of = stock_as_of.normalize()
    from methodology_config import REPLENISHMENT_CONFIG

    max_age = int(
        metadata.get("max_stock_age_days")
        or REPLENISHMENT_CONFIG.max_stock_age_days
    )

    try:
        attempt_scope = (snapshot_id, st.session_state.get("_stock_output_dependency_version"))
        if (include_forecast or include_prescriptive) and not has_valid_forecast_for_active_dataset():
            from utils.recommendation_store import forecast_version
            forecast_scope = (snapshot_id, forecast_version())
            # Guard repeated attempts from Streamlit reruns after a failure.
            attempted = st.session_state.get("_persisted_stock_forecast_attempted_id")
            if attempted != forecast_scope:
                st.session_state["_persisted_stock_forecast_attempted_id"] = forecast_scope
                from utils.loading_cache import load_stock_forecast_for_ui

                with stock_stage("forecast", transactions_shape=txns.shape, crosswalk_rows=len(crosswalk)) as stage:
                    forecasts = load_stock_forecast_for_ui(
                        txns,
                        crosswalk,
                        snapshot_id=snapshot_id,
                        stock_as_of=stock_as_of,
                        max_stock_age_days=max_age,
                    )
                    stage["forecast_rows"] = len(forecasts.get("forecast_output", ()))
                    stage["mapping_rows"] = len(forecasts.get("sku_mapping", ()))
                set_forecast_results(forecasts)
                forecast_output = forecasts.get("forecast_output")
                if forecast_output is None or getattr(forecast_output, "empty", True):
                    message = (
                        "The stock snapshot was restored, but no matching active SKUs were eligible for demand forecasting."
                    )
                    st.session_state["forecast_error_message"] = message
                    if include_prescriptive:
                        st.session_state["prescriptive_error_message"] = message
                    try:
                        update_inventory_downstream_status("failed")
                    except Exception:
                        log.exception("Could not persist stock forecast failure status")
                    return

        if include_prescriptive and not has_valid_prescriptive_for_active_dataset():
            attempted = st.session_state.get("_persisted_stock_prescriptive_attempted_id")
            if attempted != attempt_scope:
                st.session_state["_persisted_stock_prescriptive_attempted_id"] = attempt_scope
                forecasts = st.session_state.get("forecast_results")
                if not isinstance(forecasts, dict) or not forecasts:
                    raise ValueError("Stock-linked demand forecasts are unavailable.")
                forecast_output = forecasts.get("forecast_output")
                if forecast_output is None or getattr(forecast_output, "empty", True):
                    raise ValueError("No eligible SKU forecasts are available for risk, MCA, or replenishment outputs.")
                analytics = get_analytics_results() or {}
                from mca_refresh import bundled_refund_inputs, refresh_connected, review_path
                from return_refund_store import load_evidence
                from utils.recommendation_store import dependency_version
                refund_inputs = bundled_refund_inputs(
                    using_bundled_baseline=bool(st.session_state.get("_using_bundled_baseline", False))
                )
                with stock_stage("risk_mca_restock", forecast_rows=len(forecast_output)) as stage:
                    prescriptive = refresh_connected(
                        txns, analytics, forecasts, crosswalk,
                        as_of=stock_as_of, max_stock_age_days=max_age,
                        **refund_inputs,
                    )
                    stage.update({key: len(prescriptive[key]) for key in
                                  ("risk_results", "mca_results", "recommendation_results")})
                expected_version = dependency_version() if refund_inputs else attempt_scope[1]
                st.session_state["_stock_output_dependency_version"] = expected_version
                st.session_state["three_criterion_active"] = load_evidence(review_path()) is not None
                with stock_stage("save_decision_bundle"):
                    set_prescriptive_results(
                        prescriptive["risk_results"],
                        prescriptive["mca_results"],
                        prescriptive["recommendation_results"],
                        mca_audit=prescriptive.get("mca_audit"),
                        mca_sensitivity=prescriptive.get("mca_sensitivity"),
                        expected_dependency_version=expected_version,
                    )
                    update_inventory_downstream_status("ready")
    except Exception as exc:
        log.exception("Stock-linked output generation failed")
        message = f"Saved stock is available, but dependent outputs could not be refreshed ({type(exc).__name__})."
        if include_forecast and not has_valid_forecast_for_active_dataset():
            st.session_state["forecast_error_message"] = message
        if include_prescriptive and not has_valid_prescriptive_for_active_dataset():
            st.session_state["prescriptive_error_message"] = message
        try:
            update_inventory_downstream_status("failed")
        except Exception:
            log.exception("Could not persist downstream stock failure status")


def run_active_forecasting_pipeline(transactions: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Run the integrated forecast with the governed active-catalog mapping."""
    _, _, _, _, results = _prepare_default_inventory_forecasts(transactions)
    return results


def _get_active_dim_product() -> pd.DataFrame:
    star_schema = st.session_state.get("star_schema") or {}
    dim_product = star_schema.get("dim_product")
    if isinstance(dim_product, pd.DataFrame) and not dim_product.empty:
        return dim_product

    from etl import load_final_table
    from etl_config import FINAL_OUTPUT_DIR, RUNTIME_DB_PATH

    path = FINAL_OUTPUT_DIR / "dim_product.csv"
    source_mtime = tuple(source.stat().st_mtime_ns if source.is_file() else None
                         for source in (RUNTIME_DB_PATH, path))
    dataset_id = st.session_state.get("active_dataset_id")
    cached = st.session_state.get("_active_dim_product_cache")
    if (
        isinstance(cached, dict)
        and cached.get("dataset_id") == dataset_id
        and cached.get("source_mtime") == source_mtime
        and isinstance(cached.get("frame"), pd.DataFrame)
    ):
        return cached["frame"]

    if RUNTIME_DB_PATH.is_file():
        from sqlite3 import Error as SQLiteError
        from star_schema_db import read_runtime_star_schema
        with stock_stage("load_product_dimension"):
            try:
                dim_product = read_runtime_star_schema(RUNTIME_DB_PATH, table_names=("dim_product",))["dim_product"]
            except (OSError, SQLiteError, ValueError):
                dim_product = pd.DataFrame()
    if not isinstance(dim_product, pd.DataFrame) or dim_product.empty:
        # A downloaded repository may contain LFS pointers instead of final
        # CSVs. Build from the active prepared authority, not another dataset.
        from final_etl_handoff import product_dimension_from_prepared
        txns = st.session_state.get("prepared_transactions")
        if isinstance(txns, pd.DataFrame) and not txns.empty:
            dim_product = product_dimension_from_prepared(txns)
        else:
            dim_product = load_final_table("dim_product", FINAL_OUTPUT_DIR)
    st.session_state["_active_dim_product_cache"] = {
        "dataset_id": dataset_id,
        "source_mtime": source_mtime,
        "frame": dim_product,
    }
    return dim_product


def get_active_dim_product() -> pd.DataFrame:
    """Return the authoritative active product dimension."""
    return _get_active_dim_product()


def _prepare_default_inventory_forecasts(
    txns: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, dict, pd.DataFrame, dict[str, pd.DataFrame]]:
    from etl_config import CURRENT_INVENTORY_SOURCE, InventoryConfig
    from etl_inventory import (
        build_inventory_crosswalk,
        load_current_inventory,
        validate_current_inventory,
    )
    from forecasting_pipeline import run_forecasting_pipeline
    from prescriptive_pipeline import build_sku_mapping_from_stock_upload

    if st.session_state.get("authenticated_username"):
        raise ValueError("Confirm and activate stock through Upload & Manage Data first.")
    if not CURRENT_INVENTORY_SOURCE.is_file():
        raise FileNotFoundError(
            "Current-stock workbook is required to prepare mapped SKU forecasts."
        )

    stock_as_of = pd.Timestamp("2026-09-09").date()
    as_of = pd.Timestamp("2026-09-09")
    config = InventoryConfig(
        source_path=CURRENT_INVENTORY_SOURCE,
        stock_as_of=stock_as_of,
        stock_definition_confirmed=True,
    )
    inventory = load_current_inventory(config)
    validation = validate_current_inventory(inventory, config)
    if not validation.get("valid", False):
        raise ValueError("The bundled current-stock workbook did not pass validation.")

    crosswalk = build_inventory_crosswalk(inventory, _get_active_dim_product(), config)
    mapping, inventory_audit = build_sku_mapping_from_stock_upload(
        txns,
        crosswalk,
        stock_as_of=stock_as_of,
        as_of=as_of,
    )
    forecasts = run_forecasting_pipeline(txns, mapping=mapping)
    forecasts["inventory_review"] = inventory_audit
    forecasts["sku_mapping"] = mapping
    return inventory, crosswalk, validation, inventory_audit, forecasts


def _ensure_default_prescriptive_outputs(txns: pd.DataFrame) -> None:
    """Load or prepare prescriptive outputs for the active dataset."""
    import logging

    _log = logging.getLogger(__name__)

    try:
        from mca_refresh import compute_connected_three_criterion_prescriptive

        # Do not revive packaged or legacy precomputed outputs: they may have
        # been generated under a different category scope or input snapshot.
        # Rebuild from the active transaction and inventory authorities instead.

        as_of = pd.Timestamp("2026-09-09")
        inventory, crosswalk, validation, _, forecasts = _prepare_default_inventory_forecasts(txns)
        set_forecast_results(forecasts)

        from analytics_pipeline import run_analytics_pipeline

        analytics = st.session_state.get("analytics_results")
        if not analytics:
            analytics = run_analytics_pipeline(txns)
            set_analytics_results(analytics)

        from mca_refresh import bundled_refund_inputs
        refund_inputs = bundled_refund_inputs(
            using_bundled_baseline=st.session_state.get("_using_bundled_baseline", False)
        )
        prescriptive = compute_connected_three_criterion_prescriptive(
            txns,
            analytics,
            forecasts,
            crosswalk,
            as_of=as_of,
            **refund_inputs,
        )
        set_inventory_results(inventory, crosswalk, validation)
        set_prescriptive_results(
            prescriptive["risk_results"],
            prescriptive["mca_results"],
            prescriptive["recommendation_results"],
            mca_audit=prescriptive.get("mca_audit"),
            mca_sensitivity=prescriptive.get("mca_sensitivity"),
        )
        st.session_state["mca_sensitivity"] = prescriptive.get("mca_sensitivity")
        from return_refund_store import load_evidence
        from mca_refresh import review_path
        st.session_state["three_criterion_active"] = load_evidence(review_path()) is not None
    except Exception:
        _log.exception("Default prescriptive output generation failed")
        set_prescriptive_results(
            None,
            None,
            None,
            "Current-stock risk, MCA, and replenishment could not be prepared from the bundled current-stock workbook.",
        )

def bootstrap_from_active_db() -> None:
    """Compatibility wrapper for explicit data restoration without blocking sign-in."""
    restore_runtime_authority()


def ensure_star_schema_for_active_dataset() -> dict | None:
    """Load Star Schema tables on demand for pages that need dimensions.

    Runtime transactions are restored separately so authentication and the
    dashboard do not pay for a second large database read unless the upload
    page needs its dimension tables.
    """
    restore_runtime_authority()
    if st.session_state.get("data_status") != DataStatus.DATA_READY.value:
        return st.session_state.get("star_schema")

    current = st.session_state.get("star_schema")
    if current is not None:
        return current

    from etl_config import FINAL_OUTPUT_DIR, RUNTIME_DB_PATH

    star_schema = None
    if RUNTIME_DB_PATH.is_file():
        from star_schema_db import read_runtime_star_schema

        try:
            star_schema = read_runtime_star_schema(RUNTIME_DB_PATH)
        except Exception:
            star_schema = None

    if star_schema is None:
        # Reconstruct only from the active prepared dataset, not an unrelated baseline.
        from final_etl_handoff import star_schema_from_prepared

        prepared = st.session_state.get("prepared_transactions")
        if prepared is not None and not prepared.empty:
            try:
                star_schema = star_schema_from_prepared(prepared)
            except (KeyError, ValueError):
                star_schema = None

    if star_schema is not None:
        st.session_state["star_schema"] = star_schema
    return star_schema


def reset_application_session() -> None:
    """Remove temporary session data and restore the signed-out defaults."""
    st.session_state.clear()
    st.session_state.update(DEFAULT_STATE)


def get_data_status() -> DataStatus:
    """Return the current application-wide dataset status."""
    return DataStatus(st.session_state["data_status"])


def set_data_status(status: DataStatus) -> None:
    """Future ETL code should call this as its lifecycle changes."""
    st.session_state["data_status"] = status.value


def get_etl_active_step() -> int | None:
    """Return the ETL step currently reported by a future ETL orchestrator."""
    return st.session_state["etl_active_step"]


def set_etl_active_step(step_index: int | None) -> None:
    """Allow the future ETL module to update the shared visual stepper."""
    st.session_state["etl_active_step"] = step_index


def register_selected_upload(file_name: str | list[str] | tuple[str, ...] | None) -> None:
    """Persist the selected upload names without losing the real file list."""
    if file_name is None:
        st.session_state["selected_upload_name"] = None
        return

    if isinstance(file_name, (list, tuple)):
        cleaned = [name for name in file_name if name]
        if not cleaned:
            st.session_state["selected_upload_name"] = None
            return
        st.session_state["selected_upload_name"] = ", ".join(cleaned[:3]) + (
            f" +{len(cleaned) - 3} more" if len(cleaned) > 3 else ""
        )
        return

    st.session_state["selected_upload_name"] = file_name


def set_etl_results(
    star_schema: dict | None,
    prepared_transactions: Any | None,
    validation_report: Any | None,
    reconciliation_summary: dict | None = None,
    dataset_id: str | None = None,
    error_message: str | None = None,
    processed_sales: Any | None = None,
) -> None:
    """Store one coherent active runtime snapshot in session state."""
    from sales_processing import SALES_RULE_VERSION
    from utils.loading_cache import runtime_source_version
    st.session_state["_runtime_authority_version"] = runtime_source_version()
    st.session_state["_using_bundled_baseline"] = False
    st.session_state["_runtime_authority_loaded"] = True
    st.session_state.pop("_runtime_restore_error", None)
    st.session_state["star_schema"] = star_schema
    st.session_state["prepared_transactions"] = prepared_transactions
    st.session_state["processed_sales"] = processed_sales
    st.session_state["_processed_sales_version"] = SALES_RULE_VERSION
    # Keep the original shared-state compatibility field aligned with the
    # canonical handoff; it is not a separate dataset or calculation.
    st.session_state["processed_dataset"] = prepared_transactions
    st.session_state["active_dataset_id"] = dataset_id
    for key in ("_sf_active_forecast_view", "_sf_prior_week", "_sf_input_scope", "_sf_input_revision", "_sf_failed_request", "sf_active_historical_cutoff", "sf_pending_filter_updates"):
        st.session_state.pop(key, None)
    st.session_state["reconciliation_summary"] = reconciliation_summary
    st.session_state["etl_validation_report"] = validation_report
    st.session_state["etl_error_message"] = error_message


def set_etl_failure(validation_report: Any, error_message: str) -> None:
    """Expose a failed staging upload without discarding a valid active snapshot."""
    st.session_state["etl_validation_report"] = validation_report
    st.session_state["etl_error_message"] = error_message


def get_star_schema() -> dict | None:
    """Return the star schema dict or None if unavailable."""
    return st.session_state.get("star_schema")


def get_prepared_transactions() -> Any | None:
    """Return the prepared transactions DataFrame or None."""
    return st.session_state.get("prepared_transactions")


def get_processed_sales(*, cache: bool = True) -> Any | None:
    """Return persisted actual sales, or derive them for baseline/legacy snapshots."""
    from sales_processing import SALES_RULE_VERSION
    sales = st.session_state.get("processed_sales")
    if st.session_state.get("_processed_sales_version") != SALES_RULE_VERSION:
        sales = None
    if sales is None:
        transactions = get_prepared_transactions()
        if not isinstance(transactions, pd.DataFrame):
            return None
        from sales_processing import build_processed_sales_table
        from runtime_data_store import load_active_processed_sales

        try:
            dataset_id = st.session_state.get("active_dataset_id")
            if dataset_id and not st.session_state.get("_using_bundled_baseline"):
                sales = load_active_processed_sales(dataset_id)
            if sales is None:
                sales = build_processed_sales_table(transactions)
        except ValueError:
            # Legacy or partially restored runtime frames may not retain the
            # source fields needed to build an auditable sales table.
            return None
        if cache:
            st.session_state["processed_sales"] = sales
            st.session_state["_processed_sales_version"] = SALES_RULE_VERSION
    return sales


def get_active_dataset_id() -> str | None:
    return st.session_state.get("active_dataset_id")


def get_reconciliation_summary() -> dict | None:
    return st.session_state.get("reconciliation_summary")


def get_etl_validation_report() -> Any | None:
    """Return the ETL validation report or None."""
    return st.session_state.get("etl_validation_report")


def set_analytics_results(results: dict[str, pd.DataFrame] | None, error_message: str | None = None) -> None:
    """Store outputs supplied by the existing descriptive analytics pipeline."""
    from sales_processing import SALES_RULE_VERSION
    st.session_state["_analytics_sales_rule_version"] = SALES_RULE_VERSION
    st.session_state["analytics_results"] = results
    st.session_state["analytics_dataset_id"] = st.session_state.get("active_dataset_id") if results is not None else None
    st.session_state["analytics_error_message"] = error_message


def get_analytics_results() -> dict[str, pd.DataFrame] | None:
    """Return descriptive analytics generated after the ETL handoff."""
    return st.session_state.get("analytics_results")


def has_valid_analytics_for_active_dataset() -> bool:
    """True only when analytics are both present and tied to the active authority."""
    active_dataset_id = st.session_state.get("active_dataset_id")
    results = st.session_state.get("analytics_results")
    if active_dataset_id is None or results is None or not isinstance(results, dict):
        return False
    if results.get("sales_summary") is None or getattr(results["sales_summary"], "empty", True):
        return False
    from sales_processing import SALES_RULE_VERSION
    return (st.session_state.get("analytics_dataset_id") == active_dataset_id
            and st.session_state.get("_analytics_sales_rule_version") == SALES_RULE_VERSION)


def has_valid_forecast_for_active_dataset() -> bool:
    """True only when forecast output is present and matches the active dataset."""
    active_dataset_id = st.session_state.get("active_dataset_id")
    results = st.session_state.get("forecast_results")
    if active_dataset_id is None or results is None or not isinstance(results, dict):
        return False
    if st.session_state.get("forecast_dataset_id") != active_dataset_id:
        return False
    if st.session_state.get("forecast_inventory_snapshot_id") != st.session_state.get("inventory_snapshot_id"):
        return False

    forecast = results.get("forecast_output")
    if forecast is not None and not getattr(forecast, "empty", True):
        return True

    for candidate_key in ("selection_status", "eligibility"):
        frame = results.get(candidate_key)
        if isinstance(frame, pd.DataFrame) and not getattr(frame, "empty", True):
            return True

    return False


def has_valid_prescriptive_for_active_dataset() -> bool:
    active_dataset_id = st.session_state.get("active_dataset_id")
    if active_dataset_id is None:
        return False
    if st.session_state.get("prescriptive_inventory_snapshot_id") != st.session_state.get("inventory_snapshot_id"):
        return False
    return (
        st.session_state.get("prescriptive_dataset_id") == active_dataset_id
        and all(isinstance(st.session_state.get(key), pd.DataFrame)
                for key in ("risk_results", "mca_results", "recommendation_results"))
    )


def get_analytics_error_message() -> str | None:
    return st.session_state.get("analytics_error_message")


def set_forecast_results(results: dict[str, pd.DataFrame] | None, error_message: str | None = None) -> None:
    """Store outputs from the authoritative SKU forecasting pipeline."""
    from utils.recommendation_store import forecast_version
    st.session_state["_forecast_implementation_version"] = forecast_version() if results is not None else None
    st.session_state["forecast_results"] = results
    st.session_state["forecast_dataset_id"] = st.session_state.get("active_dataset_id") if results is not None else None
    st.session_state["forecast_error_message"] = error_message
    st.session_state["forecast_inventory_snapshot_id"] = (
        st.session_state.get("inventory_snapshot_id") if results is not None else None
    )


def get_forecast_results() -> dict[str, pd.DataFrame] | None:
    ensure_prescriptive_results_loaded()
    return st.session_state.get("forecast_results")


def get_forecast_error_message() -> str | None:
    return st.session_state.get("forecast_error_message")


def set_risk_results(results: pd.DataFrame | None) -> None:
    """Store the current upload's shared stock-risk output."""
    st.session_state["risk_results"] = results


def get_risk_results() -> pd.DataFrame | None:
    ensure_prescriptive_results_loaded()
    return st.session_state.get("risk_results")


def set_prescriptive_results(
    risk: pd.DataFrame | None,
    mca: pd.DataFrame | None,
    recommendations: pd.DataFrame | None,
    error_message: str | None = None,
    *,
    mca_audit: pd.DataFrame | None = None,
    mca_sensitivity: pd.DataFrame | None = None,
    expected_dependency_version: str | None = None,
) -> None:
    if error_message is None and all(isinstance(frame, pd.DataFrame) for frame in (risk, mca, recommendations)):
        owner = str(st.session_state.get("authenticated_username") or "").strip()
        dataset = st.session_state.get("active_dataset_id")
        snapshot = st.session_state.get("inventory_snapshot_id")
        if owner and dataset and snapshot:
            from utils.recommendation_store import dependency_version, save_bundle
            try:
                version = dependency_version()
                if expected_dependency_version is not None and version != expected_dependency_version:
                    raise ValueError("Return/refund evidence changed before recommendations could be saved.")
                # UI forecasting already requests retain_history=False. Preserve
                # explicitly supplied audit histories for callers of the full API.
                forecast_for_bundle = st.session_state.get("forecast_results")
                save_bundle(owner, dataset, snapshot, version, {
                    "risk_results": risk, "mca_results": mca, "mca_audit": mca_audit,
                    "recommendation_results": recommendations, "mca_sensitivity": mca_sensitivity,
                    "forecast_results": forecast_for_bundle,
                    "three_criterion_active": st.session_state.get("three_criterion_active", False),
                })
                st.session_state["_recommendation_scope"] = (owner, dataset, snapshot, version)
                st.session_state["recommendation_persistence_error"] = None
            except Exception as exc:
                message = f"Recommendation persistence failed: {exc}"
                st.session_state["recommendation_persistence_error"] = message
                st.session_state["prescriptive_error_message"] = message
                raise RuntimeError(message) from exc
    st.session_state["mca_sensitivity"] = mca_sensitivity
    st.session_state["risk_results"] = risk
    st.session_state["mca_results"] = mca
    st.session_state["mca_audit"] = mca_audit
    st.session_state["recommendation_results"] = recommendations
    st.session_state["prescriptive_error_message"] = error_message
    st.session_state["prescriptive_dataset_id"] = (
        st.session_state.get("active_dataset_id")
        if risk is not None and mca is not None and recommendations is not None
        else None
    )
    st.session_state["prescriptive_inventory_snapshot_id"] = (
        st.session_state.get("inventory_snapshot_id")
        if risk is not None and mca is not None and recommendations is not None
        else None
    )


def get_mca_results() -> pd.DataFrame | None:
    ensure_prescriptive_results_loaded()
    return st.session_state.get("mca_results")


def get_mca_audit() -> pd.DataFrame | None:
    ensure_prescriptive_results_loaded()
    return st.session_state.get("mca_audit")


def get_recommendation_results() -> pd.DataFrame | None:
    ensure_prescriptive_results_loaded()
    return st.session_state.get("recommendation_results")


def get_prescriptive_error_message() -> str | None:
    return st.session_state.get("prescriptive_error_message")


def set_inventory_results(
    data: pd.DataFrame,
    crosswalk: pd.DataFrame,
    validation: dict,
    *,
    snapshot_metadata: dict | None = None,
) -> None:
    snapshot_id = snapshot_metadata.get("snapshot_id") if snapshot_metadata else None
    if snapshot_id != st.session_state.get("inventory_snapshot_id"):
        clear_stock_derived_results()
    st.session_state["inventory_data"] = data
    st.session_state["inventory_crosswalk"] = crosswalk
    st.session_state["inventory_validation"] = validation
    st.session_state["inventory_snapshot_metadata"] = snapshot_metadata
    st.session_state["inventory_snapshot_id"] = snapshot_id
    if snapshot_metadata:
        scope = (
            snapshot_metadata.get("owner_username"),
            snapshot_metadata.get("dataset_id"),
        )
        st.session_state["_inventory_metadata_scope"] = scope
        st.session_state["_inventory_payload_scope"] = scope
    else:
        st.session_state["_inventory_payload_scope"] = None


def _restore_persisted_inventory(*, load_payload: bool) -> dict | None:
    """Restore only the requested data, once per authenticated dataset scope."""
    restore_runtime_authority()
    username = str(st.session_state.get("authenticated_username") or "").strip()
    dataset_id = str(st.session_state.get("active_dataset_id") or "").strip()
    if not username or not dataset_id:
        return None
    scope = (username, dataset_id)
    if st.session_state.get("_inventory_metadata_scope") != scope:
        from utils.inventory_store import load_active_inventory_metadata

        try:
            metadata = load_active_inventory_metadata(username, dataset_id)
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Could not load saved stock snapshot metadata")
            metadata = None
        previous_payload_scope = st.session_state.get("_inventory_payload_scope")
        if previous_payload_scope is not None and previous_payload_scope != scope:
            st.session_state["inventory_data"] = None
            st.session_state["inventory_crosswalk"] = None
            st.session_state["inventory_validation"] = None
        previous_snapshot_id = st.session_state.get("inventory_snapshot_id")
        if metadata is not None:
            metadata = dict(metadata)
        st.session_state["inventory_snapshot_metadata"] = metadata
        st.session_state["inventory_snapshot_id"] = metadata.get("snapshot_id") if metadata else None
        st.session_state["_inventory_metadata_scope"] = scope
        if metadata and metadata.get("snapshot_id") != previous_snapshot_id:
            clear_stock_derived_results()
            st.session_state["forecast_error_message"] = (
                "Validated stock inventory was restored. Dependent forecasts are pending refresh."
            )
            st.session_state["prescriptive_error_message"] = (
                "Validated stock inventory was restored. Risk, MCA, and replenishment outputs are pending refresh."
            )

    metadata = st.session_state.get("inventory_snapshot_metadata")
    if load_payload and metadata is not None and st.session_state.get("_inventory_payload_scope") != scope:
        from utils.inventory_store import load_active_inventory_snapshot

        try:
            snapshot = load_active_inventory_snapshot(username, dataset_id)
            if snapshot is not None:
                st.session_state["inventory_data"] = snapshot["inventory"]
                st.session_state["inventory_crosswalk"] = snapshot["crosswalk"]
                st.session_state["inventory_validation"] = snapshot["validation"]
                restored_metadata = dict(snapshot["metadata"])
                st.session_state["inventory_snapshot_metadata"] = restored_metadata
                st.session_state["inventory_snapshot_id"] = snapshot["metadata"]["snapshot_id"]
            st.session_state["_inventory_payload_scope"] = scope
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Could not restore saved stock inventory records")
            st.session_state["_inventory_payload_scope"] = scope
    return st.session_state.get("inventory_snapshot_metadata")


def get_inventory_snapshot_metadata() -> dict | None:
    metadata = _restore_persisted_inventory(load_payload=False)
    if metadata is not None:
        return metadata
    validation = st.session_state.get("inventory_validation")
    if validation and validation.get("valid"):
        return {
            "snapshot_id": st.session_state.get("inventory_snapshot_id"),
            "stock_as_of": validation.get("stock_as_of"),
            "validation_status": "validated",
            "downstream_status": "ready",
            "inventory_rows": validation.get("row_count"),
            "stock_definition_status": validation.get("stock_definition_status"),
            "source": "Current session",
        }
    return None


def update_inventory_downstream_status(status: str) -> None:
    metadata = st.session_state.get("inventory_snapshot_metadata")
    if not metadata or not metadata.get("snapshot_id"):
        return
    username = str(st.session_state.get("authenticated_username") or "").strip()
    dataset_id = str(st.session_state.get("active_dataset_id") or "").strip()
    from utils.inventory_store import update_active_inventory_downstream_status

    update_active_inventory_downstream_status(
        username, dataset_id, metadata["snapshot_id"], status
    )
    updated = dict(metadata)
    updated["downstream_status"] = status
    st.session_state["inventory_snapshot_metadata"] = updated


def get_inventory_data() -> pd.DataFrame | None:
    _restore_persisted_inventory(load_payload=True)
    return st.session_state.get("inventory_data")


def get_inventory_crosswalk() -> pd.DataFrame | None:
    _restore_persisted_inventory(load_payload=True)
    return st.session_state.get("inventory_crosswalk")


def get_inventory_validation() -> dict | None:
    _restore_persisted_inventory(load_payload=True)
    return st.session_state.get("inventory_validation")


def set_stock_upload_feedback(
    level: str | None,
    message: str | None = None,
    details: tuple[str, ...] = (),
) -> None:
    """Store a concise, rendered-on-next-run stock workflow outcome."""
    if level is None:
        st.session_state["stock_upload_feedback"] = None
        return
    st.session_state["stock_upload_feedback"] = {
        "level": level,
        "message": message or "",
        "details": tuple(details),
    }


def get_stock_upload_feedback() -> dict[str, Any] | None:
    return st.session_state.get("stock_upload_feedback")


def clear_stock_derived_results(*, preserve_forecast: bool = False) -> None:
    """Invalidate decisions and, for stock/sales changes, the forecast as well."""
    st.session_state.pop("_recommendation_scope", None)
    st.session_state.pop("_persisted_stock_prescriptive_attempted_id", None)
    if not preserve_forecast:
        for key in ("_sf_active_forecast_view", "_sf_prior_week", "_sf_input_scope", "_sf_input_revision", "_sf_failed_request", "sf_active_historical_cutoff", "sf_pending_filter_updates"):
            st.session_state.pop(key, None)
        st.session_state.pop("_persisted_stock_forecast_attempted_id", None)
        st.session_state["forecast_results"] = None
        st.session_state["forecast_dataset_id"] = None
        st.session_state["forecast_error_message"] = None
        st.session_state["forecast_inventory_snapshot_id"] = None
    st.session_state["risk_results"] = None
    st.session_state["mca_results"] = None
    st.session_state["mca_audit"] = None
    st.session_state["recommendation_results"] = None
    st.session_state["prescriptive_error_message"] = None
    st.session_state["mca_sensitivity"] = None
    st.session_state["prescriptive_inventory_snapshot_id"] = None
    st.session_state.pop("prescriptive_dataset_id", None)


def clear_stock_dependent_results() -> None:
    """Invalidate stock-mapped forecasts, risk, MCA, and recommendations."""
    st.session_state["inventory_data"] = None
    st.session_state["inventory_crosswalk"] = None
    st.session_state["inventory_validation"] = None
    st.session_state["inventory_snapshot_metadata"] = None
    st.session_state.pop("inventory_snapshot_id", None)
    st.session_state.pop("_inventory_metadata_scope", None)
    st.session_state.pop("_inventory_payload_scope", None)
    st.session_state.pop("forecast_inventory_snapshot_id", None)
    st.session_state.pop("prescriptive_inventory_snapshot_id", None)
    st.session_state["stock_upload_feedback"] = None
    clear_stock_derived_results()


def ensure_prescriptive_results_loaded() -> str:
    """Load exact active inputs and return ready, pending, failed or unavailable.

    Missing bundles are deliberately not cached: another accepted processing run
    may publish results for this scope while the dashboard session stays open.
    This function never runs forecasting, MCA or replenishment calculations.
    """
    # Fast reruns can overlap while a large bundle is being decoded. Keep the
    # scope check and session publication together so the next run can reuse it.
    with _stock_bundle_restore_lock:
        return _restore_prescriptive_results()


def _restore_prescriptive_results() -> str:
    metadata = _restore_persisted_inventory(load_payload=False)
    owner = str(st.session_state.get("authenticated_username") or "").strip()
    dataset = st.session_state.get("active_dataset_id")
    if owner and dataset:
        # Recheck the small authority record so another session's replacement
        # cannot leave the current page displaying the previous snapshot.
        from utils.inventory_store import load_active_inventory_metadata
        try:
            active = load_active_inventory_metadata(owner, dataset)
        except Exception as exc:
            clear_stock_derived_results()
            st.session_state["prescriptive_error_message"] = f"Saved recommendations could not be restored: {exc}"
            return "failed"
        if (active or {}).get("snapshot_id") != (metadata or {}).get("snapshot_id"):
            clear_stock_derived_results()
            st.session_state["inventory_snapshot_metadata"] = active
            st.session_state["inventory_snapshot_id"] = (active or {}).get("snapshot_id")
            st.session_state["_inventory_payload_scope"] = None
        metadata = active
    if not metadata:
        if st.session_state.get("_using_bundled_baseline") and has_valid_prescriptive_for_active_dataset():
            st.session_state["prescriptive_error_message"] = None
            return "ready"
        if st.session_state.get("_recommendation_scope") is not None:
            clear_stock_derived_results()
        st.session_state["prescriptive_error_message"] = "No validated stock snapshot is available for the current dataset."
        return "unavailable"
    snapshot = metadata.get("snapshot_id")
    if not owner or not dataset or not snapshot:
        return "unavailable"
    from utils.recommendation_store import dependency_version, forecast_version, load_bundle
    try:
        scope = (owner, dataset, snapshot, dependency_version())
        same_version = st.session_state.get("_stock_output_dependency_version") == scope[3]
        st.session_state["_stock_output_dependency_version"] = scope[3]
        if (
            st.session_state.get("_recommendation_scope") == scope
            and has_valid_prescriptive_for_active_dataset()
        ):
            return "ready"
        # A freshly calculated forecast can exist before a complete bundle.
        # Do not erase it when a getter checks for saved recommendations.
        implementation = forecast_version()
        preserve_forecast = (
            has_valid_forecast_for_active_dataset()
            and st.session_state.get("_forecast_implementation_version") == implementation
        )
        forecast_error = st.session_state.get("forecast_error_message") if same_version else None
        prescriptive_error = st.session_state.get("prescriptive_error_message") if same_version else None
        clear_stock_derived_results(preserve_forecast=preserve_forecast)
        outputs = load_bundle(*scope)
        if outputs is not None:
            # A different browser session can accept stock or refund evidence
            # while pandas is decoding. Check the authorities again before use.
            if (st.session_state.get("active_dataset_id") != dataset
                    or st.session_state.get("authenticated_username") != owner):
                return "pending"
            latest_inventory = load_active_inventory_metadata(owner, dataset)
            latest_snapshot = (latest_inventory or {}).get("snapshot_id")
            latest_version = dependency_version()
            if latest_snapshot != snapshot or latest_version != scope[3]:
                if latest_snapshot != snapshot:
                    clear_stock_derived_results()
                    st.session_state.pop("_inventory_payload_scope", None)
                    st.session_state["inventory_snapshot_metadata"] = latest_inventory
                    st.session_state["inventory_snapshot_id"] = latest_snapshot
                st.session_state["_stock_output_dependency_version"] = latest_version
                st.session_state["prescriptive_error_message"] = (
                    "Inputs changed during restoration. Priority recommendations are pending generation."
                )
                return "pending"
            st.session_state.update(outputs)
            st.session_state["prescriptive_dataset_id"] = dataset
            st.session_state["prescriptive_inventory_snapshot_id"] = snapshot
            st.session_state["forecast_dataset_id"] = dataset
            st.session_state["forecast_inventory_snapshot_id"] = snapshot
            st.session_state["_forecast_implementation_version"] = implementation
            st.session_state["prescriptive_error_message"] = None
        else:
            st.session_state["forecast_error_message"] = forecast_error
            st.session_state["prescriptive_error_message"] = prescriptive_error or (
                "Priority Recommendations are pending generation for the current dataset.")
        restored_metadata = dict(metadata)
        failed = metadata.get("downstream_status") == "failed" and same_version
        restored_metadata["downstream_status"] = "ready" if outputs is not None else "failed" if failed else "pending"
        st.session_state["inventory_snapshot_metadata"] = restored_metadata
        if outputs is not None:
            st.session_state["_recommendation_scope"] = scope
            return "ready"
        return "failed" if restored_metadata["downstream_status"] == "failed" else "pending"
    except Exception as exc:
        clear_stock_derived_results()
        st.session_state["prescriptive_error_message"] = f"Saved recommendations could not be restored: {exc}"
        return "failed"
