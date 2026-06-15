import _asbo_bootstrap  # noqa: F401  (puts src/ on sys.path before asbo imports)
import pandas as pd
import streamlit as st

from asbo.core.auth import require_login
from asbo.core.database import run_query
from asbo.ui.components import render_metric_card
from asbo.ui.layout import hero_header, render_section_header
from asbo.ui.navigation import render_grouped_sidebar_nav, render_top_nav
from asbo.ui.styles import apply_global_style
from asbo.utils.formatters import format_money


st.set_page_config(
    page_title="ATTEA manager",
    page_icon="🥐",
    layout="wide",
)
apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Dashboard")
render_top_nav("Dashboard")

STATUS_LABELS = {
    "planned": "예정",
    "completed": "완료",
    "cancelled": "취소",
}
TRANSACTION_TYPE_LABELS = {
    "income": "수입",
    "expense": "지출",
    "수입": "수입",
    "지출": "지출",
}
TRANSACTION_DATE_COLUMNS = (
    "created_at",
    "transaction_date",
    "date",
    "occurred_at",
)

hero_header(
    "ATTEA manager",
    "ATTEA에 오신걸 환영합니다!",
)


def get_scalar(df, column, default=0):
    if df.empty or column not in df.columns or pd.isna(df.loc[0, column]):
        return default
    return df.loc[0, column]


def get_inventory_metrics():
    return run_query(
        """
        WITH usable_stock AS (
            SELECT
                sb.ingredient_id,
                SUM(sb.current_quantity) AS usable_quantity,
                SUM(
                    sb.current_quantity * COALESCE(im.unit_price, 0)
                ) AS stock_value
            FROM stock_batches sb
            JOIN ingredient_master im
                ON sb.ingredient_id = im.id
            WHERE sb.current_quantity > 0
              AND sb.expiration_date >= CURRENT_DATE
            GROUP BY sb.ingredient_id
        )
        SELECT
            COALESCE((SELECT SUM(stock_value) FROM usable_stock), 0)
                AS total_stock_value,
            (
                SELECT COUNT(*)
                FROM stock_batches
                WHERE current_quantity > 0
                  AND expiration_date >= CURRENT_DATE
                  AND expiration_date <= CURRENT_DATE + INTERVAL '7 days'
            ) AS expiring_count,
            (
                SELECT COUNT(*)
                FROM stock_batches
                WHERE current_quantity > 0
                  AND expiration_date < CURRENT_DATE
            ) AS expired_count,
            (
                SELECT COUNT(*)
                FROM ingredient_master im
                LEFT JOIN usable_stock us
                    ON im.id = us.ingredient_id
                WHERE COALESCE(us.usable_quantity, 0) <= 0
                   OR COALESCE(us.usable_quantity, 0)
                        < COALESCE(im.min_stock_quantity, 0)
            ) AS shortage_count;
        """,
        "재고 운영 지표를 불러오는 중 오류가 발생했습니다.", ttl=90)


def get_completed_session_count():
    df = run_query(
        """
        SELECT COUNT(id) AS completed_count
        FROM baking_sessions
        WHERE status = 'completed';
        """,
        "완료 세션 수를 불러오는 중 오류가 발생했습니다.", ttl=90)
    return int(get_scalar(df, "completed_count"))


def get_member_count():
    df = run_query(
        """
        SELECT COUNT(id) AS member_count
        FROM members;
        """,
        "부원 현황을 불러오는 중 오류가 발생했습니다.", ttl=90)
    return int(get_scalar(df, "member_count"))


def get_upcoming_session_count():
    df = run_query(
        """
        SELECT COUNT(id) AS upcoming_count
        FROM baking_sessions
        WHERE status = 'planned'
          AND session_date >= CURRENT_DATE;
        """,
        "예정 세션 수를 불러오는 중 오류가 발생했습니다.", ttl=90)
    return int(get_scalar(df, "upcoming_count"))


def get_budget_summary():
    df = run_query(
        """
        SELECT
            COALESCE(
                SUM(
                    CASE
                        WHEN type IN ('income', '수입')
                        THEN amount
                        ELSE 0
                    END
                ),
                0
            ) AS total_income,
            COALESCE(
                SUM(
                    CASE
                        WHEN type IN ('expense', '지출')
                         AND COALESCE(description, '')
                            NOT ILIKE '%재고 폐기%'
                        THEN amount
                        ELSE 0
                    END
                ),
                0
            ) AS total_expense,
            COALESCE(
                SUM(
                    CASE
                        WHEN type IN ('loss', '손실')
                          OR (
                            type IN ('expense', '지출')
                            AND COALESCE(description, '')
                                ILIKE '%재고 폐기%'
                          )
                        THEN amount
                        ELSE 0
                    END
                ),
                0
            ) AS total_loss
        FROM transactions;
        """,
        "전체 예산 현황을 불러오는 중 오류가 발생했습니다.", ttl=90)
    total_income = float(get_scalar(df, "total_income"))
    total_expense = float(get_scalar(df, "total_expense"))
    total_loss = float(get_scalar(df, "total_loss"))
    current_balance = total_income - total_expense - total_loss
    return total_income, total_expense, total_loss, current_balance


