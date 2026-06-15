import _asbo_bootstrap  # noqa: F401  (puts src/ on sys.path)
from datetime import date

import pandas as pd
import streamlit as st
from google import genai
from sqlalchemy import text

from asbo.core.database import clear_data_caches, get_connection, run_query
from asbo.features.session_detail import show_session_detail
from asbo.services.gemini_service import GEMINI_MODEL as GEMINI_SUMMARY_MODEL, get_gemini_error_message
from asbo.core.activity_logger import log_activity
from asbo.core.auth import require_login
from asbo.core.permissions import PERMISSION_MSG, has_role
from asbo.ui.layout import render_page_header, render_section_header
from asbo.ui.navigation import render_grouped_sidebar_nav, render_top_nav
from asbo.ui.styles import apply_global_style


st.set_page_config(
    page_title="ASBO Sessions",
    page_icon="🗓️",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Sessions")
render_top_nav("Sessions")

STATUS_LABELS = {
    "planned": "예정",
    "completed": "완료",
    "cancelled": "취소",
}
SESSION_PREFILL_KEYS = (
    "prefill_session_recipe_id",
    "prefill_session_recipe_name",
    "prefill_session_target_quantity",
    "prefill_session_unit_type",
    "prefill_session_estimated_cost",
    "prefill_session_shortage_count",
)


def clear_session_prefill():
    for key in SESSION_PREFILL_KEYS:
        st.session_state.pop(key, None)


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


def load_session_preparation_board():
    return run_query(
        """
        WITH recipe_counts AS (
            SELECT
                session_id,
                COUNT(*) AS recipe_count
            FROM session_recipes
            GROUP BY session_id
        ),
        member_counts AS (
            SELECT
                session_id,
                COUNT(*) AS member_count
            FROM session_members
            GROUP BY session_id
        ),
        required_by_ingredient AS (
            SELECT
                sr.session_id,
                ri.ingredient_id,
                SUM(
                    ri.required_quantity
                    * (
                        sr.target_quantity::numeric
                        / NULLIF(r.base_unit_count, 0)
                    )
                ) AS required_quantity
            FROM session_recipes sr
            JOIN recipes r
                ON sr.recipe_id = r.id
            JOIN recipe_ingredients ri
                ON sr.recipe_id = ri.recipe_id
            GROUP BY sr.session_id, ri.ingredient_id
        ),
        usable_stock AS (
            SELECT
                ingredient_id,
                SUM(current_quantity) AS usable_quantity
            FROM stock_batches
            WHERE current_quantity > 0
              AND expiration_date >= CURRENT_DATE
            GROUP BY ingredient_id
        ),
        readiness_summary AS (
            SELECT
                required.session_id,
                COUNT(*) AS required_ingredient_count,
                COUNT(*) FILTER (
                    WHERE COALESCE(stock.usable_quantity, 0)
                        >= required.required_quantity
                ) AS covered_ingredient_count,
                COUNT(*) FILTER (
                    WHERE COALESCE(stock.usable_quantity, 0)
                        < required.required_quantity
                ) AS shortage_ingredient_count,
                COALESCE(
                    SUM(
                        GREATEST(
                            required.required_quantity
                            - COALESCE(stock.usable_quantity, 0),
                            0
                        ) * COALESCE(im.unit_price, 0)
                    ),
                    0
                ) AS estimated_shortage_cost
            FROM required_by_ingredient required
            JOIN ingredient_master im
                ON required.ingredient_id = im.id
            LEFT JOIN usable_stock stock
                ON required.ingredient_id = stock.ingredient_id
            GROUP BY required.session_id
        )
        SELECT
            bs.id AS session_id,
            bs.title AS session_title,
            bs.session_date,
            bs.status,
            COALESCE(recipes.recipe_count, 0) AS recipe_count,
            COALESCE(members.member_count, 0) AS member_count,
            COALESCE(readiness.required_ingredient_count, 0)
                AS required_ingredient_count,
            COALESCE(readiness.covered_ingredient_count, 0)
                AS covered_ingredient_count,
            COALESCE(readiness.shortage_ingredient_count, 0)
                AS shortage_ingredient_count,
            COALESCE(readiness.estimated_shortage_cost, 0)
                AS estimated_shortage_cost,
            CASE
                WHEN COALESCE(readiness.required_ingredient_count, 0) > 0
                THEN ROUND(
                    100.0
                    * COALESCE(readiness.covered_ingredient_count, 0)
                    / readiness.required_ingredient_count,
                    1
                )
                ELSE 0
            END AS readiness_rate
        FROM baking_sessions bs
        LEFT JOIN recipe_counts recipes
            ON bs.id = recipes.session_id
        LEFT JOIN member_counts members
            ON bs.id = members.session_id
        LEFT JOIN readiness_summary readiness
            ON bs.id = readiness.session_id
        WHERE bs.status = 'planned'
        ORDER BY bs.session_date ASC, bs.id ASC;
        """,
        "세션 준비 상태를 불러오는 중 오류가 발생했습니다.",
    )


def load_preparation_recipe_details():
    return run_query(
        """
        SELECT
            sr.session_id,
            r.name AS recipe_name,
            sr.target_quantity,
            r.unit_type
        FROM session_recipes sr
        JOIN recipes r
            ON sr.recipe_id = r.id
        JOIN baking_sessions bs
            ON sr.session_id = bs.id
        WHERE bs.status = 'planned'
        ORDER BY sr.session_id, r.name;
        """,
        "준비 상태 보드의 레시피 상세를 불러오는 중 오류가 발생했습니다.",
    )


def load_preparation_member_details():
    return run_query(
        """
        SELECT
            sm.session_id,
            m.name AS member_name,
            sm.role AS session_role
        FROM session_members sm
        JOIN members m
            ON sm.member_id = m.id
        JOIN baking_sessions bs
            ON sm.session_id = bs.id
        WHERE bs.status = 'planned'
        ORDER BY sm.session_id, m.name;
        """,
        "준비 상태 보드의 참여 부원 상세를 불러오는 중 오류가 발생했습니다.",
    )


def load_preparation_shortage_details():
    return run_query(
        """
        WITH required_by_ingredient AS (
            SELECT
                sr.session_id,
                ri.ingredient_id,
                SUM(
                    ri.required_quantity
                    * (
                        sr.target_quantity::numeric
                        / NULLIF(r.base_unit_count, 0)
                    )
                ) AS required_quantity
            FROM session_recipes sr
            JOIN recipes r
                ON sr.recipe_id = r.id
            JOIN recipe_ingredients ri
                ON sr.recipe_id = ri.recipe_id
            JOIN baking_sessions bs
                ON sr.session_id = bs.id
            WHERE bs.status = 'planned'
            GROUP BY sr.session_id, ri.ingredient_id
        ),
        usable_stock AS (
            SELECT
                ingredient_id,
                SUM(current_quantity) AS usable_quantity
            FROM stock_batches
            WHERE current_quantity > 0
              AND expiration_date >= CURRENT_DATE
            GROUP BY ingredient_id
        )
        SELECT
            required.session_id,
            im.name AS ingredient_name,
            required.required_quantity,
            COALESCE(stock.usable_quantity, 0) AS usable_quantity,
            GREATEST(
                required.required_quantity
                - COALESCE(stock.usable_quantity, 0),
                0
            ) AS shortage_quantity,
            im.unit,
            COALESCE(im.unit_price, 0) AS unit_price,
            GREATEST(
                required.required_quantity
                - COALESCE(stock.usable_quantity, 0),
                0
            ) * COALESCE(im.unit_price, 0)
                AS estimated_purchase_cost
        FROM required_by_ingredient required
        JOIN ingredient_master im
            ON required.ingredient_id = im.id
        LEFT JOIN usable_stock stock
            ON required.ingredient_id = stock.ingredient_id
        WHERE COALESCE(stock.usable_quantity, 0)
            < required.required_quantity
        ORDER BY required.session_id, estimated_purchase_cost DESC, im.name;
        """,
        "준비 상태 보드의 부족 재료를 불러오는 중 오류가 발생했습니다.",
    )


def determine_preparation_status(row):
    if int(row["recipe_count"]) <= 0:
        return "레시피 미등록"
    if int(row["shortage_ingredient_count"]) > 0:
        return "재료 구매 필요"
    if int(row["member_count"]) <= 0:
        return "부원 배정 필요"
    if int(row["required_ingredient_count"]) <= 0:
        return "확인 필요"
    if float(row["readiness_rate"]) >= 100:
        return "준비 완료"
    return "확인 필요"


def build_preparation_priority_prompt(action_sessions_df):
    session_lines = []
    for _, row in action_sessions_df.iterrows():
        session_lines.append(
            (
                f"- {row['session_title']} / {row['session_date']} / "
                f"{row['preparation_status']} / "
                f"부족 재료 {int(row['shortage_ingredient_count'])}개 / "
                f"예상 구매 {float(row['estimated_shortage_cost']):,.0f}원 / "
                f"참여 부원 {int(row['member_count'])}명"
            )
        )

    return f"""
당신은 대학 베이킹 동아리의 세션 준비 운영을 돕는 조언자입니다.
아래 요약 데이터만 사용해 간결한 한국어 준비 우선순위 안내를 작성하세요.
구매나 재고 차감이 이미 실행되었다고 가정하지 마세요.

준비가 필요한 세션:
{chr(10).join(session_lines)}

다음 내용을 짧은 불릿으로 포함하세요:
1. 먼저 준비해야 할 세션과 이유
2. 우선 확인하거나 구매해야 할 항목
3. 부원 배정이 필요한 세션
4. 동아리 운영을 위한 짧은 실무 조언

날짜가 빠르고 준비 문제가 많은 세션을 우선하되 데이터에 없는 내용을 추측하지 마세요.
""".strip()


def generate_preparation_priority(api_key, action_sessions_df):
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=GEMINI_SUMMARY_MODEL,
        contents=build_preparation_priority_prompt(action_sessions_df),
    )
    advice = (response.text or "").strip()
    if not advice:
        raise RuntimeError("Gemini returned an empty response.")
    return advice


