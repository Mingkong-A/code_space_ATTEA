import pandas as pd
import streamlit as st

from db_utils import run_query
from ui_style import apply_custom_style, page_header, render_top_nav, section_title


st.set_page_config(
    page_title="ASBO Budget",
    page_icon="₩",
    layout="wide",
)

apply_custom_style()
render_top_nav("Budget")

page_header(
    "예산 및 지출 분석",
    "재료 구매와 재고 폐기 등 동아리의 거래 내역과 지출 흐름을 읽기 전용으로 분석합니다.",
)

EXPENSE_TYPES = ("expense", "loss", "지출", "손실")
TRANSACTION_DATE_COLUMNS = (
    "created_at",
    "transaction_date",
    "date",
    "occurred_at",
)
TYPE_LABELS = {
    "income": "수입",
    "expense": "지출",
    "loss": "손실",
    "수입": "수입",
    "지출": "지출",
    "손실": "손실",
}


def get_scalar(df, column, default=0):
    if df.empty or column not in df.columns or pd.isna(df.loc[0, column]):
        return default
    return df.loc[0, column]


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
        "거래 날짜 컬럼을 확인하는 중 오류가 발생했습니다.",
    )
    if df.empty:
        return None
    return str(df.loc[0, "column_name"])


def load_expense_metrics(date_column):
    month_expression = (
        f"""
            COALESCE(
                SUM(
                    CASE
                        WHEN type IN ('expense', 'loss', '지출', '손실')
                         AND "{date_column}" >= DATE_TRUNC('month', CURRENT_DATE)
                         AND "{date_column}" < DATE_TRUNC('month', CURRENT_DATE)
                             + INTERVAL '1 month'
                        THEN amount
                        ELSE 0
                    END
                ),
                0
            )
        """
        if date_column
        else """
            COALESCE(
                SUM(
                    CASE
                        WHEN type IN ('expense', 'loss', '지출', '손실')
                        THEN amount
                        ELSE 0
                    END
                ),
                0
            )
        """
    )
    return run_query(
        f"""
        SELECT
            COALESCE(
                SUM(
                    CASE
                        WHEN type IN ('expense', 'loss', '지출', '손실')
                        THEN amount
                        ELSE 0
                    END
                ),
                0
            ) AS total_expense,
            {month_expression} AS month_expense,
            COALESCE(
                SUM(
                    CASE
                        WHEN type IN ('expense', 'loss', '지출', '손실')
                         AND description ILIKE '%재료 구매%'
                        THEN amount
                        ELSE 0
                    END
                ),
                0
            ) AS purchase_expense,
            COALESCE(
                SUM(
                    CASE
                        WHEN type IN ('loss', '손실')
                          OR description ILIKE '%재고 폐기%'
                        THEN amount
                        ELSE 0
                    END
                ),
                0
            ) AS disposal_expense
        FROM transactions;
        """,
        "지출 요약을 불러오는 중 오류가 발생했습니다.",
    )


def load_recent_transactions(date_column):
    date_select = (
        f', "{date_column}" AS transaction_date'
        if date_column
        else ""
    )
    order_by = (
        f'"{date_column}" DESC NULLS LAST, id DESC'
        if date_column
        else "id DESC"
    )
    return run_query(
        f"""
        SELECT
            type,
            amount,
            description
            {date_select}
        FROM transactions
        ORDER BY {order_by}
        LIMIT 50;
        """,
        "최근 거래 내역을 불러오는 중 오류가 발생했습니다.",
    )


def load_monthly_expense_summary(date_column):
    if not date_column:
        return pd.DataFrame()

    return run_query(
        f"""
        SELECT
            DATE_TRUNC('month', "{date_column}") AS expense_month,
            COALESCE(SUM(amount), 0) AS total_amount,
            COUNT(*) AS transaction_count
        FROM transactions
        WHERE type IN ('expense', 'loss', '지출', '손실')
          AND "{date_column}" IS NOT NULL
        GROUP BY DATE_TRUNC('month', "{date_column}")
        ORDER BY expense_month ASC;
        """,
        "월별 지출 요약을 불러오는 중 오류가 발생했습니다.",
    )


def load_type_summary():
    return run_query(
        """
        SELECT
            type,
            COALESCE(SUM(amount), 0) AS total_amount,
            COUNT(*) AS transaction_count
        FROM transactions
        GROUP BY type
        ORDER BY total_amount DESC, type;
        """,
        "거래 유형별 요약을 불러오는 중 오류가 발생했습니다.",
    )


def load_major_expenses(date_column):
    date_select = (
        f', "{date_column}" AS transaction_date'
        if date_column
        else ""
    )
    return run_query(
        f"""
        SELECT
            description,
            amount
            {date_select}
        FROM transactions
        WHERE type IN ('expense', 'loss', '지출', '손실')
        ORDER BY amount DESC, id DESC
        LIMIT 20;
        """,
        "주요 지출 항목을 불러오는 중 오류가 발생했습니다.",
    )


def format_transaction_date(df, column="transaction_date"):
    if column not in df.columns:
        return df
    result = df.copy()
    result[column] = pd.to_datetime(
        result[column],
        errors="coerce",
    ).dt.strftime("%Y-%m-%d %H:%M")
    return result


def format_money(value):
    return f"{float(value or 0):,.0f}원"


date_column = get_transaction_date_column()
metrics_df = load_expense_metrics(date_column)
recent_transactions_df = load_recent_transactions(date_column)
monthly_expense_df = load_monthly_expense_summary(date_column)
type_summary_df = load_type_summary()
major_expenses_df = load_major_expenses(date_column)

