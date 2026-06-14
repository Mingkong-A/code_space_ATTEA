import _asbo_bootstrap  # noqa: F401  (puts src/ on sys.path)
import pandas as pd
import streamlit as st

from asbo.core.database import run_query
from asbo.core.auth import require_login
from asbo.ui.components import safe_dataframe
from asbo.ui.layout import render_page_header, render_section_header
from asbo.ui.navigation import render_grouped_sidebar_nav, render_top_nav
from asbo.ui.styles import apply_global_style


st.set_page_config(
    page_title="ASBO 통합 검색 센터",
    page_icon="🔎",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Global Search")
render_top_nav("Global Search")

render_page_header(
    "통합 검색 센터",
    "재료, 재고, 레시피, 세션, 부원, 거래와 재고 차감 이력을 한 번에 검색합니다.",
)

SEARCH_CATEGORIES = (
    "전체",
    "재료",
    "재고",
    "레시피",
    "세션",
    "부원",
    "거래/지출",
    "재고 차감 이력",
)
TRANSACTION_DATE_COLUMNS = (
    "created_at",
    "transaction_date",
    "date",
    "occurred_at",
)


@st.cache_data(ttl=3600)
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
        "거래 날짜 컬럼을 확인하는 중 오류가 발생했습니다.",
    )
    if result_df.empty:
        return None
    return str(result_df.loc[0, "column_name"])


def escape_search_term(search_term):
    return search_term.replace("'", "''")


@st.cache_data(ttl=30)
def load_ingredient_results(search_term):
    keyword = escape_search_term(search_term)
    return run_query(
        f"""
        SELECT
            id AS ingredient_id,
            name AS ingredient_name,
            category,
            unit,
            unit_price
        FROM ingredient_master
        WHERE name ILIKE '%{keyword}%'
           OR COALESCE(category, '') ILIKE '%{keyword}%'
           OR COALESCE(unit, '') ILIKE '%{keyword}%'
        ORDER BY category, name;
        """,
        "재료 검색 중 오류가 발생했습니다.",
    )


@st.cache_data(ttl=30)
def load_stock_results(search_term):
    keyword = escape_search_term(search_term)
    return run_query(
        f"""
        SELECT
            batches.id AS stock_batch_id,
            ingredients.name AS ingredient_name,
            ingredients.category,
            batches.expiration_date,
            batches.current_quantity,
            ingredients.unit,
            CASE
                WHEN batches.expiration_date < CURRENT_DATE
                    THEN '유통기한 지남'
                WHEN batches.expiration_date
                    <= CURRENT_DATE + INTERVAL '7 days'
                    THEN '유통기한 임박'
                ELSE '정상'
            END AS stock_status
        FROM stock_batches batches
        JOIN ingredient_master ingredients
            ON batches.ingredient_id = ingredients.id
        WHERE ingredients.name ILIKE '%{keyword}%'
           OR COALESCE(ingredients.category, '') ILIKE '%{keyword}%'
           OR CAST(batches.id AS TEXT) ILIKE '%{keyword}%'
           OR CAST(batches.expiration_date AS TEXT) ILIKE '%{keyword}%'
        ORDER BY batches.expiration_date ASC, batches.id ASC;
        """,
        "재고 검색 중 오류가 발생했습니다.",
    )


@st.cache_data(ttl=30)
def load_recipe_results(search_term):
    keyword = escape_search_term(search_term)
    return run_query(
        f"""
        SELECT
            id AS recipe_id,
            name AS recipe_name,
            category,
            base_unit_count,
            unit_type
        FROM recipes
        WHERE name ILIKE '%{keyword}%'
           OR COALESCE(category, '') ILIKE '%{keyword}%'
           OR COALESCE(unit_type, '') ILIKE '%{keyword}%'
        ORDER BY category, name;
        """,
        "레시피 검색 중 오류가 발생했습니다.",
    )


