"""Server-validated, revocable opaque browser sessions."""
from contextlib import closing
import hashlib
import secrets
import time
from utils import account_store


def _connect():
    conn = account_store._connect()
    conn.execute("""CREATE TABLE IF NOT EXISTS browser_sessions (
        token_hash TEXT PRIMARY KEY, username TEXT NOT NULL, credential_version TEXT NOT NULL,
        expires_at REAL NOT NULL, last_seen REAL NOT NULL, idle_seconds INTEGER NOT NULL)""")
    conn.commit()
    return conn


def _hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


def issue(username, *, remember=False, idle_minutes=30):
    token = secrets.token_urlsafe(32)
    now = time.time()
    with closing(_connect()) as conn, conn:
        row = conn.execute("SELECT password_hash FROM app_users WHERE username=?", (username,)).fetchone()
        if row is None:
            raise ValueError("Cannot create a session for an unknown account")
        conn.execute("DELETE FROM browser_sessions WHERE expires_at <= ? OR last_seen + idle_seconds <= ?", (now, now))
        conn.execute("INSERT INTO browser_sessions VALUES (?, ?, ?, ?, ?, ?)",
                     (_hash(token), username, _hash(row[0]), now + (30*86400 if remember else 86400), now, idle_minutes*60))
    return token


def validate(token, *, touch=True):
    if not isinstance(token, str) or not 32 <= len(token) <= 128:
        return None
    now = time.time()
    with closing(_connect()) as conn, conn:
        row = conn.execute("""SELECT s.*, u.password_hash FROM browser_sessions s
            JOIN app_users u ON u.username=s.username WHERE token_hash=?""", (_hash(token),)).fetchone()
        if row is None:
            return None
        if now >= row["expires_at"] or now >= row["last_seen"] + row["idle_seconds"] or _hash(row["password_hash"]) != row["credential_version"]:
            conn.execute("DELETE FROM browser_sessions WHERE token_hash=?", (_hash(token),))
            return None
        if touch:
            conn.execute("UPDATE browser_sessions SET last_seen=? WHERE token_hash=?", (now, _hash(token)))
        return {"username": row["username"], "idle_minutes": row["idle_seconds"] // 60}


def revoke(token):
    if token:
        with closing(_connect()) as conn, conn:
            conn.execute("DELETE FROM browser_sessions WHERE token_hash=?", (_hash(token),))


def set_idle_timeout(token, minutes):
    if validate(token, touch=False):
        with closing(_connect()) as conn, conn:
            conn.execute("UPDATE browser_sessions SET idle_seconds=? WHERE token_hash=?", (minutes*60, _hash(token)))