total_expense = float(get_scalar(metrics_df, "total_expense"))
month_expense = float(get_scalar(metrics_df, "month_expense"))
purchase_expense = float(get_scalar(metrics_df, "purchase_expense"))
disposal_expense = float(get_scalar(metrics_df, "disposal_expense"))

section_title("지출 핵심 지표")

metric_columns = st.columns(4)
with metric_columns[0]:
    st.metric("총 지출 금액", format_money(total_expense))
with metric_columns[1]:
    st.metric(
        "이번 달 지출 금액" if date_column else "총 지출 금액 (날짜 없음)",
        format_money(month_expense),
    )
with metric_columns[2]:
    st.metric("재료 구매 지출", format_money(purchase_expense))
with metric_columns[3]:
    st.metric("재고 폐기·손실 금액", format_money(disposal_expense))

if date_column is None:
    st.info(
        "transactions 테이블에 사용할 수 있는 날짜 컬럼이 없어 "
        "이번 달 지출 대신 총 지출 금액을 표시합니다."
    )

if recent_transactions_df.empty:
    st.info("등록된 거래 내역이 없어 분석할 데이터가 없습니다.")
else:
    st.divider()
    section_title("최근 거래 내역")

    recent_display_df = format_transaction_date(recent_transactions_df.copy())
    recent_display_df["type"] = recent_display_df["type"].map(
        lambda value: TYPE_LABELS.get(value, value)
    )
    recent_display_df["amount"] = pd.to_numeric(
        recent_display_df["amount"],
        errors="coerce",
    ).fillna(0).map(format_money)

    recent_columns = {
        "type": "거래 유형",
        "amount": "금액",
        "description": "설명",
    }
    if "transaction_date" in recent_display_df.columns:
        recent_columns["transaction_date"] = "거래 일시"

    recent_display_df = recent_display_df.rename(columns=recent_columns)
    st.dataframe(
        recent_display_df[list(recent_columns.values())],
        use_container_width=True,
        hide_index=True,
    )

    st.divider()
    section_title("월별 지출 요약")

    if date_column is None:
        st.info("거래 날짜 컬럼이 없어 월별 지출 요약을 표시할 수 없습니다.")
    elif monthly_expense_df.empty:
        st.info("월별로 집계할 지출 내역이 없습니다.")
    else:
        monthly_chart_df = monthly_expense_df.copy()
        monthly_chart_df["expense_month"] = pd.to_datetime(
            monthly_chart_df["expense_month"],
            errors="coerce",
        )
        monthly_chart_df = monthly_chart_df.dropna(
            subset=["expense_month"]
        ).sort_values("expense_month")
        monthly_chart_df["월"] = monthly_chart_df[
            "expense_month"
        ].dt.strftime("%Y-%m")
        monthly_chart_df["total_amount"] = pd.to_numeric(
            monthly_chart_df["total_amount"],
            errors="coerce",
        ).fillna(0)

        if not monthly_chart_df.empty:
            st.bar_chart(
                monthly_chart_df.set_index("월")[["total_amount"]]
                .rename(columns={"total_amount": "지출 금액"})
            )

        monthly_display_df = monthly_chart_df[
            ["월", "total_amount", "transaction_count"]
        ].copy()
        monthly_display_df["total_amount"] = monthly_display_df[
            "total_amount"
        ].map(format_money)
        monthly_display_df = monthly_display_df.rename(
            columns={
                "total_amount": "총 지출 금액",
                "transaction_count": "거래 건수",
            }
        )
        st.dataframe(
            monthly_display_df,
            use_container_width=True,
            hide_index=True,
        )

    st.divider()
    section_title("거래 유형별 요약")

    if type_summary_df.empty:
        st.info("거래 유형별로 집계할 내역이 없습니다.")
    else:
        type_chart_df = type_summary_df.copy()
        type_chart_df["거래 유형"] = type_chart_df["type"].map(
            lambda value: TYPE_LABELS.get(value, value)
        )
        type_chart_df["total_amount"] = pd.to_numeric(
            type_chart_df["total_amount"],
            errors="coerce",
        ).fillna(0)

        st.bar_chart(
            type_chart_df.set_index("거래 유형")[["total_amount"]]
            .rename(columns={"total_amount": "총 금액"})
        )

        type_display_df = type_chart_df[
            ["거래 유형", "total_amount", "transaction_count"]
        ].copy()
        type_display_df["total_amount"] = type_display_df[
            "total_amount"
        ].map(format_money)
        type_display_df = type_display_df.rename(
            columns={
                "total_amount": "총 금액",
                "transaction_count": "거래 건수",
            }
        )
        st.dataframe(
            type_display_df,
            use_container_width=True,
            hide_index=True,
        )

    st.divider()
    section_title("주요 지출 항목")

    if major_expenses_df.empty:
        st.info("표시할 주요 지출 항목이 없습니다.")
    else:
        major_display_df = format_transaction_date(major_expenses_df.copy())
        major_display_df["amount"] = pd.to_numeric(
            major_display_df["amount"],
            errors="coerce",
        ).fillna(0).map(format_money)

        major_columns = {
            "description": "설명",
            "amount": "금액",
        }
        if "transaction_date" in major_display_df.columns:
            major_columns["transaction_date"] = "거래 일시"

        major_display_df = major_display_df.rename(columns=major_columns)
        st.dataframe(
            major_display_df[list(major_columns.values())],
            use_container_width=True,
            hide_index=True,
        )
