"""Secure 'remember me' (auto-login) and 'remember username' via browser cookies.

Security guarantees:
- The user's password and password_hash are NEVER stored in a cookie, in
  localStorage, in session_state, or in logs.
- 'Remember me' uses a high-entropy random token. Only the SHA-256 *hash* of the
  token is stored in the DB (user_remember_tokens). The raw token exists only in
  the browser cookie. A leaked DB row therefore cannot be replayed.
- Tokens expire (14 days) and are revoked on logout.
- Every cookie / DB operation is defensive: if the cookie component or the DB
  table is unavailable, the feature silently no-ops and normal login still works.
"""
import hashlib
import secrets
from datetime import datetime, timedelta

import streamlit as st
from sqlalchemy import text

from asbo.core.database import get_connection

try:  # Optional dependency — feature degrades gracefully if missing.
    import extra_streamlit_components as stx
except Exception:  # pragma: no cover - import guard
    stx = None

_REMEMBER_COOKIE = "asbo_remember_token"
_USERNAME_COOKIE = "asbo_remembered_username"
_TOKEN_TTL_DAYS = 14


# ---------------------------------------------------------------------------
# Cookie manager (single instance per session, lazy + defensive)
# ---------------------------------------------------------------------------

def _cookie_manager():
    """Return a single CookieManager per browser session, or None if unavailable.

    One instance is reused so the keyed frontend component is not duplicated.
    Cookies are per-browser, so this is cached in session_state (NOT cache_resource,
    which would share one user's cookies with everyone).
    """
    if stx is None:
        return None
    mgr = st.session_state.get("_asbo_cookie_mgr")
    if mgr is None:
        try:
            mgr = stx.CookieManager(key="asbo_cookie_manager")
            st.session_state["_asbo_cookie_mgr"] = mgr
        except Exception:
            return None
    return mgr


def prime_cookies() -> None:
    """Load all cookies ONCE per script run into a session cache.

    Must be the only place that calls get_all() so the keyed component is not
    rendered twice in one run (which raises DuplicateWidgetID). Call near the top
    of every run (done in require_login). On the very first run after a fresh page
    load the values may not be available yet (frontend round-trip) — the next run
    populates them.
    """
    mgr = _cookie_manager()
    if mgr is None:
        return
    try:
        cookies = mgr.get_all()
        if cookies:
            st.session_state["_asbo_cookies_cache"] = dict(cookies)
    except Exception:
        pass


def cookies_available() -> bool:
    """True if the cookie component library is importable on the server.

    If False, 'remember username' and 'remember me' cannot work — the server is
    missing the `extra-streamlit-components` dependency (redeploy / pip install).
    """
    return stx is not None


def _get_cookie(name: str):
    cache = st.session_state.get("_asbo_cookies_cache") or {}
    value = cache.get(name)
    return value if value else None


def _set_cookie(name: str, value: str, ttl_days: int) -> None:
    mgr = _cookie_manager()
    if mgr is None:
        return
    try:
        mgr.set(
            name,
            value,
            expires_at=datetime.now() + timedelta(days=ttl_days),
            key=f"set_{name}",
        )
        # Reflect immediately in the per-run cache.
        cache = st.session_state.get("_asbo_cookies_cache") or {}
        cache[name] = value
        st.session_state["_asbo_cookies_cache"] = cache
    except Exception:
        pass


def _delete_cookie(name: str) -> None:
    mgr = _cookie_manager()
    if mgr is None:
        return
    try:
        mgr.delete(name, key=f"del_{name}")
    except Exception:
        pass
    cache = st.session_state.get("_asbo_cookies_cache") or {}
    cache.pop(name, None)
    st.session_state["_asbo_cookies_cache"] = cache


# ---------------------------------------------------------------------------
# Token hashing
# ---------------------------------------------------------------------------

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# DB access for remember tokens (table may not exist → all defensive)
# ---------------------------------------------------------------------------

def _store_token_hash(user_id: int, token_hash: str) -> bool:
    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                text("""
                    INSERT INTO user_remember_tokens (user_id, token_hash, expires_at)
                    VALUES (:uid, :th, NOW() + (:days || ' days')::interval)
                """),
                {"uid": int(user_id), "th": token_hash, "days": _TOKEN_TTL_DAYS},
            )
            session.commit()
        return True
    except Exception:
        return False


