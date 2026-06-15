import _asbo_bootstrap  # noqa: F401  (puts src/ on sys.path)
import streamlit as st
from sqlalchemy import text

from asbo.core.database import clear_data_caches, get_connection, run_query
from asbo.core.auth import require_login
from asbo.core.permissions import PERMISSION_MSG, has_role
from asbo.ui.components import danger_notice
from asbo.ui.layout import render_page_header, render_section_header
from asbo.ui.navigation import render_grouped_sidebar_nav, render_top_nav
from asbo.ui.styles import apply_global_style

st.set_page_config(
    page_title="ATTEA 부원",
    page_icon="👥",
    layout="wide"
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Members")
render_top_nav("Members")

render_page_header(
    "부원 정보 관리",
    "ATTEA 부원 정보와 제과·제빵 숙련도를 조회하고 관리합니다."
)


def load_members():
    query = """
        SELECT
            id::TEXT AS id,
            name,
            student_id,
            role,
            pastry_score,
            bakery_score
        FROM members
        ORDER BY name;
    """

    return run_query(
        query,
        "부원 데이터를 불러오는 중 오류가 발생했습니다.",
    )


def add_member(name, student_id, role, pastry_score, bakery_score):
    query = text("""
        INSERT INTO members (
            name,
            student_id,
            role,
            pastry_score,
            bakery_score
        )
        VALUES (
            :name,
            :student_id,
            :role,
            :pastry_score,
            :bakery_score
        );
    """)

    try:
        conn = get_connection()

        with conn.session as session:
            session.execute(
                query,
                {
                    "name": name,
                    "student_id": student_id,
                    "role": role,
                    "pastry_score": pastry_score,
                    "bakery_score": bakery_score
                }
            )
            session.commit()
            clear_data_caches()

        return True

    except Exception:
        st.error("부원 정보를 등록하는 중 오류가 발생했습니다. 입력값과 DB 연결 상태를 확인해 주세요.")
        return False


def delete_member(member_id):
    query = text("""
        DELETE FROM members
        WHERE id = :member_id;
    """)

    try:
        conn = get_connection()

        with conn.session as session:
            session.execute(
                query,
                {
                    "member_id": member_id
                }
            )
            session.commit()
            clear_data_caches()

        return True

    except Exception:
        st.error("부원 정보를 삭제하는 중 오류가 발생했습니다. DB 연결 상태를 확인해 주세요.")
        return False


if "member_add_success" in st.session_state:
    st.success(st.session_state["member_add_success"])
    del st.session_state["member_add_success"]

if "member_delete_success" in st.session_state:
    st.success(st.session_state["member_delete_success"])
    del st.session_state["member_delete_success"]

if st.session_state.pop("reset_member_delete_confirmation", False):
    st.session_state["confirm_member_delete"] = False


# Load once, then group by workflow: 목록(조회) / 신규 등록 / 부원 삭제.
raw_df = load_members()

member_tab_list, member_tab_add, member_tab_delete = st.tabs(
    ["부원 목록", "신규 등록", "부원 삭제"]
)


with member_tab_list:
    render_section_header("부원 조회 조건")

    if raw_df.empty:
        st.info("조회된 데이터가 없습니다.")
    else:
        display_df = raw_df.drop(columns=["id"]).rename(
            columns={
                "name": "이름",
                "student_id": "학번",
                "role": "역할",
                "pastry_score": "제과 숙련도",
                "bakery_score": "제빵 숙련도"
            }
        )

        filter_col1, filter_col2, filter_col3 = st.columns(3)

        with filter_col1:
            role_options = sorted(display_df["역할"].dropna().unique().tolist())
            selected_roles = st.multiselect(
                "역할 필터",
                options=role_options,
                default=role_options
            )

        with filter_col2:
            min_pastry_score = st.slider(
                "최소 제과 숙련도",
                min_value=0,
                max_value=100,
                value=0,
                step=5
            )

        with filter_col3:
            min_bakery_score = st.slider(
                "최소 제빵 숙련도",
                min_value=0,
                max_value=100,
                value=0,
                step=5
            )

        sort_option = st.selectbox(
            "정렬 기준",
            [
                "이름 오름차순",
                "제과 숙련도 높은 순",
                "제빵 숙련도 높은 순",
                "평균 숙련도 높은 순"
            ]
        )

        filtered_df = display_df.copy()

        if selected_roles:
            filtered_df = filtered_df[filtered_df["역할"].isin(selected_roles)].copy()
        else:
            filtered_df = filtered_df.iloc[0:0].copy()

        filtered_df = filtered_df[
            (filtered_df["제과 숙련도"] >= min_pastry_score) &
            (filtered_df["제빵 숙련도"] >= min_bakery_score)
        ].copy()

        filtered_df["평균 숙련도"] = (
            filtered_df["제과 숙련도"] + filtered_df["제빵 숙련도"]
        ) / 2

        if sort_option == "이름 오름차순":
            filtered_df = filtered_df.sort_values(by="이름", ascending=True)
        elif sort_option == "제과 숙련도 높은 순":
            filtered_df = filtered_df.sort_values(by="제과 숙련도", ascending=False)
        elif sort_option == "제빵 숙련도 높은 순":
            filtered_df = filtered_df.sort_values(by="제빵 숙련도", ascending=False)
        elif sort_option == "평균 숙련도 높은 순":
            filtered_df = filtered_df.sort_values(by="평균 숙련도", ascending=False)

        st.divider()

        render_section_header("조회 결과 요약")

        metric_col1, metric_col2, metric_col3 = st.columns(3)

        with metric_col1:
            st.metric("조회된 부원 수", f"{len(filtered_df)}명")

        with metric_col2:
            if filtered_df.empty:
                st.metric("평균 제과 숙련도", "0.0점")
            else:
                st.metric("평균 제과 숙련도", f"{filtered_df['제과 숙련도'].mean():.1f}점")

        with metric_col3:
            if filtered_df.empty:
                st.metric("평균 제빵 숙련도", "0.0점")
            else:
                st.metric("평균 제빵 숙련도", f"{filtered_df['제빵 숙련도'].mean():.1f}점")

        st.divider()

        render_section_header("부원 목록")

        if filtered_df.empty:
            st.info("조회된 데이터가 없습니다.")
        else:
            st.dataframe(
                filtered_df,
                use_container_width=True,
                hide_index=True
            )


with member_tab_add:
    render_section_header("신규 부원 등록")

    if not has_role("admin", "manager"):
        st.info(PERMISSION_MSG)
    else:
        with st.expander("부원 추가하기", expanded=True):
            with st.form("add_member_form", clear_on_submit=True):
                input_col1, input_col2 = st.columns(2)

                with input_col1:
                    name = st.text_input("이름")
                    student_id = st.text_input("학번")

                with input_col2:
                    role = st.selectbox(
                        "역할",
                        ["부원", "회장", "부회장", "총무", "운영진"]
                    )

                score_col1, score_col2 = st.columns(2)

                with score_col1:
                    pastry_score = st.number_input(
                        "제과 숙련도",
                        min_value=0.0,
                        max_value=100.0,
                        value=0.0,
                        step=1.0
                    )

                with score_col2:
                    bakery_score = st.number_input(
                        "제빵 숙련도",
                        min_value=0.0,
                        max_value=100.0,
                        value=0.0,
                        step=1.0
                    )

                submitted = st.form_submit_button("부원 등록", type="primary")

                if submitted:
                    name = name.strip()
                    student_id = student_id.strip()

                    if not name:
                        st.error("이름을 입력해 주세요.")
                    elif not student_id:
                        st.error("학번을 입력해 주세요.")
                    else:
                        is_success = add_member(
                            name=name,
                            student_id=student_id,
                            role=role,
                            pastry_score=pastry_score,
                            bakery_score=bakery_score
                        )

                        if is_success:
                            st.session_state["member_add_success"] = "신규 부원 정보가 등록되었습니다."
                            st.rerun()


with member_tab_delete:
    render_section_header("부원 삭제")

    if raw_df.empty:
        st.info("조회된 데이터가 없습니다.")
    elif not has_role("admin", "manager"):
        st.info(PERMISSION_MSG)
    else:
        with st.expander("부원 삭제하기", expanded=False):
            label_map = {}

            for _, row in raw_df.iterrows():
                label_map[row["id"]] = f"{row['name']} ({row['student_id']} / {row['role']})"

            selected_member_id = st.selectbox(
                "삭제할 부원 선택",
                options=list(label_map.keys()),
                format_func=lambda member_id: label_map[member_id]
            )

            selected_member = raw_df[raw_df["id"] == selected_member_id].iloc[0]

            danger_notice(
                "부원 삭제",
                f"{selected_member['name']} 부원의 정보를 삭제합니다. 삭제한 데이터는 복구하기 어렵습니다.",
            )

            confirm_delete = st.checkbox(
                "위 부원 정보를 삭제하는 것에 동의합니다.",
                key="confirm_member_delete",
            )

            if st.button("선택한 부원 삭제", disabled=not confirm_delete):
                is_deleted = delete_member(selected_member_id)

                if is_deleted:
                    st.session_state["member_delete_success"] = "부원 정보가 삭제되었습니다."
                    st.session_state["reset_member_delete_confirmation"] = True
                    st.rerun()
