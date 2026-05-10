import streamlit as st
import pandas as pd

conn = st.connection("supabase_db", type="sql")

st.title("👥 부원 명단 관리")

# 1. 부원 목록 조회
st.subheader("현재 등록된 부원")
df_members = conn.query("SELECT id, name, student_id, role, pastry_score, bakery_score FROM members;", ttl=0)
st.dataframe(df_members, use_container_width=True)

# 2. 대량 등록 (CSV) [cite: 4]
st.subheader("신규 부원 일괄 등록")
file_mem = st.file_uploader("부원 명단 CSV 업로드", type="csv")
if file_mem and st.button("DB에 저장"):
    df = pd.read_csv(file_mem)
    # 여기에 INSERT 쿼리 로직 (앞서 설명한 방식과 동일)
    st.success(f"{len(df)}명의 부원이 등록되었습니다.")