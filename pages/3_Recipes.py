import streamlit as st

conn = st.connection("supabase_db", type="sql")

st.title("📜 레시피 관리")

# 1. 레시피 목록 (제과/제빵 카테고리 포함) 
df_recipes = conn.query("SELECT * FROM recipes;", ttl=0)
st.table(df_recipes)

# 2. 상세 레시피 비율 설정 (Recipe Ingredients)
st.subheader("레시피 상세 비율(%) 설정")
# 특정 레시피를 선택하면 해당 재료들의 % 비율을 보여주거나 수정하는 로직
st.info("베이커즈 퍼센트 기반으로 재료 비중을 관리합니다.")