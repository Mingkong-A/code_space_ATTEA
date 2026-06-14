from datetime import date

import pandas as pd
import streamlit as st
from google import genai

from db_utils import run_query
from session_detail.session_detail import (
    GEMINI_SUMMARY_MODEL,
    get_gemini_error_message,
)
from auth import require_login
from ui_style import apply_global_style, render_page_header, render_grouped_sidebar_nav, render_top_nav, render_section_header


st.set_page_config(
    page_title="ASBO Monthly Report",
    page_icon="📅",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Monthly Report")
render_top_nav("Monthly Report")

render_page_header(
    "월간 운영 리포트",
    "세션, 참여 부원, 재료 사용, 지출과 현재 발주 항목을 월 단위로 모아 확인합니다.",
)

TRANSACTION_DATE_COLUMNS = (
    "created_at",
    "transaction_date",
    "date",
    "occurred_at",
)
EXPENSE_TYPES = ("expense", "loss", "지출", "손실")


def get_available_column(table_name, candidates):
    candidate_sql = ", ".join(f"'{column}'" for column in candidates)
    priority_sql = " ".join(
        f"WHEN '{column}' THEN {index}"
        for index, column in enumerate(candidates, start=1)
    )
    result_df = run_query(
        f"""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = '{table_name}'
          AND column_name IN ({candidate_sql})
        ORDER BY CASE column_name {priority_sql} ELSE 99 END
        LIMIT 1;
        """,
        f"{table_name}의 날짜 컬럼을 확인하는 중 오류가 발생했습니다.",
    )
    if result_df.empty:
        return None
    return str(result_df.loc[0, "column_name"])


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
        f"{table_name}.{column_name} 컬럼을 확인하는 중 오류가 발생했습니다.",
    )
    if result_df.empty:
        return False
    return bool(result_df.loc[0, "column_exists"])


def month_bounds_sql(year, month):
    month_start = f"{int(year):04d}-{int(month):02d}-01"
    return (
        f"DATE '{month_start}'",
        f"DATE '{month_start}' + INTERVAL '1 month'",
    )


def load_month_sessions(year, month):
    month_start, next_month = month_bounds_sql(year, month)
    return run_query(
        f"""
        SELECT
            sessions.id,
            sessions.session_date,
            sessions.title,
            sessions.status,
            sessions.memo,
            COUNT(DISTINCT members.member_id) AS participant_count
        FROM baking_sessions sessions
        LEFT JOIN session_members members
            ON sessions.id = members.session_id
        WHERE sessions.session_date >= {month_start}
          AND sessions.session_date < {next_month}
        GROUP BY
            sessions.id,
            sessions.session_date,
            sessions.title,
            sessions.status,
            sessions.memo
        ORDER BY sessions.session_date DESC, sessions.id DESC;
        """,
        "해당 월 세션 목록을 불러오는 중 오류가 발생했습니다.",
    )


def load_month_participation(year, month):
    month_start, next_month = month_bounds_sql(year, month)
    return run_query(
        f"""
        SELECT
            members.id AS member_id,
            members.name AS member_name,
            members.role AS base_role,
            COUNT(DISTINCT sessions.id) AS participation_count,
            MAX(sessions.session_date) AS latest_session_date,
            STRING_AGG(
                DISTINCT sessions.title,
                ', ' ORDER BY sessions.title
            ) AS session_titles
        FROM members
        JOIN session_members participation
            ON members.id = participation.member_id
        JOIN baking_sessions sessions
            ON participation.session_id = sessions.id
        WHERE sessions.session_date >= {month_start}
          AND sessions.session_date < {next_month}
        GROUP BY members.id, members.name, members.role
        ORDER BY participation_count DESC, members.name;
        """,
        "해당 월 부원 참여 요약을 불러오는 중 오류가 발생했습니다.",
    )


def load_month_transactions(year, month, date_column):
    if not date_column:
        return run_query(
            """
            SELECT
                type,
                amount,
                description
            FROM transactions
            ORDER BY id DESC
            LIMIT 200;
            """,
            "전체 거래 내역을 불러오는 중 오류가 발생했습니다.",
        )

    month_start, next_month = month_bounds_sql(year, month)
    return run_query(
        f"""
        SELECT
            type,
            amount,
            description,
            "{date_column}" AS transaction_date
        FROM transactions
        WHERE "{date_column}" >= {month_start}
          AND "{date_column}" < {next_month}
        ORDER BY "{date_column}" DESC, id DESC;
        """,
        "해당 월 거래 내역을 불러오는 중 오류가 발생했습니다.",
    )