def get_transaction_date_column():
    candidates = ", ".join(
        f"'{column_name}'" for column_name in TRANSACTION_DATE_COLUMNS
    )
    priority = " ".join(
        f"WHEN '{column_name}' THEN {index}"
        for index, column_name in enumerate(TRANSACTION_DATE_COLUMNS, start=1)
    )
    df = run_query(
        f"""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'transactions'
          AND column_name IN ({candidates})
        ORDER BY CASE column_name {priority} ELSE 99 END
        LIMIT 1;
        """,
        "거래 날짜 컬럼 정보를 확인하는 중 오류가 발생했습니다.", ttl=90)
    if df.empty:
        return None
    return str(df.loc[0, "column_name"])


def get_expense_summary(date_column):
    if date_column:
        df = run_query(
            f"""
            SELECT COALESCE(SUM(amount), 0) AS expense_amount
            FROM transactions
            WHERE type IN ('expense', '지출')
              AND {date_column} >= DATE_TRUNC('month', CURRENT_DATE)
              AND {date_column} < DATE_TRUNC('month', CURRENT_DATE)
                  + INTERVAL '1 month';
            """,
            "이번 달 지출 금액을 불러오는 중 오류가 발생했습니다.", ttl=90)
        return float(get_scalar(df, "expense_amount")), "이번 달 지출 금액"

    df = run_query(
        """
        SELECT COALESCE(SUM(amount), 0) AS expense_amount
        FROM transactions
        WHERE type IN ('expense', '지출');
        """,
        "총 지출 금액을 불러오는 중 오류가 발생했습니다.", ttl=90)
    return float(get_scalar(df, "expense_amount")), "총 지출 금액 (날짜 없음)"


def get_expiring_stock():
    return run_query(
        """
        SELECT
            im.name AS ingredient_name,
            sb.id AS stock_batch_id,
            sb.expiration_date,
            sb.current_quantity,
            im.unit,
            (sb.expiration_date - CURRENT_DATE) AS days_left
        FROM stock_batches sb
        JOIN ingredient_master im
            ON sb.ingredient_id = im.id
        WHERE sb.current_quantity > 0
          AND sb.expiration_date >= CURRENT_DATE
          AND sb.expiration_date <= CURRENT_DATE + INTERVAL '7 days'
        ORDER BY sb.expiration_date ASC, sb.id ASC;
        """,
        "유통기한 임박 재고를 불러오는 중 오류가 발생했습니다.", ttl=90)


def get_shortage_ingredients():
    return run_query(
        """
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
            im.name AS ingredient_name,
            COALESCE(us.usable_quantity, 0) AS usable_quantity,
            im.unit,
            im.category,
            COALESCE(im.min_stock_quantity, 0) AS min_stock_quantity,
            COALESCE(im.reorder_quantity, 0) AS reorder_quantity,
            GREATEST(
                COALESCE(im.min_stock_quantity, 0)
                - COALESCE(us.usable_quantity, 0),
                0
            ) AS threshold_shortage_quantity,
            CASE
                WHEN COALESCE(us.usable_quantity, 0) <= 0
                    THEN '발주 필요'
                WHEN COALESCE(us.usable_quantity, 0)
                    < COALESCE(im.min_stock_quantity, 0)
                    THEN '발주 검토'
                ELSE '재고 충분'
            END AS reorder_status
        FROM ingredient_master im
        LEFT JOIN usable_stock us
            ON im.id = us.ingredient_id
        WHERE COALESCE(us.usable_quantity, 0) <= 0
           OR COALESCE(us.usable_quantity, 0)
                < COALESCE(im.min_stock_quantity, 0)
        ORDER BY
            CASE
                WHEN COALESCE(us.usable_quantity, 0) <= 0 THEN 0
                ELSE 1
            END,
            im.category NULLS LAST,
            im.name;
        """,
        "발주 검토 재료를 불러오는 중 오류가 발생했습니다.", ttl=90)


