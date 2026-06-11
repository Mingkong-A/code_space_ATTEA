import pandas as pd
import streamlit as st

from db_utils import run_query
from ui_style import apply_custom_style, hero_header, render_top_nav, section_title


st.set_page_config(
    page_title="ATTEA",
    page_icon="🥐",
    layout="wide",
)
apply_custom_style()
render_top_nav("Dashboard")

STATUS_LABELS = {
    "planned": "예정",
    "completed": "완료",
    "cancelled": "취소",
}

hero_header(
    "ATTEA",
    "베이킹 동아리 운영에 필요한 부원, 재고, 레시피와 세션 정보를 한곳에서 관리합니다.",
)


def get_member_count():
    df = run_query(
        """
        SELECT COUNT(id) AS member_count
        FROM members;
        """,
        "부원 현황을 불러오는 중 오류가 발생했습니다.",
    )
    return 0 if df.empty else int(df.loc[0, "member_count"])


def get_budget_summary():
    df = run_query(
        """
        SELECT
            COALESCE(SUM(CASE WHEN type IN ('income', '수입') THEN amount ELSE 0 END), 0) AS total_income,
            COALESCE(SUM(CASE WHEN type IN ('expense', '지출') THEN amount ELSE 0 END), 0) AS total_expense
        FROM transactions;
        """,
        "예산 현황을 불러오는 중 오류가 발생했습니다.",
    )

    if df.empty:
        return 0, 0, 0

    total_income = int(df.loc[0, "total_income"])
    total_expense = int(df.loc[0, "total_expense"])
    return total_income, total_expense, total_income - total_expense


def get_expiring_stock_count():
    df = run_query(
        """
        SELECT COUNT(id) AS expiring_count
        FROM stock_batches
        WHERE expiration_date BETWEEN CURRENT_DATE AND CURRENT_DATE + INTERVAL '7 days'
          AND current_quantity > 0;
        """,
        "유통기한 임박 재고를 불러오는 중 오류가 발생했습니다.",
    )
    return 0 if df.empty else int(df.loc[0, "expiring_count"])


def get_upcoming_session_count():
    df = run_query(
        """
        SELECT COUNT(id) AS upcoming_count
        FROM baking_sessions
        WHERE status = 'planned'
          AND session_date >= CURRENT_DATE;
        """,
        "다가오는 세션 현황을 불러오는 중 오류가 발생했습니다.",
    )
    return 0 if df.empty else int(df.loc[0, "upcoming_count"])


def get_planned_shortage_count():
    df = run_query(
        """
        WITH planned_requirements AS (
            SELECT
                ri.ingredient_id,
                SUM(
                    ri.required_quantity
                    * (
                        sr.target_quantity::numeric
                        / NULLIF(r.base_unit_count, 0)
                    )
                ) AS required_quantity
            FROM baking_sessions bs
            JOIN session_recipes sr ON bs.id = sr.session_id
            JOIN recipes r ON sr.recipe_id = r.id
            JOIN recipe_ingredients ri ON r.id = ri.recipe_id
            WHERE bs.status = 'planned'
              AND bs.session_date >= CURRENT_DATE
            GROUP BY ri.ingredient_id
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
        SELECT COUNT(*) AS shortage_count
        FROM planned_requirements pr
        LEFT JOIN usable_stock us ON pr.ingredient_id = us.ingredient_id
        WHERE COALESCE(us.usable_quantity, 0) < pr.required_quantity;
        """,
        "예정 세션의 재료 부족 현황을 불러오는 중 오류가 발생했습니다.",
    )
    return 0 if df.empty else int(df.loc[0, "shortage_count"])


def get_recent_sessions():
    return run_query(
        """
        SELECT session_date, title, status
        FROM baking_sessions
        ORDER BY session_date DESC, id DESC
        LIMIT 5;
        """,
        "최근 세션을 불러오는 중 오류가 발생했습니다.",
    )


member_count = get_member_count()
total_income, total_expense, budget_balance = get_budget_summary()
expiring_count = get_expiring_stock_count()
upcoming_count = get_upcoming_session_count()
shortage_count = get_planned_shortage_count()
recent_sessions_df = get_recent_sessions()

section_title("운영 현황")

metric_col1, metric_col2, metric_col3, metric_col4 = st.columns(4)

with metric_col1:
    st.metric("전체 부원", f"{member_count}명", help="등록된 전체 부원 수입니다.")
with metric_col2:
    st.metric("다가오는 세션", f"{upcoming_count}건", help="오늘 이후 예정 상태인 세션 수입니다.")
with metric_col3:
    st.metric(
        "유통기한 임박 재고",
        f"{expiring_count}건",
        help="7일 이내 유통기한이 도래하는 사용 가능한 재고 배치 수입니다.",
    )
with metric_col4:
    st.metric(
        "예정 세션 부족 재료",
        f"{shortage_count}개",
        help="다가오는 세션의 필요량보다 사용 가능 재고가 적은 재료 수입니다.",
    )

if expiring_count > 0:
    st.warning(f"7일 이내 유통기한이 도래하는 재고 배치가 {expiring_count}건 있습니다.")
if shortage_count > 0:
    st.error(
        f"다가오는 세션에 필요한 재료 중 {shortage_count}개가 부족합니다. "
        "세션 상세 화면에서 수량을 확인해 주세요."
    )
if expiring_count == 0 and shortage_count == 0:
    st.success("현재 확인이 필요한 유통기한 임박 재고나 예정 세션 부족 재료가 없습니다.")

st.divider()
section_title("예산 현황")

budget_col1, budget_col2, budget_col3 = st.columns(3)
with budget_col1:
    st.metric("총 수입", f"{total_income:,}원")
with budget_col2:
    st.metric("총 지출", f"{total_expense:,}원")
with budget_col3:
    st.metric("현재 잔액", f"{budget_balance:,}원")

if budget_balance < 0:
    st.error("현재 예산 잔액이 음수입니다. 거래 내역을 확인해 주세요.")
elif budget_balance == 0:
    st.info("현재 예산 잔액은 0원입니다.")

st.divider()
section_title("최근 세션")

if recent_sessions_df.empty:
    st.info("등록된 베이킹 세션이 없습니다.")
else:
    recent_sessions_df = recent_sessions_df.copy()
    recent_sessions_df["session_date"] = pd.to_datetime(
        recent_sessions_df["session_date"]
    ).dt.strftime("%Y-%m-%d")
    recent_sessions_df["status"] = recent_sessions_df["status"].map(
        lambda status: STATUS_LABELS.get(status, status)
    )
    recent_sessions_df = recent_sessions_df.rename(
        columns={
            "session_date": "날짜",
            "title": "세션명",
            "status": "상태",
        }
    )
    st.dataframe(
        recent_sessions_df,
        use_container_width=True,
        hide_index=True,
    )

st.info(
    "세션 완료 처리는 현재 세션 상태만 변경합니다. "
    "재고 차감과 거래 내역 생성은 자동으로 수행되지 않습니다."
)
