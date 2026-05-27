import streamlit as st


st.set_page_config(
    page_title="ASBO Sessions",
    page_icon="🗓️",
    layout="wide"
)

st.title("세션 이력 조회")

st.write(
    "ATTEA 정기 베이킹 세션의 진행 이력, 참여 부원, 사용 재료, 예산 사용 내역을 "
    "관리하기 위한 페이지이다."
)

st.info(
    "이번 단계에서는 세션 관련 테이블 조회 기능을 구현하지 않고, "
    "멀티페이지 화면 전환 흐름을 확인하기 위한 기본 뼈대 화면만 구성한다."
)

st.subheader("추후 구현 예정 항목")

st.write("정기 베이킹 세션 이력 조회")
st.write("세션별 참여 부원 조회")
st.write("세션별 사용 재료 조회")
st.write("세션별 예산 사용 내역 조회")
st.write("세션별 결과 기록 및 회고 관리")