def add_session(
    session_date,
    title,
    status,
    memo,
    prefill_recipe_id=None,
    prefill_target_quantity=None,
):
    session_query = text("""
        INSERT INTO baking_sessions (
            session_date,
            title,
            status,
            memo
        )
        VALUES (
            :session_date,
            :title,
            :status,
            :memo
        )
        RETURNING id;
    """)
    recipe_query = text("""
        INSERT INTO session_recipes (
            session_id,
            recipe_id,
            target_quantity
        )
        SELECT
            :session_id,
            :recipe_id,
            :target_quantity
        WHERE NOT EXISTS (
            SELECT 1
            FROM session_recipes
            WHERE session_id = :session_id
              AND recipe_id = :recipe_id
        );
    """)

    has_recipe_prefill = prefill_recipe_id is not None
    if has_recipe_prefill:
        if (
            prefill_target_quantity is None
            or float(prefill_target_quantity) <= 0
        ):
            st.error("전달된 목표 생산량이 올바르지 않습니다.")
            return False
        status = "planned"

    try:
        conn = get_connection()
        with conn.session as session:
            try:
                new_session_id = session.execute(
                    session_query,
                    {
                        "session_date": session_date,
                        "title": title,
                        "status": status,
                        "memo": memo,
                    },
                ).scalar_one()

                if has_recipe_prefill:
                    session.execute(
                        recipe_query,
                        {
                            "session_id": int(new_session_id),
                            "recipe_id": int(prefill_recipe_id),
                            "target_quantity": float(
                                prefill_target_quantity
                            ),
                        },
                    )

                session.commit()
                clear_data_caches()
            except Exception:
                session.rollback()
                raise
        return True
    except Exception:
        st.error(
            "베이킹 세션을 등록하는 중 오류가 발생했습니다. "
            "세션과 전달된 레시피는 모두 저장되지 않았습니다."
        )
        return False


