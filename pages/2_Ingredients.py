import streamlit as st
import pandas as pd

conn = st.connection("supabase_db", type="sql")

st.title("📦 재고 및 유통기한 관리")

# 1. 재료 마스터 정보 (단가, 필수 여부 등)
st.subheader("재료 마스터 정보")
df_master = conn.query("SELECT * FROM ingredient_master;", ttl=0)
st.dataframe(df_master)

# 2. 입고 관리 (Stock Batches) 
st.subheader("새로운 재료 입고 (유통기한 입력)")
with st.form("inventory_form"):
    # ingredient_master에서 이름을 가져와 셀렉트박스로 구성
    ing_name = st.selectbox("재료 선택", df_master['name'])
    exp_date = st.date_input("유통기한")
    qty = st.number_input("입고 수량", min_value=0.0)
    
    if st.form_submit_button("입고 등록"):
        # INSERT INTO stock_batches 쿼리 실행
        st.success("재고 배치가 등록되었습니다.")