import streamlit as st

# 1. 페이지 설정
st.set_page_config(
    page_title="ATTEA",
    page_icon="🍞",
    layout="wide"
)

# 2. DB 연결 (입력하신 secrets.toml의 [connections.supabase_db] 사용)
conn = st.connection("supabase_db", type="sql")

# 3. 메인 대시보드 화면 구성
st.title("🚀 ASBO: ATTEA 운영 관제탑")
st.markdown("---")

# 주요 지표 (Metrics) 섹션
col1, col2, col3, col4 = st.columns(4)

with col1:
    try:
        member_count = conn.query("SELECT COUNT(*) FROM members;", ttl=0).iloc[0, 0]
        st.metric("전체 부원 수", f"{member_count}명")
    except:
        st.metric("전체 부원 수", "연결 확인 중")

with col2:
    try:
        income = conn.query("SELECT SUM(amount) FROM transactions WHERE type='입금';", ttl=0).iloc[0, 0] or 0
        expense = conn.query("SELECT SUM(amount) FROM transactions WHERE type='지출';", ttl=0).iloc[0, 0] or 0
        st.metric("예산 잔액", f"₩ {income - expense:,}")
    except:
        st.metric("예산 잔액", "₩ 0")

with col3:
    try:
        # 유통기한이 7일 이내로 남은 재료 수 조회
        near_expiry = conn.query("SELECT COUNT(*) FROM stock_batches WHERE expiration_date <= CURRENT_DATE + INTERVAL '7 days' AND current_quantity > 0;", ttl=0).iloc[0, 0]
        st.metric("유통기한 임박 재료", f"{near_expiry}건", delta_color="inverse")
    except:
        st.metric("유통기한 임박 재료", "0건")

with col4:
    try:
        session_count = conn.query("SELECT COUNT(*) FROM sessions;", ttl=0).iloc[0, 0]
        st.metric("누적 세션 횟수", f"{session_count}회")
    except:
        st.metric("누적 세션 횟수", "0회")

st.markdown("---")

# 대시보드 상세 내용
c1, c2 = st.columns(2)

with c1:
    st.subheader("📅 최근 진행 세션 리포트")
    try:
        recent_sessions = conn.query("""
            SELECT s.session_date, r.name as recipe_name, s.actual_cost 
            FROM sessions s 
            JOIN recipes r ON s.recipe_id = r.id 
            ORDER BY s.session_date DESC LIMIT 5;
        """, ttl=0)
        st.table(recent_sessions)
    except:
        st.info("진행된 세션 기록이 아직 없습니다.")

with c2:
    st.subheader("💡 운영 가이드")
    st.info("""
    **시스템 활용 방법:**
    1. 왼쪽 사이드바의 **Members** 페이지에서 부원 명단을 관리하세요.
    2. **Ingredients** 페이지에서 재료 입고 및 유통기한을 등록하세요.
    3. **Recipes** 페이지에서 베이커즈 퍼센트 비율을 설정할 수 있습니다.
    4. 모든 데이터는 실시간으로 Supabase DB에 동기화됩니다.
    """)