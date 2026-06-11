import streamlit as st

from db_utils import run_query
from ui_style import apply_custom_style


st.set_page_config(
    page_title="ATTEA",
    page_icon="🥐",
    layout="wide"
)
apply_custom_style()

st.markdown(
    """
    <div class="asbo-hero">
        <div class="asbo-kicker">ATTEA Smart Baking Optimizer</div>
        <h1>ATTEA</h1>
        <p>
            대학 연합 베이킹 동아리 ATTEA에 오신걸 환영합니다!
        </p>
    </div>
    """,
    unsafe_allow_html=True
)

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

st.divider()

st.markdown('<div class="section-title">전체 현황 요약</div>', unsafe_allow_html=True)

col1, col2, col3 = st.columns(3)

with col1:
    st.metric(
        label="전체 부원 수",
        value=f"{member_count}명",
        help="members 테이블의 전체 부원 수를 조회한 값이다."
    )

with col2:
    st.metric(
        label="예산 잔액",
        value=f"{budget_balance:,}원",
        help="transactions 테이블의 수입 합계에서 지출 합계를 뺀 값이다."
    )

with col3:
    st.metric(
        label="유통기한 임박 재료",
        value=f"{expiring_count}건",
        help="오늘부터 7일 이내 유통기한이 도래하는 재고 배치 수이다."
    )

if budget_balance > 0:
    st.success("현재 예산 잔액이 양수 상태이다.")
elif budget_balance == 0:
    st.warning("현재 예산 잔액이 0원이다.")
else:
    st.error("현재 예산 잔액이 음수 상태이다. 지출 내역 확인이 필요하다.")

if expiring_count > 0:
    st.warning(f"유통기한이 7일 이내로 임박한 재료가 {expiring_count}건 있다.")
else:
    st.success("현재 유통기한이 임박한 재료가 없다.")

st.divider()

st.markdown('<div class="section-title">예산 흐름 요약</div>', unsafe_allow_html=True)

budget_col1, budget_col2, budget_col3 = st.columns(3)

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

with budget_col3:
    st.metric(
        label="현재 잔액",
        value=f"{budget_balance:,}원"
    )

st.divider()

st.markdown('<div class="section-title">이번 단계 구현 범위</div>', unsafe_allow_html=True)

st.info(
    "현재 단계에서는 기본 대시보드 레이아웃, 멀티페이지 화면 전환, "
    "Supabase 테이블 SELECT 조회 기능을 구현하였다."
)

st.markdown('<div class="section-title">추후 구현 예정 기능</div>', unsafe_allow_html=True)

st.write("FEFO 기반 재고 자동 차감 알고리즘")
st.write("Gemini API 기반 팀 빌딩 및 추천 기능")
st.write("데이터 등록, 수정, 삭제 기능")
st.write("세션별 참여자 및 사용 재료 관리 기능")