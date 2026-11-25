import pytest
from utils import browser_sessions as sessions
from utils import account_store

@pytest.fixture
def account(monkeypatch, tmp_path):
    monkeypatch.setattr(account_store, "RUNTIME_DIR", tmp_path)
    monkeypatch.setattr(account_store, "OPERATIONAL_DB_PATH", tmp_path / "account.db")
    monkeypatch.setattr(account_store, "_configured_auth", lambda: {"username":"owner", "password":"Password123"})
    assert account_store.is_auth_configured()
    return "owner"

def test_session_uses_random_hashed_token_and_rejects_forgery(account):
    a, b = sessions.issue(account), sessions.issue(account)
    assert a != b
    assert sessions.validate(a)["username"] == account
    assert sessions.validate("owner") is None
    assert sessions.validate("x"*43) is None
    with sessions._connect() as conn:
        rows = conn.execute("SELECT token_hash FROM browser_sessions").fetchall()
    assert all(row[0] not in (a, b) for row in rows)

def test_logout_and_password_change_revoke_access(account):
    token = sessions.issue(account)
    sessions.revoke(token)
    assert sessions.validate(token) is None
    token = sessions.issue(account)
    assert account_store.change_password(account, "Password123", "Replacement456")[0]
    assert sessions.validate(token) is None

def test_idle_timeout_and_absolute_expiry_are_enforced(account, monkeypatch):
    monkeypatch.setattr(sessions.time, "time", lambda: 1000.)
    token = sessions.issue(account, idle_minutes=15)
    monkeypatch.setattr(sessions.time, "time", lambda: 1900.)
    assert sessions.validate(token) is None
    monkeypatch.setattr(sessions.time, "time", lambda: 2000.)
    token = sessions.issue(account, remember=True)
    with sessions._connect() as conn:
        conn.execute("UPDATE browser_sessions SET expires_at=2001")
    monkeypatch.setattr(sessions.time, "time", lambda: 2001.)
    assert sessions.validate(token) is None

def test_active_session_refreshes_idle_timer(account, monkeypatch):
    monkeypatch.setattr(sessions.time, "time", lambda: 1000.)
    token = sessions.issue(account, idle_minutes=15)
    monkeypatch.setattr(sessions.time, "time", lambda: 1800.)
    assert sessions.validate(token)
    monkeypatch.setattr(sessions.time, "time", lambda: 2000.)
    assert sessions.validate(token)
