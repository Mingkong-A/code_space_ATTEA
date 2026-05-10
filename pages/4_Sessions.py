import streamlit as st

conn = st.connection("supabase_db", type="sql")

st.title("🤖 베이킹 세션 및 AI 팀 구성")

# 1. 세션 생성 및 메뉴 선택
st.subheader("세션 기획")
menu = st.selectbox("오늘의 메뉴 선택", ["휘낭시에", "소금빵", "애플파이"]) # Recipes 테이블 연동

# 2. AI 팀 구성 (Gemini API 연동 포인트) [cite: 36]
if st.button("Gemini 기반 팀 구성 시작"):
    st.write("부원 숙련도와 메뉴 경험을 분석 중...")
    # API 호출 후 결과를 team_json으로 저장하는 로직
    st.success("최적의 팀 구성이 완료되었습니다!")

# 3. 세션 마감 및 재고 차감 [cite: 19]
if st.button("세션 종료 (재고 자동 차감)"):
    # FEFO 로직에 따른 stock_batches 차감 실행
    st.warning("실제 사용량에 맞춰 재고가 업데이트되었습니다.")