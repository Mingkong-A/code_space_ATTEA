import _asbo_bootstrap  # noqa: F401  (puts src/ on sys.path)
import pandas as pd
import streamlit as st
from sqlalchemy import text

from asbo.core.activity_logger import log_activity
from asbo.core.auth import MEMBER_NOT_FOUND_MSG, _find_member, _username_exists, create_user_account, get_password_hash, require_login
from asbo.core.permissions import ADMIN_ONLY_MSG, can_admin
from asbo.core.database import clear_data_caches, get_connection, run_query
from asbo.core.remember import revoke_all_tokens_for_user
from asbo.ui.layout import render_page_header, render_section_header
from asbo.ui.navigation import render_grouped_sidebar_nav, render_top_nav
from asbo.ui.styles import apply_global_style

st.set_page_config(
    page_title="ASBO 사용자 관리",
    page_icon="👤",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="User Management")
render_top_nav("User Management")

render_page_header(
    "사용자 관리",
    "ASBO 시스템 사용자를 조회하고 권한과 활성화 상태를 관리합니다.",
)

if not can_admin():
    st.error(ADMIN_ONLY_MSG)
    st.stop()

_ROLE_OPTIONS = ["admin", "manager", "viewer"]
_ROLE_LABELS = {"admin": "관리자", "manager": "운영진", "viewer": "열람"}


def load_users():
    return run_query(
        """
        SELECT id, username, display_name, student_id, role, is_active, created_at
        FROM app_users
        ORDER BY created_at DESC NULLS LAST
        """,
        "사용자 목록을 불러오는 중 오류가 발생했습니다.",
    )


def load_pending_users():
    return run_query(
        """
        SELECT id, username, display_name, student_id, role, created_at
        FROM app_users
        WHERE is_active = FALSE
        ORDER BY created_at ASC NULLS LAST
        """,
        "승인 대기 사용자 목록을 불러오는 중 오류가 발생했습니다.",
    )


def approve_user(user_id: int) -> bool:
    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                text("UPDATE app_users SET is_active = TRUE WHERE id = :id"),
                {"id": user_id},
            )
            session.commit()
            clear_data_caches()
        return True
    except Exception:
        return False


def delete_pending_user(user_id: int) -> bool:
    """Delete a pending account (is_active=False). Safe — pending users have no activity data."""
    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                text("DELETE FROM app_users WHERE id = :id AND is_active = FALSE"),
                {"id": user_id},
            )
            session.commit()
            clear_data_caches()
        return True
    except Exception:
        return False


def reset_user_password(user_id: int, new_hash: str) -> bool:
    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                text("UPDATE app_users SET password_hash = :h WHERE id = :id"),
                {"h": new_hash, "id": user_id},
            )
            session.commit()
            clear_data_caches()
        return True
    except Exception:
        return False


def update_user(user_id: int, role: str, is_active: bool) -> bool:
    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                text("""
                    UPDATE app_users
                    SET role = :role, is_active = :is_active
                    WHERE id = :user_id
                """),
                {"role": role, "is_active": is_active, "user_id": user_id},
            )
            session.commit()
            clear_data_caches()
        return True
    except Exception:
        return False


if "user_mgmt_success" in st.session_state:
    st.success(st.session_state.pop("user_mgmt_success"))

tab_pending, tab_list, tab_create, tab_edit, tab_reset = st.tabs(
    ["회원가입 승인 대기", "사용자 목록", "사용자 등록", "권한 및 상태 변경", "비밀번호 초기화"]
)


