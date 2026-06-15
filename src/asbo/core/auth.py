"""Authentication, member-verified signup, and role-based access control for ASBO."""
import functools
import logging
import time

import streamlit as st
from sqlalchemy import text

from asbo.core.activity_logger import log_activity
from asbo.core.database import get_connection
from asbo.core.remember import (
    cookies_available,
    forget_username,
    get_remembered_username,
    issue_remember_me,
    prime_cookies,
    remember_table_exists,
    remember_username,
    revoke_remember_on_logout,
    try_restore_session,
)

# Login session lifetime: force re-login after 1 day, matching remember-me.
_SESSION_TTL_SECONDS = 24 * 60 * 60

SESSION_EXPIRED_MSG = "로그인 시간이 만료되었습니다. 다시 로그인해주세요."
REMEMBER_EXPIRED_MSG = "자동 로그인 정보가 만료되었습니다. 다시 로그인해주세요."


def _session_expired() -> bool:
    """True if the active login is older than the 1-day session lifetime."""
    login_at = st.session_state.get("login_at")
    if login_at is None:
        return False
    try:
        return (time.time() - float(login_at)) > _SESSION_TTL_SECONDS
    except (TypeError, ValueError):
        return False


def _expire_session() -> None:
    """Tear down an expired login: revoke token, clear cookie + session_state."""
    try:
        # Revoke by user_id (cookies aren't primed while logged in) + delete cookie.
        revoke_remember_on_logout(st.session_state.get("user_id"))
    except Exception:
        pass
    log_activity(
        "remember_me_token_expired",
        target_table="app_users",
        target_id=str(st.session_state.get("user_id", "")),
        description="로그인 세션 만료로 자동 로그아웃",
    )
    for key in ("user_id", "username", "display_name", "role", "member_id", "login_at"):
        st.session_state.pop(key, None)


def _remember_table_ready() -> bool:
    """Cached check for the user_remember_tokens table (one query per session)."""
    if "_asbo_remember_table" not in st.session_state:
        st.session_state["_asbo_remember_table"] = remember_table_exists()
    return st.session_state["_asbo_remember_table"]


def _process_pending_remember() -> None:
    """Write remember-me / username cookies on a run that completes normally.

    Cookie writes are deferred from the login-submit run to here because writing
    a cookie and calling st.rerun() in the same run discards the cookie component
    before the browser applies it (the cookie would never persist). This runs on
    the post-login rerun, which renders the page fully without an immediate rerun.
    """
    pending = st.session_state.pop("_pending_remember", None)
    if not pending:
        return
    if pending.get("remember_id"):
        remember_username(pending["username"])
    else:
        forget_username()
    if pending.get("keep_logged_in"):
        issue_remember_me(pending["user_id"])

try:
    import bcrypt as _bcrypt
except ImportError:
    _bcrypt = None

_ROLE_LEVEL = {"admin": 3, "manager": 2, "viewer": 1}
_ROLE_LABELS = {"admin": "관리자", "manager": "운영진", "viewer": "열람"}

PERMISSION_MSG = "이 기능은 관리자 또는 운영진 권한이 필요합니다."
ADMIN_ONLY_MSG = "사용자 관리는 관리자 권한이 필요합니다."
SIGNUP_SUCCESS_MSG = "회원가입 신청이 완료되었습니다. 관리자 승인 후 로그인할 수 있습니다."
MEMBER_NOT_FOUND_MSG = "등록된 부원 정보와 일치하지 않아 회원가입할 수 없습니다."


# ---------------------------------------------------------------------------
# Password helpers
# ---------------------------------------------------------------------------