def _lookup_user_id_by_token_hash(token_hash: str):
    """Return user_id for a valid, unexpired, unrevoked token of an active user."""
    try:
        conn = get_connection()
        with conn.session as session:
            row = session.execute(
                text("""
                    SELECT t.user_id
                    FROM user_remember_tokens t
                    JOIN app_users u ON u.id = t.user_id
                    WHERE t.token_hash = :th
                      AND t.expires_at > NOW()
                      AND t.revoked_at IS NULL
                      AND u.is_active = TRUE
                    LIMIT 1
                """),
                {"th": token_hash},
            ).fetchone()
        return int(row.user_id) if row else None
    except Exception:
        return None


def _revoke_token_hash(token_hash: str) -> None:
    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                text("""
                    UPDATE user_remember_tokens
                    SET revoked_at = NOW()
                    WHERE token_hash = :th AND revoked_at IS NULL
                """),
                {"th": token_hash},
            )
            session.commit()
    except Exception:
        pass


def remember_table_exists() -> bool:
    """True if the user_remember_tokens table exists (needed for 'remember me')."""
    try:
        conn = get_connection()
        with conn.session as session:
            row = session.execute(
                text("""
                    SELECT 1
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_name = 'user_remember_tokens'
                    LIMIT 1
                """)
            ).fetchone()
        return row is not None
    except Exception:
        return False


def _load_active_user(user_id: int):
    """Load the session dict for an active user by id, or None."""
    try:
        conn = get_connection()
        with conn.session as session:
            row = session.execute(
                text("""
                    SELECT id, username, display_name, role, member_id, is_active
                    FROM app_users
                    WHERE id = :uid
                    LIMIT 1
                """),
                {"uid": int(user_id)},
            ).fetchone()
    except Exception:
        return None
    if row is None or not row.is_active:
        return None
    return {
        "user_id": int(row.id),
        "username": str(row.username),
        "display_name": str(row.display_name or row.username),
        "role": str(row.role),
        "member_id": str(row.member_id) if getattr(row, "member_id", None) else None,
    }


# ---------------------------------------------------------------------------
# Public API — remember username
# ---------------------------------------------------------------------------

def get_remembered_username() -> str:
    value = _get_cookie(_USERNAME_COOKIE)
    return str(value) if value else ""


def remember_username(username: str) -> None:
    if username:
        _set_cookie(_USERNAME_COOKIE, username, ttl_days=180)


def forget_username() -> None:
    _delete_cookie(_USERNAME_COOKIE)


# ---------------------------------------------------------------------------
# Public API — remember me (auto-login)
# ---------------------------------------------------------------------------

def issue_remember_me(user_id: int) -> None:
    """Create a remember-me token: store its hash in the DB, raw token in a cookie."""
    token = secrets.token_urlsafe(32)
    token_hash = _hash_token(token)
    if _store_token_hash(user_id, token_hash):
        _set_cookie(_REMEMBER_COOKIE, token, ttl_days=_TOKEN_TTL_DAYS)
    # token / token_hash are local only and go out of scope here; never logged.


def clear_remember_me() -> None:
    """Revoke the current remember-me token (if any) and delete the cookie."""
    token = _get_cookie(_REMEMBER_COOKIE)
    if token:
        _revoke_token_hash(_hash_token(token))
    _delete_cookie(_REMEMBER_COOKIE)


def try_restore_session() -> dict | None:
    """If a valid remember-me cookie exists, populate session_state and return user.

    Returns the restored user dict on success, else None. Safe to call when the
    user is already logged in (returns None without touching anything).
    Reads from the per-run cookie cache primed by prime_cookies(); on the first
    run after a fresh page load the cookie may not be available yet, so this
    naturally retries on the next run once the cache is populated.
    """
    if "user_id" in st.session_state:
        return None

    token = _get_cookie(_REMEMBER_COOKIE)
    if not token:
        return None

    # Avoid re-querying the DB every run for a token already known to be invalid.
    if st.session_state.get("_asbo_restore_failed_token") == token:
        return None

    user_id = _lookup_user_id_by_token_hash(_hash_token(token))
    if user_id is None:
        st.session_state["_asbo_restore_failed_token"] = token
        return None

    user = _load_active_user(user_id)
    if user is None:
        st.session_state["_asbo_restore_failed_token"] = token
        return None

    st.session_state["user_id"] = user["user_id"]
    st.session_state["username"] = user["username"]
    st.session_state["display_name"] = user["display_name"]
    st.session_state["role"] = user["role"]
    st.session_state["member_id"] = user["member_id"]
    return user