def get_recent_expenses(date_column):
    if date_column:
        return run_query(
            f"""
            SELECT
                type,
                amount,
                description,
                {date_column} AS transaction_date
            FROM transactions
            WHERE type IN ('expense', '지출')
            ORDER BY {date_column} DESC NULLS LAST, id DESC
            LIMIT 10;
            """,
            "최근 지출 내역을 불러오는 중 오류가 발생했습니다.", ttl=90)

    return run_query(
        """
        SELECT type, amount, description
        FROM transactions
        WHERE type IN ('expense', '지출')
        ORDER BY id DESC
        LIMIT 10;
        """,
        "최근 지출 내역을 불러오는 중 오류가 발생했습니다.", ttl=90)


def get_recent_sessions():
    return run_query(
        """
        SELECT title, session_date, status
        FROM baking_sessions
        ORDER BY session_date DESC, id DESC
        LIMIT 10;
        """,
        "최근 세션을 불러오는 중 오류가 발생했습니다.", ttl=90)


inventory_metrics_df = get_inventory_metrics()
transaction_date_column = get_transaction_date_column()
expense_amount, expense_metric_label = get_expense_summary(
    transaction_date_column
)
completed_session_count = get_completed_session_count()
member_count = get_member_count()
upcoming_session_count = get_upcoming_session_count()
(
    total_income,
    total_expense,
    total_loss,
    budget_balance,
) = get_budget_summary()

total_stock_value = float(
    get_scalar(inventory_metrics_df, "total_stock_value")
)
expiring_count = int(get_scalar(inventory_metrics_df, "expiring_count"))
expired_count = int(get_scalar(inventory_metrics_df, "expired_count"))
shortage_count = int(get_scalar(inventory_metrics_df, "shortage_count"))

expiring_stock_df = get_expiring_stock()
shortage_ingredients_df = get_shortage_ingredients()
recent_expenses_df = get_recent_expenses(transaction_date_column)
recent_sessions_df = get_recent_sessions()

render_section_header("핵심 운영 지표")

metric_row1 = st.columns(3)
with metric_row1[0]:
    st.metric(
        "총 재고 가치",
        f"{total_stock_value:,.0f}원",
        help="유통기한이 지나지 않고 현재 수량이 0보다 큰 재고의 기준 단가 합계입니다.",
    )
with metric_row1[1]:
    st.metric("유통기한 임박 재고 수", f"{expiring_count}건")
with metric_row1[2]:
    st.metric("유통기한 지난 재고 수", f"{expired_count}건")

metric_row2 = st.columns(3)
with metric_row2[0]:
    st.metric(
        "재고 부족 재료 수",
        f"{shortage_count}개",
        help="사용 가능한 재고가 없거나 재료별 최소 재고 기준보다 적은 재료 수입니다.",
    )
with metric_row2[1]:
    st.metric(expense_metric_label, f"{expense_amount:,.0f}원")
with metric_row2[2]:
    st.metric("완료된 세션 수", f"{completed_session_count}건")

render_section_header("이번 주 관리 포인트")

has_management_issue = False
if expired_count > 0:
    has_management_issue = True
    st.error(
        f"유통기한이 지난 재고 배치가 {expired_count}건 있습니다. "
        "사용하지 않도록 상태를 확인해 주세요."
    )
if expiring_count > 0:
    has_management_issue = True
    st.warning(
        f"7일 이내 유통기한이 도래하는 재고가 {expiring_count}건 있습니다. "
        "가능하면 먼저 사용할 수 있는지 확인해 주세요."
    )
if shortage_count > 0:
    has_management_issue = True
    st.warning(
        f"발주 필요 또는 검토 상태인 재료가 {shortage_count}개 있습니다. "
        "최소 재고 기준과 구매 필요 여부를 확인해 주세요."
    )
if not has_management_issue:
    st.success("현재 즉시 확인이 필요한 만료, 임박 또는 품절 재고가 없습니다.")

st.divider()

# Dashboard detail grouped into tabs — KPIs + alerts above stay always visible.
dash_tab_stock, dash_tab_recent, dash_tab_summary = st.tabs(
    ["📦 재고 현황", "🧾 최근 세션·지출", "📊 운영·예산 요약"]
)