def get_password_hash(password: str) -> str:
    """Return bcrypt hash of password (rounds=12) as a decoded string.

    Raises RuntimeError if bcrypt is not installed.
    """
    if _bcrypt is None:
        raise RuntimeError(
            "bcrypt 라이브러리가 설치되지 않았습니다. pip install bcrypt 를 실행해 주세요."
        )
    return _bcrypt.hashpw(
        password.encode("utf-8"), _bcrypt.gensalt(rounds=12)
    ).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify plaintext password against bcrypt hash. Returns False on any error."""
    if _bcrypt is None:
        return False
    try:
        return _bcrypt.checkpw(
            password.encode("utf-8"), password_hash.encode("utf-8")
        )
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Session / role helpers
# ---------------------------------------------------------------------------

def get_current_user() -> dict | None:
    """Return current user dict from session_state, or None if not logged in."""
    if "user_id" not in st.session_state:
        return None
    return {
        "user_id": st.session_state["user_id"],
        "username": st.session_state["username"],
        "display_name": st.session_state.get(
            "display_name", st.session_state["username"]
        ),
        "role": st.session_state.get("role", "viewer"),
        "member_id": st.session_state.get("member_id"),
    }


def has_role(*required_roles: str) -> bool:
    """True if logged-in user's level >= minimum level among *required_roles*.

    has_role("admin", "manager") → admin or manager pass; viewer blocked
    has_role("admin")            → only admin passes
    has_role("admin", "manager", "viewer") → any authenticated user
    """
    user = get_current_user()
    if not user:
        return False
    user_level = _ROLE_LEVEL.get(user["role"], 0)
    min_required = min(_ROLE_LEVEL.get(r, 0) for r in required_roles)
    return user_level >= min_required


def can_write() -> bool:
    """True if current user is admin or manager (may use write features)."""
    return has_role("admin", "manager")


def can_admin() -> bool:
    """True if current user is admin (may manage users and all data)."""
    return has_role("admin")


def require_role(*allowed_roles: str) -> None:
    """Show a permission error and stop page execution if role requirement not met."""
    if not has_role(*allowed_roles):
        if list(allowed_roles) == ["admin"]:
            st.error(ADMIN_ONLY_MSG)
        else:
            st.error(PERMISSION_MSG)
        st.stop()


def logout_button(key: str = "asbo_logout_standalone") -> None:
    """Render a standalone logout button that clears session and reruns."""
    if st.button("로그아웃", key=key, use_container_width=True):
        try:
            revoke_remember_on_logout(st.session_state.get("user_id"))
        except Exception:
            pass
        for k in ("user_id", "username", "display_name", "role", "member_id", "login_at"):
            st.session_state.pop(k, None)
        st.session_state["_remember_checked"] = True
        st.rerun()


# ---------------------------------------------------------------------------
# DB column introspection — cached for process lifetime
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=1)
def _extended_cols() -> tuple[bool, bool]:
    """Return (has_member_id, has_student_id) for app_users. Checked once at startup."""
    try:
        conn = get_connection()
        with conn.session as session:
            row = session.execute(
                text("""
                    SELECT
                        EXISTS(
                            SELECT 1 FROM information_schema.columns
                            WHERE table_schema = 'public'
                              AND table_name = 'app_users'
                              AND column_name = 'member_id'
                        ) AS has_member_id,
                        EXISTS(
                            SELECT 1 FROM information_schema.columns
                            WHERE table_schema = 'public'
                              AND table_name = 'app_users'
                              AND column_name = 'student_id'
                        ) AS has_student_id
                """)
            ).fetchone()
            return (
                bool(row.has_member_id),
                bool(row.has_student_id),
            ) if row else (False, False)
    except Exception:
        return (False, False)


# ---------------------------------------------------------------------------
# Login / credential check
# ---------------------------------------------------------------------------

def check_password(username: str, password: str) -> dict | None:
    """Verify credentials against app_users.

    Returns a user dict on success, None on failure.
    Never logs the password or hash.
    """
    if _bcrypt is None:
        st.error(
            "bcrypt 라이브러리가 설치되지 않았습니다. "
            "관리자에게 문의하거나 pip install bcrypt 를 실행해 주세요."
        )
        return None

    has_member_col, _ = _extended_cols()

    if has_member_col:
        select_cols = (
            "id, username, password_hash, role, display_name, member_id, is_active"
        )
    else:
        select_cols = "id, username, password_hash, role, display_name, is_active"

    try:
        conn = get_connection()
        with conn.session as session:
            result = session.execute(
                text(f"""
                    SELECT {select_cols}
                    FROM app_users
                    WHERE username = :username
                    LIMIT 1
                """),
                {"username": username},
            )
            row = result.fetchone()
    except Exception:
        return None

    if row is None:
        return None

    if not verify_password(password, row.password_hash):
        return None

    if not row.is_active:
        return {"pending": True}

    return {
        "user_id": int(row.id),
        "username": str(row.username),
        "display_name": str(row.display_name or row.username),
        "role": str(row.role),
        "member_id": (
            str(row.member_id) if (has_member_col and row.member_id) else None
        ),
    }


# ---------------------------------------------------------------------------
# Signup helpers
# ---------------------------------------------------------------------------

def _find_member(name: str, student_id: str) -> dict | None:
    """Look up a member by exact name + student_id. Returns {id, name} or None."""
    try:
        conn = get_connection()
        with conn.session as session:
            result = session.execute(
                text("""
                    SELECT id, name
                    FROM members
                    WHERE name = :name
                      AND CAST(student_id AS TEXT) = :student_id
                    LIMIT 1
                """),
                {"name": name, "student_id": student_id},
            )
            row = result.fetchone()
    except Exception:
        return None
    if row is None:
        return None
    return {"id": str(row.id), "name": str(row.name)}


def _username_exists(username: str) -> bool:
    """Return True if username already exists in app_users."""
    try:
        conn = get_connection()
        with conn.session as session:
            result = session.execute(
                text("SELECT 1 FROM app_users WHERE username = :u LIMIT 1"),
                {"u": username},
            )
            return result.fetchone() is not None
    except Exception:
        return False


def username_exists(username: str) -> bool:
    """Public alias for _username_exists."""
    return _username_exists(username)


def _username_status(username: str) -> str | None:
    """Return 'active' / 'pending' for an existing username, else None."""
    try:
        conn = get_connection()
        with conn.session as session:
            row = session.execute(
                text("SELECT is_active FROM app_users WHERE username = :u LIMIT 1"),
                {"u": username},
            ).fetchone()
        if row is None:
            return None
        return "active" if row.is_active else "pending"
    except Exception:
        return None


def _member_account_status(member_id: str | None) -> str | None:
    """Return 'active' / 'pending' for an app_users row linked to member_id, else None.

    Prefers 'active' if any active account exists for the member. Used to avoid
    creating duplicate pending accounts for the same member.
    """
    has_member_col, _ = _extended_cols()
    if not has_member_col or not member_id:
        return None
    try:
        conn = get_connection()
        with conn.session as session:
            row = session.execute(
                text("""
                    SELECT is_active
                    FROM app_users
                    WHERE member_id = :mid
                    ORDER BY is_active DESC
                    LIMIT 1
                """),
                {"mid": member_id},
            ).fetchone()
        if row is None:
            return None
        return "active" if row.is_active else "pending"
    except Exception:
        return None


def _insert_app_user(
    username: str,
    pw_hash: str,
    display_name: str,
    role: str,
    member_id: str | None,
    student_id: str | None,
    is_active: bool = True,
) -> int | None:
    """Low-level INSERT into app_users. Returns new user id on success, None on failure."""
    has_member_col, has_student_col = _extended_cols()
    try:
        conn = get_connection()
        with conn.session as session:
            if has_member_col and has_student_col:
                row = session.execute(
                    text("""
                        INSERT INTO app_users
                            (username, password_hash, role, display_name,
                             member_id, student_id, is_active)
                        VALUES
                            (:username, :pw_hash, :role, :display_name,
                             :member_id, :student_id, :is_active)
                        RETURNING id
                    """),
                    {
                        "username": username,
                        "pw_hash": pw_hash,
                        "role": role,
                        "display_name": display_name,
                        "member_id": member_id,
                        "student_id": student_id,
                        "is_active": is_active,
                    },
                ).fetchone()
            else:
                row = session.execute(
                    text("""
                        INSERT INTO app_users
                            (username, password_hash, role, display_name, is_active)
                        VALUES
                            (:username, :pw_hash, :role, :display_name, :is_active)
                        RETURNING id
                    """),
                    {
                        "username": username,
                        "pw_hash": pw_hash,
                        "role": role,
                        "display_name": display_name,
                        "is_active": is_active,
                    },
                ).fetchone()
            session.commit()
        return int(row.id) if row else None
    except Exception:
        return None


def _create_viewer_account(
    username: str,
    password: str,
    display_name: str,
    member_id: str | None,
    student_id: str | None,
) -> int | None:
    """Create a pending (is_active=False) viewer account for self-signup. Returns new user id or None."""
    try:
        pw_hash = get_password_hash(password)
    except RuntimeError as exc:
        logging.getLogger(__name__).error("Signup hashing unavailable: %s", type(exc).__name__)
        st.error("처리 중 문제가 발생했습니다. 잠시 후 다시 시도해주세요.")
        return None
    try:
        new_id = _insert_app_user(
            username, pw_hash, display_name, "viewer", member_id, student_id,
            is_active=False,
        )
    finally:
        del pw_hash

    if new_id is None:
        st.error("계정 생성 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.")
    return new_id


def create_user_account(
    username: str,
    password: str,
    display_name: str,
    role: str,
    member_id: str | None = None,
    student_id: str | None = None,
) -> tuple[bool, str]:
    """Create an app_users row with any role (used by admin user management).

    Returns (success, error_message). Never stores or logs plaintext password.
    """
    if role not in _ROLE_LEVEL:
        return False, "올바르지 않은 권한입니다."
    if _username_exists(username):
        return False, "이미 사용 중인 사용자 이름입니다."
    try:
        pw_hash = get_password_hash(password)
    except RuntimeError as exc:
        return False, str(exc)
    try:
        ok = _insert_app_user(
            username, pw_hash, display_name or username, role, member_id, student_id
        )
    finally:
        del pw_hash

    if ok:
        return True, ""
    return False, "계정 생성 중 오류가 발생했습니다."


# ---------------------------------------------------------------------------
# Signup form UI
# ---------------------------------------------------------------------------

def _render_signup_form() -> None:
    """Render the member-verified self-signup form."""
    with st.form("asbo_signup_form", clear_on_submit=False):
        st.caption(
            "이름과 학번이 부원 명단에 등록된 경우에만 가입할 수 있습니다. "
            "신청 후 관리자 승인이 완료되면 로그인할 수 있습니다."
        )
        name = st.text_input("이름", placeholder="홍길동")
        student_id_input = st.text_input("학번", placeholder="20240001")
        st.divider()
        username = st.text_input("사용자 이름 (로그인 ID)", placeholder="hong_gildong")
        password = st.text_input(
            "비밀번호", type="password", placeholder="8자 이상"
        )
        password_confirm = st.text_input(
            "비밀번호 확인", type="password", placeholder="••••••••"
        )
        submitted = st.form_submit_button(
            "회원가입", use_container_width=True, type="primary"
        )

    if not submitted:
        return

    name = name.strip()
    student_id_input = student_id_input.strip()
    username = username.strip()

    if not all([name, student_id_input, username, password, password_confirm]):
        st.error("모든 항목을 입력해 주세요.")
        return

    if len(password) < 8:
        del password, password_confirm
        st.error("비밀번호는 8자 이상이어야 합니다.")
        return

    if password != password_confirm:
        del password, password_confirm
        st.error("비밀번호와 비밀번호 확인이 일치하지 않습니다.")
        return
    del password_confirm

    username_status = _username_status(username)
    if username_status == "pending":
        del password
        log_activity(
            "signup_pending_duplicate_attempt",
            target_table="app_users",
            description="이미 승인 대기 중인 아이디로 재신청 시도",
        )
        st.info("이미 회원가입 신청이 완료되어 관리자 승인 대기 중입니다.")
        return
    if username_status == "active":
        del password
        st.error("이미 사용 중인 아이디입니다.")
        return

    member = _find_member(name, student_id_input)
    if member is None:
        del password
        st.error(MEMBER_NOT_FOUND_MSG)
        return

    member_status = _member_account_status(member["id"])
    if member_status == "pending":
        del password
        log_activity(
            "signup_pending_duplicate_attempt",
            target_table="app_users",
            description="이미 승인 대기 중인 부원으로 재신청 시도",
        )
        st.info("이미 회원가입 신청이 완료되어 관리자 승인 대기 중입니다.")
        return
    if member_status == "active":
        del password
        st.info("이미 가입된 부원입니다.")
        return

    new_id = _create_viewer_account(
        username=username,
        password=password,
        display_name=member["name"],
        member_id=member["id"],
        student_id=student_id_input,
    )
    del password

    if new_id is not None:
        log_activity(
            "signup_pending",
            target_table="app_users",
            target_id=str(new_id),
            description="회원가입 신청이 생성되었습니다.",
        )
        st.success(SIGNUP_SUCCESS_MSG)


# ---------------------------------------------------------------------------
# Login gate
# ---------------------------------------------------------------------------

def require_login() -> None:
    """Block page execution with login/signup UI if user is not authenticated.

    Call after apply_global_style() and before rendering page content.
    """
    # Load cookies once per run (must happen before any restore / read).
    if "user_id" in st.session_state:
        # Already logged in: skip ALL remember-me cookie/token work (no priming,
        # no DB token validation) so navigation and widget reruns stay fast.
        # Enforce the 1-day session lifetime even for a long-open tab.
        if _session_expired():
            _expire_session()
            st.warning(SESSION_EXPIRED_MSG)
            _render_login_page()
            st.stop()
        # Perform any deferred cookie writes from a just-completed login.
        _process_pending_remember()
        return

    # No active session — load cookies once and attempt remember-me restore.
    prime_cookies()
    # Try to restore a previous session from a secure 'remember me' cookie.
    # IMPORTANT: a failed restore must NOT revoke the token or clear the cookie.
    # On the first run after a refresh the cookie cache may not be populated yet
    # (frontend round-trip), and a read replica can briefly lag a just-created
    # token. Revoking here would permanently break a still-valid token. Tokens are
    # only revoked on logout / password change / reset / deactivation / real
    # expiry. An invalid cookie simply fails to restore and expires on its own
    # (<= 1 day); the next run/refresh retries restore naturally.
    restored = try_restore_session()
    if restored is not None:
        log_activity(
            "remember_me_login_restored",
            target_table="app_users",
            target_id=str(restored["user_id"]),
            description=f"{restored['display_name']} 자동 로그인 복원",
        )
        return

    _render_login_page()
    st.stop()


def _render_login_page() -> None:
    """Render centered login + signup tabs with ASBO brand."""
    st.markdown(
        """
        <style>
        .asbo-login-outer {
            display: flex;
            justify-content: center;
            padding: 3rem 1rem 2rem;
        }
        .asbo-login-logo {
            align-items: center;
            display: flex;
            gap: 0.72rem;
            margin-bottom: 1.8rem;
        }
        .asbo-login-mark {
            align-items: center;
            background: #2563eb;
            border-radius: 10px;
            color: #fff;
            display: inline-flex;
            font-size: 0.78rem;
            font-weight: 850;
            height: 2.4rem;
            justify-content: center;
            width: 2.4rem;
        }
        .asbo-login-brand-name {
            color: #172554;
            font-size: 1.5rem;
            font-weight: 800;
            letter-spacing: -0.03em;
            line-height: 1.1;
        }
        .asbo-login-brand-sub {
            color: #6b7280;
            font-size: 0.78rem;
            margin-top: 0.12rem;
        }
        </style>
        <div class="asbo-login-outer">
          <div class="asbo-login-logo">
            <div class="asbo-login-mark">AS</div>
            <div>
              <div class="asbo-login-brand-name">ASBO</div>
              <div class="asbo-login-brand-sub">Smart Baking Operation System</div>
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Reading a cookie here also instantiates the cookie manager so that
    # set/delete work later in this run. Falls back to "" if cookies unavailable.
    remembered_username = get_remembered_username()
    cookies_ok = cookies_available()
    _cookie_help = (
        None if cookies_ok
        else "서버에 extra-streamlit-components 설치 후 사용할 수 있습니다."
    )

    _, col, _ = st.columns([1, 2, 1])
    with col:
        tab_login, tab_signup = st.tabs(["로그인", "회원가입"])

        with tab_login:
            with st.form("asbo_login_form"):
                st.subheader("로그인")
                username = st.text_input(
                    "사용자 이름", value=remembered_username, placeholder="username"
                )
                password = st.text_input(
                    "비밀번호", type="password", placeholder="••••••••"
                )
                remember_id = st.checkbox(
                    "아이디 기억하기",
                    value=bool(remembered_username) and cookies_ok,
                    disabled=not cookies_ok,
                    help=_cookie_help,
                )
                keep_logged_in = st.checkbox(
                    "로그인 상태 유지",
                    disabled=not cookies_ok,
                    help=_cookie_help,
                )
                submitted = st.form_submit_button(
                    "로그인", use_container_width=True, type="primary"
                )

            # Surface exactly why persistence may be unavailable.
            if not cookies_ok:
                st.caption(
                    "ℹ️ '아이디 기억하기'·'로그인 상태 유지' 기능이 서버에 설치되지 "
                    "않았습니다. requirements.txt 재설치(재배포)가 필요합니다."
                )
            elif not _remember_table_ready():
                st.caption(
                    "ℹ️ '로그인 상태 유지'를 사용하려면 user_remember_tokens 테이블 "
                    "생성이 필요합니다. ('아이디 기억하기'는 바로 사용할 수 있습니다.)"
                )

            if submitted:
                if not username or not password:
                    st.error("사용자 이름과 비밀번호를 모두 입력해 주세요.")
                else:
                    user = check_password(username.strip(), password)
                    if user and user.get("pending"):
                        st.error("관리자 승인 대기 중입니다.")
                    elif user:
                        st.session_state["user_id"] = user["user_id"]
                        st.session_state["username"] = user["username"]
                        st.session_state["display_name"] = user["display_name"]
                        st.session_state["role"] = user["role"]
                        st.session_state["member_id"] = user["member_id"]
                        # Start the 1-day session clock.
                        st.session_state["login_at"] = time.time()

                        # Defer cookie writes to the next run. Writing a cookie and
                        # calling st.rerun() in the same run discards the cookie
                        # component before the browser applies it, so the cookie
                        # would never persist. _process_pending_remember() writes
                        # them on the next (normally-completing) run.
                        st.session_state["_pending_remember"] = {
                            "remember_id": bool(remember_id),
                            "keep_logged_in": bool(keep_logged_in),
                            "user_id": user["user_id"],
                            "username": user["username"],
                        }

                        log_activity(
                            "login",
                            target_table="app_users",
                            target_id=str(user["user_id"]),
                            description=f"{user['display_name']} 로그인 성공",
                        )
                        st.rerun()
                    else:
                        st.error("사용자 이름 또는 비밀번호가 올바르지 않습니다.")

        with tab_signup:
            st.subheader("회원가입")
            _render_signup_form()