@st.cache_data(ttl=30)
def load_session_results(search_term):
    keyword = escape_search_term(search_term)
    return run_query(
        f"""
        SELECT
            id AS session_id,
            title AS session_title,
            session_date,
            status,
            memo
        FROM baking_sessions
        WHERE title ILIKE '%{keyword}%'
           OR COALESCE(status, '') ILIKE '%{keyword}%'
           OR COALESCE(memo, '') ILIKE '%{keyword}%'
           OR CAST(session_date AS TEXT) ILIKE '%{keyword}%'
        ORDER BY session_date DESC, id DESC;
        """,
        "세션 검색 중 오류가 발생했습니다.",
    )


@st.cache_data(ttl=30)
def load_member_results(search_term):
    keyword = escape_search_term(search_term)
    return run_query(
        f"""
        SELECT
            id AS member_id,
            name AS member_name,
            CAST(student_id AS TEXT) AS student_id,
            role,
            pastry_score,
            bakery_score
        FROM members
        WHERE name ILIKE '%{keyword}%'
           OR COALESCE(CAST(student_id AS TEXT), '') ILIKE '%{keyword}%'
           OR COALESCE(role, '') ILIKE '%{keyword}%'
        ORDER BY name;
        """,
        "부원 검색 중 오류가 발생했습니다.",
    )


@st.cache_data(ttl=30)
def load_transaction_results(search_term, date_column):
    keyword = escape_search_term(search_term)
    date_select = (
        f', "{date_column}" AS transaction_date'
        if date_column
        else ""
    )
    date_order = (
        f'"{date_column}" DESC NULLS LAST, '
        if date_column
        else ""
    )
    return run_query(
        f"""
        SELECT
            id AS transaction_id,
            type,
            amount,
            description
            {date_select}
        FROM transactions
        WHERE COALESCE(type, '') ILIKE '%{keyword}%'
           OR COALESCE(description, '') ILIKE '%{keyword}%'
           OR CAST(amount AS TEXT) ILIKE '%{keyword}%'
        ORDER BY {date_order}id DESC;
        """,
        "거래/지출 검색 중 오류가 발생했습니다.",
    )


@st.cache_data(ttl=30)
def load_deduction_log_results(search_term):
    keyword = escape_search_term(search_term)
    return run_query(
        f"""
        SELECT
            logs.id AS deduction_log_id,
            logs.created_at,
            sessions.title AS session_title,
            sessions.session_date,
            ingredients.name AS ingredient_name,
            ingredients.category,
            logs.stock_batch_id,
            logs.deducted_quantity,
            ingredients.unit
        FROM stock_deduction_logs logs
        JOIN ingredient_master ingredients
            ON logs.ingredient_id = ingredients.id
        LEFT JOIN baking_sessions sessions
            ON logs.session_id = sessions.id
        WHERE ingredients.name ILIKE '%{keyword}%'
           OR COALESCE(ingredients.category, '') ILIKE '%{keyword}%'
           OR COALESCE(sessions.title, '') ILIKE '%{keyword}%'
           OR CAST(logs.stock_batch_id AS TEXT) ILIKE '%{keyword}%'
        ORDER BY logs.created_at DESC, logs.id DESC;
        """,
        "재고 차감 이력 검색 중 오류가 발생했습니다.",
    )


def dataframe_to_csv(dataframe):
    return dataframe.to_csv(index=False).encode("utf-8-sig")


def render_search_results(
    title,
    dataframe,
    column_labels,
    file_name,
    download_key,
):
    render_section_header(title)
    st.caption(f"검색 결과 {len(dataframe):,}건")

    display_df = dataframe.rename(columns=column_labels)
    if not safe_dataframe(
        display_df,
        message="검색 결과가 없습니다.",
    ):
        return
    st.download_button(
        "검색 결과 CSV 다운로드",
        data=dataframe_to_csv(display_df),
        file_name=file_name,
        mime="text/csv",
        key=download_key,
    )


search_col, category_col = st.columns([3, 1])
with search_col:
    search_term = st.text_input(
        "검색어를 입력하세요",
        placeholder="재료명, 레시피명, 세션명, 부원명 등을 입력하세요.",
    )