def load_expense_total(year, month, date_column):
    date_filter = ""
    if date_column:
        month_start, next_month = month_bounds_sql(year, month)
        date_filter = f"""
          AND "{date_column}" >= {month_start}
          AND "{date_column}" < {next_month}
        """

    return run_query(
        f"""
        SELECT COALESCE(SUM(amount), 0) AS expense_total
        FROM transactions
        WHERE type IN ('expense', 'loss', '지출', '손실')
        {date_filter};
        """,
        "지출 합계를 불러오는 중 오류가 발생했습니다.",
    )


def load_month_usage(year, month, has_created_at):
    if not has_created_at:
        return pd.DataFrame()

    month_start, next_month = month_bounds_sql(year, month)
    return run_query(
        f"""
        SELECT
            ingredients.id AS ingredient_id,
            ingredients.name AS ingredient_name,
            ingredients.category,
            ingredients.unit,
            COALESCE(ingredients.unit_price, 0) AS unit_price,
            SUM(logs.deducted_quantity) AS total_used_quantity,
            COUNT(*) AS usage_record_count,
            SUM(
                logs.deducted_quantity
                * COALESCE(ingredients.unit_price, 0)
            ) AS estimated_used_cost
        FROM stock_deduction_logs logs
        JOIN ingredient_master ingredients
            ON logs.ingredient_id = ingredients.id
        WHERE logs.created_at >= {month_start}
          AND logs.created_at < {next_month}
        GROUP BY
            ingredients.id,
            ingredients.name,
            ingredients.category,
            ingredients.unit,
            ingredients.unit_price
        ORDER BY total_used_quantity DESC, usage_record_count DESC
        LIMIT 10;
        """,
        "해당 월 재료 사용량을 불러오는 중 오류가 발생했습니다.",
    )


def load_month_usage_record_count(year, month, has_created_at):
    if not has_created_at:
        return pd.DataFrame()

    month_start, next_month = month_bounds_sql(year, month)
    return run_query(
        f"""
        SELECT COUNT(*) AS usage_record_count
        FROM stock_deduction_logs
        WHERE created_at >= {month_start}
          AND created_at < {next_month};
        """,
        "해당 월 재료 사용 기록 수를 불러오는 중 오류가 발생했습니다.",
    )


def load_reorder_ingredients(has_is_essential):
    essential_expression = (
        "COALESCE(ingredients.is_essential, FALSE)"
        if has_is_essential
        else "FALSE"
    )
    return run_query(
        f"""
        WITH usable_stock AS (
            SELECT
                ingredient_id,
                SUM(current_quantity) AS usable_quantity
            FROM stock_batches
            WHERE current_quantity > 0
              AND expiration_date >= CURRENT_DATE
            GROUP BY ingredient_id
        )
        SELECT
            ingredients.name AS ingredient_name,
            ingredients.category,
            ingredients.unit,
            COALESCE(ingredients.unit_price, 0) AS unit_price,
            {essential_expression} AS is_essential,
            COALESCE(stock.usable_quantity, 0) AS usable_quantity,
            CASE
                WHEN COALESCE(stock.usable_quantity, 0) <= 0
                    THEN '발주 필요'
                WHEN {essential_expression}
                 AND COALESCE(stock.usable_quantity, 0) <= 1
                    THEN '발주 검토'
                ELSE '재고 충분'
            END AS reorder_status
        FROM ingredient_master ingredients
        LEFT JOIN usable_stock stock
            ON ingredients.id = stock.ingredient_id
        WHERE COALESCE(stock.usable_quantity, 0) <= 0
           OR (
                {essential_expression}
                AND COALESCE(stock.usable_quantity, 0) <= 1
           )
        ORDER BY
            CASE
                WHEN COALESCE(stock.usable_quantity, 0) <= 0 THEN 0
                ELSE 1
            END,
            ingredients.name;
        """,
        "현재 발주 필요 재료를 불러오는 중 오류가 발생했습니다.",
    )


