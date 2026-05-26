import streamlit as st
import pandas as pd


st.set_page_config(
    page_title="ASBO Dashboard",
    page_icon="🥐",
    layout="wide"
)

st.title("ASBO 메인 관제 대시보드")
st.caption("ATTEA Smart Baking Optimizer")


@st.cache_resource
def get_connection():
    return st.connection("supabase_db", type="sql")


def run_query(query: str):
    try:
        conn = get_connection()
        return conn.query(query, ttl=0)
    except Exception:
        st.error("데이터베이스 연결 또는 조회 중 오류가 발생했습니다. 설정 정보를 확인해 주세요.")
        return pd.DataFrame()


def get_member_count():
    query = """
        SELECT COUNT(id) AS member_count
        FROM members;
    """
    df = run_query(query)

    if df.empty:
        return 0

    return int(df.loc[0, "member_count"])


def get_budget_summary():
    query = """
        SELECT
            COALESCE(SUM(CASE WHEN type IN ('income', '수입') THEN amount ELSE 0 END), 0) AS total_income,
            COALESCE(SUM(CASE WHEN type IN ('expense', '지출') THEN amount ELSE 0 END), 0) AS total_expense
        FROM transactions;
    """
    df = run_query(query)

    if df.empty:
        return 0, 0, 0

    total_income = int(df.loc[0, "total_income"])
    total_expense = int(df.loc[0, "total_expense"])
    balance = total_income - total_expense

    return total_income, total_expense, balance


def get_expiring_stock_count():
    query = """
        SELECT COUNT(id) AS expiring_count
        FROM stock_batches
        WHERE expiration_date BETWEEN CURRENT_DATE AND CURRENT_DATE + INTERVAL '7 days'
          AND current_quantity > 0;
    """
    df = run_query(query)

    if df.empty:
        return 0

    return int(df.loc[0, "expiring_count"])


member_count = get_member_count()
total_income, total_expense, budget_balance = get_budget_summary()
expiring_count = get_expiring_stock_count()

st.subheader("전체 현황 요약")

col1, col2, col3 = st.columns(3)

with col1:
    st.metric(
        label="전체 부원 수",
        value=f"{member_count}명"
    )

with col2:
    st.metric(
        label="예산 잔액",
        value=f"{budget_balance:,}원"
    )

with col3:
    st.metric(
        label="유통기한 임박 재료",
        value=f"{expiring_count}건"
    )

st.divider()

st.subheader("예산 흐름 요약")

budget_col1, budget_col2 = st.columns(2)

with budget_col1:
    st.metric(
        label="총 수입",
        value=f"{total_income:,}원"
    )

with budget_col2:
    st.metric(
        label="총 지출",
        value=f"{total_expense:,}원"
    )

st.info(
    "현재 단계에서는 기본 대시보드 레이아웃과 Supabase 테이블 SELECT 조회 기능만 구현한다. "
    "FEFO 재고 자동 차감 및 Gemini API 기반 팀 빌딩 기능은 추후 세부 구현 단계에서 진행한다."
)