import _asbo_bootstrap  # noqa: F401  (puts src/ on sys.path)
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from asbo.core.database import run_query
from asbo.core.auth import require_login
from asbo.ui.layout import render_page_header, render_section_header
from asbo.ui.navigation import render_grouped_sidebar_nav, render_top_nav
from asbo.ui.styles import apply_global_style
from asbo.utils.formatters import format_ingredient_quantity


st.set_page_config(
    page_title="ASBO 운영 캘린더",
    page_icon="📅",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Operation Calendar")
render_top_nav("Operation Calendar")

render_page_header(
    "운영 캘린더 / 일정 보드",
    "세션 일정, 재고 유통기한과 거래 기록을 월별로 확인하고 가까운 운영 조치를 정리합니다.",
)

TRANSACTION_DATE_COLUMNS = (
    "created_at",
    "transaction_date",
    "date",
    "occurred_at",
)
STATUS_LABELS = {
    "planned": "예정",
    "completed": "완료",
    "cancelled": "취소",
}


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


def month_bounds(year, month):
    month_start = date(int(year), int(month), 1)
    if month == 12:
        next_month = date(int(year) + 1, 1, 1)
    else:
        next_month = date(int(year), int(month) + 1, 1)
    return month_start, next_month


def load_session_events(start_date, end_date):
    return run_query(
        f"""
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
                selected.session_id,
                recipe_ingredients.ingredient_id,
                SUM(
                    recipe_ingredients.required_quantity
                    * (
                        selected.target_quantity::numeric
                        / NULLIF(recipes.base_unit_count, 0)
                    )
                ) AS required_quantity
            FROM session_recipes selected
            JOIN recipes
                ON selected.recipe_id = recipes.id
            JOIN recipe_ingredients
                ON selected.recipe_id = recipe_ingredients.recipe_id
            GROUP BY
                selected.session_id,
                recipe_ingredients.ingredient_id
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
        shortage_summary AS (
            SELECT
                required.session_id,
                COUNT(*) FILTER (
                    WHERE COALESCE(stock.usable_quantity, 0)
                        < required.required_quantity
                ) AS shortage_ingredient_count
            FROM required_by_ingredient required
            LEFT JOIN usable_stock stock
                ON required.ingredient_id = stock.ingredient_id
            GROUP BY required.session_id
        )
        SELECT
            sessions.id AS session_id,
            sessions.session_date,
            sessions.title AS session_title,
            sessions.status,
            sessions.memo,
            COALESCE(recipes.recipe_count, 0) AS recipe_count,
            COALESCE(members.member_count, 0) AS member_count,
            COALESCE(shortages.shortage_ingredient_count, 0)
                AS shortage_ingredient_count,
            (
                sessions.status = 'planned'
                AND (
                    COALESCE(recipes.recipe_count, 0) <= 0
                    OR COALESCE(members.member_count, 0) <= 0
                    OR COALESCE(shortages.shortage_ingredient_count, 0) > 0
                )
            ) AS preparation_issue,
            CONCAT_WS(
                ', ',
                CASE
                    WHEN COALESCE(recipes.recipe_count, 0) <= 0
                        THEN '레시피 미등록'
                END,
                CASE
                    WHEN COALESCE(members.member_count, 0) <= 0
                        THEN '부원 배정 필요'
                END,
                CASE
                    WHEN COALESCE(shortages.shortage_ingredient_count, 0) > 0
                        THEN '재료 구매 필요'
                END
            ) AS action_reason
        FROM baking_sessions sessions
        LEFT JOIN recipe_counts recipes
            ON sessions.id = recipes.session_id
        LEFT JOIN member_counts members
            ON sessions.id = members.session_id
        LEFT JOIN shortage_summary shortages
            ON sessions.id = shortages.session_id
        WHERE sessions.session_date >= DATE '{start_date.isoformat()}'
          AND sessions.session_date < DATE '{end_date.isoformat()}'
        ORDER BY sessions.session_date, sessions.id;
        """,
        "세션 일정 데이터를 불러오는 중 오류가 발생했습니다.", ttl=90)


def load_expiration_events(start_date, end_date):
    return run_query(
        f"""
        SELECT
            batches.expiration_date AS event_date,
            ingredients.name AS ingredient_name,
            batches.id AS stock_batch_id,
            batches.current_quantity,
            ingredients.unit,
            CASE
                WHEN batches.expiration_date < CURRENT_DATE
                    THEN '유통기한 만료'
                ELSE '유통기한 임박'
            END AS expiration_status
        FROM stock_batches batches
        JOIN ingredient_master ingredients
            ON batches.ingredient_id = ingredients.id
        WHERE batches.current_quantity > 0
          AND batches.expiration_date >= DATE '{start_date.isoformat()}'
          AND batches.expiration_date < DATE '{end_date.isoformat()}'
        ORDER BY batches.expiration_date, ingredients.name, batches.id;
        """,
        "재고 유통기한 일정을 불러오는 중 오류가 발생했습니다.", ttl=90)


def load_transaction_events(start_date, end_date, date_column):
    if not date_column:
        return pd.DataFrame()

    return run_query(
        f"""
        SELECT
            id AS transaction_id,
            "{date_column}" AS transaction_date,
            type,
            amount,
            description
        FROM transactions
        WHERE "{date_column}" >= DATE '{start_date.isoformat()}'
          AND "{date_column}" < DATE '{end_date.isoformat()}'
        ORDER BY "{date_column}", id;
        """,
        "거래 일정을 불러오는 중 오류가 발생했습니다.", ttl=90)


def build_calendar_events(
    session_df,
    expiration_df,
    transaction_df,
):
    event_rows = []

    for _, row in session_df.iterrows():
        event_rows.append(
            {
                "event_date": pd.to_datetime(
                    row["session_date"]
                ).date(),
                "event_type": "세션",
                "event_title": str(row["session_title"]),
                "event_detail": (
                    f"상태 {STATUS_LABELS.get(row['status'], row['status'])} / "
                    f"레시피 {int(row['recipe_count'])}개 / "
                    f"참여 부원 {int(row['member_count'])}명"
                ),
                "is_issue": bool(row["preparation_issue"]),
            }
        )

    for _, row in expiration_df.iterrows():
        event_rows.append(
            {
                "event_date": pd.to_datetime(
                    row["event_date"]
                ).date(),
                "event_type": "재고 유통기한",
                "event_title": str(row["ingredient_name"]),
                "event_detail": (
                    f"배치 {int(row['stock_batch_id'])} / "
                    f"{format_ingredient_quantity(row['current_quantity'], row['unit'])} / "
                    f"{row['expiration_status']}"
                ),
                "is_issue": row["expiration_status"] == "유통기한 만료",
            }
        )

    for _, row in transaction_df.iterrows():
        event_rows.append(
            {
                "event_date": pd.to_datetime(
                    row["transaction_date"]
                ).date(),
                "event_type": "거래/지출",
                "event_title": str(
                    row["description"] or "설명 없는 거래"
                ),
                "event_detail": (
                    f"{row['type']} / {float(row['amount'] or 0):,.0f}원"
                ),
                "is_issue": False,
            }
        )

    return pd.DataFrame(
        event_rows,
        columns=[
            "event_date",
            "event_type",
            "event_title",
            "event_detail",
            "is_issue",
        ],
    )


def dataframe_to_csv(dataframe):
    return dataframe.to_csv(index=False).encode("utf-8-sig")


today = date.today()
selector_col1, selector_col2 = st.columns(2)
with selector_col1:
    selected_year = int(
        st.number_input(
            "연도",
            min_value=2000,
            max_value=2100,
            value=today.year,
            step=1,
        )
    )
with selector_col2:
    selected_month = st.selectbox(
        "월",
        options=list(range(1, 13)),
        index=today.month - 1,
        format_func=lambda month: f"{month}월",
    )

month_start, next_month = month_bounds(
    selected_year,
    selected_month,
)
transaction_date_column = get_transaction_date_column()

month_sessions_df = load_session_events(month_start, next_month)
month_expirations_df = load_expiration_events(
    month_start,
    next_month,
)
month_transactions_df = load_transaction_events(
    month_start,
    next_month,
    transaction_date_column,
)

planned_session_count = (
    int((month_sessions_df["status"] == "planned").sum())
    if not month_sessions_df.empty
    else 0
)
completed_session_count = (
    int((month_sessions_df["status"] == "completed").sum())
    if not month_sessions_df.empty
    else 0
)
expired_stock_count = (
    int(
        (
            month_expirations_df["expiration_status"]
            == "유통기한 만료"
        ).sum()
    )
    if not month_expirations_df.empty
    else 0
)
expiring_stock_count = (
    int(
        (
            month_expirations_df["expiration_status"]
            == "유통기한 임박"
        ).sum()
    )
    if not month_expirations_df.empty
    else 0
)
transaction_count = len(month_transactions_df)

render_section_header(
    f"{selected_year}년 {selected_month}월 운영 요약"
)
metric_columns = st.columns(5)
with metric_columns[0]:
    st.metric("해당 월 예정 세션 수", f"{planned_session_count}건")
with metric_columns[1]:
    st.metric("해당 월 완료 세션 수", f"{completed_session_count}건")
with metric_columns[2]:
    st.metric(
        "해당 월 유통기한 임박 재고 수",
        f"{expiring_stock_count}건",
    )
with metric_columns[3]:
    st.metric(
        "해당 월 유통기한 만료 재고 수",
        f"{expired_stock_count}건",
    )
with metric_columns[4]:
    st.metric(
        "해당 월 거래/지출 기록 수",
        f"{transaction_count}건",
    )

if not transaction_date_column:
    st.info(
        "transactions에 날짜 컬럼이 없어 거래 일정과 월별 거래 건수는 표시하지 않습니다."
    )

st.divider()
render_section_header("캘린더 표시 필터")
filter_columns = st.columns(4)
with filter_columns[0]:
    show_sessions = st.checkbox("세션만 보기", value=True)
with filter_columns[1]:
    show_expirations = st.checkbox(
        "재고 유통기한만 보기",
        value=True,
    )
with filter_columns[2]:
    show_transactions = st.checkbox(
        "거래만 보기",
        value=bool(transaction_date_column),
        disabled=not bool(transaction_date_column),
    )
with filter_columns[3]:
    issues_only = st.checkbox(
        "문제 있는 일정만 보기",
        value=False,
    )

calendar_df = build_calendar_events(
    month_sessions_df,
    month_expirations_df,
    month_transactions_df,
)
selected_types = []
if show_sessions:
    selected_types.append("세션")
if show_expirations:
    selected_types.append("재고 유통기한")
if show_transactions:
    selected_types.append("거래/지출")

filtered_calendar_df = calendar_df[
    calendar_df["event_type"].isin(selected_types)
].copy()
if issues_only:
    filtered_calendar_df = filtered_calendar_df[
        filtered_calendar_df["is_issue"]
    ].copy()

st.divider()
render_section_header("날짜별 운영 일정")

if filtered_calendar_df.empty:
    st.info("선택한 월과 필터 조건에 해당하는 운영 일정이 없습니다.")
else:
    filtered_calendar_df = filtered_calendar_df.sort_values(
        ["event_date", "event_type", "event_title"]
    )
    for event_date, date_events in filtered_calendar_df.groupby(
        "event_date",
        sort=True,
    ):
        st.subheader(
            pd.to_datetime(event_date).strftime("%Y년 %m월 %d일")
        )
        date_display_df = date_events.rename(
            columns={
                "event_type": "유형",
                "event_title": "일정",
                "event_detail": "상세",
            }
        )
        st.dataframe(
            date_display_df[["유형", "일정", "상세"]],
            use_container_width=True,
            hide_index=True,
        )

    export_df = filtered_calendar_df.rename(
        columns={
            "event_date": "날짜",
            "event_type": "유형",
            "event_title": "일정",
            "event_detail": "상세",
            "is_issue": "문제 일정 여부",
        }
    )
    st.download_button(
        "선택 월 운영 일정 CSV 다운로드",
        data=dataframe_to_csv(export_df),
        file_name=(
            f"asbo_operation_calendar_"
            f"{selected_year}_{selected_month:02d}.csv"
        ),
        mime="text/csv",
        key="download_operation_calendar",
    )

st.divider()
render_section_header("세션 일정")
if month_sessions_df.empty:
    st.info("선택한 월에 등록된 세션이 없습니다.")
else:
    session_display_df = month_sessions_df.copy()
    session_display_df["status"] = session_display_df["status"].map(
        lambda status: STATUS_LABELS.get(status, status)
    )
    session_display_df = session_display_df.rename(
        columns={
            "session_date": "날짜",
            "session_title": "세션명",
            "status": "상태",
            "recipe_count": "레시피 수",
            "member_count": "참여 부원 수",
            "memo": "메모",
        }
    )
    st.dataframe(
        session_display_df[
            [
                "날짜",
                "세션명",
                "상태",
                "레시피 수",
                "참여 부원 수",
                "메모",
            ]
        ],
        use_container_width=True,
        hide_index=True,
        column_config={
            "날짜": st.column_config.DateColumn(format="YYYY-MM-DD"),
            "레시피 수": st.column_config.NumberColumn(format="%d"),
            "참여 부원 수": st.column_config.NumberColumn(format="%d"),
        },
    )

st.divider()
render_section_header("재고 유통기한 일정")
if month_expirations_df.empty:
    st.info("선택한 월에 유통기한이 도래하는 재고가 없습니다.")
else:
    expiration_display_df = month_expirations_df.rename(
        columns={
            "event_date": "날짜",
            "ingredient_name": "재료명",
            "stock_batch_id": "재고 배치 ID",
            "current_quantity": "현재 수량",
            "unit": "단위",
            "expiration_status": "상태",
        }
    )
    st.dataframe(
        expiration_display_df[
            [
                "날짜",
                "재료명",
                "재고 배치 ID",
                "현재 수량",
                "단위",
                "상태",
            ]
        ],
        use_container_width=True,
        hide_index=True,
        column_config={
            "날짜": st.column_config.DateColumn(format="YYYY-MM-DD"),
            "재고 배치 ID": st.column_config.NumberColumn(format="%d"),
            "현재 수량": st.column_config.NumberColumn(format="%.2f"),
        },
    )

st.divider()
render_section_header("앞으로 7일 운영 조치")

upcoming_start = today
upcoming_end = today + timedelta(days=8)
upcoming_sessions_df = load_session_events(
    upcoming_start,
    upcoming_end,
)
upcoming_expirations_df = load_expiration_events(
    upcoming_start,
    upcoming_end,
)

st.subheader("예정 세션")
planned_upcoming_df = upcoming_sessions_df[
    upcoming_sessions_df["status"] == "planned"
].copy()
if planned_upcoming_df.empty:
    st.info("앞으로 7일 안에 예정된 세션이 없습니다.")
else:
    planned_display_df = planned_upcoming_df.rename(
        columns={
            "session_date": "날짜",
            "session_title": "세션명",
            "recipe_count": "레시피 수",
            "member_count": "참여 부원 수",
        }
    )
    st.dataframe(
        planned_display_df[
            ["날짜", "세션명", "레시피 수", "참여 부원 수"]
        ],
        use_container_width=True,
        hide_index=True,
    )

st.subheader("유통기한 도래 재고")
if upcoming_expirations_df.empty:
    st.info("앞으로 7일 안에 유통기한이 끝나는 재고가 없습니다.")
else:
    upcoming_expiration_display_df = upcoming_expirations_df.rename(
        columns={
            "event_date": "날짜",
            "ingredient_name": "재료명",
            "stock_batch_id": "재고 배치 ID",
            "current_quantity": "현재 수량",
            "unit": "단위",
        }
    )
    st.dataframe(
        upcoming_expiration_display_df[
            [
                "날짜",
                "재료명",
                "재고 배치 ID",
                "현재 수량",
                "단위",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )

st.subheader("준비 확인 필요 세션")
preparation_issue_df = planned_upcoming_df[
    planned_upcoming_df["preparation_issue"]
].copy()
if preparation_issue_df.empty:
    st.success("앞으로 7일 안에 준비 확인이 필요한 예정 세션이 없습니다.")
else:
    preparation_display_df = preparation_issue_df.rename(
        columns={
            "session_date": "날짜",
            "session_title": "세션명",
            "recipe_count": "레시피 수",
            "member_count": "참여 부원 수",
            "shortage_ingredient_count": "부족 재료 수",
            "action_reason": "조치 필요 사유",
        }
    )
    st.dataframe(
        preparation_display_df[
            [
                "날짜",
                "세션명",
                "레시피 수",
                "참여 부원 수",
                "부족 재료 수",
                "조치 필요 사유",
            ]
        ],
        use_container_width=True,
        hide_index=True,
        column_config={
            "레시피 수": st.column_config.NumberColumn(format="%d"),
            "참여 부원 수": st.column_config.NumberColumn(format="%d"),
            "부족 재료 수": st.column_config.NumberColumn(format="%d"),
        },
    )