with tab_pending:
    render_section_header("회원가입 승인 대기")
    pending_df = load_pending_users()

    if pending_df.empty:
        st.info("승인 대기 계정이 없습니다.")
    else:
        display_pending = pending_df.copy()
        display_pending["role"] = display_pending["role"].map(
            lambda r: _ROLE_LABELS.get(r, r)
        )
        if "created_at" in display_pending.columns:
            display_pending["created_at"] = pd.to_datetime(
                display_pending["created_at"], errors="coerce"
            ).dt.strftime("%Y-%m-%d %H:%M")
        display_pending = display_pending.rename(
            columns={
                "username": "사용자 이름",
                "display_name": "표시 이름",
                "student_id": "학번",
                "role": "권한",
                "created_at": "신청 일시",
            }
        )
        st.dataframe(
            display_pending.drop(columns=["id"], errors="ignore"),
            use_container_width=True,
            hide_index=True,
        )
        st.caption(f"승인 대기 중인 계정 {len(pending_df)}명 (비밀번호 해시는 표시되지 않습니다)")

        pending_label_map = {
            int(row["id"]): f"{row['username']} ({row['display_name'] or row['username']})"
            for _, row in pending_df.iterrows()
        }

        st.divider()
        approve_col, reject_col = st.columns(2)

        with approve_col:
            render_section_header("승인하기")
            selected_approve_id = st.selectbox(
                "승인할 사용자",
                options=list(pending_label_map.keys()),
                format_func=lambda uid: pending_label_map[uid],
                key="approve_user_select",
            )
            if st.button("승인하기", type="primary", key="approve_user_btn"):
                approve_row = pending_df[pending_df["id"] == selected_approve_id].iloc[0]
                if approve_user(int(selected_approve_id)):
                    log_activity(
                        "user_approved",
                        target_table="app_users",
                        target_id=str(selected_approve_id),
                        description="관리자가 회원가입 신청을 승인했습니다.",
                    )
                    st.session_state["user_mgmt_success"] = (
                        f"'{approve_row['username']}' 계정이 승인되었습니다."
                    )
                    st.rerun()
                else:
                    st.error("승인 처리 중 오류가 발생했습니다.")

        with reject_col:
            render_section_header("거절하기")
            selected_reject_id = st.selectbox(
                "거절할 사용자",
                options=list(pending_label_map.keys()),
                format_func=lambda uid: pending_label_map[uid],
                key="reject_user_select",
            )
            reject_row = pending_df[pending_df["id"] == selected_reject_id].iloc[0]
            confirm_reject = st.checkbox(
                f"'{reject_row['username']}' 계정 신청을 거절하는 것에 동의합니다.",
                key="reject_confirm_checkbox",
            )
            if st.button(
                "거절하기",
                key="reject_user_btn",
                disabled=not confirm_reject,
            ):
                if delete_pending_user(int(selected_reject_id)):
                    log_activity(
                        "user_rejected",
                        target_table="app_users",
                        target_id=str(selected_reject_id),
                        description="관리자가 회원가입 신청을 거절했습니다.",
                    )
                    st.session_state["user_mgmt_success"] = (
                        f"'{reject_row['username']}' 계정 신청이 거절되었습니다."
                    )
                    st.rerun()
                else:
                    st.error("거절 처리 중 오류가 발생했습니다.")


with tab_list:
    render_section_header("전체 사용자 목록")
    users_df = load_users()

    if users_df.empty:
        st.info("등록된 사용자가 없습니다.")
    else:
        display_df = users_df.copy()
        display_df["role"] = display_df["role"].map(
            lambda r: _ROLE_LABELS.get(r, r)
        )
        display_df["is_active"] = display_df["is_active"].map(
            lambda x: "활성" if x else "비활성"
        )
        if "created_at" in display_df.columns:
            display_df["created_at"] = pd.to_datetime(
                display_df["created_at"], errors="coerce"
            ).dt.strftime("%Y-%m-%d %H:%M")
        display_df = display_df.rename(
            columns={
                "username": "사용자 이름",
                "display_name": "표시 이름",
                "student_id": "학번",
                "role": "권한",
                "is_active": "상태",
                "created_at": "가입 일시",
            }
        )
        st.dataframe(
            display_df.drop(columns=["id"], errors="ignore"),
            use_container_width=True,
            hide_index=True,
        )
        st.caption(f"전체 {len(users_df)}명 (비밀번호 해시는 표시되지 않습니다)")


