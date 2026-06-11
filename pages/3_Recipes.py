import streamlit as st
import pandas as pd
from sqlalchemy import text

from ui_style import apply_custom_style, page_header, section_title
from recipe_detail.recipe_detail import show_recipe_detail


st.set_page_config(
    page_title="ASBO Recipes",
    page_icon="📖",
    layout="wide"
)

apply_custom_style()


<<<<<<< HEAD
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


=======
>>>>>>> dd3c157f8fe06bb877885606463567ad9f39f7ac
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

    return run_query(
        query,
<<<<<<< HEAD
        "레시피 데이터를 불러오는 중 오류가 발생했습니다."
    )


def add_recipe(name, category, base_unit_count, unit_type):
    query = text("""
        INSERT INTO recipes (
            name,
            category,
            base_unit_count,
            unit_type
        )
        VALUES (
            :name,
            :category,
            :base_unit_count,
            :unit_type
        );
    """)

    try:
        conn = get_connection()

        with conn.session as session:
            session.execute(
                query,
                {
                    "name": name,
                    "category": category,
                    "base_unit_count": base_unit_count,
                    "unit_type": unit_type
                }
            )
            session.commit()

        return True

    except Exception:
        st.error("레시피를 추가하는 중 오류가 발생했습니다. 입력값과 DB 연결 상태를 확인해 주세요.")
        return False
=======
        "레시피 데이터를 불러오는 중 오류가 발생했습니다.",
    )
>>>>>>> dd3c157f8fe06bb877885606463567ad9f39f7ac


if "recipe_add_success" in st.session_state:
    st.success(st.session_state["recipe_add_success"])
    del st.session_state["recipe_add_success"]


selected_recipe_id = st.session_state.get("selected_recipe_id")


if selected_recipe_id is not None:
    show_recipe_detail(int(selected_recipe_id))

else:
    page_header(
        "레시피 마스터 관리",
        "ATTEA 정기 베이킹에서 사용할 레시피를 조회하고, 각 레시피의 상세 재료 정보를 확인하는 페이지이다."
    )

    section_title("신규 레시피 추가")

    with st.expander("새 레시피 등록하기"):
        with st.form("add_recipe_form", clear_on_submit=True):
            recipe_name = st.text_input("레시피명")

            recipe_category = st.selectbox(
                "분류",
                ["bread", "pastry", "cookie", "cake", "etc"]
            )

            form_col1, form_col2 = st.columns(2)

            with form_col1:
                base_unit_count = st.number_input(
                    "기준 생산 수량",
                    min_value=1,
                    value=1,
                    step=1
                )

            with form_col2:
                unit_type = st.text_input(
                    "생산 단위",
                    value="개"
                )

            submitted_add_recipe = st.form_submit_button("레시피 추가")

            if submitted_add_recipe:
                if not recipe_name.strip():
                    st.error("레시피명을 입력해 주세요.")
                elif not unit_type.strip():
                    st.error("생산 단위를 입력해 주세요.")
                else:
                    is_success = add_recipe(
                        name=recipe_name.strip(),
                        category=recipe_category,
                        base_unit_count=base_unit_count,
                        unit_type=unit_type.strip()
                    )

                    if is_success:
                        st.session_state["recipe_add_success"] = "신규 레시피가 추가되었습니다."
                        st.rerun()

    st.divider()

    recipes_df = load_recipes()

    if recipes_df.empty:
        st.info("조회된 레시피 데이터가 없습니다.")

    else:
        section_title("레시피 요약")

        total_recipes = len(recipes_df)
        category_count = recipes_df["category"].nunique()
        avg_base_count = recipes_df["base_unit_count"].mean()

        metric_col1, metric_col2, metric_col3 = st.columns(3)

        with metric_col1:
            st.metric("전체 레시피 수", f"{total_recipes}개")

        with metric_col2:
            st.metric("레시피 분류 수", f"{category_count}개")

        with metric_col3:
            st.metric("평균 기준 생산 수량", f"{avg_base_count:.1f}")

        st.divider()

        section_title("레시피 조회 조건")

        filter_col1, filter_col2 = st.columns(2)

        with filter_col1:
            category_options = sorted(recipes_df["category"].dropna().unique().tolist())
            selected_categories = st.multiselect(
                "레시피 분류 필터",
                options=category_options,
                default=category_options
            )

        with filter_col2:
            sort_option = st.selectbox(
                "정렬 기준",
                [
                    "레시피명 오름차순",
                    "기준 생산 수량 높은 순",
                    "기준 생산 수량 낮은 순"
                ]
            )

        filtered_df = recipes_df.copy()

        if selected_categories:
            filtered_df = filtered_df[
                filtered_df["category"].isin(selected_categories)
            ].copy()
        else:
            filtered_df = filtered_df.iloc[0:0].copy()

        if sort_option == "레시피명 오름차순":
            filtered_df = filtered_df.sort_values(by="name", ascending=True)
        elif sort_option == "기준 생산 수량 높은 순":
            filtered_df = filtered_df.sort_values(by="base_unit_count", ascending=False)
        elif sort_option == "기준 생산 수량 낮은 순":
            filtered_df = filtered_df.sort_values(by="base_unit_count", ascending=True)

        st.divider()

        section_title("레시피 목록")

        if filtered_df.empty:
            st.info("조회된 레시피 데이터가 없습니다.")

        else:
            header_col1, header_col2, header_col3, header_col4, header_col5 = st.columns(
                [3, 2, 2, 1, 1]
            )

            with header_col1:
                st.write("레시피명")
            with header_col2:
                st.write("분류")
            with header_col3:
                st.write("기준 생산 수량")
            with header_col4:
                st.write("단위")
            with header_col5:
                st.write("상세")

            st.divider()

            for _, row in filtered_df.iterrows():
                col1, col2, col3, col4, col5 = st.columns([3, 2, 2, 1, 1])

                with col1:
                    st.write(row["name"])

                with col2:
                    st.write(row["category"])

                with col3:
                    st.write(row["base_unit_count"])

                with col4:
                    st.write(row["unit_type"])

                with col5:
                    if st.button("상세 보기", key=f"recipe_detail_{row['id']}"):
                        st.session_state["selected_recipe_id"] = int(row["id"])
                        st.rerun()