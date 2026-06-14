import _asbo_bootstrap  # noqa: F401  (puts src/ on sys.path)
import pandas as pd
import streamlit as st
from sqlalchemy import text

from asbo.core.auth import require_login
from asbo.core.permissions import can_admin
from asbo.core.database import get_connection
from asbo.ui.layout import render_page_header, render_section_header
from asbo.ui.navigation import render_grouped_sidebar_nav, render_top_nav
from asbo.ui.styles import apply_global_style

st.set_page_config(
    page_title="ASBO 활동 로그",
    page_icon="📋",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Activity Log")
render_top_nav("Activity Log")

render_page_header(
    "활동 로그",
    "시스템 내 주요 작업 이력을 조회합니다.",
)

if not can_admin():
    st.error("활동 로그는 관리자 권한이 필요합니다.")
    st.stop()

ACTION_TYPE_LABELS = {
    "login": "로그인",
    "logout": "로그아웃",
    "signup": "신규 가입",
    "signup_pending": "회원가입 신청",
    "user_created": "사용자 생성",
    "user_approved": "회원가입 승인",
    "user_rejected": "회원가입 거절",
    "user_role_changed": "권한/상태 변경",
    "purchase_registered": "구매 등록",
    "stock_added": "재고 추가",
    "stock_updated": "재고 수정",
    "stock_deleted": "재고 삭제",
    "stock_adjusted": "재고 폐기·조정",
    "reorder_threshold_updated": "발주 기준 저장",
    "recipe_created": "레시피 생성",
    "session_created": "세션 생성",
    "session_copied": "세션 복사",
    "session_updated": "세션 수정",
    "session_completed": "세션 완료",
    "session_member_added": "참여 부원 추가",
    "session_member_removed": "참여 부원 제거",
    "session_recipe_added": "세션 레시피 추가",
    "session_recipe_removed": "세션 레시피 제거",
    "fefo_deducted": "FEFO 재고 차감",
    "income_registered": "수입 등록",
    "budget_saved": "예산 목표 저장",
    "password_changed": "비밀번호 변경",
    "password_reset_by_admin": "비밀번호 초기화 (관리자)",
}


@st.cache_data(ttl=30)
def load_activity_logs(
    username_filter: str,
    action_type_filter: str,
    date_from: str,
    date_to: str,
) -> pd.DataFrame:
    try:
        conn = get_connection()
        conditions = ["created_at::date BETWEEN :date_from AND :date_to"]
        params: dict = {"date_from": date_from, "date_to": date_to}

        if username_filter:
            conditions.append("username ILIKE :username")
            params["username"] = f"%{username_filter}%"
        if action_type_filter:
            conditions.append("action_type = :action_type")
            params["action_type"] = action_type_filter

        where = " AND ".join(conditions)
        with conn.session as session:
            rows = session.execute(
                text(f"""
                    SELECT created_at, username, action_type,
                           target_table, target_id, description
                    FROM activity_logs
                    WHERE {where}
                    ORDER BY created_at DESC
                    LIMIT 1000
                """),
                params,
            ).fetchall()
        return pd.DataFrame(rows, columns=[
            "created_at", "username", "action_type",
            "target_table", "target_id", "description",
        ])
    except Exception:
        return pd.DataFrame()


render_section_header("필터")

filter_col1, filter_col2, filter_col3, filter_col4 = st.columns([2, 2, 2, 2])

with filter_col1:
    username_filter = st.text_input("사용자 이름", placeholder="일부 입력 가능")
with filter_col2:
    action_options = {"": "전체 작업"} | ACTION_TYPE_LABELS
    selected_action_key = st.selectbox(
        "작업 유형",
        options=list(action_options.keys()),
        format_func=lambda k: action_options[k],
    )
with filter_col3:
    import datetime
    date_from = st.date_input("시작 날짜", value=datetime.date.today() - datetime.timedelta(days=30))
with filter_col4:
    date_to = st.date_input("종료 날짜", value=datetime.date.today())

st.divider()
render_section_header("활동 로그")

logs_df = load_activity_logs(
    username_filter=username_filter.strip(),
    action_type_filter=selected_action_key,
    date_from=str(date_from),
    date_to=str(date_to),
)

if logs_df.empty:
    st.info("조건에 맞는 활동 로그가 없습니다.")
else:
    display_df = logs_df.copy()
    display_df["created_at"] = pd.to_datetime(
        display_df["created_at"], errors="coerce"
    ).dt.strftime("%Y-%m-%d %H:%M:%S")
    display_df["action_type"] = display_df["action_type"].map(
        lambda a: ACTION_TYPE_LABELS.get(a, a)
    )
    display_df = display_df.rename(
        columns={
            "created_at": "일시",
            "username": "사용자",
            "action_type": "작업 유형",
            "target_table": "대상 테이블",
            "target_id": "대상 ID",
            "description": "설명",
        }
    )

    st.dataframe(display_df, use_container_width=True, hide_index=True)
    st.caption(f"총 {len(display_df)}건 (최대 1,000건 표시)")

    csv_bytes = display_df.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        label="CSV 다운로드",
        data=csv_bytes,
        file_name=f"activity_log_{date_from}_{date_to}.csv",
        mime="text/csv",
    )
