import streamlit as st


st.set_page_config(
    page_title="ASBO Sessions",
    page_icon="🗓️",
    layout="wide"
)

st.title("세션 이력 조회")

st.info(
    "세션 이력 조회 페이지의 기본 뼈대 화면이다. "
    "이번 단계에서는 화면 전환 흐름 확인을 목표로 하며, "
    "세션 관련 테이블 조회 기능은 추후 세부 구현 단계에서 추가한다."
)

st.subheader("추후 구현 예정 항목")

st.write("정기 베이킹 세션 이력 조회")
st.write("세션별 참여 부원 조회")
st.write("세션별 사용 재료 조회")
st.write("세션별 예산 사용 내역 조회")