def scalar_value(dataframe, column, default=0):
    if dataframe.empty or column not in dataframe.columns:
        return default
    value = dataframe.loc[0, column]
    return default if pd.isna(value) else value


def build_monthly_report_prompt(
    year,
    month,
    metrics,
    sessions_df,
    transactions_df,
    usage_df,
    participation_df,
    reorder_df,
):
    session_lines = [
        (
            f"- {row['title']} / {row['session_date']} / "
            f"{row['status']} / 참여 {int(row['participant_count'])}명"
        )
        for _, row in sessions_df.head(10).iterrows()
    ]
    expense_lines = [
        f"- {row['description']}: {float(row['amount']):,.0f}원"
        for _, row in transactions_df[
            transactions_df["type"].isin(EXPENSE_TYPES)
        ].head(10).iterrows()
    ] if not transactions_df.empty else []
    usage_lines = [
        (
            f"- {row['ingredient_name']}: "
            f"{float(row['total_used_quantity']):.2f}{row['unit'] or ''}"
        )
        for _, row in usage_df.head(10).iterrows()
    ]
    participation_lines = [
        (
            f"- {row['member_name']}: "
            f"{int(row['participation_count'])}회 참여"
        )
        for _, row in participation_df.head(15).iterrows()
    ]
    reorder_lines = [
        (
            f"- {row['ingredient_name']}: {row['reorder_status']} / "
            f"사용 가능 {float(row['usable_quantity']):.2f}{row['unit'] or ''}"
        )
        for _, row in reorder_df.head(15).iterrows()
    ]

    return f"""
당신은 대학 베이킹 동아리 ASBO의 월간 운영 리포트를 작성하는 조언자입니다.
아래 집계 데이터만 사용하여 {year}년 {month}월의 간결한 한국어 운영 요약을 작성하세요.
데이터에 없는 사실을 추측하지 말고 구매나 재고 변경이 이미 실행되었다고 표현하지 마세요.

월간 지표:
- 세션 수: {metrics['session_count']}건
- 완료 세션 수: {metrics['completed_session_count']}건
- 지출: {metrics['expense_total']:,.0f}원 ({'선택 월 기준' if metrics['expense_is_monthly'] else '거래 날짜 컬럼이 없어 전체 기준'})
- 재료 사용 기록: {metrics['usage_record_count']}건
- 참여 부원: {metrics['participant_count']}명

세션:
{chr(10).join(session_lines) if session_lines else "- 없음"}

주요 지출:
{chr(10).join(expense_lines) if expense_lines else "- 없음 또는 월별 날짜 정보 없음"}

많이 사용한 재료:
{chr(10).join(usage_lines) if usage_lines else "- 없음"}

부원 참여:
{chr(10).join(participation_lines) if participation_lines else "- 없음"}

현재 발주 검토 재료:
{chr(10).join(reorder_lines) if reorder_lines else "- 없음"}

다음 항목을 짧은 제목과 불릿으로 작성하세요:
1. 운영 성과
2. 주요 지출
3. 많이 사용한 재료
4. 발주 필요 재료
5. 다음 달 운영 제안
""".strip()


def generate_monthly_report(api_key, prompt):
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=GEMINI_SUMMARY_MODEL,
        contents=prompt,
    )
    summary = (response.text or "").strip()
    if not summary:
        raise RuntimeError("Gemini returned an empty response.")
    return summary


today = date.today()
filter_col1, filter_col2 = st.columns(2)
with filter_col1:
    selected_year = st.number_input(
        "연도",
        min_value=2000,
        max_value=2100,
        value=today.year,
        step=1,
    )
with filter_col2:
    selected_month = st.selectbox(
        "월",
        options=list(range(1, 13)),
        index=today.month - 1,
        format_func=lambda month: f"{month}월",
    )

selected_year = int(selected_year)
selected_month = int(selected_month)
report_label = f"{selected_year}년 {selected_month}월"

transaction_date_column = get_available_column(
    "transactions",
    TRANSACTION_DATE_COLUMNS,
)
usage_has_created_at = has_column("stock_deduction_logs", "created_at")
ingredient_has_is_essential = has_column(
    "ingredient_master",
    "is_essential",
)