with dash_tab_stock:
    render_section_header("유통기한 임박 재고")

    if expiring_stock_df.empty:
        st.info("7일 이내 유통기한이 도래하는 사용 가능 재고가 없습니다.")
    else:
        expiring_display_df = expiring_stock_df.copy()
        expiring_display_df["expiration_date"] = pd.to_datetime(
            expiring_display_df["expiration_date"],
            errors="coerce",
        ).dt.strftime("%Y-%m-%d")
        expiring_display_df = expiring_display_df.rename(
            columns={
                "ingredient_name": "재료명",
                "stock_batch_id": "재고 배치 ID",
                "expiration_date": "유통기한",
                "current_quantity": "현재 수량",
                "unit": "단위",
                "days_left": "남은 일수",
            }
        )
        st.dataframe(
            expiring_display_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "현재 수량": st.column_config.NumberColumn(format="%.2f"),
                "남은 일수": st.column_config.NumberColumn(format="%d일"),
            },
        )

    st.divider()
    render_section_header("발주 검토 재료")

    if shortage_ingredients_df.empty:
        st.success("모든 재료가 설정된 최소 재고 기준을 충족합니다.")
    else:
        shortage_display_df = shortage_ingredients_df.rename(
            columns={
                "ingredient_name": "재료명",
                "usable_quantity": "현재 사용 가능 재고",
                "unit": "단위",
                "category": "분류",
                "min_stock_quantity": "최소 재고 기준",
                "reorder_quantity": "권장 발주 수량",
                "threshold_shortage_quantity": "부족 기준 수량",
                "reorder_status": "발주 상태",
            }
        )
        st.dataframe(
            shortage_display_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "현재 사용 가능 재고": st.column_config.NumberColumn(format="%.2f"),
                "최소 재고 기준": st.column_config.NumberColumn(format="%.2f"),
                "권장 발주 수량": st.column_config.NumberColumn(format="%.2f"),
                "부족 기준 수량": st.column_config.NumberColumn(format="%.2f"),
            },
        )

with dash_tab_recent:
    table_col1, table_col2 = st.columns(2)

    with table_col1:
        render_section_header("최근 지출 내역")
        if recent_expenses_df.empty:
            st.info("등록된 지출 내역이 없습니다.")
        else:
            expense_display_df = recent_expenses_df.copy()
            expense_display_df["type"] = expense_display_df["type"].map(
                lambda value: TRANSACTION_TYPE_LABELS.get(value, value)
            )
            expense_display_df["amount"] = pd.to_numeric(
                expense_display_df["amount"],
                errors="coerce",
            ).fillna(0).map(lambda value: f"{value:,.0f}원")

            expense_columns = {
                "type": "거래 유형",
                "amount": "금액",
                "description": "설명",
            }
            if "transaction_date" in expense_display_df.columns:
                expense_display_df["transaction_date"] = pd.to_datetime(
                    expense_display_df["transaction_date"],
                    errors="coerce",
                ).dt.strftime("%Y-%m-%d %H:%M")
                expense_columns["transaction_date"] = "거래 일시"

            expense_display_df = expense_display_df.rename(columns=expense_columns)
            st.dataframe(
                expense_display_df[list(expense_columns.values())],
                use_container_width=True,
                hide_index=True,
            )
            if transaction_date_column is None:
                st.caption(
                    "transactions 테이블에 날짜 컬럼이 없어 최신 등록 순서와 "
                    "전체 지출 기준으로 표시합니다."
                )

    with table_col2:
        render_section_header("최근 세션")
        if recent_sessions_df.empty:
            st.info("등록된 베이킹 세션이 없습니다.")
        else:
            session_display_df = recent_sessions_df.copy()
            session_display_df["session_date"] = pd.to_datetime(
                session_display_df["session_date"],
                errors="coerce",
            ).dt.strftime("%Y-%m-%d")
            session_display_df["status"] = session_display_df["status"].map(
                lambda value: STATUS_LABELS.get(value, value)
            )
            session_display_df = session_display_df.rename(
                columns={
                    "title": "세션명",
                    "session_date": "세션 날짜",
                    "status": "상태",
                }
            )
            st.dataframe(
                session_display_df,
                use_container_width=True,
                hide_index=True,
            )

with dash_tab_summary:
    render_section_header("추가 운영 현황")

    operations_col1, operations_col2 = st.columns(2)
    with operations_col1:
        render_metric_card(
            "전체 부원",
            f"{member_count}명",
            "현재 등록된 ATTEA 부원",
        )
    with operations_col2:
        render_metric_card(
            "다가오는 세션",
            f"{upcoming_session_count}건",
            "오늘 이후 예정 상태인 세션",
        )

    budget_col1, budget_col2, budget_col3, budget_col4 = st.columns(4)
    with budget_col1:
        st.metric("총 수입", format_money(total_income))
    with budget_col2:
        st.metric(
            "총 지출",
            format_money(total_expense),
            help="재고 폐기로 기록된 expense는 손실 금액에만 포함합니다.",
        )
    with budget_col3:
        st.metric("총 손실·폐기", format_money(total_loss))
    with budget_col4:
        st.metric("현재 잔액", format_money(budget_balance))

    if budget_balance < 0:
        st.error("현재 예산 잔액이 음수입니다. 거래 내역을 확인해 주세요.")
    elif budget_balance == 0:
        st.info("현재 예산 잔액은 0원입니다.")