with category_col:
    selected_category = st.selectbox(
        "검색 카테고리",
        options=SEARCH_CATEGORIES,
    )

normalized_search_term = search_term.strip()

if not normalized_search_term:
    st.info(
        "검색어를 입력하면 선택한 카테고리의 결과를 조회합니다. "
        "빈 검색어로는 전체 테이블을 불러오지 않습니다."
    )
else:
    transaction_date_column = get_transaction_date_column()
    search_file_term = "".join(
        character
        for character in normalized_search_term
        if character.isalnum() or character in ("-", "_")
    )[:30] or "search"

    result_loaders = [
        (
            "재료",
            "재료 검색 결과",
            lambda: load_ingredient_results(normalized_search_term),
            {
                "ingredient_id": "재료 ID",
                "ingredient_name": "재료명",
                "category": "카테고리",
                "unit": "단위",
                "unit_price": "기준 단가",
            },
            "ingredients",
        ),
        (
            "재고",
            "재고 검색 결과",
            lambda: load_stock_results(normalized_search_term),
            {
                "stock_batch_id": "재고 배치 ID",
                "ingredient_name": "재료명",
                "category": "카테고리",
                "expiration_date": "유통기한",
                "current_quantity": "현재 수량",
                "unit": "단위",
                "stock_status": "상태",
            },
            "stock",
        ),
        (
            "레시피",
            "레시피 검색 결과",
            lambda: load_recipe_results(normalized_search_term),
            {
                "recipe_id": "레시피 ID",
                "recipe_name": "레시피명",
                "category": "카테고리",
                "base_unit_count": "기준 생산량",
                "unit_type": "생산 단위",
            },
            "recipes",
        ),
        (
            "세션",
            "세션 검색 결과",
            lambda: load_session_results(normalized_search_term),
            {
                "session_id": "세션 ID",
                "session_title": "세션명",
                "session_date": "세션 날짜",
                "status": "상태",
                "memo": "메모",
            },
            "sessions",
        ),
        (
            "부원",
            "부원 검색 결과",
            lambda: load_member_results(normalized_search_term),
            {
                "member_id": "부원 ID",
                "member_name": "부원명",
                "student_id": "학번",
                "role": "기본 역할",
                "pastry_score": "제과 점수",
                "bakery_score": "제빵 점수",
            },
            "members",
        ),
        (
            "거래/지출",
            "거래/지출 검색 결과",
            lambda: load_transaction_results(
                normalized_search_term,
                transaction_date_column,
            ),
            {
                "transaction_id": "거래 ID",
                "type": "거래 유형",
                "amount": "금액",
                "description": "설명",
                "transaction_date": "거래 일시",
            },
            "transactions",
        ),
        (
            "재고 차감 이력",
            "재고 차감 이력 검색 결과",
            lambda: load_deduction_log_results(
                normalized_search_term
            ),
            {
                "deduction_log_id": "차감 로그 ID",
                "created_at": "차감 일시",
                "session_title": "세션명",
                "session_date": "세션 날짜",
                "ingredient_name": "재료명",
                "category": "카테고리",
                "stock_batch_id": "재고 배치 ID",
                "deducted_quantity": "차감 수량",
                "unit": "단위",
            },
            "deduction_logs",
        ),
    ]

    selected_loaders = [
        loader
        for loader in result_loaders
        if selected_category == "전체"
        or loader[0] == selected_category
    ]

    total_result_count = 0
    for index, (
        _category,
        section_name,
        loader,
        labels,
        file_prefix,
    ) in enumerate(selected_loaders):
        if index > 0:
            st.divider()
        result_df = loader()
        total_result_count += len(result_df)
        render_search_results(
            section_name,
            result_df,
            labels,
            f"asbo_{file_prefix}_{search_file_term}.csv",
            f"download_search_{file_prefix}",
        )

    st.divider()
    st.metric("전체 검색 결과", f"{total_result_count:,}건")