sessions_df = load_month_sessions(selected_year, selected_month)
transactions_df = load_month_transactions(
    selected_year,
    selected_month,
    transaction_date_column,
)
expense_df = load_expense_total(
    selected_year,
    selected_month,
    transaction_date_column,
)
usage_df = load_month_usage(
    selected_year,
    selected_month,
    usage_has_created_at,
)
usage_count_df = load_month_usage_record_count(
    selected_year,
    selected_month,
    usage_has_created_at,
)
participation_df = load_month_participation(
    selected_year,
    selected_month,
)
reorder_df = load_reorder_ingredients(ingredient_has_is_essential)

session_count = len(sessions_df)
completed_session_count = (
    int((sessions_df["status"] == "completed").sum())
    if not sessions_df.empty
    else 0
)
expense_total = float(scalar_value(expense_df, "expense_total", 0))
usage_record_count = int(
    scalar_value(usage_count_df, "usage_record_count", 0)
)
participant_count = (
    int(participation_df["member_id"].nunique())
    if not participation_df.empty
    else 0
)

metrics = {
    "session_count": session_count,
    "completed_session_count": completed_session_count,
    "expense_total": expense_total,
    "usage_record_count": usage_record_count,
    "participant_count": participant_count,
    "expense_is_monthly": bool(transaction_date_column),
}

render_section_header(f"{report_label} 핵심 지표")
metric_columns = st.columns(5)
with metric_columns[0]:
    st.metric("해당 월 세션 수", f"{session_count}건")
with metric_columns[1]:
    st.metric("완료된 세션 수", f"{completed_session_count}건")
with metric_columns[2]:
    st.metric(
        "해당 월 총 지출" if transaction_date_column else "전체 지출 (날짜 없음)",
        f"{expense_total:,.0f}원",
    )
with metric_columns[3]:
    st.metric("해당 월 재료 사용 기록 수", f"{usage_record_count}건")
with metric_columns[4]:
    st.metric("참여 부원 수", f"{participant_count}명")

if not transaction_date_column:
    st.info(
        "transactions에 날짜 컬럼이 없어 선택한 월 대신 전체 지출 합계와 최근 거래를 표시합니다."
    )
if not usage_has_created_at:
    st.info(
        "stock_deduction_logs에 created_at 컬럼이 없어 월별 재료 사용 기록을 계산할 수 없습니다."
    )

st.divider()
render_section_header("해당 월 세션 목록")
if sessions_df.empty:
    st.info(f"{report_label}에 등록된 세션이 없습니다.")
else:
    session_display_df = sessions_df.rename(
        columns={
            "session_date": "세션 날짜",
            "title": "세션명",
            "status": "상태",
            "memo": "메모",
            "participant_count": "참여 부원 수",
        }
    )
    st.dataframe(
        session_display_df[
            ["세션 날짜", "세션명", "상태", "참여 부원 수", "메모"]
        ],
        use_container_width=True,
        hide_index=True,
        column_config={
            "세션 날짜": st.column_config.DateColumn(format="YYYY-MM-DD"),
            "참여 부원 수": st.column_config.NumberColumn(format="%d"),
        },
    )

st.divider()
render_section_header("해당 월 거래 내역")
if transactions_df.empty:
    st.info("표시할 거래 내역이 없습니다.")
else:
    transaction_columns = {
        "type": "거래 유형",
        "amount": "금액",
        "description": "설명",
        "transaction_date": "거래 일시",
    }
    transaction_display_df = transactions_df.rename(columns=transaction_columns)
    visible_transaction_columns = ["거래 유형", "금액", "설명"]
    if transaction_date_column:
        visible_transaction_columns.append("거래 일시")
    st.dataframe(
        transaction_display_df[visible_transaction_columns],
        use_container_width=True,
        hide_index=True,
        column_config={
            "금액": st.column_config.NumberColumn(format="₩ %.0f"),
            "거래 일시": st.column_config.DatetimeColumn(
                format="YYYY-MM-DD HH:mm"
            ),
        },
    )

st.divider()
render_section_header("해당 월 많이 사용한 재료 TOP 10")
if usage_df.empty:
    st.info("해당 월에 기록된 재료 사용 이력이 없습니다.")
