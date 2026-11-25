"""Reactive return/refund confirmation and validation-entry regression checks."""
import ast
from datetime import date
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from streamlit.testing.v1 import AppTest


def _app():
    source = (Path(__file__).resolve().parents[1] / "pages/data_upload.py").read_text(encoding="utf-8")
    render = next(node for node in ast.parse(source).body
                  if isinstance(node, ast.FunctionDef) and node.name == "render_return_refund_upload")
    harness = '''
import hashlib
from inspect import signature
import logging
from datetime import date, datetime, timezone
import pandas as pd
import streamlit as st
from utils.stock_diagnostics import stock_stage
LOGGER = logging.getLogger(__name__)
class Upload:
    @property
    def name(self): return st.session_state.get("test_filename", "returns.csv")
    @property
    def size(self): return len(self.getvalue())
    def getvalue(self):
        content = st.session_state.get("test_content", "product_key\\np1\\n")
        return content.encode() if isinstance(content, str) else content
def get_prepared_transactions():
    return pd.DataFrame({"Order ID": ["o1"]}) if st.session_state.get("test_dependencies", True) else None
def get_inventory_crosswalk():
    return pd.DataFrame({"SKU": ["s1"]}) if st.session_state.get("test_stock", True) else pd.DataFrame()
def get_inventory_snapshot_metadata():
    return {"validation_status": "validated"} if st.session_state.get("test_stock", True) else None
def get_forecast_results(): return {"forecast_output": pd.DataFrame({"SKU": ["s1"]})}
def _transaction_date_bounds(_): return date(2026, 1, 1), date(2026, 1, 31)
def ensure_derived_outputs_for_active_dataset(**kwargs):
    raise AssertionError("Refund validation must not run stock-linked calculations")
def current_clear_stock_results(*, preserve_forecast):
    if st.session_state.get("test_session_refresh_failure"):
        raise RuntimeError("session refresh failed")
    st.session_state["test_cleared"] = preserve_forecast
def old_clear_stock_results():
    raise AssertionError("A stale state helper must be rejected before saving")
clear_stock_derived_results = (old_clear_stock_results if st.session_state.get("test_stale_state")
                               else current_clear_stock_results)
def save_return_evidence(*args, **kwargs):
    st.session_state["test_validation_runs"] = st.session_state.get("test_validation_runs", 0) + 1
    return {key: pd.DataFrame() for key in ("risk_results", "mca_results", "recommendation_results", "mca_audit", "mca_sensitivity")}
'''
    harness += ast.unparse(render)
    harness += '\nrender_return_refund_upload(Upload() if st.session_state.get("test_has_file", True) else None, st.session_state.get("test_process_requested", False))'
    return AppTest.from_string(harness, default_timeout=30)


def _button(app):
    return next(button for button in app.button if button.key == "validate_return_refund")


def _confirm(app):
    app.checkbox[0].check().run()
    assert not app.exception


def test_confirmation_gates_button_immediately_and_survives_reruns():
    app = _app().run()
    assert not app.exception and _button(app).disabled and not app.error
    _confirm(app)
    assert not _button(app).disabled
    app.run()
    assert not _button(app).disabled
    app.checkbox[0].uncheck().run()
    assert _button(app).disabled and not app.error
    assert "test_validation_runs" not in app.session_state


def test_file_and_prerequisites_gate_even_with_confirmation():
    app = _app()
    app.session_state["test_has_file"] = False
    app.run()
    _confirm(app)
    assert _button(app).disabled
    app.session_state["test_has_file"] = True
    app.session_state["test_dependencies"] = False
    app.run()
    _confirm(app)
    assert _button(app).disabled
    app.session_state["test_dependencies"] = True
    app.session_state["test_stock"] = False
    app.run()
    _confirm(app)
    assert not _button(app).disabled
    app.session_state["test_stock"] = True
    app.session_state["test_filename"] = "unsupported.txt"
    app.run()
    _confirm(app)
    assert _button(app).disabled
    app.session_state["test_filename"] = "returns.csv"
    app.session_state["test_content"] = ""
    app.run()
    _confirm(app)
    assert _button(app).disabled


def test_successful_validation_requires_reconfirmation_for_file_or_dates():
    app = _app().run()
    _confirm(app)
    _button(app).click().run()
    assert not app.exception and not app.error and app.success
    assert app.session_state["test_validation_runs"] == 1
    # Same filename and size, different contents must still reset confirmation.
    app.session_state["test_content"] = "product_key\np2\n"
    app.run()
    assert not app.checkbox[0].value and _button(app).disabled
    _confirm(app)
    app.date_input[0].set_value(date(2026, 1, 2)).run()
    assert not app.checkbox[0].value and _button(app).disabled
    _confirm(app)
    assert not _button(app).disabled
    app.date_input[1].set_value(date(2025, 12, 31)).run()
    _confirm(app)
    assert _button(app).disabled and not app.error
    assert app.session_state["test_validation_runs"] == 1


