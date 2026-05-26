import streamlit as st
import pandas as pd


st.set_page_config(
    page_title="ASBO Members",
    page_icon="👥",
    layout="wide"
)

st.title("부원 정보 조회")


@st.cache_resource
def get_connection():
    return st.connection("supabase_db", type="sql")


def load_members():
    query = """
        SELECT
            name,
            student_id,
            role,
            pastry_score,
            bakery_score
        FROM members
        ORDER BY name;
    """

    try:
        conn = get_connection()
        return conn.query(query, ttl=0)
    except Exception:
        st.error("부원 데이터를 불러오는 중 오류가 발생했습니다.")
        return pd.DataFrame()


members_df = load_members()

members_df = members_df.rename(
    columns={
        "name": "이름",
        "student_id": "학번",
        "role": "역할",
        "pastry_score": "제과 숙련도",
        "bakery_score": "제빵 숙련도"
    }
)#컬럼명 한국어로 수정 과정


if members_df.empty:
    st.info("조회된 데이터가 없습니다.")
else:
    st.dataframe(
        members_df,
        use_container_width=True,
        hide_index=True
    )