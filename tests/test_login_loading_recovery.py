from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import pytest
from utils import account_store as accounts
from utils import loading_cache as cache


def test_analytics_cache_detects_middle_row_corrections_and_returns_copies(monkeypatch):
    calls = []
    def calculate(frame):
        calls.append(1)
        return {"total": pd.DataFrame({"value": [frame.value.sum()]})}
    monkeypatch.setattr("analytics_pipeline.run_analytics_pipeline", calculate)
    cache._analytics.clear()
    frame = pd.DataFrame({"value": [1.] * 60000})
    first = cache.load_analytics_for_ui(frame)
    first["total"].iloc[0, 0] = -1
    assert cache.load_analytics_for_ui(frame)["total"].iloc[0, 0] == 60000
    assert len(calls) == 1
    frame.loc[32123, "value"] = 5
    assert cache.load_analytics_for_ui(frame)["total"].iloc[0, 0] == 60004
    assert len(calls) == 2
    cache._analytics.clear()


def test_runtime_cache_refreshes_after_source_replacement(monkeypatch, tmp_path):
    db = tmp_path / "runtime.db"
    baseline = tmp_path / "baseline.csv"
    monkeypatch.setattr("etl_config.RUNTIME_DB_PATH", db)
    monkeypatch.setattr("runtime_data_store.BASELINE_PATH", baseline)
    calls = []
    def load():
        calls.append(1)
        return {"value": db.read_text() if db.exists() else "baseline"}
    monkeypatch.setattr("runtime_data_store.load_active_state", load)
    cache._runtime.clear()
    assert cache.load_runtime_for_ui()["value"] == "baseline"
    assert cache.load_runtime_for_ui()["value"] == "baseline"
    db.write_text("one")
    assert cache.load_runtime_for_ui()["value"] == "one"
    replacement = tmp_path / "new.db"
    replacement.write_text("two")
    replacement.replace(db)
    assert cache.load_runtime_for_ui()["value"] == "two"
    assert len(calls) == 3
    cache._runtime.clear()


@pytest.fixture
def recovery(monkeypatch, tmp_path):
    monkeypatch.setattr(accounts, "RUNTIME_DIR", tmp_path)
    monkeypatch.setattr(accounts, "OPERATIONAL_DB_PATH", tmp_path / "accounts.db")
    monkeypatch.setattr(accounts, "_configured_auth", lambda: {"username": "owner", "password": "OriginalPass1", "email": "owner@example.com"})
    monkeypatch.setattr(accounts, "_email_config", lambda: dict(smtp_host="example.com", smtp_port="587", smtp_username="sender", smtp_password="test", from_email="sender@example.com", app_base_url="http://localhost:8520"))
    messages = []
    class SMTP:
        def __init__(self, *args, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def starttls(self): pass
        def login(self, *args): pass
        def send_message(self, message): messages.append(message)
    monkeypatch.setattr(accounts.smtplib, "SMTP", SMTP)
    assert accounts.authenticate_user("owner", "OriginalPass1")
    return messages


def test_recovery_tokens_are_hashed_single_use_and_expire(recovery):
    assert accounts.request_password_reset("owner@example.com").requested
    link = next(line for line in recovery[0].get_content().splitlines() if line.startswith("http"))
    token = parse_qs(urlsplit(link).query)["reset_token"][0]
    with accounts._connect() as conn:
        saved = conn.execute("SELECT token_hash FROM password_reset_tokens").fetchone()[0]
    assert token != saved
    assert accounts.reset_password_with_token(token, "ReplacementPass2")[0]
    assert not accounts.reset_password_with_token(token, "AnotherPass3")[0]
    assert not accounts.authenticate_user("owner", "OriginalPass1")
    assert accounts.authenticate_user("owner", "ReplacementPass2")
    assert accounts.request_password_reset("owner@example.com").requested
    link = next(line for line in recovery[-1].get_content().splitlines() if line.startswith("http"))
    expired = parse_qs(urlsplit(link).query)["reset_token"][0]
    with accounts._connect() as conn:
        conn.execute("UPDATE password_reset_tokens SET expires_at = ?", ((accounts._utc_now() - timedelta(minutes=1)).isoformat(),))
    assert not accounts.reset_password_with_token(expired, "AnotherPass3")[0]


def test_recovery_does_not_disclose_unknown_email_or_send_without_configuration(recovery, monkeypatch):
    known = accounts.request_password_reset("owner@example.com")
    unknown = accounts.request_password_reset("unknown@example.com")
    assert known == unknown
    assert len(recovery) == 1
    monkeypatch.setattr(accounts, "_email_config", lambda: {})
    assert not accounts.request_password_reset("owner@example.com").configured
    assert len(recovery) == 1


def test_bundle_lookup_keeps_fresh_forecast_while_recommendations_are_pending(monkeypatch):
    from utils import state
    from utils.recommendation_store import dependency_version
    values = {"authenticated_username": "owner", "active_dataset_id": "data",
              "inventory_snapshot_id": "stock", "inventory_snapshot_metadata": {"snapshot_id": "stock"}}
    monkeypatch.setattr(state.st, "session_state", values)
    monkeypatch.setattr(state, "_restore_persisted_inventory", lambda **kwargs: {"snapshot_id": "stock"})
    monkeypatch.setattr("utils.inventory_store.load_active_inventory_metadata", lambda *args: {"snapshot_id": "stock"})
    monkeypatch.setattr("utils.recommendation_store.load_bundle", lambda *args: None)
    forecast = {"forecast_output": pd.DataFrame({"SKU": ["one"], "Forecast": [3.]})}
    state.set_forecast_results(forecast)
    assert state.get_forecast_results() is forecast
    values["_forecast_implementation_version"] = "obsolete"
    assert state.get_forecast_results() is None