def load_session_copy_recipes(session_id):
    session_id = int(session_id)
    return run_query(
        f"""
        SELECT
            r.name AS recipe_name,
            sr.target_quantity,
            r.unit_type
        FROM session_recipes sr
        JOIN recipes r
            ON sr.recipe_id = r.id
        WHERE sr.session_id = {session_id}
        ORDER BY r.name;
        """,
        "복사할 세션의 레시피를 불러오는 중 오류가 발생했습니다.",
    )


def load_session_copy_members(session_id):
    session_id = int(session_id)
    return run_query(
        f"""
        SELECT
            m.name AS member_name,
            sm.role AS session_role
        FROM session_members sm
        JOIN members m
            ON sm.member_id = m.id
        WHERE sm.session_id = {session_id}
        ORDER BY m.name;
        """,
        "복사할 세션의 참여 부원을 불러오는 중 오류가 발생했습니다.",
    )


def copy_baking_session(
    source_session_id,
    new_session_date,
    new_title,
    new_memo,
    copy_recipes,
    copy_members,
    copy_member_roles,
):
    session_query = text("""
        INSERT INTO baking_sessions (
            session_date,
            title,
            status,
            memo
        )
        VALUES (
            :session_date,
            :title,
            'planned',
            :memo
        )
        RETURNING id;
    """)
    recipe_query = text("""
        INSERT INTO session_recipes (
            session_id,
            recipe_id,
            target_quantity
        )
        SELECT
            :new_session_id,
            recipe_id,
            target_quantity
        FROM session_recipes
        WHERE session_id = :source_session_id;
    """)
    member_query = text("""
        INSERT INTO session_members (
            session_id,
            member_id,
            role
        )
        SELECT
            :new_session_id,
            member_id,
            CASE
                WHEN :copy_member_roles THEN role
                ELSE ''
            END
        FROM session_members
        WHERE session_id = :source_session_id;
    """)

    try:
        conn = get_connection()
        with conn.session as session:
            try:
                new_session_id = session.execute(
                    session_query,
                    {
                        "session_date": new_session_date,
                        "title": new_title,
                        "memo": new_memo,
                    },
                ).scalar_one()

                parameters = {
                    "new_session_id": int(new_session_id),
                    "source_session_id": int(source_session_id),
                }
                if copy_recipes:
                    session.execute(recipe_query, parameters)
                if copy_members:
                    session.execute(
                        member_query,
                        {
                            **parameters,
                            "copy_member_roles": bool(copy_member_roles),
                        },
                    )

                session.commit()
                clear_data_caches()
            except Exception:
                session.rollback()
                raise

        return True, int(new_session_id)

    except Exception:
        st.error(
            "기존 세션을 복사하는 중 오류가 발생했습니다. "
            "새 세션과 참여 부원, 레시피는 모두 저장되지 않았습니다."
        )
        return False, None


