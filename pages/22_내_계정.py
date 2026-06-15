import _asbo_bootstrap  # noqa: F401  (puts src/ on sys.path)
import streamlit as st
from sqlalchemy import text

from asbo.core.activity_logger import log_activity
from asbo.core.auth import get_current_user, get_password_hash, require_login, verify_password
from asbo.core.database import clear_data_caches, get_connection
from asbo.core.remember import clear_remember_me, revoke_all_tokens_for_user
from asbo.ui.layout import render_page_header, render_section_header
from asbo.ui.navigation import render_grouped_sidebar_nav, render_top_nav
from asbo.ui.styles import apply_global_style

st.set_page_config(
    page_title="ASBO 내 계정",
    page_icon="👤",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="My Account")
render_top_nav("My Account")

render_page_header("내 계정", "계정 정보를 확인하고 비밀번호를 변경합니다.")

_ROLE_LABELS = {"admin": "관리자", "manager": "운영진", "viewer": "열람"}

user = get_current_user()
user_id = int(user["user_id"])


def _load_account_row(uid: int) -> dict | None:
    """Fetch student_id and password_hash for the current user. Never displayed together."""
    try:
        conn = get_connection()
        with conn.session as session:
            row = session.execute(
                text("""
                    SELECT student_id, password_hash
                    FROM app_users
                    WHERE id = :id
                    LIMIT 1
                """),
                {"id": uid},
            ).fetchone()
        if row is None:
            return None
        return {
            "student_id": str(row.student_id) if row.student_id else None,
            "password_hash": str(row.password_hash),
        }
    except Exception:
        return None


def _update_password_hash(uid: int, new_hash: str) -> bool:
    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                text("UPDATE app_users SET password_hash = :h WHERE id = :id"),
                {"h": new_hash, "id": uid},
            )
            session.commit()
            clear_data_caches()
        return True
    except Exception:
        return False


# ── Account info ────────────────────────────────────────────────────────────

render_section_header("계정 정보")

account_row = _load_account_row(user_id)
student_id = account_row["student_id"] if account_row else None

info_col1, info_col2 = st.columns(2)
with info_col1:
    st.text_input("사용자 이름", value=user["username"], disabled=True)
    st.text_input("표시 이름", value=user["display_name"], disabled=True)
with info_col2:
    st.text_input("권한", value=_ROLE_LABELS.get(user["role"], user["role"]), disabled=True)
    if student_id:
        st.text_input("학번", value=student_id, disabled=True)

# ── Password change ──────────────────────────────────────────────────────────

st.divider()
render_section_header("비밀번호 변경")

if "pw_change_success" in st.session_state:
    st.success(st.session_state.pop("pw_change_success"))

with st.form("change_password_form", clear_on_submit=True):
    current_pw = st.text_input("현재 비밀번호", type="password")
    new_pw = st.text_input("새 비밀번호", type="password", placeholder="8자 이상")
    confirm_pw = st.text_input("새 비밀번호 확인", type="password")
    submitted = st.form_submit_button("비밀번호 변경", type="primary")

if submitted:
    if not current_pw or not new_pw or not confirm_pw:
        st.error("모든 항목을 입력해 주세요.")
    elif len(new_pw) < 8:
        del current_pw, new_pw, confirm_pw
        st.error("새 비밀번호는 8자 이상이어야 합니다.")
    elif new_pw != confirm_pw:
        del current_pw, new_pw, confirm_pw
        st.error("새 비밀번호가 일치하지 않습니다.")
    else:
        del confirm_pw
        row = _load_account_row(user_id)
        stored_hash = row["password_hash"] if row else None
        if stored_hash is None or not verify_password(current_pw, stored_hash):
            del current_pw, new_pw, stored_hash
            st.error("현재 비밀번호가 올바르지 않습니다.")
        elif verify_password(new_pw, stored_hash):
            del current_pw, new_pw, stored_hash
            st.error("새 비밀번호는 현재 비밀번호와 달라야 합니다.")
        else:
            del current_pw, stored_hash
            try:
                new_hash = get_password_hash(new_pw)
            except RuntimeError:
                del new_pw
                st.error("처리 중 문제가 발생했습니다. 잠시 후 다시 시도해주세요.")
                st.stop()
            del new_pw
            ok = _update_password_hash(user_id, new_hash)
            del new_hash
            if ok:
                log_activity(
                    "password_changed",
                    target_table="app_users",
                    target_id=str(user_id),
                    description="사용자가 비밀번호를 변경했습니다.",
                )
                # Invalidate all auto-login tokens for this user and clear the
                # current remember-me cookie (the current session continues).
                revoke_all_tokens_for_user(user_id)
                clear_remember_me()
                log_activity(
                    "remember_tokens_revoked_after_password_change",
                    target_table="app_users",
                    target_id=str(user_id),
                    description="비밀번호 변경으로 자동 로그인 토큰 전체 무효화",
                )
                st.session_state["pw_change_success"] = "비밀번호가 성공적으로 변경되었습니다."
                st.rerun()
            else:
                st.error("비밀번호 변경 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.")
