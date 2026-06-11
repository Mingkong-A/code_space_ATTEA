from datetime import date

import pandas as pd
import streamlit as st
from sqlalchemy import text

from db_utils import get_connection, run_query
from session_detail.session_detail import show_session_detail
from ui_style import apply_custom_style, page_header, render_top_nav, section_title


st.set_page_config(
    page_title="ASBO Sessions",
    page_icon="🗓️",
    layout="wide",
)

apply_custom_style()
render_top_nav("Sessions")

STATUS_LABELS = {
    "planned": "예정",
    "completed": "완료",
    "cancelled": "취소",
}


def load_sessions():
    query = """
        SELECT
            bs.id,
            bs.session_date,
            bs.title,
            bs.status,
            bs.memo,
            COALESCE(sm.member_count, 0) AS member_count,
            COALESCE(sr.recipe_count, 0) AS recipe_count
        FROM baking_sessions bs
        LEFT JOIN (
            SELECT session_id, COUNT(*) AS member_count
            FROM session_members
            GROUP BY session_id
        ) sm ON bs.id = sm.session_id
        LEFT JOIN (
            SELECT session_id, COUNT(*) AS recipe_count
            FROM session_recipes
            GROUP BY session_id
        ) sr ON bs.id = sr.session_id
        ORDER BY bs.session_date DESC, bs.id DESC;
    """
    return run_query(
        query,
        "베이킹 세션 데이터를 불러오는 중 오류가 발생했습니다.",
    )


def add_session(session_date, title, status, memo):
    query = text("""
        INSERT INTO baking_sessions (session_date, title, status, memo)
        VALUES (:session_date, :title, :status, :memo);
    """)

    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                query,
                {
                    "session_date": session_date,
                    "title": title,
                    "status": status,
                    "memo": memo,
                },
            )
            session.commit()
        return True
    except Exception:
        st.error(
            "베이킹 세션을 등록하는 중 오류가 발생했습니다. "
            "입력값과 DB 연결 상태를 확인해 주세요."
        )
        return False


if "session_add_success" in st.session_state:
    st.success(st.session_state.pop("session_add_success"))

selected_session_id = st.session_state.get("selected_session_id")

if selected_session_id is not None:
    show_session_detail(int(selected_session_id))

else:
    page_header(
        "베이킹 세션 관리",
        "ATTEA 베이킹 일정을 등록하고 참여 부원, 레시피와 필요 재료를 관리합니다.",
    )

    section_title("신규 세션 등록")

    with st.expander("새 베이킹 세션 등록하기"):
        with st.form("add_baking_session_form", clear_on_submit=True):
            form_col1, form_col2 = st.columns(2)

            with form_col1:
                new_session_date = st.date_input(
                    "세션 날짜",
                    value=date.today(),
                )
                new_status = st.selectbox(
                    "상태",
                    options=list(STATUS_LABELS.keys()),
                    format_func=lambda status: STATUS_LABELS[status],
                )

            with form_col2:
                new_title = st.text_input("세션명")
                new_memo = st.text_area("메모")

            submitted_session = st.form_submit_button("세션 등록", type="primary")

            if submitted_session:
                if not new_title.strip():
                    st.error("세션명을 입력해 주세요.")
                elif add_session(
                    session_date=new_session_date,
                    title=new_title.strip(),
                    status=new_status,
                    memo=new_memo.strip(),
                ):
                    st.session_state["session_add_success"] = (
                        "새 베이킹 세션이 등록되었습니다."
                    )
                    st.rerun()

    st.divider()
    sessions_df = load_sessions()

    if sessions_df.empty:
        st.info("조회된 베이킹 세션이 없습니다.")

    else:
        sessions_df["session_date"] = pd.to_datetime(
            sessions_df["session_date"]
        )

        section_title("세션 현황")

        today = pd.Timestamp(date.today())
        planned_count = len(
            sessions_df[sessions_df["status"] == "planned"]
        )
        completed_count = len(
            sessions_df[sessions_df["status"] == "completed"]
        )
        upcoming_count = len(
            sessions_df[
                (sessions_df["status"] == "planned")
                & (sessions_df["session_date"] >= today)
            ]
        )

        metric_col1, metric_col2, metric_col3, metric_col4 = st.columns(4)

        with metric_col1:
            st.metric("전체 세션", f"{len(sessions_df)}건")
        with metric_col2:
            st.metric("예정 세션", f"{planned_count}건")
        with metric_col3:
            st.metric("완료 세션", f"{completed_count}건")
        with metric_col4:
            st.metric("다가오는 세션", f"{upcoming_count}건")

        st.divider()
        section_title("세션 필터")

        filter_col1, filter_col2, filter_col3 = st.columns(3)
        status_options = sorted(
            sessions_df["status"].dropna().unique().tolist()
        )

        with filter_col1:
            selected_statuses = st.multiselect(
                "상태 필터",
                options=status_options,
                default=status_options,
                format_func=lambda status: STATUS_LABELS.get(
                    status,
                    status,
                ),
            )

        with filter_col2:
            start_date = st.date_input(
                "시작 날짜",
                value=sessions_df["session_date"].min().date(),
                key="session_filter_start_date",
            )

        with filter_col3:
            end_date = st.date_input(
                "종료 날짜",
                value=sessions_df["session_date"].max().date(),
                key="session_filter_end_date",
            )

        filtered_df = sessions_df.copy()

        if selected_statuses:
            filtered_df = filtered_df[
                filtered_df["status"].isin(selected_statuses)
            ].copy()
        else:
            filtered_df = filtered_df.iloc[0:0].copy()

        filtered_df = filtered_df[
            (filtered_df["session_date"].dt.date >= start_date)
            & (filtered_df["session_date"].dt.date <= end_date)
        ].sort_values(
            by=["session_date", "id"],
            ascending=[False, False],
        )

        st.divider()
        section_title("세션 목록")

        if start_date > end_date:
            st.warning("시작 날짜는 종료 날짜보다 늦을 수 없습니다.")
        elif filtered_df.empty:
            st.info("조회 조건에 맞는 세션이 없습니다.")
        else:
            header_cols = st.columns([2, 3, 1.5, 1.5, 1.5, 1])
            for column, label in zip(
                header_cols,
                ["날짜", "세션명", "상태", "참여 부원", "레시피", "관리"],
            ):
                with column:
                    st.write(label)

            st.divider()

            for _, row in filtered_df.iterrows():
                row_cols = st.columns([2, 3, 1.5, 1.5, 1.5, 1])

                with row_cols[0]:
                    st.write(row["session_date"].strftime("%Y-%m-%d"))
                with row_cols[1]:
                    st.write(row["title"])
                with row_cols[2]:
                    st.write(
                        STATUS_LABELS.get(row["status"], row["status"])
                    )
                with row_cols[3]:
                    st.write(f"{int(row['member_count'])}명")
                with row_cols[4]:
                    st.write(f"{int(row['recipe_count'])}개")
                with row_cols[5]:
                    if st.button(
                        "상세 관리",
                        key=f"session_detail_{row['id']}",
                    ):
                        st.session_state["selected_session_id"] = int(
                            row["id"]
                        )
                        st.rerun()
