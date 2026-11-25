"""Durable recommendation lifecycle, isolation and failed publication regressions."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
import sqlite3
from threading import Event

import pandas as pd
import pytest

from utils import inventory_store, recommendation_store as store, state


@pytest.fixture
def backend(tmp_path, monkeypatch):
    db = tmp_path / "operational.db"

    def snapshot():
        return inventory_store.save_active_inventory_snapshot(
            owner_username="owner", dataset_id="dataset-v1", filename="stock.xlsx",
            stock_as_of=date(2026, 11, 10), uploaded_at="2026-11-10T00:00:00Z",
            validated_at="2026-11-10T00:01:00Z",
            inventory=pd.DataFrame({"SKU": ["00042"], "Stock": [4]}),
            crosswalk=pd.DataFrame({"SKU": ["00042"]}),
            validation={"valid": True, "row_checks": pd.DataFrame({"valid": [True]})}, db_path=db)

    metadata = snapshot()
    save, load = store.save_bundle, store.load_bundle
    monkeypatch.setattr(store, "save_bundle", lambda *args: save(*args, db_path=db))
    monkeypatch.setattr(store, "load_bundle", lambda *args: load(*args, db_path=db))
    monkeypatch.setattr(store, "dependency_version", lambda: "config-and-evidence-v1")
    monkeypatch.setattr(state, "restore_runtime_authority", lambda: None)
    metadata_load = inventory_store.load_active_inventory_metadata
    monkeypatch.setattr(inventory_store, "load_active_inventory_metadata",
                        lambda *args, **kwargs: metadata_load(*args, db_path=db))
    values = {}
    monkeypatch.setattr(state.st, "session_state", values)

    def login(owner="owner", dataset="dataset-v1"):
        state.reset_application_session()
        values.update(authenticated=True, authenticated_username=owner, active_dataset_id=dataset,
                      prepared_transactions=pd.DataFrame({"test": [1]}))
        state.get_inventory_snapshot_metadata()

    login()
    return db, metadata, snapshot, values, login


def outputs():
    frame = pd.DataFrame({"SKU": pd.Series(["00042"], dtype="string"),
                          "Priority Score": [0.875], "Rank": pd.Series([1], dtype="Int64"),
                          "Reason": ["Existing calculated reason"],
                          "Stock-Out Risk": ["High"], "Recommended Quantity": [7.5]})
    return {"risk_results": frame.copy(), "mca_results": frame.copy(),
            "recommendation_results": frame.copy(), "mca_audit": frame.copy(),
            "mca_sensitivity": frame.copy(), "forecast_results": {"forecast_output": frame.copy()}}


def publish(bundle):
    state.set_forecast_results(bundle["forecast_results"])
    state.set_prescriptive_results(bundle["risk_results"], bundle["mca_results"],
        bundle["recommendation_results"], mca_audit=bundle["mca_audit"],
        mca_sensitivity=bundle["mca_sensitivity"])


def test_refresh_navigation_logout_restore_without_recalculation(backend, monkeypatch):
    db, metadata, _, values, login = backend
    bundle = outputs()
    publish(bundle)
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT status, generated_at FROM recommendation_bundles").fetchone()[0] == "complete"
    for _ in range(3):  # Fresh browser session and logout/login use the same restore path.
        login()
        def unexpected(*args, **kwargs):
            pytest.fail("Ordinary navigation must not calculate forecasts or MCA")
        monkeypatch.setattr(state, "_ensure_persisted_stock_outputs", unexpected)
        monkeypatch.setattr(state, "run_active_forecasting_pipeline", unexpected)
        monkeypatch.setattr(state, "_ensure_default_prescriptive_outputs", unexpected)
        state.ensure_derived_outputs_for_active_dataset(include_analytics=False, include_forecast=False)
        for getter, key in ((state.get_recommendation_results, "recommendation_results"),
                            (state.get_mca_results, "mca_results"), (state.get_mca_audit, "mca_audit"),
                            (state.get_risk_results, "risk_results")):
            pd.testing.assert_frame_equal(getter(), bundle[key])
        pd.testing.assert_frame_equal(state.get_forecast_results()["forecast_output"],
                                      bundle["forecast_results"]["forecast_output"])
        pd.testing.assert_frame_equal(values["mca_sensitivity"], bundle["mca_sensitivity"])
        assert state.has_valid_prescriptive_for_active_dataset()
        assert values["prescriptive_inventory_snapshot_id"] == metadata["snapshot_id"]


def test_bundle_round_trips_chunked_forecast_history(backend, monkeypatch):
    _, _, _, _, login = backend
    monkeypatch.setattr(store, "_FRAME_CHUNK_ROWS", 2)
    bundle = outputs()
    frame = pd.DataFrame({
        "SKU": pd.Series(["001", "002", "003"], dtype="string"),
        "Demand": pd.Series([1, None, 3], dtype="Int64"),
        # The existing JSON-table reader restores timestamps at ns resolution.
        "Time": pd.to_datetime(["2026-04-01", "2026-04-02", "2026-04-03"]).astype("datetime64[ns]"),
    }).set_index(pd.Index([3, 8, 11], name="source_row"))
    bundle["forecast_results"]["sku_dataset"] = frame
    publish(bundle)
    login()
    pd.testing.assert_frame_equal(state.get_forecast_results()["sku_dataset"], frame)


def test_overlapping_restores_share_the_published_bundle(backend, monkeypatch):
    _, _, _, _, login = backend
    publish(outputs())
    login()
    original_load = store.load_bundle
    started = Event()
    release = Event()
    second_started = Event()
    duplicate_decode = Event()
    calls = []

    def load(*args):
        calls.append(args)
        if len(calls) > 1:
            duplicate_decode.set()
        started.set()
        assert release.wait(5)
        return original_load(*args)

    def second_restore():
        second_started.set()
        return state.ensure_prescriptive_results_loaded()

    monkeypatch.setattr(store, "load_bundle", load)
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(state.ensure_prescriptive_results_loaded)
        try:
            assert started.wait(5)
            second = executor.submit(second_restore)
            assert second_started.wait(5)
            assert not duplicate_decode.wait(0.2)
        finally:
            release.set()
        assert first.result(timeout=5) == second.result(timeout=5) == "ready"
    assert len(calls) == 1


def test_stock_replacement_and_new_generation(backend):
    db, first, snapshot, values, login = backend
    publish(outputs())
    second = snapshot()
    login()
    assert state.get_recommendation_results() is None
    assert "pending generation" in state.get_prescriptive_error_message()
    changed = outputs()
    changed["recommendation_results"]["Recommended Quantity"] = 12.0
    publish(changed)
    login()
    pd.testing.assert_frame_equal(state.get_recommendation_results(), changed["recommendation_results"])
    assert first["snapshot_id"] != second["snapshot_id"]
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM recommendation_bundles").fetchone()[0] == 2


def test_restock_first_reuses_forecast_when_refund_evidence_changes(backend, monkeypatch):
    _, metadata, _, _, _ = backend
    state.set_inventory_results(pd.DataFrame({"SKU": ["00042"]}), pd.DataFrame({"SKU": ["00042"]}),
                                {"valid": True}, snapshot_metadata=metadata)
    state.set_analytics_results({"sales_summary": pd.DataFrame({"units": [1]})})
    calls = []
    inputs = outputs()

    def mapping(*_args, **_kwargs):
        calls.append("mapping")
        return pd.DataFrame({"SKU": ["00042"]}), pd.DataFrame()

    def forecast(*_args, **_kwargs):
        calls.append("forecast")
        return dict(inputs["forecast_results"])

    def decide(_transactions, _analytics, forecast_results, *_args, **_kwargs):
        calls.append("decisions")
        assert not forecast_results["forecast_output"].empty
        return dict(inputs, mca_results=inputs["mca_results"].iloc[:0])

    monkeypatch.setattr("prescriptive_pipeline.build_sku_mapping_from_stock_upload", mapping)
    monkeypatch.setattr("forecasting_pipeline.run_forecasting_pipeline", forecast)
    monkeypatch.setattr("mca_refresh.refresh_connected", decide)
    monkeypatch.setattr(inventory_store, "update_active_inventory_downstream_status", lambda *_args: None)

    for _ in range(2):
        state.ensure_derived_outputs_for_active_dataset(include_forecast=False, include_prescriptive=True)
    assert calls == ["mapping", "forecast", "decisions"]
    assert state.get_mca_results().empty

    monkeypatch.setattr(store, "dependency_version", lambda: "new-evidence")
    state.ensure_derived_outputs_for_active_dataset(include_forecast=False, include_prescriptive=True)
    assert calls == ["mapping", "forecast", "decisions", "decisions"]


def test_evidence_change_during_calculation_does_not_publish_stale_decisions(backend, monkeypatch):
    db, _, _, _, _ = backend
    result = outputs()
    monkeypatch.setattr(store, "dependency_version", lambda: "updated-evidence")
    with pytest.raises(RuntimeError, match="evidence changed"):
        state.set_prescriptive_results(
            result["risk_results"], result["mca_results"], result["recommendation_results"],
            expected_dependency_version="evidence-used-by-calculation",
        )
    with sqlite3.connect(db) as conn:
        assert not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name='recommendation_bundles'"
        ).fetchone()


@pytest.mark.parametrize("owner,dataset", [("other", "dataset-v1"), ("owner", "dataset-v2")])
def test_scope_isolation(backend, owner, dataset):
    _, metadata, _, _, login = backend
    publish(outputs())
    assert store.load_bundle(owner, dataset, metadata["snapshot_id"], "config-and-evidence-v1") is None
    login(owner, dataset)
    assert state.get_recommendation_results() is None


def test_configuration_or_evidence_change_invalidates_live_and_saved_results(backend, monkeypatch):
    _, _, _, values, login = backend
    publish(outputs())
    monkeypatch.setattr(store, "dependency_version", lambda: "config-or-evidence-v2")
    assert state.get_recommendation_results() is None
    assert not state.has_valid_prescriptive_for_active_dataset()
    login()
    assert state.get_recommendation_results() is None


@pytest.mark.parametrize("changed_input", ["refund", "stock"])
def test_input_change_during_restore_keeps_prior_results_hidden(backend, monkeypatch, changed_input):
    _, metadata, replace_stock, values, login = backend
    publish(outputs())
    login()
    load = store.load_bundle
    version = ["config-and-evidence-v1"]
    active_snapshot = [metadata["snapshot_id"]]

    def load_then_replace_input(*args):
        saved = load(*args)
        if changed_input == "refund":
            version[0] = "updated-evidence"
        else:
            active_snapshot[0] = replace_stock()["snapshot_id"]
        return saved

    monkeypatch.setattr(store, "dependency_version", lambda: version[0])
    monkeypatch.setattr(store, "load_bundle", load_then_replace_input)
    assert state.ensure_prescriptive_results_loaded() == "pending"
    assert values["mca_results"] is None
    assert values["recommendation_results"] is None
    assert values["inventory_snapshot_id"] == active_snapshot[0]
    assert values["_stock_output_dependency_version"] == version[0]
    assert not state.has_valid_prescriptive_for_active_dataset()


def test_failed_atomic_write_reports_error_and_preserves_previous_bundle_and_stock(backend):
    db, metadata, _, values, login = backend
    original = outputs()
    publish(original)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TRIGGER reject_bundle BEFORE INSERT ON recommendation_bundles "
                     "BEGIN SELECT RAISE(ABORT, 'simulated database write failure'); END")
    with pytest.raises(RuntimeError, match="Recommendation persistence failed"):
        publish(outputs())
    assert "simulated database write failure" in values["prescriptive_error_message"]
    assert inventory_store.load_active_inventory_metadata("owner", "dataset-v1", db_path=db)["snapshot_id"] == metadata["snapshot_id"]
    login()
    pd.testing.assert_frame_equal(state.get_recommendation_results(), original["recommendation_results"])


def test_incomplete_results_not_published(backend):
    _, metadata, _, _, _ = backend
    with pytest.raises(ValueError, match="Incomplete"):
        store.save_bundle("owner", "dataset-v1", metadata["snapshot_id"], "v1", {})


def test_another_session_replaces_stock(backend):
    _, _, snapshot, _, _ = backend
    publish(outputs())
    snapshot()
    assert state.get_recommendation_results() is None
    assert not state.has_valid_prescriptive_for_active_dataset()


def test_real_priority_page_renders_saved_table_after_fresh_session(backend, monkeypatch):
    from streamlit.testing.v1 import AppTest
    from test_backend_refinement import covered_inputs
    from prescriptive_pipeline import run_prescriptive_pipeline
    import utils.components as components

    _, _, _, values, login = backend
    root = Path(__file__).resolve().parents[1]
    txns, analytics, forecasts, stock, coverage, refund = covered_inputs()
    # Exercise the real page and persistence with computed, isolated test inputs.
    bundle = run_prescriptive_pipeline(txns, analytics, forecasts, stock,
        as_of="2026-09-28", mca_coverage=coverage, mca_return_snapshot=refund)
    expected_count = len(bundle["mca_results"])
    assert expected_count > 0
    bundle["forecast_results"] = forecasts
    publish(bundle)
    login()
    values.update(data_status=state.DataStatus.DATA_READY.value, prepared_transactions=txns,
                  analytics_results=analytics, analytics_dataset_id="dataset-v1")
    # AppTest supplies its own session state; restore the backend into that fresh state.
    monkeypatch.undo()
    from functools import partial
    db = backend[0]
    monkeypatch.setattr(store, "load_bundle", partial(store.load_bundle, db_path=db))
    monkeypatch.setattr(store, "dependency_version", lambda: "config-and-evidence-v1")
    monkeypatch.setattr(inventory_store, "load_active_inventory_metadata",
                        partial(inventory_store.load_active_inventory_metadata, db_path=db))
    monkeypatch.setattr(state, "restore_runtime_authority", lambda: None)
    monkeypatch.setattr(components, "guard_protected_page", lambda: None)
    app = AppTest.from_file(root / "pages" / "product_prioritization.py", default_timeout=30)
    for key, value in values.items():
        app.session_state[key] = value
    app.run()
    assert not app.exception
    html = " ".join(m.value for m in app.markdown)
    assert "Product Ranking" in html and f'<strong>Products Reviewed</strong><b>{expected_count:,}</b>' in html
    assert any(b.label == "Download MCA rankings" for b in app.get("download_button"))
    pd.testing.assert_frame_equal(app.session_state["mca_results"], bundle["mca_results"])
    pd.testing.assert_frame_equal(app.session_state["recommendation_results"], bundle["recommendation_results"])
    app.run()
    assert not app.exception


def test_dependency_fingerprint_tracks_return_evidence_and_coverage(monkeypatch):
    import return_refund_store
    frame = pd.DataFrame({"Return ID": ["r1"], "Quantity": [1]})
    coverage = {"export_end": "2026-11-10"}
    monkeypatch.setattr(return_refund_store, "load_evidence", lambda _: (frame, coverage))
    first = store.dependency_version()
    frame.loc[0, "Quantity"] = 2
    second = store.dependency_version()
    assert first != second
    coverage["export_end"] = "2026-11-11"
    assert second != store.dependency_version()


def test_pending_restore_rechecks_backend_after_another_session_publishes(backend):
    _, metadata, _, _, _ = backend
    assert state.ensure_prescriptive_results_loaded() == "pending"
    # A different processing session writes the backend without touching this session.
    store.save_bundle("owner", "dataset-v1", metadata["snapshot_id"],
                      "config-and-evidence-v1", outputs())
    assert state.ensure_prescriptive_results_loaded() == "ready"
    pd.testing.assert_frame_equal(state.get_recommendation_results(), outputs()["recommendation_results"])


def test_dashboard_restores_directly_across_refresh_login_and_stock_replacement(backend, monkeypatch):
    from functools import partial
    from streamlit.testing.v1 import AppTest
    from test_downstream_page_rendering import _populated_session
    import forecasting_pipeline
    import prescriptive_pipeline
    import mca_refresh
    import utils.components as components

    db, metadata, snapshot, _, _ = backend
    seed = _populated_session()
    bundle = {key: seed[key] for key in
              ("risk_results", "mca_results", "recommendation_results", "forecast_results")}
    bundle["recommendation_results"]["Recommendation"] = "Replenish to target"
    bundle["recommendation_results"]["Recommendation Priority"] = "High"
    bundle["recommendation_results"]["Explanation"] = "Persisted calculation explanation"
    bundle["recommendation_results"]["Priority Rank"] = 1
    bundle["recommendation_results"]["SKU Priority Score"] = 0.8
    store.save_bundle("owner", "dataset-v1", metadata["snapshot_id"], "config-and-evidence-v1", bundle)
    # Use real Streamlit session objects rather than the state fixture's dictionary.
    monkeypatch.undo()
    monkeypatch.setattr(store, "load_bundle", partial(store.load_bundle, db_path=db))
    monkeypatch.setattr(store, "dependency_version", lambda: "config-and-evidence-v1")
    monkeypatch.setattr(inventory_store, "load_active_inventory_metadata",
                        partial(inventory_store.load_active_inventory_metadata, db_path=db))
    monkeypatch.setattr(inventory_store, "load_active_inventory_snapshot",
                        partial(inventory_store.load_active_inventory_snapshot, db_path=db))

    def restore_runtime():
        # Only identity and transactions are restored; no analytical session outputs.
        state.st.session_state.update(active_dataset_id="dataset-v1",
            prepared_transactions=seed["prepared_transactions"], data_status=state.DataStatus.DATA_READY.value)

    monkeypatch.setattr(state, "restore_runtime_authority", restore_runtime)
    monkeypatch.setattr(components, "guard_protected_page", lambda: state.initialize_app_state())
    # This fixture loads a page without app.py and its registered navigation routes.
    monkeypatch.setattr(state.st, "page_link", lambda *args, **kwargs: None)

    def forbidden(*args, **kwargs):
        pytest.fail("Refreshing or navigating must restore saved outputs without recalculation")

    monkeypatch.setattr(forecasting_pipeline, "run_forecasting_pipeline", forbidden)
    monkeypatch.setattr(prescriptive_pipeline, "run_prescriptive_pipeline", forbidden)
    monkeypatch.setattr(mca_refresh, "refresh_connected", forbidden)
    monkeypatch.setattr(state, "_ensure_default_prescriptive_outputs", forbidden)
    root = Path(__file__).resolve().parents[1]

    def fresh(page="dashboard.py"):
        app = AppTest.from_file(root / "pages" / page, default_timeout=30)
        app.session_state["authenticated"] = True
        app.session_state["authenticated_username"] = "owner"
        # Descriptive fixtures isolate this regression from chart calculation.
        app.session_state["analytics_results"] = seed["analytics_results"]
        app.session_state["analytics_dataset_id"] = "dataset-v1"
        return app.run()

    def priority_html(app):
        assert not app.exception
        return next((m.value for m in app.markdown if '<section class="priority-list"' in m.value), None)

    # Dashboard is the first page executed: Replenishment has never been opened.
    app = fresh()
    original = priority_html(app)
    assert original and "Product 1" in original and "2 units" in original
    pd.testing.assert_frame_equal(app.session_state["recommendation_results"], bundle["recommendation_results"])
    for _ in range(3):
        assert priority_html(fresh()) == original  # Browser refresh / direct login.
    app.run()
    assert priority_html(app) == original

    replenishment = fresh("replenishment_recommendations.py")
    assert not replenishment.exception
    pd.testing.assert_frame_equal(replenishment.session_state["recommendation_results"], bundle["recommendation_results"])
    assert priority_html(fresh()) == original

    replacement = snapshot()
    stale = fresh()
    assert priority_html(stale) is None
    assert any("pending generation" in m.value for m in stale.markdown)
    updated = dict(bundle)
    updated["recommendation_results"] = bundle["recommendation_results"].copy()
    updated["recommendation_results"]["Recommended Quantity"] = 3
    store.save_bundle("owner", "dataset-v1", replacement["snapshot_id"],
                      "config-and-evidence-v1", updated, db_path=db)
    regenerated = priority_html(fresh())
    assert regenerated and "3 units" in regenerated
    assert priority_html(fresh()) == regenerated
