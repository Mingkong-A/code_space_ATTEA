import _asbo_bootstrap  # noqa: F401  (puts src/ on sys.path)
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

from asbo.core.database import run_query
from asbo.core.auth import require_login
from asbo.core.permissions import PERMISSION_MSG, has_role
from asbo.ui.layout import render_page_header, render_section_header
from asbo.ui.navigation import render_grouped_sidebar_nav, render_top_nav
from asbo.ui.styles import apply_global_style


st.set_page_config(
    page_title="ASBO Export Center",
    page_icon="CSV",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Export Center")
render_top_nav("Export Center")

render_page_header(
    "데이터 내보내기 / 백업 센터",
    "ASBO의 주요 운영 데이터를 조회하고 Excel에서 바로 열 수 있는 CSV 형식으로 내려받습니다.",
)

if not has_role("admin", "manager"):
    st.info(PERMISSION_MSG)
    st.stop()

TRANSACTION_DATE_COLUMNS = (
    "created_at",
    "transaction_date",
    "date",
    "occurred_at",
)


def has_column(table_name, column_name):
    result_df = run_query(
        f"""
        SELECT EXISTS (
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = '{table_name}'
              AND column_name = '{column_name}'
        ) AS column_exists;
        """,
        f"{table_name}.{column_name} 컬럼을 확인하는 중 오류가 발생했습니다.", ttl=90)
    if result_df.empty:
        return False
    return bool(result_df.loc[0, "column_exists"])


def get_transaction_date_column():
    candidates = ", ".join(
        f"'{column}'" for column in TRANSACTION_DATE_COLUMNS
    )
    priority = " ".join(
        f"WHEN '{column}' THEN {index}"
        for index, column in enumerate(
            TRANSACTION_DATE_COLUMNS,
            start=1,
        )
    )
    result_df = run_query(
        f"""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'transactions'
          AND column_name IN ({candidates})
        ORDER BY CASE column_name {priority} ELSE 99 END
        LIMIT 1;
        """,
        "거래 날짜 컬럼을 확인하는 중 오류가 발생했습니다.", ttl=90)
    if result_df.empty:
        return None
    return str(result_df.loc[0, "column_name"])


def load_session_date_bounds():
    return run_query(
        """
        SELECT
            MIN(session_date) AS min_date,
            MAX(session_date) AS max_date
        FROM baking_sessions;
        """,
        "세션 날짜 범위를 불러오는 중 오류가 발생했습니다.", ttl=90)


def load_transaction_date_bounds(date_column):
    if not date_column:
        return pd.DataFrame()
    return run_query(
        f"""
        SELECT
            MIN("{date_column}")::date AS min_date,
            MAX("{date_column}")::date AS max_date
        FROM transactions;
        """,
        "거래 날짜 범위를 불러오는 중 오류가 발생했습니다.", ttl=90)


def load_ingredient_master(has_is_essential):
    essential_select = (
        "is_essential,"
        if has_is_essential
        else "FALSE AS is_essential,"
    )
    return run_query(
        f"""
        SELECT
            id,
            name,
            unit,
            unit_price,
            {essential_select}
            category
        FROM ingredient_master
        ORDER BY category, name;
        """,
        "재료 마스터 데이터를 불러오는 중 오류가 발생했습니다.", ttl=90)


def load_stock_data(ingredient_id=None):
    ingredient_filter = (
        f"WHERE batches.ingredient_id = {int(ingredient_id)}"
        if ingredient_id is not None
        else ""
    )
    return run_query(
        f"""
        SELECT
            batches.id AS stock_batch_id,
            batches.ingredient_id,
            ingredients.name AS ingredient_name,
            ingredients.category,
            ingredients.unit,
            ingredients.unit_price,
            batches.expiration_date,
            batches.current_quantity,
            CASE
                WHEN batches.expiration_date < CURRENT_DATE
                    THEN '유통기한 지남'
                WHEN batches.expiration_date
                    <= CURRENT_DATE + INTERVAL '7 days'
                    THEN '유통기한 임박'
                ELSE '정상'
            END AS stock_status,
            COALESCE(
                batches.current_quantity * ingredients.unit_price,
                0
            ) AS estimated_stock_value
        FROM stock_batches batches
        JOIN ingredient_master ingredients
            ON batches.ingredient_id = ingredients.id
        {ingredient_filter}
        ORDER BY batches.expiration_date ASC, batches.id ASC;
        """,
        "현재 재고 데이터를 불러오는 중 오류가 발생했습니다.", ttl=90)


def load_transactions(date_column, start_date=None, end_date=None):
    date_select = (
        f', "{date_column}" AS transaction_date'
        if date_column
        else ""
    )
    date_filter = ""
    date_order = "id DESC"
    if date_column and start_date and end_date:
        date_filter = f"""
        WHERE "{date_column}" >= DATE '{start_date.isoformat()}'
          AND "{date_column}" < DATE '{end_date.isoformat()}'
              + INTERVAL '1 day'
        """
        date_order = f'"{date_column}" DESC NULLS LAST, id DESC'

    return run_query(
        f"""
        SELECT
            id,
            type,
            amount,
            description
            {date_select}
        FROM transactions
        {date_filter}
        ORDER BY {date_order};
        """,
        "거래/지출 내역을 불러오는 중 오류가 발생했습니다.", ttl=90)


def load_sessions(start_date, end_date):
    return run_query(
        f"""
        SELECT
            sessions.id AS session_id,
            sessions.session_date,
            sessions.title,
            sessions.status,
            sessions.memo,
            COUNT(DISTINCT members.member_id) AS participant_count,
            COUNT(DISTINCT recipes.recipe_id) AS recipe_count
        FROM baking_sessions sessions
        LEFT JOIN session_members members
            ON sessions.id = members.session_id
        LEFT JOIN session_recipes recipes
            ON sessions.id = recipes.session_id
        WHERE sessions.session_date >= DATE '{start_date.isoformat()}'
          AND sessions.session_date <= DATE '{end_date.isoformat()}'
        GROUP BY
            sessions.id,
            sessions.session_date,
            sessions.title,
            sessions.status,
            sessions.memo
        ORDER BY sessions.session_date DESC, sessions.id DESC;
        """,
        "세션 목록을 불러오는 중 오류가 발생했습니다.", ttl=90)


def load_session_recipes(start_date, end_date):
    return run_query(
        f"""
        SELECT
            sessions.id AS session_id,
            sessions.title AS session_title,
            sessions.session_date,
            sessions.status AS session_status,
            recipes.id AS recipe_id,
            recipes.name AS recipe_name,
            recipes.category AS recipe_category,
            selected.target_quantity,
            recipes.base_unit_count,
            recipes.unit_type
        FROM session_recipes selected
        JOIN baking_sessions sessions
            ON selected.session_id = sessions.id
        JOIN recipes
            ON selected.recipe_id = recipes.id
        WHERE sessions.session_date >= DATE '{start_date.isoformat()}'
          AND sessions.session_date <= DATE '{end_date.isoformat()}'
        ORDER BY
            sessions.session_date DESC,
            sessions.id DESC,
            recipes.name;
        """,
        "세션별 레시피 데이터를 불러오는 중 오류가 발생했습니다.", ttl=90)


def load_session_members(start_date, end_date):
    return run_query(
        f"""
        SELECT
            sessions.id AS session_id,
            sessions.title AS session_title,
            sessions.session_date,
            sessions.status AS session_status,
            members.id AS member_id,
            members.name AS member_name,
            members.student_id,
            members.role AS base_role,
            participation.role AS session_role
        FROM session_members participation
        JOIN baking_sessions sessions
            ON participation.session_id = sessions.id
        JOIN members
            ON participation.member_id = members.id
        WHERE sessions.session_date >= DATE '{start_date.isoformat()}'
          AND sessions.session_date <= DATE '{end_date.isoformat()}'
        ORDER BY
            sessions.session_date DESC,
            sessions.id DESC,
            members.name;
        """,
        "세션별 참여 부원 데이터를 불러오는 중 오류가 발생했습니다.", ttl=90)


def load_stock_deduction_logs():
    return run_query(
        """
        SELECT
            logs.id AS deduction_log_id,
            logs.created_at,
            logs.session_id,
            sessions.title AS session_title,
            sessions.session_date,
            logs.ingredient_id,
            ingredients.name AS ingredient_name,
            ingredients.category,
            ingredients.unit,
            logs.stock_batch_id,
            batches.expiration_date,
            logs.deducted_quantity,
            logs.deducted_quantity
                * COALESCE(ingredients.unit_price, 0)
                AS estimated_used_cost
        FROM stock_deduction_logs logs
        JOIN ingredient_master ingredients
            ON logs.ingredient_id = ingredients.id
        LEFT JOIN baking_sessions sessions
            ON logs.session_id = sessions.id
        LEFT JOIN stock_batches batches
            ON logs.stock_batch_id = batches.id
        ORDER BY logs.created_at DESC, logs.id DESC;
        """,
        "재고 차감 이력을 불러오는 중 오류가 발생했습니다.", ttl=90)


def load_members():
    return run_query(
        """
        SELECT
            id AS member_id,
            name,
            student_id,
            role,
            pastry_score,
            bakery_score
        FROM members
        ORDER BY name;
        """,
        "부원 목록을 불러오는 중 오류가 발생했습니다.", ttl=90)


def dataframe_to_csv(dataframe):
    return dataframe.to_csv(
        index=False,
    ).encode("utf-8-sig")


def normalize_date(value, fallback):
    if pd.isna(value):
        return fallback
    return pd.to_datetime(value).date()


def render_export_section(
    title,
    description,
    dataframe,
    file_name,
    key,
    column_labels=None,
):
    render_section_header(title)
    st.caption(description)

    display_df = dataframe.copy()
    if column_labels:
        display_df = display_df.rename(columns=column_labels)

    if display_df.empty:
        st.info("내보낼 데이터가 없습니다.")
    else:
        st.dataframe(
            display_df.head(20),
            use_container_width=True,
            hide_index=True,
        )
        if len(display_df) > 20:
            st.caption(
                f"전체 {len(display_df):,}행 중 처음 20행을 미리 표시합니다."
            )

    st.download_button(
        label=f"{title} CSV 다운로드",
        data=dataframe_to_csv(display_df),
        file_name=file_name,
        mime="text/csv",
        key=key,
        disabled=display_df.empty,
        use_container_width=True,
    )


today = date.today()
has_is_essential = has_column(
    "ingredient_master",
    "is_essential",
)
transaction_date_column = get_transaction_date_column()

session_bounds_df = load_session_date_bounds()
default_session_start = today - timedelta(days=365)
default_session_end = today + timedelta(days=365)
if not session_bounds_df.empty:
    default_session_start = normalize_date(
        session_bounds_df.loc[0, "min_date"],
        default_session_start,
    )
    default_session_end = normalize_date(
        session_bounds_df.loc[0, "max_date"],
        default_session_end,
    )

render_section_header("내보내기 필터")
session_filter_col1, session_filter_col2 = st.columns(2)
with session_filter_col1:
    session_start_date = st.date_input(
        "세션 시작 날짜",
        value=default_session_start,
        key="export_session_start_date",
    )
with session_filter_col2:
    session_end_date = st.date_input(
        "세션 종료 날짜",
        value=default_session_end,
        key="export_session_end_date",
    )

if session_start_date > session_end_date:
    st.warning("세션 시작 날짜는 종료 날짜보다 늦을 수 없습니다.")
    valid_session_range = False
else:
    valid_session_range = True

transaction_start_date = None
transaction_end_date = None
if transaction_date_column:
    transaction_bounds_df = load_transaction_date_bounds(
        transaction_date_column
    )
    default_transaction_start = today - timedelta(days=365)
    default_transaction_end = today
    if not transaction_bounds_df.empty:
        default_transaction_start = normalize_date(
            transaction_bounds_df.loc[0, "min_date"],
            default_transaction_start,
        )
        default_transaction_end = normalize_date(
            transaction_bounds_df.loc[0, "max_date"],
            default_transaction_end,
        )

    transaction_filter_col1, transaction_filter_col2 = st.columns(2)
    with transaction_filter_col1:
        transaction_start_date = st.date_input(
            "거래 시작 날짜",
            value=default_transaction_start,
            key="export_transaction_start_date",
        )
    with transaction_filter_col2:
        transaction_end_date = st.date_input(
            "거래 종료 날짜",
            value=default_transaction_end,
            key="export_transaction_end_date",
        )

    if transaction_start_date > transaction_end_date:
        st.warning("거래 시작 날짜는 종료 날짜보다 늦을 수 없습니다.")
        valid_transaction_range = False
    else:
        valid_transaction_range = True
else:
    valid_transaction_range = True
    st.info(
        "transactions에 날짜 컬럼이 없어 거래 내역은 날짜 필터 없이 전체 데이터를 내보냅니다."
    )

ingredient_master_df = load_ingredient_master(has_is_essential)
ingredient_options = [None]
ingredient_label_map = {None: "전체 재료"}
if not ingredient_master_df.empty:
    for _, ingredient in ingredient_master_df.iterrows():
        ingredient_id = int(ingredient["id"])
        ingredient_options.append(ingredient_id)
        ingredient_label_map[ingredient_id] = str(ingredient["name"])

selected_stock_ingredient_id = st.selectbox(
    "재고 데이터 재료 필터",
    options=ingredient_options,
    format_func=lambda ingredient_id: ingredient_label_map[ingredient_id],
    key="export_stock_ingredient_filter",
)

# Lazy gate: do not load the (heavy) export datasets until the user opts in.
# Filters above render first; data is only queried after this button is clicked.
if not st.session_state.get("export_ready"):
    if st.button(
        "내보내기 데이터 불러오기",
        type="primary",
        key="export_load_btn",
    ):
        st.session_state["export_ready"] = True
        st.rerun()
    st.info(
        "필터를 설정한 뒤 '내보내기 데이터 불러오기'를 누르면 데이터를 조회하고 "
        "내보내기 옵션이 표시됩니다."
    )
    st.stop()

stock_df = load_stock_data(selected_stock_ingredient_id)
transactions_df = (
    load_transactions(
        transaction_date_column,
        transaction_start_date,
        transaction_end_date,
    )
    if valid_transaction_range
    else pd.DataFrame()
)
sessions_df = (
    load_sessions(session_start_date, session_end_date)
    if valid_session_range
    else pd.DataFrame()
)
session_recipes_df = (
    load_session_recipes(session_start_date, session_end_date)
    if valid_session_range
    else pd.DataFrame()
)
session_members_df = (
    load_session_members(session_start_date, session_end_date)
    if valid_session_range
    else pd.DataFrame()
)
deduction_logs_df = load_stock_deduction_logs()
members_df = load_members()

exported_at = datetime.now()
file_suffix = exported_at.strftime("%Y%m%d_%H%M%S")

datasets = [
    ("재료 마스터 데이터", ingredient_master_df),
    ("현재 재고 데이터", stock_df),
    ("거래/지출 내역", transactions_df),
    ("세션 목록", sessions_df),
    ("세션별 레시피", session_recipes_df),
    ("세션별 참여 부원", session_members_df),
    ("재고 차감 이력", deduction_logs_df),
    ("부원 목록", members_df),
]

st.divider()
render_section_header("내보내기 요약")
summary_df = pd.DataFrame(
    [
        {
            "데이터셋": dataset_name,
            "내보내기 행 수": len(dataset_df),
        }
        for dataset_name, dataset_df in datasets
    ]
)
summary_col1, summary_col2 = st.columns([1, 2])
with summary_col1:
    st.metric(
        "전체 내보내기 행 수",
        f"{sum(len(dataset_df) for _, dataset_df in datasets):,}행",
    )
with summary_col2:
    st.metric(
        "현재 내보내기 일시",
        exported_at.strftime("%Y-%m-%d %H:%M:%S"),
    )
st.dataframe(
    summary_df,
    use_container_width=True,
    hide_index=True,
    column_config={
        "내보내기 행 수": st.column_config.NumberColumn(format="%d"),
    },
)

st.divider()
render_export_section(
    "재료 마스터 데이터",
    "재료명, 단위, 단가, 필수 여부와 카테고리를 내보냅니다.",
    ingredient_master_df,
    f"asbo_ingredient_master_{file_suffix}.csv",
    "download_ingredient_master",
    {
        "id": "재료 ID",
        "name": "재료명",
        "unit": "단위",
        "unit_price": "기준 단가",
        "is_essential": "필수 재료 여부",
        "category": "카테고리",
    },
)

st.divider()
render_export_section(
    "현재 재고 데이터",
    "선택한 재료 필터가 적용된 재고 배치와 현재 수량을 내보냅니다.",
    stock_df,
    f"asbo_current_stock_{file_suffix}.csv",
    "download_current_stock",
    {
        "stock_batch_id": "재고 배치 ID",
        "ingredient_id": "재료 ID",
        "ingredient_name": "재료명",
        "category": "카테고리",
        "unit": "단위",
        "unit_price": "기준 단가",
        "expiration_date": "유통기한",
        "current_quantity": "현재 수량",
        "stock_status": "재고 상태",
        "estimated_stock_value": "예상 재고 가치",
    },
)

st.divider()
render_export_section(
    "거래/지출 내역",
    "거래 날짜 컬럼이 있으면 선택한 거래 날짜 범위를 적용합니다.",
    transactions_df,
    f"asbo_transactions_{file_suffix}.csv",
    "download_transactions",
    {
        "id": "거래 ID",
        "type": "거래 유형",
        "amount": "금액",
        "description": "설명",
        "transaction_date": "거래 일시",
    },
)

st.divider()
render_export_section(
    "세션 목록",
    "선택한 세션 날짜 범위의 기본 정보와 참여·레시피 수를 내보냅니다.",
    sessions_df,
    f"asbo_sessions_{file_suffix}.csv",
    "download_sessions",
    {
        "session_id": "세션 ID",
        "session_date": "세션 날짜",
        "title": "세션명",
        "status": "상태",
        "memo": "메모",
        "participant_count": "참여 부원 수",
        "recipe_count": "레시피 수",
    },
)

st.divider()
render_export_section(
    "세션별 레시피",
    "선택한 기간의 세션과 배정된 레시피·목표 생산량을 내보냅니다.",
    session_recipes_df,
    f"asbo_session_recipes_{file_suffix}.csv",
    "download_session_recipes",
    {
        "session_id": "세션 ID",
        "session_title": "세션명",
        "session_date": "세션 날짜",
        "session_status": "세션 상태",
        "recipe_id": "레시피 ID",
        "recipe_name": "레시피명",
        "recipe_category": "레시피 카테고리",
        "target_quantity": "목표 생산량",
        "base_unit_count": "기준 생산량",
        "unit_type": "단위",
    },
)

st.divider()
render_export_section(
    "세션별 참여 부원",
    "선택한 기간의 세션 참여 부원과 담당 역할을 내보냅니다.",
    session_members_df,
    f"asbo_session_members_{file_suffix}.csv",
    "download_session_members",
    {
        "session_id": "세션 ID",
        "session_title": "세션명",
        "session_date": "세션 날짜",
        "session_status": "세션 상태",
        "member_id": "부원 ID",
        "member_name": "부원명",
        "student_id": "학번",
        "base_role": "기본 역할",
        "session_role": "세션 담당 역할",
    },
)

st.divider()
render_export_section(
    "재고 차감 이력",
    "세션별 실제 재료 사용량과 차감된 재고 배치 정보를 내보냅니다.",
    deduction_logs_df,
    f"asbo_stock_deduction_logs_{file_suffix}.csv",
    "download_stock_deduction_logs",
    {
        "deduction_log_id": "차감 로그 ID",
        "created_at": "차감 일시",
        "session_id": "세션 ID",
        "session_title": "세션명",
        "session_date": "세션 날짜",
        "ingredient_id": "재료 ID",
        "ingredient_name": "재료명",
        "category": "카테고리",
        "unit": "단위",
        "stock_batch_id": "재고 배치 ID",
        "expiration_date": "유통기한",
        "deducted_quantity": "차감 수량",
        "estimated_used_cost": "예상 사용 비용",
    },
)

st.divider()
render_export_section(
    "부원 목록",
    "부원 기본 정보와 제과·제빵 점수를 내보냅니다.",
    members_df,
    f"asbo_members_{file_suffix}.csv",
    "download_members",
    {
        "member_id": "부원 ID",
        "name": "부원명",
        "student_id": "학번",
        "role": "기본 역할",
        "pastry_score": "제과 점수",
        "bakery_score": "제빵 점수",
    },
)
