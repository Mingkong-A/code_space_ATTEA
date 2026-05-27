import streamlit as st
import pandas as pd


st.set_page_config(
    page_title="ASBO Ingredients",
    page_icon="🥣",
    layout="wide"
)

st.title("재료 마스터 및 재고 배치 조회")


@st.cache_resource
def get_connection():
    return st.connection("supabase_db", type="sql")


def run_query(query: str, error_message: str):
    try:
        conn = get_connection()
        return conn.query(query, ttl=0)
    except Exception:
        st.error(error_message)
        return pd.DataFrame()


def load_ingredient_master():
    query = """
        SELECT
            id,
            name,
            unit,
            unit_price,
            is_essential,
            category
        FROM ingredient_master
        ORDER BY category, name;
    """

    return run_query(
        query,
        "재료 마스터 데이터를 불러오는 중 오류가 발생했습니다."
    )



def load_stock_batches():
    query = """
        SELECT
            sb.id,
            sb.ingredient_id,
            im.name AS ingredient_name,
            im.unit,
            sb.expiration_date,
            sb.current_quantity,
            CASE
                WHEN sb.expiration_date < CURRENT_DATE THEN '유통기한 지남'
                WHEN sb.expiration_date BETWEEN CURRENT_DATE AND CURRENT_DATE + INTERVAL '7 days' THEN '임박'
                ELSE '정상'
            END AS expiration_status
        FROM stock_batches sb
        LEFT JOIN ingredient_master im
            ON sb.ingredient_id = im.id
        ORDER BY sb.expiration_date ASC, im.name ASC;
    """

    return run_query(
        query,
        "재고 배치 데이터를 불러오는 중 오류가 발생했습니다."
    )


st.subheader("재료 마스터")

ingredient_df = load_ingredient_master()

ingredient_df = ingredient_df.rename(
    columns={
        "id": "재료 ID",
        "name": "재료명",
        "unit": "단위",
        "unit_price": "기준 단가",
        "is_essential": "필수 재료 여부",
        "category": "분류"
    }
)#컬럼명 한국어 변경

if ingredient_df.empty:
    st.info("조회된 데이터가 없습니다.")
else:
    st.dataframe(
        ingredient_df,
        use_container_width=True,
        hide_index=True
    )

st.divider()

st.subheader("재고 배치")

stock_df = load_stock_batches()

stock_df = stock_df.rename(
    columns={
        "id": "재고 ID",
        "ingredient_id": "재료 ID",
        "ingredient_name": "재료명",
        "unit": "단위",
        "expiration_date": "유통기한",
        "current_quantity": "현재 수량",
        "expiration_status": "유통기한 상태"
    }
)

if stock_df.empty:
    st.info("조회된 데이터가 없습니다.")
else:
    st.dataframe(
        stock_df,
        use_container_width=True,
        hide_index=True
    )