def test_process_dataset_route_does_not_bypass_unchecked_confirmation():
    app = _app()
    app.session_state["test_process_requested"] = True
    app.run()
    assert not app.exception and not app.error and _button(app).disabled
    assert "test_validation_runs" not in app.session_state


@pytest.mark.parametrize("zipped", [False, True])
def test_git_lfs_refund_pointer_explains_recovery_and_keeps_evidence(zipped):
    pointer = b"version https://git-lfs.github.com/spec/v1\noid sha256:" + b"0" * 64 + b"\nsize 1950874\n"
    app = _app()
    content = pointer
    if zipped:
        archive = BytesIO()
        with ZipFile(archive, "w") as zipped_file:
            zipped_file.writestr("prepared_return_refund_backend.csv", pointer)
        app.session_state["test_filename"] = "returns.zip"
        content = archive.getvalue()
    app.session_state["test_content"] = content
    app.run()
    _confirm(app)
    _button(app).click().run()
    assert not app.exception
    assert any("Git LFS pointer" in item.value and "git lfs pull" in item.value for item in app.error)
    assert "test_validation_runs" not in app.session_state


def test_persisted_coverage_dates_are_shown_after_new_session(monkeypatch):
    import pandas as pd
    coverage={'order_start':'2020-05-22','order_end':'2026-04-24',
              'request_start':'2020-05-01','request_end':'2026-04-24',
              'export_start':'2026-10-15','export_end':'2026-10-16'}
    monkeypatch.setattr('return_refund_store.load_upload_summary',lambda _: {
        'requests':0,'unresolved_lines':0,'counted_units':0,'coverage':coverage})
    monkeypatch.setattr('return_refund_store.load_request_review',lambda _:pd.DataFrame())
    app=_app().run()
    assert not app.exception
    for widget in app.date_input:
        field={'return_order_start':'order_start','return_order_end':'order_end',
               'return_request_start':'request_start','return_request_end':'request_end',
               'return_export_start':'export_start','return_export_end':'export_end'}[widget.key]
        assert widget.value==date.fromisoformat(coverage[field])
    assert not app.session_state['return_coverage_confirmed']


def test_refund_saved_without_waiting_for_forecasts_before_stock_is_validated():
    app = _app()
    app.session_state["test_stock"] = False
    app.run()
    _confirm(app)
    _button(app).click().run()
    assert not app.exception and not app.error
    assert app.session_state["test_validation_runs"] == 1
    assert "test_refresh_attempted" not in app.session_state
    assert any("validate stock inventory" in item.value.lower() for item in app.info)


def test_refund_after_stock_saves_without_running_forecasts_or_decisions():
    app = _app()
    app.run()
    _confirm(app)
    assert not _button(app).disabled
    _button(app).click().run()
    assert not app.exception and not app.error
    assert app.session_state["test_validation_runs"] == 1
    assert app.session_state["test_cleared"]
    assert any("validated and saved" in item.value for item in app.success)
    assert any("pending stock-linked outputs" in item.value for item in app.info)


@pytest.mark.parametrize("stock_ready", [False, True])
def test_old_state_signature_blocks_write_until_current_helper_is_loaded(stock_ready):
    app = _app()
    app.session_state["test_stock"] = stock_ready
    app.session_state["test_stale_state"] = True
    app.run()
    _confirm(app)
    _button(app).click().run()
    assert not app.exception
    assert "test_validation_runs" not in app.session_state
    assert any("running app modules are out of sync" in message.value for message in app.error)

    app.session_state["test_stale_state"] = False
    app.run()
    _button(app).click().run()
    assert not app.exception and not app.error
    assert app.session_state["test_validation_runs"] == 1
    assert app.session_state["test_cleared"] is True
    assert any("validated and saved" in message.value for message in app.success)


def test_post_save_refresh_error_reports_saved_evidence():
    app = _app()
    app.session_state["test_session_refresh_failure"] = True
    app.run()
    _confirm(app)
    _button(app).click().run()
    assert not app.exception and not app.error
    assert app.session_state["test_validation_runs"] == 1
    assert any("evidence was saved, but this session could not refresh" in message.value
               for message in app.warning)
