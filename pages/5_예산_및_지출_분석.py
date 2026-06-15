import _asbo_bootstrap  # noqa: F401  (puts src/ on sys.path)
from datetime import date

import pandas as pd
import streamlit as st
from sqlalchemy import text

from asbo.core.database import clear_data_caches, get_connection, run_query
from asbo.core.activity_logger import log_activity
from asbo.core.auth import require_login
from asbo.core.permissions import PERMISSION_MSG, has_role
from asbo.ui.layout import render_page_header, render_section_header
from asbo.ui.navigation import render_grouped_sidebar_nav, render_top_nav
from asbo.ui.styles import apply_global_style


st.set_page_config(
    page_title="ASBO Budget",
    page_icon="₩",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Budget")
render_top_nav("Budget")

render_page_header(
    "예산 및 지출 분석",
    "수입, 일반 지출과 재고 손실을 등록·분석하고 현재 동아리 예산 잔액을 확인합니다.",
)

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
INCOME_TYPES = ("회비", "지원금", "행사 수익", "기타 수입")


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
        for index, column_name in enumerate(
            TRANSACTION_DATE_COLUMNS,
            start=1,
        )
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


def register_income(amount, income_type, memo):
    description = (
        f"수입 등록: {income_type} / {float(amount):,.0f}원"
        + (f" / {memo.strip()}" if memo.strip() else "")
    )
    query = text("""
        INSERT INTO transactions (
            type,
            amount,
            description
        )
        VALUES (
            'income',
            :amount,
            :description
        );
    """)

    try:
        connection = get_connection()
        with connection.session as session:
            session.execute(
                query,
                {
                    "amount": float(amount),
                    "description": description,
                },
            )
            session.commit()
            clear_data_caches()
        return True
    except Exception:
        st.error(
            "수입을 등록하는 중 오류가 발생했습니다. "
            "입력값과 데이터베이스 연결 상태를 확인해 주세요."
        )
        return False



def save_monthly_budget(budget_year, budget_month, total_budget, memo):
    query = text("""
        INSERT INTO monthly_budgets (
            budget_year,
            budget_month,
            total_budget,
            memo
        )
        VALUES (
            :budget_year,
            :budget_month,
            :total_budget,
            :memo
        )
        ON CONFLICT (budget_year, budget_month)
        DO UPDATE SET
            total_budget = EXCLUDED.total_budget,
            memo = EXCLUDED.memo;
    """)

    try:
        connection = get_connection()
        with connection.session as session:
            try:
                session.execute(
                    query,
                    {
                        "budget_year": int(budget_year),
                        "budget_month": int(budget_month),
                        "total_budget": float(total_budget),
                        "memo": memo.strip() or None,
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
            "월별 예산 목표를 저장하는 중 오류가 발생했습니다. "
            "입력값과 데이터베이스 연결 상태를 확인해 주세요."
        )
        return False


def load_monthly_budget(budget_year, budget_month):
    return run_query(
        f"""
        SELECT
            budget_year,
            budget_month,
            total_budget,
            memo
        FROM monthly_budgets
        WHERE budget_year = {int(budget_year)}
          AND budget_month = {int(budget_month)}
        LIMIT 1;
        """,
        "선택한 월의 예산 목표를 불러오는 중 오류가 발생했습니다.",
    )


def load_selected_month_financials(budget_year, budget_month, date_column):
    if not date_column:
        return pd.DataFrame(
            [
                {
                    "monthly_income": 0.0,
                    "monthly_expense": 0.0,
                    "monthly_loss": 0.0,
                }
            ]
        )

    start_date = f"MAKE_DATE({int(budget_year)}, {int(budget_month)}, 1)"
    return run_query(
        f"""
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
            ) AS monthly_income,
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
            ) AS monthly_expense,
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
            ) AS monthly_loss
        FROM transactions
        WHERE "{date_column}" >= {start_date}
          AND "{date_column}" < {start_date} + INTERVAL '1 month';
        """,
        "선택한 월의 수입과 지출을 불러오는 중 오류가 발생했습니다.",
    )


def load_monthly_budget_comparison(date_column):
    if not date_column:
        return run_query(
            """
            SELECT
                budget_year,
                budget_month,
                total_budget,
                0::FLOAT8 AS actual_spending
            FROM monthly_budgets
            ORDER BY budget_year DESC, budget_month DESC;
            """,
            "월별 예산 비교 자료를 불러오는 중 오류가 발생했습니다.",
        )

    return run_query(
        f"""
        WITH monthly_transactions AS (
            SELECT
                EXTRACT(YEAR FROM "{date_column}")::INT AS budget_year,
                EXTRACT(MONTH FROM "{date_column}")::INT AS budget_month,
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
                ) AS expense_amount,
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
                ) AS loss_amount
            FROM transactions
            WHERE "{date_column}" IS NOT NULL
            GROUP BY
                EXTRACT(YEAR FROM "{date_column}"),
                EXTRACT(MONTH FROM "{date_column}")
        )
        SELECT
            b.budget_year,
            b.budget_month,
            b.total_budget,
            COALESCE(t.expense_amount, 0)
                + COALESCE(t.loss_amount, 0) AS actual_spending
        FROM monthly_budgets AS b
        LEFT JOIN monthly_transactions AS t
          ON t.budget_year = b.budget_year
         AND t.budget_month = b.budget_month
        ORDER BY b.budget_year DESC, b.budget_month DESC;
        """,
        "월별 예산 비교 자료를 불러오는 중 오류가 발생했습니다.",
    )


def get_monthly_budget_status(total_budget, usage_rate):
    if float(total_budget or 0) <= 0:
        return "예산 미설정"
    if usage_rate < 70:
        return "예산 여유"
    if usage_rate < 100:
        return "예산 주의"
    return "예산 초과"


def load_budget_metrics(date_column):
    month_condition = (
        f"""
        AND "{date_column}" >= DATE_TRUNC('month', CURRENT_DATE)
        AND "{date_column}" < DATE_TRUNC('month', CURRENT_DATE)
            + INTERVAL '1 month'
        """
        if date_column
        else ""
    )
    return run_query(
        f"""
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
            ) AS total_loss,
            COALESCE(
                SUM(
                    CASE
                        WHEN type IN ('expense', '지출')
                         AND COALESCE(description, '')
                            ILIKE '%재료 구매%'
                        THEN amount
                        ELSE 0
                    END
                ),
                0
            ) AS purchase_expense,
            COALESCE(
                SUM(
                    CASE
                        WHEN (
                            type IN ('expense', '지출', 'loss', '손실')
                        )
                        {month_condition}
                        THEN amount
                        ELSE 0
                    END
                ),
                0
            ) AS month_outflow
        FROM transactions;
        """,
        "예산 핵심 지표를 불러오는 중 오류가 발생했습니다.",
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


def load_income_history(date_column):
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
        WHERE type IN ('income', '수입')
        ORDER BY {order_by};
        """,
        "수입 내역을 불러오는 중 오류가 발생했습니다.",
    )


def load_monthly_financial_summary(date_column):
    if not date_column:
        return pd.DataFrame()

    return run_query(
        f"""
        WITH monthly AS (
            SELECT
                DATE_TRUNC('month', "{date_column}") AS financial_month,
                COALESCE(
                    SUM(
                        CASE
                            WHEN type IN ('income', '수입')
                            THEN amount
                            ELSE 0
                        END
                    ),
                    0
                ) AS income_amount,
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
                ) AS expense_amount,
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
                ) AS loss_amount,
                COUNT(*) AS transaction_count
            FROM transactions
            WHERE "{date_column}" IS NOT NULL
            GROUP BY DATE_TRUNC('month', "{date_column}")
        )
        SELECT
            financial_month,
            income_amount,
            expense_amount,
            loss_amount,
            income_amount - expense_amount - loss_amount
                AS monthly_balance,
            transaction_count
        FROM monthly
        ORDER BY financial_month ASC;
        """,
        "월별 예산 요약을 불러오는 중 오류가 발생했습니다.",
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
            type,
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


if "income_registration_success" in st.session_state:
    st.success(st.session_state.pop("income_registration_success"))
if "monthly_budget_success" in st.session_state:
    st.success(st.session_state.pop("monthly_budget_success"))

render_section_header("수입 등록")

if not has_role("admin", "manager"):
    st.info(PERMISSION_MSG)
else:
    st.info(
        "회비, 지원금, 행사 수익 등 실제로 확보된 수입만 등록합니다. "
        "등록된 수입은 현재 예산 잔액에 반영됩니다."
    )

    with st.form("income_registration_form", clear_on_submit=True):
        income_col1, income_col2 = st.columns(2)
        with income_col1:
            income_amount = st.number_input(
                "수입 금액",
                min_value=0.0,
                value=0.0,
                step=1000.0,
            )
        with income_col2:
            income_type = st.selectbox(
                "수입 유형",
                options=INCOME_TYPES,
            )
        income_memo = st.text_input(
            "설명 또는 메모",
            placeholder="예: 6월 회비",
        )
        submitted_income = st.form_submit_button(
            "수입 등록",
            type="primary",
        )

        if submitted_income:
            if income_amount <= 0:
                st.error("수입 금액은 0원보다 커야 합니다.")
            elif register_income(
                income_amount,
                income_type,
                income_memo,
            ):
                log_activity(
                    "income_registered",
                    target_table="transactions",
                    description=f"{income_type} {income_amount:,.0f}원 수입 등록",
                )
                st.session_state["income_registration_success"] = (
                    f"{income_type} 수입 {income_amount:,.0f}원이 등록되었습니다."
                )
                st.rerun()


date_column = get_transaction_date_column()
today = date.today()
# Initialise with defaults so viewer-path code that references these vars is safe
selected_budget_year = today.year
selected_budget_month = today.month
# Defined for all roles; only the admin/manager branch lets the user change the
# target month. Loaded after the role block so the read-only summary never
# references an undefined variable (previously crashed for viewers).
selected_budget_df = None

st.divider()
render_section_header("월별 예산 목표 관리")

if not has_role("admin", "manager"):
    st.info("예산 수정은 운영진 권한이 필요합니다.")
else:
    st.info(
        "연도와 월별 예산 목표를 저장합니다. 같은 연도와 월을 다시 저장하면 "
        "기존 목표 금액과 메모가 갱신됩니다."
    )

    budget_selector_columns = st.columns(2)
    with budget_selector_columns[0]:
        selected_budget_year = st.number_input(
            "예산 연도",
            min_value=2000,
            max_value=2100,
            value=today.year,
            step=1,
            key="monthly_budget_year",
        )
    with budget_selector_columns[1]:
        selected_budget_month = st.selectbox(
            "예산 월",
            options=list(range(1, 13)),
            index=today.month - 1,
            format_func=lambda value: f"{value}월",
            key="monthly_budget_month",
        )

    selected_budget_df = load_monthly_budget(
        selected_budget_year,
        selected_budget_month,
    )
    existing_budget = float(
        get_scalar(selected_budget_df, "total_budget", 0)
    )
    existing_budget_memo = str(
        get_scalar(selected_budget_df, "memo", "") or ""
    )

    with st.form(
        f"monthly_budget_form_{int(selected_budget_year)}_"
        f"{int(selected_budget_month)}"
    ):
        total_budget_input = st.number_input(
            "월 예산 목표",
            min_value=0.0,
            value=existing_budget,
            step=10000.0,
            key=(
                f"monthly_budget_amount_{int(selected_budget_year)}_"
                f"{int(selected_budget_month)}"
            ),
            help="0원보다 큰 예산 목표를 입력해 주세요.",
        )
        budget_memo_input = st.text_input(
            "예산 메모",
            value=existing_budget_memo,
            key=(
                f"monthly_budget_memo_{int(selected_budget_year)}_"
                f"{int(selected_budget_month)}"
            ),
            placeholder="예: 6월 정기 활동 운영 예산",
        )
        submitted_monthly_budget = st.form_submit_button(
            "월별 예산 목표 저장",
            type="primary",
        )

        if submitted_monthly_budget:
            if total_budget_input <= 0:
                st.error("월 예산 목표는 0원보다 커야 합니다.")
            elif save_monthly_budget(
                selected_budget_year,
                selected_budget_month,
                total_budget_input,
                budget_memo_input,
            ):
                log_activity(
                    "budget_saved",
                    target_table="monthly_budgets",
                    description=f"{int(selected_budget_year)}년 {int(selected_budget_month)}월 예산 목표 {total_budget_input:,.0f}원 저장",
                )
                st.session_state["monthly_budget_success"] = (
                    f"{int(selected_budget_year)}년 "
                    f"{int(selected_budget_month)}월 예산 목표 "
                    f"{total_budget_input:,.0f}원이 저장되었습니다."
                )
                st.rerun()

# Load the selected month's budget for the read-only summary shown to every role.
if selected_budget_df is None:
    selected_budget_df = load_monthly_budget(
        selected_budget_year,
        selected_budget_month,
    )

metrics_df = load_budget_metrics(date_column)
recent_transactions_df = load_recent_transactions(date_column)
income_history_df = load_income_history(date_column)
monthly_financial_df = load_monthly_financial_summary(date_column)
type_summary_df = load_type_summary()
major_expenses_df = load_major_expenses(date_column)
selected_month_financials_df = load_selected_month_financials(
    selected_budget_year,
    selected_budget_month,
    date_column,
)
monthly_budget_comparison_df = load_monthly_budget_comparison(date_column)

total_income = float(get_scalar(metrics_df, "total_income"))
total_expense = float(get_scalar(metrics_df, "total_expense"))
total_loss = float(get_scalar(metrics_df, "total_loss"))
purchase_expense = float(get_scalar(metrics_df, "purchase_expense"))
month_outflow = float(get_scalar(metrics_df, "month_outflow"))
current_balance = total_income - total_expense - total_loss


selected_monthly_budget = float(
    get_scalar(selected_budget_df, "total_budget", 0)
)
selected_monthly_income = float(
    get_scalar(selected_month_financials_df, "monthly_income", 0)
)
selected_monthly_expense = float(
    get_scalar(selected_month_financials_df, "monthly_expense", 0)
)
selected_monthly_loss = float(
    get_scalar(selected_month_financials_df, "monthly_loss", 0)
)
selected_monthly_outflow = (
    selected_monthly_expense + selected_monthly_loss
)
selected_remaining_budget = (
    selected_monthly_budget - selected_monthly_outflow
)
selected_usage_rate = (
    selected_monthly_outflow / selected_monthly_budget * 100
    if selected_monthly_budget > 0
    else 0.0
)
selected_budget_status = get_monthly_budget_status(
    selected_monthly_budget,
    selected_usage_rate,
)

st.divider()
render_section_header("월별 예산 사용 현황")
st.caption(
    f"{int(selected_budget_year)}년 {int(selected_budget_month)}월 기준 · "
    f"해당 월 수입 {format_money(selected_monthly_income)} · "
    "재고 폐기로 기록된 expense는 손실에만 포함합니다."
)

monthly_status_columns = st.columns(4)
with monthly_status_columns[0]:
    st.metric(
        "월 예산 목표",
        format_money(selected_monthly_budget),
    )
with monthly_status_columns[1]:
    st.metric(
        "해당 월 지출",
        format_money(selected_monthly_outflow),
        help=(
            f"일반 지출 {format_money(selected_monthly_expense)} + "
            f"손실·폐기 {format_money(selected_monthly_loss)}"
        ),
    )
with monthly_status_columns[2]:
    st.metric(
        "남은 예산",
        format_money(selected_remaining_budget),
    )
with monthly_status_columns[3]:
    st.metric("예산 사용률", f"{selected_usage_rate:,.1f}%")

if selected_budget_status == "예산 초과":
    st.error(
        f"예산 초과: 월 예산보다 "
        f"{abs(selected_remaining_budget):,.0f}원을 더 사용했습니다."
    )
elif selected_budget_status == "예산 주의":
    st.warning(
        f"예산 주의: 현재 예산 사용률은 {selected_usage_rate:,.1f}%입니다."
    )
elif selected_budget_status == "예산 여유":
    st.success(
        f"예산 여유: 현재 예산 사용률은 {selected_usage_rate:,.1f}%입니다."
    )
else:
    st.info("선택한 월의 예산 목표를 먼저 등록해 주세요.")

selected_budget_chart_df = pd.DataFrame(
    {
        "구분": ["예산 목표", "실제 지출"],
        "금액": [selected_monthly_budget, selected_monthly_outflow],
    }
).set_index("구분")
st.bar_chart(selected_budget_chart_df)

render_section_header("월별 예산 비교")
if monthly_budget_comparison_df.empty:
    st.info("등록된 월별 예산 목표가 없습니다.")
else:
    budget_comparison_display_df = monthly_budget_comparison_df.copy()
    for column in ("total_budget", "actual_spending"):
        budget_comparison_display_df[column] = pd.to_numeric(
            budget_comparison_display_df[column],
            errors="coerce",
        ).fillna(0)

    budget_comparison_display_df["remaining_budget"] = (
        budget_comparison_display_df["total_budget"]
        - budget_comparison_display_df["actual_spending"]
    )
    budget_comparison_display_df["usage_rate"] = (
        budget_comparison_display_df.apply(
            lambda row: (
                row["actual_spending"] / row["total_budget"] * 100
                if row["total_budget"] > 0
                else 0.0
            ),
            axis=1,
        )
    )
    budget_comparison_display_df["status"] = (
        budget_comparison_display_df.apply(
            lambda row: get_monthly_budget_status(
                row["total_budget"],
                row["usage_rate"],
            ),
            axis=1,
        )
    )

    budget_comparison_chart_df = (
        budget_comparison_display_df.assign(
            월=lambda df: (
                df["budget_year"].astype(int).astype(str)
                + "-"
                + df["budget_month"].astype(int).astype(str).str.zfill(2)
            )
        )
        .sort_values(["budget_year", "budget_month"])
        .set_index("월")[["total_budget", "actual_spending"]]
        .rename(
            columns={
                "total_budget": "예산 목표",
                "actual_spending": "실제 지출",
            }
        )
    )
    st.bar_chart(budget_comparison_chart_df)

    for column in (
        "total_budget",
        "actual_spending",
        "remaining_budget",
    ):
        budget_comparison_display_df[column] = (
            budget_comparison_display_df[column].map(format_money)
        )
    budget_comparison_display_df["usage_rate"] = (
        budget_comparison_display_df["usage_rate"].map(
            lambda value: f"{value:,.1f}%"
        )
    )
    budget_comparison_display_df = budget_comparison_display_df.rename(
        columns={
            "budget_year": "연도",
            "budget_month": "월",
            "total_budget": "예산 목표",
            "actual_spending": "실제 지출",
            "remaining_budget": "남은 예산",
            "usage_rate": "사용률",
            "status": "상태",
        }
    )
    st.dataframe(
        budget_comparison_display_df[
            [
                "연도",
                "월",
                "예산 목표",
                "실제 지출",
                "남은 예산",
                "사용률",
                "상태",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )

st.divider()
render_section_header("예산 잔액 현황")

metric_columns = st.columns(4)
with metric_columns[0]:
    st.metric("총 수입", format_money(total_income))
with metric_columns[1]:
    st.metric(
        "총 지출",
        format_money(total_expense),
        help="재고 폐기로 기록된 expense는 손실 금액에만 포함해 중복 계산하지 않습니다.",
    )
with metric_columns[2]:
    st.metric("총 손실·폐기 비용", format_money(total_loss))
with metric_columns[3]:
    st.metric("현재 예산 잔액", format_money(current_balance))

if current_balance < 0:
    st.error("현재 예산 잔액이 음수입니다. 수입과 지출 내역을 확인해 주세요.")
elif current_balance == 0:
    st.info("현재 예산 잔액은 0원입니다.")
else:
    st.success(f"현재 사용 가능한 예산은 {current_balance:,.0f}원입니다.")

secondary_metrics = st.columns(2)
with secondary_metrics[0]:
    st.metric("재료 구매 지출", format_money(purchase_expense))
with secondary_metrics[1]:
    st.metric(
        "이번 달 지출·손실" if date_column else "전체 지출·손실",
        format_money(month_outflow),
    )

if date_column is None:
    st.info(
        "transactions 테이블에 사용할 수 있는 날짜 컬럼이 없어 "
        "월별 요약 대신 전체 거래 기준으로 표시합니다."
    )

st.divider()
render_section_header("수입 내역")
if income_history_df.empty:
    st.info("등록된 수입 내역이 없습니다.")
else:
    income_display_df = format_transaction_date(
        income_history_df.copy()
    )
    income_display_df["type"] = income_display_df["type"].map(
        lambda value: TYPE_LABELS.get(value, value)
    )
    income_display_df["amount"] = pd.to_numeric(
        income_display_df["amount"],
        errors="coerce",
    ).fillna(0).map(format_money)
    income_columns = {
        "type": "유형",
        "amount": "금액",
        "description": "설명",
    }
    if "transaction_date" in income_display_df.columns:
        income_columns["transaction_date"] = "날짜"
    income_display_df = income_display_df.rename(
        columns=income_columns
    )
    st.dataframe(
        income_display_df[list(income_columns.values())],
        use_container_width=True,
        hide_index=True,
    )

st.divider()
render_section_header("최근 거래 내역")
if recent_transactions_df.empty:
    st.info("등록된 거래 내역이 없습니다.")
else:
    recent_display_df = format_transaction_date(
        recent_transactions_df.copy()
    )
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

    recent_display_df = recent_display_df.rename(
        columns=recent_columns
    )
    st.dataframe(
        recent_display_df[list(recent_columns.values())],
        use_container_width=True,
        hide_index=True,
    )

st.divider()
render_section_header("월별 수입·지출·잔액 요약")
if date_column is None:
    st.info("거래 날짜 컬럼이 없어 월별 예산 요약을 표시할 수 없습니다.")
elif monthly_financial_df.empty:
    st.info("월별로 집계할 거래 내역이 없습니다.")
else:
    monthly_chart_df = monthly_financial_df.copy()
    monthly_chart_df["financial_month"] = pd.to_datetime(
        monthly_chart_df["financial_month"],
        errors="coerce",
    )
    monthly_chart_df = monthly_chart_df.dropna(
        subset=["financial_month"]
    ).sort_values("financial_month")
    monthly_chart_df["월"] = monthly_chart_df[
        "financial_month"
    ].dt.strftime("%Y-%m")
    financial_columns = [
        "income_amount",
        "expense_amount",
        "loss_amount",
        "monthly_balance",
    ]
    for column in financial_columns:
        monthly_chart_df[column] = pd.to_numeric(
            monthly_chart_df[column],
            errors="coerce",
        ).fillna(0)

    st.bar_chart(
        monthly_chart_df.set_index("월")[
            ["income_amount", "expense_amount", "loss_amount"]
        ].rename(
            columns={
                "income_amount": "수입",
                "expense_amount": "지출",
                "loss_amount": "손실·폐기",
            }
        )
    )

    monthly_display_df = monthly_chart_df[
        [
            "월",
            "income_amount",
            "expense_amount",
            "loss_amount",
            "monthly_balance",
            "transaction_count",
        ]
    ].copy()
    for column in financial_columns:
        monthly_display_df[column] = monthly_display_df[
            column
        ].map(format_money)
    monthly_display_df = monthly_display_df.rename(
        columns={
            "income_amount": "총 수입",
            "expense_amount": "총 지출",
            "loss_amount": "총 손실·폐기",
            "monthly_balance": "월 잔액",
            "transaction_count": "거래 건수",
        }
    )
    st.dataframe(
        monthly_display_df,
        use_container_width=True,
        hide_index=True,
    )

st.divider()
render_section_header("거래 유형별 요약")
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
render_section_header("주요 지출 항목")
if major_expenses_df.empty:
    st.info("표시할 주요 지출 항목이 없습니다.")
else:
    major_display_df = format_transaction_date(
        major_expenses_df.copy()
    )
    major_display_df["type"] = major_display_df["type"].map(
        lambda value: TYPE_LABELS.get(value, value)
    )
    major_display_df["amount"] = pd.to_numeric(
        major_display_df["amount"],
        errors="coerce",
    ).fillna(0).map(format_money)

    major_columns = {
        "type": "유형",
        "description": "설명",
        "amount": "금액",
    }
    if "transaction_date" in major_display_df.columns:
        major_columns["transaction_date"] = "거래 일시"

    major_display_df = major_display_df.rename(
        columns=major_columns
    )
    st.dataframe(
        major_display_df[list(major_columns.values())],
        use_container_width=True,
        hide_index=True,
    )