with tab_create:
    render_section_header("사용자 수동 등록")
    st.info(
        "관리자가 직접 계정을 생성합니다. "
        "부원 연결 항목을 채우면 이름·학번으로 부원 명단과 자동 연결됩니다."
    )

    with st.form("admin_create_user_form", clear_on_submit=True):
        create_col1, create_col2 = st.columns(2)
        with create_col1:
            new_username = st.text_input("사용자 이름 (로그인 ID) *")
            new_display_name = st.text_input(
                "표시 이름 (비울 경우 사용자 이름 사용)"
            )
            new_password = st.text_input(
                "비밀번호 *", type="password", placeholder="8자 이상"
            )
            new_password_confirm = st.text_input("비밀번호 확인 *", type="password")
        with create_col2:
            new_role = st.selectbox(
                "권한 *",
                options=_ROLE_OPTIONS,
                format_func=lambda r: _ROLE_LABELS.get(r, r),
            )
            st.caption("부원 연결 (선택) — 이름과 학번으로 부원 명단과 연결합니다.")
            new_member_name = st.text_input("이름 (부원 검색용, 선택)")
            new_member_student_id = st.text_input("학번 (부원 검색용, 선택)")

        submitted_create = st.form_submit_button("계정 생성", type="primary")

    if submitted_create:
        new_username = new_username.strip()
        new_display_name = new_display_name.strip()
        new_member_name = new_member_name.strip()
        new_member_student_id = new_member_student_id.strip()

        if not new_username or not new_password or not new_password_confirm:
            st.error("사용자 이름과 비밀번호를 모두 입력해 주세요.")
        elif len(new_password) < 8:
            del new_password, new_password_confirm
            st.error("비밀번호는 8자 이상이어야 합니다.")
        elif new_password != new_password_confirm:
            del new_password, new_password_confirm
            st.error("비밀번호가 일치하지 않습니다.")
        elif _username_exists(new_username):
            del new_password, new_password_confirm
            st.error("이미 사용 중인 사용자 이름입니다.")
        else:
            del new_password_confirm

            linked_member_id = None
            linked_student_id = None

            if new_member_name and new_member_student_id:
                member = _find_member(new_member_name, new_member_student_id)
                if member is None:
                    del new_password
                    st.error(MEMBER_NOT_FOUND_MSG)
                    st.stop()
                linked_member_id = member["id"]
                linked_student_id = new_member_student_id

            ok, err = create_user_account(
                username=new_username,
                password=new_password,
                display_name=new_display_name or new_username,
                role=new_role,
                member_id=linked_member_id,
                student_id=linked_student_id,
            )
            del new_password

            if ok:
                role_label = _ROLE_LABELS.get(new_role, new_role)
                log_activity(
                    "user_created",
                    target_table="app_users",
                    description=f"'{new_username}' 생성, 권한: {role_label}",
                )
                st.session_state["user_mgmt_success"] = (
                    f"사용자 '{new_username}'이(가) {role_label} 권한으로 생성되었습니다."
                )
                st.rerun()
            else:
                st.error(err or "계정 생성 중 오류가 발생했습니다.")


with tab_edit:
    render_section_header("권한 및 상태 변경")
    users_df_edit = load_users()

    if users_df_edit.empty:
        st.info("등록된 사용자가 없습니다.")
    else:
        edit_label_map = {
            int(row["id"]): (
                f"{row['username']} "
                f"({row['display_name'] or row['username']} / "
                f"{_ROLE_LABELS.get(row['role'], row['role'])} / "
                f"{'활성' if row['is_active'] else '비활성'})"
            )
            for _, row in users_df_edit.iterrows()
        }

        selected_user_id = st.selectbox(
            "수정할 사용자 선택",
            options=list(edit_label_map.keys()),
            format_func=lambda uid: edit_label_map[uid],
        )

        selected_user = users_df_edit[
            users_df_edit["id"] == selected_user_id
        ].iloc[0]

        current_role = str(selected_user["role"])
        current_active = bool(selected_user["is_active"])
        current_user_id = st.session_state.get("user_id")

        if int(selected_user_id) == int(current_user_id or -1):
            st.warning(
                "자신의 계정을 수정하고 있습니다. "
                "권한을 낮추면 관리자 기능을 즉시 사용할 수 없게 됩니다."
            )

        with st.form("admin_edit_user_form"):
            edit_col1, edit_col2 = st.columns(2)
            with edit_col1:
                new_role = st.selectbox(
                    "권한",
                    options=_ROLE_OPTIONS,
                    index=(
                        _ROLE_OPTIONS.index(current_role)
                        if current_role in _ROLE_OPTIONS
                        else 2
                    ),
                    format_func=lambda r: _ROLE_LABELS.get(r, r),
                    key="edit_user_role",
                )
            with edit_col2:
                new_active = st.checkbox(
                    "계정 활성화",
                    value=current_active,
                    key="edit_user_active",
                )

            submitted_edit = st.form_submit_button("변경 저장", type="primary")

        if submitted_edit:
            if update_user(int(selected_user_id), new_role, new_active):
                log_activity(
                    "user_role_changed",
                    target_table="app_users",
                    target_id=str(selected_user_id),
                    description=(
                        f"'{selected_user['username']}' 권한: "
                        f"{_ROLE_LABELS.get(new_role, new_role)}, "
                        f"상태: {'활성' if new_active else '비활성'}"
                    ),
                )
                # On deactivation, revoke that user's auto-login tokens so a
                # lingering remember-me cookie can never restore the account.
                if not new_active:
                    revoke_all_tokens_for_user(int(selected_user_id))
                    log_activity(
                        "remember_tokens_revoked_after_deactivation",
                        target_table="app_users",
                        target_id=str(selected_user_id),
                        description="계정 비활성화로 자동 로그인 토큰 전체 무효화",
                    )
                st.session_state["user_mgmt_success"] = (
                    f"사용자 '{selected_user['username']}'의 정보가 업데이트되었습니다."
                )
                st.rerun()
            else:
                st.error("사용자 정보 수정 중 오류가 발생했습니다.")


