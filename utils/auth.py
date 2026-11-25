"""Local access control for the offline TESPH DSS."""

from __future__ import annotations

import streamlit as st
import time
from uuid import uuid4

from utils.account_store import authenticate_user, is_auth_configured
from utils.state import DEFAULT_STATE

DEFAULT_SESSION_TIMEOUT_MINUTES = 30
VALID_SESSION_TIMEOUT_MINUTES = (15, 30, 60, 120)


def get_session_timeout_minutes() -> int:
    """Return the configured inactivity timeout for this Streamlit session."""
    value = st.session_state.get("session_timeout_minutes")
    if value in VALID_SESSION_TIMEOUT_MINUTES:
        return int(value)
    try:
        configured = st.secrets.get("auth", {}).get("session_timeout_minutes")
    except (FileNotFoundError, KeyError, OSError):
        configured = None
    if configured in VALID_SESSION_TIMEOUT_MINUTES:
        return int(configured)
    return DEFAULT_SESSION_TIMEOUT_MINUTES


def set_session_timeout_minutes(minutes: int) -> None:
    """Persist the inactivity timeout preference in the current session."""
    if minutes in VALID_SESSION_TIMEOUT_MINUTES:
        st.session_state["session_timeout_minutes"] = int(minutes)
        token = st.session_state.get("_browser_auth_token")
        if token:
            from utils.browser_sessions import set_idle_timeout
            set_idle_timeout(token, int(minutes))


def is_authentication_configured() -> bool:
    """Return whether a local credential has been configured."""
    return is_auth_configured()


def authenticate(username: str, password: str) -> bool:
    """Validate a submitted credential against the operational account store."""
    return authenticate_user(username, password)


def is_authenticated() -> bool:
    """Return the centralized authentication state for this browser session."""
    if not bool(st.session_state.get("authenticated", False)):
        return False
    token = st.session_state.get("_browser_auth_token")
    if token:
        from utils.browser_sessions import validate
        if validate(token) is None:
            logout()
            return False
    now = time.time()
    last_active = st.session_state.get("_last_activity_time")
    if not token and last_active is not None and now - float(last_active) > get_session_timeout_minutes() * 60:
        logout()
        return False
    st.session_state["_last_activity_time"] = now
    return True


def start_authenticated_session(username: str | None = None, *, remember: bool = False) -> None:
    """Mark the current Streamlit session as authenticated after validation."""
    st.session_state["authenticated"] = True
    st.session_state["_last_activity_time"] = time.time()
    st.session_state["_authenticated_session_id"] = uuid4().hex
    if username:
        st.session_state["authenticated_username"] = username
        from utils.browser_sessions import issue
        token = issue(username, remember=remember, idle_minutes=get_session_timeout_minutes())
        st.session_state["_browser_auth_token"] = token
        st.session_state["_browser_auth_command"] = {"id":uuid4().hex, "token":token, "remember":remember}


def logout() -> None:
    """Clear temporary session data and restore the signed-out defaults."""
    token = st.session_state.get("_browser_auth_token")
    if token:
        from utils.browser_sessions import revoke
        revoke(token)
    st.session_state.clear()
    st.session_state.update(DEFAULT_STATE)
    st.session_state["_browser_auth_command"] = {"id":uuid4().hex, "token":""}


def sync_browser_session():
    """Restore refresh-safe authentication only after server token validation."""
    import os
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return  # AppTest has no browser iframe; token lifecycle is tested separately.
    from components.browser_session import browser_session
    from utils.browser_sessions import validate
    command = st.session_state.get("_browser_auth_command")
    response = browser_session(command)
    if response is None:
        st.stop()
    if response.get("error"):
        st.caption("Browser storage is unavailable; refreshing will require signing in again.")
        st.session_state.pop("_browser_auth_command", None)
        return
    if command:
        if response.get("ack") == command["id"]:
            st.session_state.pop("_browser_auth_command", None)
        else:
            st.stop()  # Wait for storage write/clear before accepting stale browser output.
    if not st.session_state.get("authenticated") and not command:
        token = response.get("token", "")
        account = validate(token)
        if account:
            st.session_state.update(authenticated=True, authenticated_username=account["username"],
                session_timeout_minutes=account["idle_minutes"], _last_activity_time=time.time(),
                _authenticated_session_id=uuid4().hex, _browser_auth_token=token)
        elif token:
            st.session_state["_browser_auth_command"] = {"id":uuid4().hex, "token":""}
            st.rerun()
