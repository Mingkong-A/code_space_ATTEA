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
import logging
import secrets
import time
from datetime import datetime, timedelta

import streamlit as st
from sqlalchemy import text

from asbo.core.activity_logger import log_activity
from asbo.core.database import get_connection

logger = logging.getLogger(__name__)

try:  # Optional dependency — feature degrades gracefully if missing.
    import extra_streamlit_components as stx
except Exception:  # pragma: no cover - import guard
    stx = None

_REMEMBER_COOKIE = "asbo_remember_token"
_USERNAME_COOKIE = "asbo_remembered_username"
# Remember-me auto-login expires after exactly 1 day (DB token + cookie + session).
_TOKEN_TTL_DAYS = 1
_USERNAME_TTL_DAYS = 180  # "아이디 기억하기" only stores the username; may last longer.


def _is_secure_context() -> bool:
    """Best-effort detection of HTTPS so the cookie 'secure' flag works in prod
    without breaking local HTTP testing (where Secure cookies are dropped)."""
    try:
        proto = st.context.headers.get("X-Forwarded-Proto", "")
        return str(proto).lower() == "https"
    except Exception:
        return False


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
    # 1-day cookie. expires_at takes a datetime (NOT a seconds max_age), so this is
    # exactly one day — never accidentally 1 second.
    expires = datetime.now() + timedelta(days=ttl_days)
    try:
        try:
            mgr.set(
                name,
                value,
                expires_at=expires,
                key=f"set_{name}",
                # CSRF hardening; Secure only when actually served over HTTPS so
                # local HTTP testing still works. (httponly is NOT possible:
                # extra-streamlit-components sets cookies from JS and cannot set
                # the HttpOnly flag.)
                secure=_is_secure_context(),
                same_site="lax",
            )
        except TypeError:
            # The installed cookie-library version may not accept secure/same_site
            # (the dependency is unpinned). Fall back so the cookie is still set —
            # functionality must not depend on those optional hardening kwargs.
            mgr.set(name, value, expires_at=expires, key=f"set_{name}")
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


def _validate_and_load_by_token(token_hash: str):
    """Validate a remember-me token AND load the user in a single DB query.

    Valid only if the token_hash matches, the token is unexpired and unrevoked,
    and the linked app_user is active. Returns the session user dict or None.
    Selects only the columns needed (no SELECT *). Never cached; never logs the
    token or token_hash.
    """
    try:
        conn = get_connection()
        with conn.session as session:
            row = session.execute(
                text("""
                    SELECT u.id, u.username, u.display_name, u.role, u.member_id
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
    except Exception:
        return None
    if row is None:
        return None
    return {
        "user_id": int(row.id),
        "username": str(row.username),
        "display_name": str(row.display_name or row.username),
        "role": str(row.role),
        "member_id": str(row.member_id) if getattr(row, "member_id", None) else None,
    }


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


def revoke_all_tokens_for_user(user_id: int) -> None:
    """Revoke every active remember-me token for a user.

    Used after a password change/reset or account deactivation so any existing
    auto-login cookie is immediately invalidated server-side. Never logs tokens.
    """
    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                text("""
                    UPDATE user_remember_tokens
                    SET revoked_at = NOW()
                    WHERE user_id = :uid AND revoked_at IS NULL
                """),
                {"uid": int(user_id)},
            )
            session.commit()
    except Exception:
        pass


def _cleanup_expired_tokens() -> None:
    """Delete expired/revoked tokens. Called only on login (not every rerun)."""
    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                text("""
                    DELETE FROM user_remember_tokens
                    WHERE expires_at < NOW() OR revoked_at IS NOT NULL
                """)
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


def revoke_remember_on_logout(user_id) -> None:
    """Logout / session-expiry cleanup: revoke the user's remember tokens and
    delete the cookie.

    Revokes by user_id (not by reading the cookie token), because cookies are not
    primed while a user is logged in. This reliably invalidates auto-login
    server-side without depending on the cookie cache. Never logs token values.
    """
    try:
        if user_id is not None:
            revoke_all_tokens_for_user(int(user_id))
    except Exception:
        pass
    _delete_cookie(_REMEMBER_COOKIE)


# ---------------------------------------------------------------------------
# Public API — remember username
# ---------------------------------------------------------------------------

def get_remembered_username() -> str:
    value = _get_cookie(_USERNAME_COOKIE)
    return str(value) if value else ""


def remember_username(username: str) -> None:
    if username:
        _set_cookie(_USERNAME_COOKIE, username, ttl_days=_USERNAME_TTL_DAYS)


def forget_username() -> None:
    _delete_cookie(_USERNAME_COOKIE)


# ---------------------------------------------------------------------------
# Public API — remember me (auto-login)
# ---------------------------------------------------------------------------

def issue_remember_me(user_id: int) -> None:
    """Create a remember-me token: store its hash in the DB, raw token in a cookie.

    Token + cookie both expire after 1 day. Old expired/revoked rows are cleaned
    up here (login time), not on every rerun, to keep page loads light.
    """
    _cleanup_expired_tokens()
    token = secrets.token_urlsafe(32)
    token_hash = _hash_token(token)
    if _store_token_hash(user_id, token_hash):
        _set_cookie(_REMEMBER_COOKIE, token, ttl_days=_TOKEN_TTL_DAYS)
        log_activity(
            "remember_me_login_created",
            target_table="app_users",
            target_id=str(user_id),
            description="자동 로그인 토큰 생성 (1일 후 만료)",
        )
    # token / token_hash are local only and go out of scope here; never logged.


def has_remember_cookie() -> bool:
    """True if a remember-me cookie is present in this browser (value not checked)."""
    return bool(_get_cookie(_REMEMBER_COOKIE))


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

    # Single lightweight query: validate token + load user fields together.
    _t0 = time.perf_counter()
    user = _validate_and_load_by_token(_hash_token(token))
    logger.debug(
        "remember-me token validation took %.1f ms",
        (time.perf_counter() - _t0) * 1000.0,
    )
    if user is None:
        st.session_state["_asbo_restore_failed_token"] = token
        return None

    st.session_state["user_id"] = user["user_id"]
    st.session_state["username"] = user["username"]
    st.session_state["display_name"] = user["display_name"]
    st.session_state["role"] = user["role"]
    st.session_state["member_id"] = user["member_id"]
    # Start a fresh 1-day session clock on restore.
    st.session_state["login_at"] = time.time()
    return user
