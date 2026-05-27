import streamlit as st
import pandas as pd


st.set_page_config(
    page_title="ASBO Recipes",
    page_icon="📖",
    layout="wide"
)

st.title("레시피 마스터 조회")
st.write(
    "동아리 정기 베이킹에서 사용할 수 있는 레시피 마스터 데이터를 조회하는 페이지이다. "
    "현재 단계에서는 recipes 테이블의 레시피명, 분류, 기준 생산 수량을 표 형태로 표시한다."
)

@st.cache_resource
def get_connection():
    return st.connection("supabase_db", type="sql")


def load_recipes():
    query = """
        SELECT
            id,
            name,
            category,
            base_unit_count,
            unit_type
        FROM recipes
        ORDER BY category, name;
    """

    try:
        conn = get_connection()
        return conn.query(query, ttl=0)
    except Exception:
        st.error("레시피 데이터를 불러오는 중 오류가 발생했습니다.")
        return pd.DataFrame()


recipes_df = load_recipes()

recipes_df = recipes_df.rename(
    columns={
        "id": "레시피 ID",
        "name": "레시피명",
        "category": "분류",
        "base_unit_count": "기준 생산 수량",
        "unit_type": "단위"
    }
)# 컬럼명 한국어 수정

if recipes_df.empty:
    st.info("조회된 데이터가 없습니다.")
else:
    st.dataframe(
        recipes_df,
        use_container_width=True,
        hide_index=True
    )