with tab_reset:
    render_section_header("비밀번호 초기화")
    st.info(
        "관리자가 선택한 사용자의 비밀번호를 임시 비밀번호로 초기화합니다. "
        "초기화 후 해당 사용자에게 임시 비밀번호를 안전하게 전달하고 즉시 변경하도록 안내하세요."
    )

    users_df_reset = load_users()

    if users_df_reset.empty:
        st.info("등록된 사용자가 없습니다.")
    else:
        reset_label_map = {
            int(row["id"]): (
                f"{row['username']} ({row['display_name'] or row['username']})"
            )
            for _, row in users_df_reset.iterrows()
        }

        selected_reset_user_id = st.selectbox(
            "비밀번호를 초기화할 사용자",
            options=list(reset_label_map.keys()),
            format_func=lambda uid: reset_label_map[uid],
            key="reset_pw_user_select",
        )

        selected_reset_user = users_df_reset[
            users_df_reset["id"] == selected_reset_user_id
        ].iloc[0]

        if int(selected_reset_user_id) == int(st.session_state.get("user_id") or -1):
            st.warning(
                "자신의 계정 비밀번호를 초기화하려 합니다. "
                "비밀번호 변경은 '내 계정' 페이지에서 안전하게 할 수 있습니다."
            )

        with st.form("admin_reset_password_form", clear_on_submit=True):
            new_temp_pw = st.text_input(
                "임시 비밀번호", type="password", placeholder="8자 이상"
            )
            confirm_temp_pw = st.text_input("임시 비밀번호 확인", type="password")
            confirm_reset = st.checkbox(
                f"'{selected_reset_user['username']}' 사용자의 비밀번호를 "
                "초기화하는 것에 동의합니다.",
            )
            submitted_reset = st.form_submit_button("비밀번호 초기화", type="primary")

        if submitted_reset:
            if not confirm_reset:
                st.error("초기화에 동의하는 체크박스를 선택해 주세요.")
            elif not new_temp_pw or not confirm_temp_pw:
                st.error("임시 비밀번호를 입력해 주세요.")
            elif len(new_temp_pw) < 8:
                del new_temp_pw, confirm_temp_pw
                st.error("비밀번호는 8자 이상이어야 합니다.")
            elif new_temp_pw != confirm_temp_pw:
                del new_temp_pw, confirm_temp_pw
                st.error("비밀번호가 일치하지 않습니다.")
            else:
                del confirm_temp_pw
                try:
                    new_hash = get_password_hash(new_temp_pw)
                except RuntimeError:
                    del new_temp_pw
                    st.error("처리 중 문제가 발생했습니다. 잠시 후 다시 시도해주세요.")
                    st.stop()
                del new_temp_pw
                ok = reset_user_password(int(selected_reset_user_id), new_hash)
                del new_hash
                if ok:
                    log_activity(
                        "password_reset_by_admin",
                        target_table="app_users",
                        target_id=str(selected_reset_user_id),
                        description=f"관리자가 '{selected_reset_user['username']}' 비밀번호를 초기화했습니다.",
                    )
                    # Invalidate the target user's auto-login tokens so the old
                    # password's remember-me cookie can no longer restore them.
                    revoke_all_tokens_for_user(int(selected_reset_user_id))
                    log_activity(
                        "remember_tokens_revoked_after_admin_reset",
                        target_table="app_users",
                        target_id=str(selected_reset_user_id),
                        description="관리자 비밀번호 초기화로 자동 로그인 토큰 전체 무효화",
                    )
                    st.session_state["user_mgmt_success"] = (
                        f"'{selected_reset_user['username']}'의 비밀번호가 초기화되었습니다."
                    )
                    st.rerun()
                else:
                    st.error("비밀번호 초기화 중 오류가 발생했습니다.")