else:
    usage_display_df = usage_df.rename(
        columns={
            "ingredient_name": "재료명",
            "category": "카테고리",
            "unit": "단위",
            "total_used_quantity": "총 사용량",
            "usage_record_count": "사용 기록 수",
            "estimated_used_cost": "예상 사용 비용",
        }
    )
    st.dataframe(
        usage_display_df[
            [
                "재료명",
                "카테고리",
                "총 사용량",
                "단위",
                "사용 기록 수",
                "예상 사용 비용",
            ]
        ],
        use_container_width=True,
        hide_index=True,
        column_config={
            "총 사용량": st.column_config.NumberColumn(format="%.2f"),
            "사용 기록 수": st.column_config.NumberColumn(format="%d"),
            "예상 사용 비용": st.column_config.NumberColumn(format="₩ %.0f"),
        },
    )

st.divider()
render_section_header("해당 월 부원 참여 요약")
if participation_df.empty:
    st.info("해당 월에 부원 참여 기록이 없습니다.")
else:
    participation_display_df = participation_df.rename(
        columns={
            "member_name": "부원명",
            "base_role": "기본 역할",
            "participation_count": "참여 세션 수",
            "latest_session_date": "최근 참여일",
            "session_titles": "참여 세션",
        }
    )
    st.dataframe(
        participation_display_df[
            [
                "부원명",
                "기본 역할",
                "참여 세션 수",
                "최근 참여일",
                "참여 세션",
            ]
        ],
        use_container_width=True,
        hide_index=True,
        column_config={
            "참여 세션 수": st.column_config.NumberColumn(format="%d"),
            "최근 참여일": st.column_config.DateColumn(format="YYYY-MM-DD"),
        },
    )

st.divider()
render_section_header("현재 발주 필요 재료")
if reorder_df.empty:
    st.success("현재 기준으로 발주 검토가 필요한 재료가 없습니다.")
else:
    reorder_display_df = reorder_df.copy()
    reorder_display_df["is_essential"] = reorder_display_df[
        "is_essential"
    ].map(lambda value: "필수" if bool(value) else "일반")
    reorder_display_df = reorder_display_df.rename(
        columns={
            "ingredient_name": "재료명",
            "category": "카테고리",
            "unit": "단위",
            "unit_price": "기준 단가",
            "is_essential": "재료 구분",
            "usable_quantity": "사용 가능 재고",
            "reorder_status": "발주 상태",
        }
    )
    st.dataframe(
        reorder_display_df[
            [
                "재료명",
                "카테고리",
                "재료 구분",
                "사용 가능 재고",
                "단위",
                "기준 단가",
                "발주 상태",
            ]
        ],
        use_container_width=True,
        hide_index=True,
        column_config={
            "사용 가능 재고": st.column_config.NumberColumn(format="%.2f"),
            "기준 단가": st.column_config.NumberColumn(format="₩ %.0f"),
        },
    )

st.divider()
render_section_header("Gemini 월간 운영 요약")
st.info(
    "버튼을 누를 때만 현재 화면의 월간 집계 요약을 Gemini에 전달합니다."
)
gemini_state_key = (
    f"gemini_monthly_report_{selected_year}_{selected_month:02d}"
)
if st.button(
    "Gemini로 월간 운영 요약 생성",
    type="primary",
    key=f"generate_{gemini_state_key}",
):
    try:
        api_key = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
    except Exception:
        api_key = ""

    if not api_key:
        st.warning(
            "GEMINI_API_KEY가 설정되지 않아 월간 운영 요약을 생성할 수 없습니다."
        )
    else:
        prompt = build_monthly_report_prompt(
            selected_year,
            selected_month,
            metrics,
            sessions_df,
            transactions_df,
            usage_df,
            participation_df,
            reorder_df,
        )
        try:
            with st.spinner("Gemini가 월간 운영 리포트를 작성하고 있습니다."):
                st.session_state[gemini_state_key] = (
                    generate_monthly_report(api_key, prompt)
                )
        except Exception as error:
            st.error(get_gemini_error_message(error, api_key))

if st.session_state.get(gemini_state_key):
    st.markdown(st.session_state[gemini_state_key])