if "session_add_success" in st.session_state:
    st.success(st.session_state.pop("session_add_success"))

if "session_copy_success" in st.session_state:
    copy_success = st.session_state.pop("session_copy_success")
    st.success(
        f"'{copy_success['title']}' 세션이 예정 상태로 복사되었습니다."
    )
    if st.button(
        "복사한 세션 상세 열기",
        key=f"open_copied_session_{copy_success['id']}",
    ):
        st.session_state["selected_session_id"] = int(copy_success["id"])
        st.rerun()

selected_session_id = st.session_state.get("selected_session_id")

if selected_session_id is not None:
    show_session_detail(int(selected_session_id))

else:
    render_page_header(
        "베이킹 세션 관리",
        "ATTEA 베이킹 일정을 등록하고 참여 부원, 레시피와 필요 재료를 관리합니다.",
    )

    _can_write = has_role("admin", "manager")

    render_section_header("신규 세션 등록")
    if not _can_write:
        st.info(PERMISSION_MSG)

    prefill_recipe_id = st.session_state.get(
        "prefill_session_recipe_id"
    )
    has_session_prefill = prefill_recipe_id is not None
    prefill_recipe_name = str(
        st.session_state.get(
            "prefill_session_recipe_name",
            "선택한 레시피",
        )
    )
    prefill_target_quantity = st.session_state.get(
        "prefill_session_target_quantity"
    )
    prefill_unit_type = str(
        st.session_state.get("prefill_session_unit_type", "")
    )
    prefill_estimated_cost = float(
        st.session_state.get(
            "prefill_session_estimated_cost",
            0,
        )
        or 0
    )
    prefill_shortage_count = int(
        st.session_state.get(
            "prefill_session_shortage_count",
            0,
        )
        or 0
    )

    if has_session_prefill:
        st.info(
            "레시피 배합 계산기에서 전달된 세션 계획 정보입니다."
        )
        prefill_columns = st.columns(4)
        with prefill_columns[0]:
            st.metric("선택 레시피", prefill_recipe_name)
        with prefill_columns[1]:
            st.metric(
                "목표 생산량",
                f"{float(prefill_target_quantity or 0):,.2f}"
                f"{prefill_unit_type}",
            )
        with prefill_columns[2]:
            st.metric(
                "예상 재료비",
                f"{prefill_estimated_cost:,.0f}원",
            )
        with prefill_columns[3]:
            st.metric(
                "부족 재료 수",
                f"{prefill_shortage_count}개",
            )
        st.caption(
            "세션을 등록하면 위 레시피가 목표 생산량과 함께 자동으로 "
            "연결됩니다. 새 세션 상태는 예정으로 저장됩니다."
        )
        if st.button(
            "전달된 세션 계획 초기화",
            key="clear_session_plan_prefill",
        ):
            clear_session_prefill()
            st.rerun()

    with st.expander(
        "새 베이킹 세션 등록하기",
        expanded=has_session_prefill,
    ):
        form_key = (
            f"add_baking_session_form_{prefill_recipe_id}"
            if has_session_prefill
            else "add_baking_session_form"
        )
        with st.form(form_key, clear_on_submit=True):
            form_col1, form_col2 = st.columns(2)

            with form_col1:
                new_session_date = st.date_input(
                    "세션 날짜",
                    value=date.today(),
                )
                if has_session_prefill:
                    new_status = st.selectbox(
                        "상태",
                        options=["planned"],
                        format_func=lambda status: STATUS_LABELS[status],
                        disabled=True,
                    )
                else:
                    new_status = st.selectbox(
                        "상태",
                        options=list(STATUS_LABELS.keys()),
                        format_func=lambda status: STATUS_LABELS[status],
                    )

            with form_col2:
                new_title = st.text_input("세션명")
                new_memo = st.text_area("메모")

            submitted_session = st.form_submit_button(
                "세션 등록",
                type="primary",
                disabled=not _can_write,
            )

            if submitted_session and _can_write:
                if not new_title.strip():
                    st.error("세션명을 입력해 주세요.")
                elif (
                    has_session_prefill
                    and (
                        prefill_target_quantity is None
                        or float(prefill_target_quantity) <= 0
                    )
                ):
                    st.error(
                        "전달된 목표 생산량이 올바르지 않습니다. "
                        "세션 계획을 초기화한 뒤 다시 전달해 주세요."
                    )
                elif add_session(
                    session_date=new_session_date,
                    title=new_title.strip(),
                    status=(
                        "planned"
                        if has_session_prefill
                        else new_status
                    ),
                    memo=new_memo.strip(),
                    prefill_recipe_id=(
                        prefill_recipe_id
                        if has_session_prefill
                        else None
                    ),
                    prefill_target_quantity=(
                        prefill_target_quantity
                        if has_session_prefill
                        else None
                    ),
                ):
                    clear_session_prefill()
                    log_activity(
                        "session_created",
                        target_table="baking_sessions",
                        description=f"'{new_title.strip()}' 세션 생성, 날짜: {new_session_date}",
                    )
                    st.session_state["session_add_success"] = (
                        "새 베이킹 세션이 등록되었으며 전달된 레시피 계획도 "
                        "함께 저장되었습니다."
                        if has_session_prefill
                        else "새 베이킹 세션이 등록되었습니다."
                    )
                    st.rerun()

    st.divider()
    sessions_df = load_sessions()

    render_section_header("세션 준비 상태 보드")
    st.info(
        "예정 상태인 세션의 레시피, 참여 부원과 사용 가능한 재고를 "
        "읽기 전용으로 비교합니다."
    )

    preparation_df = load_session_preparation_board()

    if preparation_df.empty:
        st.info("준비 상태를 확인할 예정 세션이 없습니다.")
    else:
        preparation_df = preparation_df.copy()
        preparation_df["session_date"] = pd.to_datetime(
            preparation_df["session_date"],
            errors="coerce",
        )
        preparation_df["preparation_status"] = preparation_df.apply(
            determine_preparation_status,
            axis=1,
        )

        prep_filter_col1, prep_filter_col2, prep_filter_col3 = st.columns(3)
        preparation_status_options = [
            "준비 완료",
            "재료 구매 필요",
            "레시피 미등록",
            "부원 배정 필요",
            "확인 필요",
        ]
        available_preparation_statuses = [
            status
            for status in preparation_status_options
            if status in set(preparation_df["preparation_status"])
        ]

        with prep_filter_col1:
            selected_preparation_statuses = st.multiselect(
                "준비 상태 필터",
                options=available_preparation_statuses,
                default=available_preparation_statuses,
                key="preparation_status_filter",
            )
        with prep_filter_col2:
            preparation_start_date = st.date_input(
                "준비 보드 시작 날짜",
                value=preparation_df["session_date"].min().date(),
                key="preparation_start_date",
            )
        with prep_filter_col3:
            preparation_end_date = st.date_input(
                "준비 보드 종료 날짜",
                value=preparation_df["session_date"].max().date(),
                key="preparation_end_date",
            )

        show_action_only = st.checkbox(
            "조치가 필요한 세션만 보기",
            value=False,
            key="preparation_action_only",
        )

        filtered_preparation_df = preparation_df.copy()
        if selected_preparation_statuses:
            filtered_preparation_df = filtered_preparation_df[
                filtered_preparation_df["preparation_status"].isin(
                    selected_preparation_statuses
                )
            ].copy()
        else:
            filtered_preparation_df = filtered_preparation_df.iloc[0:0].copy()

        filtered_preparation_df = filtered_preparation_df[
            (
                filtered_preparation_df["session_date"].dt.date
                >= preparation_start_date
            )
            & (
                filtered_preparation_df["session_date"].dt.date
                <= preparation_end_date
            )
        ].copy()

        if show_action_only:
            filtered_preparation_df = filtered_preparation_df[
                filtered_preparation_df["preparation_status"]
                != "준비 완료"
            ].copy()

        if preparation_start_date > preparation_end_date:
            st.warning(
                "준비 보드 시작 날짜는 종료 날짜보다 늦을 수 없습니다."
            )
        elif filtered_preparation_df.empty:
            st.info("선택한 조건에 해당하는 세션 준비 상태가 없습니다.")
        else:
            board_display_df = filtered_preparation_df.copy()
            board_display_df["session_date"] = board_display_df[
                "session_date"
            ].dt.strftime("%Y-%m-%d")
            board_display_df["status"] = board_display_df["status"].map(
                lambda status: STATUS_LABELS.get(status, status)
            )
            board_display_df["readiness_rate"] = board_display_df[
                "readiness_rate"
            ].map(lambda value: f"{float(value):.1f}%")
            board_display_df["estimated_shortage_cost"] = board_display_df[
                "estimated_shortage_cost"
            ].map(lambda value: f"{float(value):,.0f}원")
            board_display_df = board_display_df.rename(
                columns={
                    "session_title": "세션명",
                    "session_date": "세션 날짜",
                    "status": "상태",
                    "recipe_count": "레시피 수",
                    "member_count": "참여 부원 수",
                    "readiness_rate": "재료 준비율",
                    "shortage_ingredient_count": "부족 재료 수",
                    "estimated_shortage_cost": "예상 추가 구매 비용",
                    "preparation_status": "준비 상태",
                }
            )
            st.dataframe(
                board_display_df[
                    [
                        "세션명",
                        "세션 날짜",
                        "상태",
                        "레시피 수",
                        "참여 부원 수",
                        "재료 준비율",
                        "부족 재료 수",
                        "예상 추가 구매 비용",
                        "준비 상태",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
            )

            preparation_recipes_df = load_preparation_recipe_details()
            preparation_members_df = load_preparation_member_details()
            preparation_shortages_df = load_preparation_shortage_details()

            for _, preparation_row in filtered_preparation_df.iterrows():
                preparation_session_id = int(
                    preparation_row["session_id"]
                )
                with st.expander(
                    (
                        f"{preparation_row['session_title']} / "
                        f"{preparation_row['preparation_status']}"
                    ),
                    expanded=False,
                ):
                    session_recipe_details = preparation_recipes_df[
                        preparation_recipes_df["session_id"]
                        == preparation_session_id
                    ].copy()
                    session_member_details = preparation_members_df[
                        preparation_members_df["session_id"]
                        == preparation_session_id
                    ].copy()
                    session_shortage_details = preparation_shortages_df[
                        preparation_shortages_df["session_id"]
                        == preparation_session_id
                    ].copy()

                    detail_col1, detail_col2 = st.columns(2)
                    with detail_col1:
                        st.write("레시피")
                        if session_recipe_details.empty:
                            st.info("등록된 레시피가 없습니다.")
                        else:
                            recipe_detail_df = session_recipe_details.rename(
                                columns={
                                    "recipe_name": "레시피명",
                                    "target_quantity": "목표 수량",
                                    "unit_type": "단위",
                                }
                            )
                            st.dataframe(
                                recipe_detail_df[
                                    ["레시피명", "목표 수량", "단위"]
                                ],
                                use_container_width=True,
                                hide_index=True,
                            )

                    with detail_col2:
                        st.write("참여 부원")
                        if session_member_details.empty:
                            st.info("배정된 참여 부원이 없습니다.")
                        else:
                            member_detail_df = session_member_details.copy()
                            member_detail_df["session_role"] = (
                                member_detail_df["session_role"].map(
                                    lambda role: {
                                        "participant": "참여자",
                                        "leader": "리더",
                                        "assistant": "보조",
                                    }.get(role, role or "역할 미지정")
                                )
                            )
                            member_detail_df = member_detail_df.rename(
                                columns={
                                    "member_name": "부원명",
                                    "session_role": "담당 역할",
                                }
                            )
                            st.dataframe(
                                member_detail_df[
                                    ["부원명", "담당 역할"]
                                ],
                                use_container_width=True,
                                hide_index=True,
                            )

                    st.write("부족 재료")
                    if session_shortage_details.empty:
                        if int(preparation_row["recipe_count"]) > 0:
                            st.success("현재 확인된 부족 재료가 없습니다.")
                        else:
                            st.info(
                                "레시피가 없어 부족 재료를 계산할 수 없습니다."
                            )
                    else:
                        shortage_detail_df = session_shortage_details.rename(
                            columns={
                                "ingredient_name": "재료명",
                                "required_quantity": "필요 수량",
                                "usable_quantity": "사용 가능 재고",
                                "shortage_quantity": "부족 수량",
                                "unit": "단위",
                                "estimated_purchase_cost": "예상 구매 비용",
                            }
                        )
                        st.dataframe(
                            shortage_detail_df[
                                [
                                    "재료명",
                                    "필요 수량",
                                    "사용 가능 재고",
                                    "부족 수량",
                                    "단위",
                                    "예상 구매 비용",
                                ]
                            ],
                            use_container_width=True,
                            hide_index=True,
                            column_config={
                                "필요 수량": st.column_config.NumberColumn(
                                    format="%.2f"
                                ),
                                "사용 가능 재고": (
                                    st.column_config.NumberColumn(
                                        format="%.2f"
                                    )
                                ),
                                "부족 수량": st.column_config.NumberColumn(
                                    format="%.2f"
                                ),
                                "예상 구매 비용": (
                                    st.column_config.NumberColumn(
                                        format="₩ %.0f"
                                    )
                                ),
                            },
                        )
                        st.metric(
                            "예상 추가 구매 비용",
                            (
                                f"{float(preparation_row['estimated_shortage_cost']):,.0f}원"
                            ),
                        )

                    if st.button(
                        "이 세션 상세 열기",
                        key=f"open_preparation_session_{preparation_session_id}",
                    ):
                        st.session_state["selected_session_id"] = (
                            preparation_session_id
                        )
                        st.rerun()

        st.divider()
        render_section_header("Gemini 준비 우선순위 조언")
        action_sessions_df = preparation_df[
            preparation_df["preparation_status"] != "준비 완료"
        ].copy()

        if action_sessions_df.empty:
            st.success("현재 추가 준비 조치가 필요한 예정 세션이 없습니다.")
        else:
            st.info(
                "버튼을 누르면 조치가 필요한 세션의 요약 정보만 Gemini에 전달합니다."
            )
            priority_key = "gemini_session_preparation_priority"
            if st.button(
                "Gemini로 준비 우선순위 생성",
                key="generate_session_preparation_priority",
            ):
                try:
                    gemini_api_key = str(
                        st.secrets.get("GEMINI_API_KEY", "")
                    ).strip()
                except Exception:
                    gemini_api_key = ""

                if not gemini_api_key:
                    st.warning(
                        "GEMINI_API_KEY가 설정되지 않아 준비 우선순위를 생성할 수 없습니다."
                    )
                else:
                    try:
                        with st.spinner(
                            "Gemini가 준비 우선순위를 정리하고 있습니다."
                        ):
                            st.session_state[priority_key] = (
                                generate_preparation_priority(
                                    gemini_api_key,
                                    action_sessions_df,
                                )
                            )
                    except Exception as error:
                        st.error(
                            get_gemini_error_message(
                                error,
                                gemini_api_key,
                            )
                        )

            if st.session_state.get(priority_key):
                st.markdown(st.session_state[priority_key])

    st.divider()
    render_section_header("기존 세션 복사")
    if not _can_write:
        st.info(PERMISSION_MSG)
    st.info(
        "선택한 세션의 레시피와 참여 부원만 새 세션에 복사합니다. "
        "새 세션은 항상 예정 상태로 생성되며 재고 차감 이력과 완료 정보는 복사하지 않습니다."
    )

    if sessions_df.empty:
        st.info("복사할 수 있는 기존 세션이 없습니다.")
    else:
        copy_session_label_map = {
            int(row["id"]): (
                f"{row['title']} ({row['session_date']} / "
                f"{STATUS_LABELS.get(row['status'], row['status'])})"
            )
            for _, row in sessions_df.iterrows()
        }
        source_session_id = st.selectbox(
            "복사할 기존 세션 선택",
            options=list(copy_session_label_map.keys()),
            format_func=lambda session_id: copy_session_label_map[session_id],
            key="copy_source_session",
        )
        source_session = sessions_df[
            sessions_df["id"] == source_session_id
        ].iloc[0]
        source_recipes_df = load_session_copy_recipes(source_session_id)
        source_members_df = load_session_copy_members(source_session_id)

        preview_col1, preview_col2, preview_col3 = st.columns(3)
        with preview_col1:
            st.metric("원본 세션명", source_session["title"])
        with preview_col2:
            st.metric("원본 날짜", str(source_session["session_date"]))
        with preview_col3:
            st.metric(
                "원본 상태",
                STATUS_LABELS.get(
                    source_session["status"],
                    source_session["status"],
                ),
            )

        recipe_preview_col, member_preview_col = st.columns(2)
        with recipe_preview_col:
            st.write("선택된 레시피")
            if source_recipes_df.empty:
                st.info("원본 세션에 선택된 레시피가 없습니다.")
            else:
                recipe_preview_df = source_recipes_df.rename(
                    columns={
                        "recipe_name": "레시피명",
                        "target_quantity": "목표 수량",
                        "unit_type": "단위",
                    }
                )
                st.dataframe(
                    recipe_preview_df,
                    use_container_width=True,
                    hide_index=True,
                )

        with member_preview_col:
            st.write("참여 부원")
            if source_members_df.empty:
                st.info("원본 세션에 참여 부원이 없습니다.")
            else:
                member_preview_df = source_members_df.copy()
                member_preview_df["session_role"] = member_preview_df[
                    "session_role"
                ].map(
                    lambda role: {
                        "participant": "참여자",
                        "leader": "리더",
                        "assistant": "보조",
                    }.get(role, role or "역할 미지정")
                )
                member_preview_df = member_preview_df.rename(
                    columns={
                        "member_name": "부원명",
                        "session_role": "담당 역할",
                    }
                )
                st.dataframe(
                    member_preview_df,
                    use_container_width=True,
                    hide_index=True,
                )

        default_copy_title = f"{source_session['title']} 복사본"
        original_memo = source_session.get("memo")
        default_copy_memo = (
            ""
            if pd.isna(original_memo)
            else str(original_memo)
        )

        with st.form(
            f"copy_baking_session_form_{source_session_id}"
        ):
            copy_form_col1, copy_form_col2 = st.columns(2)
            with copy_form_col1:
                copied_session_title = st.text_input(
                    "새 세션명",
                    value=default_copy_title,
                )
                copied_session_date = st.date_input(
                    "새 세션 날짜",
                    value=date.today(),
                )
            with copy_form_col2:
                copied_session_memo = st.text_area(
                    "새 메모",
                    value=default_copy_memo,
                )

            option_col1, option_col2, option_col3 = st.columns(3)
            with option_col1:
                copy_selected_recipes = st.checkbox(
                    "선택된 레시피 복사",
                    value=True,
                )
            with option_col2:
                copy_participating_members = st.checkbox(
                    "참여 부원 복사",
                    value=True,
                )
            with option_col3:
                copy_roles = st.checkbox(
                    "담당 역할 함께 복사",
                    value=True,
                    disabled=not copy_participating_members,
                )

            submitted_copy = st.form_submit_button(
                "예정 세션으로 복사",
                type="primary",
                disabled=not _can_write,
            )

            if submitted_copy and _can_write:
                if not copied_session_title.strip():
                    st.error("새 세션명을 입력해 주세요.")
                else:
                    copy_success, new_session_id = copy_baking_session(
                        source_session_id=source_session_id,
                        new_session_date=copied_session_date,
                        new_title=copied_session_title.strip(),
                        new_memo=copied_session_memo.strip(),
                        copy_recipes=copy_selected_recipes,
                        copy_members=copy_participating_members,
                        copy_member_roles=(
                            copy_roles and copy_participating_members
                        ),
                    )
                    if copy_success:
                        log_activity(
                            "session_copied",
                            target_table="baking_sessions",
                            target_id=str(new_session_id),
                            description=f"'{source_session['title']}' → '{copied_session_title.strip()}' 세션 복사",
                        )
                        st.session_state["session_copy_success"] = {
                            "id": new_session_id,
                            "title": copied_session_title.strip(),
                        }
                        st.rerun()

    st.divider()

    if sessions_df.empty:
        st.info("조회된 베이킹 세션이 없습니다.")

    else:
        sessions_df["session_date"] = pd.to_datetime(
            sessions_df["session_date"]
        )

        render_section_header("세션 현황")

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
        render_section_header("세션 필터")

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
        render_section_header("세션 목록")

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
