import pandas as pd
import pytest

import mca_refresh
import utils.state as state


@pytest.mark.parametrize("baseline,expected", [(True, 1), (False, 0)])
def test_authenticated_forecasts_use_only_verified_bundled_fallback(monkeypatch, baseline, expected):
    values = {"authenticated_username": "reviewer", "_using_bundled_baseline": baseline,
              "prepared_transactions": pd.DataFrame({"quantity": [1]})}
    monkeypatch.setattr(state.st, "session_state", values)
    monkeypatch.setattr(state, "restore_runtime_authority", lambda: None)
    monkeypatch.setattr(state, "_restore_persisted_inventory", lambda **kwargs: None)
    monkeypatch.setattr(state, "ensure_prescriptive_results_loaded", lambda: "unavailable")
    monkeypatch.setattr(state, "has_valid_forecast_for_active_dataset", lambda: False)
    calls = []
    monkeypatch.setattr(state, "run_active_forecasting_pipeline", lambda tx: calls.append(tx) or {})
    monkeypatch.setattr(state, "set_forecast_results", lambda result: None)
    state.ensure_derived_outputs_for_active_dataset(include_analytics=False)
    assert len(calls) == expected


def test_bundled_refunds_never_replace_uploaded_evidence(monkeypatch):
    monkeypatch.setattr(mca_refresh, "load_evidence", lambda path: object())
    assert mca_refresh.bundled_refund_inputs(using_bundled_baseline=True) == {}
    assert mca_refresh.bundled_refund_inputs(using_bundled_baseline=False) == {}


def test_bundled_refunds_use_documented_coverage(monkeypatch):
    monkeypatch.setattr(mca_refresh, "load_evidence", lambda path: None)
    result = mca_refresh.bundled_refund_inputs(using_bundled_baseline=True)
    assert len(result["snapshot"]) == 3705
    assert result["coverage"].established
    assert str(result["coverage"].order_end) == "2026-04-24"


def test_baseline_outputs_are_available_without_uploaded_stock_metadata(monkeypatch):
    monkeypatch.setattr(state.st, "session_state", {"_using_bundled_baseline": True})
    monkeypatch.setattr(state, "_restore_persisted_inventory", lambda **kwargs: None)
    monkeypatch.setattr(state, "has_valid_prescriptive_for_active_dataset", lambda: True)
    assert state.ensure_prescriptive_results_loaded() == "ready"


def test_generate_forecast_refreshes_connected_bundled_inputs(monkeypatch):
    from utils.forecast_view import regenerate_forecast
    monkeypatch.setattr(state.st, "session_state", {"_using_bundled_baseline": True})
    monkeypatch.setattr(state, "get_prepared_transactions", lambda: "baseline")
    monkeypatch.setattr(state, "get_inventory_crosswalk", lambda: None)
    monkeypatch.setattr(state, "get_inventory_snapshot_metadata", lambda: None)
    refreshed = []
    monkeypatch.setattr(state, "_ensure_default_prescriptive_outputs", refreshed.append)
    monkeypatch.setattr(state, "has_valid_prescriptive_for_active_dataset", lambda: True)
    monkeypatch.setattr(state, "get_forecast_results", lambda: {"updated": True})
    assert regenerate_forecast() == {"updated": True}
    assert refreshed == ["baseline"]
