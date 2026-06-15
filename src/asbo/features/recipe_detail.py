import pandas as pd
import streamlit as st
from sqlalchemy import text

from asbo.core.database import clear_data_caches, get_connection, run_query
from asbo.ui.components import danger_notice, render_empty_state
from asbo.ui.layout import render_page_header, render_section_header


RECIPE_CATEGORY_LABELS = {
    "bread": "빵",
    "pastry": "페이스트리",
    "cookie": "쿠키",
    "cake": "케이크",
    "etc": "기타",
}


def load_recipe(recipe_id: int):
    recipe_id = int(recipe_id)

    query = f"""
        SELECT
            id,
            name,
            category,
            base_unit_count,
            unit_type
        FROM recipes
        WHERE id = {recipe_id};
    """

    return run_query(
        query,
        "레시피 기본 정보를 불러오는 중 오류가 발생했습니다."
    )


def load_recipe_ingredients(recipe_id: int):
    recipe_id = int(recipe_id)

    query = f"""
        SELECT
            ri.id,
            im.name AS ingredient_name,
            im.unit,
            ri.required_quantity,
            im.unit_price,
            COALESCE(ri.required_quantity * im.unit_price, 0) AS expected_cost,
            ri.note
        FROM recipe_ingredients ri
        JOIN ingredient_master im
            ON ri.ingredient_id = im.id
        WHERE ri.recipe_id = {recipe_id}
        ORDER BY im.name;
    """

    return run_query(
        query,
        "레시피 필요 재료 정보를 불러오는 중 오류가 발생했습니다."
    )


def load_ingredient_master():
    query = """
        SELECT
            id,
            name,
            unit,
            unit_price
        FROM ingredient_master
        ORDER BY name;
    """

    return run_query(
        query,
        "재료 마스터 데이터를 불러오는 중 오류가 발생했습니다."
    )


def update_recipe(recipe_id, name, category, base_unit_count, unit_type):
    query = text("""
        UPDATE recipes
        SET
            name = :name,
            category = :category,
            base_unit_count = :base_unit_count,
            unit_type = :unit_type
        WHERE id = :recipe_id;
    """)

    try:
        conn = get_connection()

        with conn.session as session:
            session.execute(
                query,
                {
                    "recipe_id": recipe_id,
                    "name": name,
                    "category": category,
                    "base_unit_count": base_unit_count,
                    "unit_type": unit_type
                }
            )
            session.commit()
            clear_data_caches()

        return True

    except Exception:
        st.error("레시피 기본 정보를 수정하는 중 오류가 발생했습니다.")
        return False


def add_recipe_ingredient(recipe_id, ingredient_id, required_quantity, note):
    query = text("""
        INSERT INTO recipe_ingredients (
            recipe_id,
            ingredient_id,
            required_quantity,
            note
        )
        VALUES (
            :recipe_id,
            :ingredient_id,
            :required_quantity,
            :note
        )
        ON CONFLICT (recipe_id, ingredient_id)
        DO UPDATE SET
            required_quantity = EXCLUDED.required_quantity,
            note = EXCLUDED.note;
    """)

    try:
        conn = get_connection()

        with conn.session as session:
            session.execute(
                query,
                {
                    "recipe_id": recipe_id,
                    "ingredient_id": ingredient_id,
                    "required_quantity": required_quantity,
                    "note": note
                }
            )
            session.commit()
            clear_data_caches()

        return True

    except Exception:
        st.error("필요 재료를 추가하는 중 오류가 발생했습니다.")
        return False


def update_recipe_ingredient(recipe_ingredient_id, required_quantity, note):
    query = text("""
        UPDATE recipe_ingredients
        SET
            required_quantity = :required_quantity,
            note = :note
        WHERE id = :recipe_ingredient_id;
    """)

    try:
        conn = get_connection()

        with conn.session as session:
            session.execute(
                query,
                {
                    "recipe_ingredient_id": recipe_ingredient_id,
                    "required_quantity": required_quantity,
                    "note": note
                }
            )
            session.commit()
            clear_data_caches()

        return True

    except Exception:
        st.error("필요 재료를 수정하는 중 오류가 발생했습니다.")
        return False


def delete_recipe_ingredient(recipe_ingredient_id):
    query = text("""
        DELETE FROM recipe_ingredients
        WHERE id = :recipe_ingredient_id;
    """)

    try:
        conn = get_connection()

        with conn.session as session:
            session.execute(
                query,
                {
                    "recipe_ingredient_id": recipe_ingredient_id
                }
            )
            session.commit()
            clear_data_caches()

        return True

    except Exception:
        st.error("필요 재료를 삭제하는 중 오류가 발생했습니다.")
        return False


def show_recipe_detail(recipe_id: int):
    recipe_id = int(recipe_id)
    recipe_df = load_recipe(recipe_id)

    if recipe_df.empty:
        render_page_header(
            "레시피 상세 정보",
            "선택한 레시피 정보를 찾을 수 없습니다."
        )

        st.error("선택한 레시피 정보가 존재하지 않습니다.")

        if st.button("레시피 목록으로 이동"):
            st.session_state["selected_recipe_id"] = None
            st.rerun()

        return

    recipe = recipe_df.iloc[0]

    render_page_header(
        f"{recipe['name']} 상세 정보",
        "레시피 기본 정보, 필요 재료와 예상 재료 비용을 확인하고 관리합니다."
    )

    if st.button("레시피 목록으로 이동"):
        st.session_state["selected_recipe_id"] = None
        st.rerun()

    render_section_header("레시피 기본 정보")

    ingredients_df = load_recipe_ingredients(recipe_id)

    total_expected_cost = 0
    ingredient_count = 0

    if not ingredients_df.empty:
        total_expected_cost = ingredients_df["expected_cost"].sum()
        ingredient_count = len(ingredients_df)

    info_col1, info_col2, info_col3, info_col4 = st.columns(4)

    with info_col1:
        st.metric("분류", RECIPE_CATEGORY_LABELS.get(recipe["category"], recipe["category"]))

    with info_col2:
        st.metric("기준 생산 수량", f"{recipe['base_unit_count']}{recipe['unit_type']}")

    with info_col3:
        st.metric("필요 재료 수", f"{ingredient_count}개")

    with info_col4:
        st.metric("예상 재료 비용", f"{total_expected_cost:,.0f}원")

    st.divider()

    render_section_header("레시피 기본 정보 수정")

    with st.expander("레시피 기본 정보 수정하기"):
        with st.form("update_recipe_form"):
            updated_name = st.text_input(
                "레시피명",
                value=recipe["name"]
            )

            updated_category = st.text_input(
                "분류",
                value=recipe["category"]
            )

            update_col1, update_col2 = st.columns(2)

            with update_col1:
                updated_base_unit_count = st.number_input(
                    "기준 생산 수량",
                    min_value=1,
                    value=int(recipe["base_unit_count"]),
                    step=1
                )

            with update_col2:
                updated_unit_type = st.text_input(
                    "생산 단위",
                    value=recipe["unit_type"]
                )

            submitted_update_recipe = st.form_submit_button("레시피 기본 정보 수정", type="primary")

            if submitted_update_recipe:
                if not updated_name.strip():
                    st.error("레시피명을 입력해 주세요.")
                elif not updated_category.strip():
                    st.error("분류를 입력해 주세요.")
                elif not updated_unit_type.strip():
                    st.error("생산 단위를 입력해 주세요.")
                else:
                    is_success = update_recipe(
                        recipe_id=recipe_id,
                        name=updated_name.strip(),
                        category=updated_category.strip(),
                        base_unit_count=updated_base_unit_count,
                        unit_type=updated_unit_type.strip()
                    )

                    if is_success:
                        st.success("레시피 기본 정보가 수정되었습니다.")
                        st.rerun()

    st.divider()

    render_section_header("필요 재료 추가")

    ingredient_master_df = load_ingredient_master()

    with st.expander("필요 재료 추가하기"):
        if ingredient_master_df.empty:
            render_empty_state("등록된 재료 마스터 데이터가 없습니다.")

        else:
            with st.form("add_recipe_ingredient_form", clear_on_submit=True):
                ingredient_label_map = {}

                for _, ingredient_row in ingredient_master_df.iterrows():
                    ingredient_label_map[ingredient_row["id"]] = (
                        f"{ingredient_row['name']} ({ingredient_row['unit']})"
                    )

                selected_ingredient_id = st.selectbox(
                    "재료 선택",
                    options=list(ingredient_label_map.keys()),
                    format_func=lambda ingredient_id: ingredient_label_map[ingredient_id]
                )

                add_col1, add_col2 = st.columns(2)

                with add_col1:
                    required_quantity = st.number_input(
                        "필요 수량",
                        min_value=0.0,
                        value=1.0,
                        step=0.1
                    )

                with add_col2:
                    note = st.text_input(
                        "비고",
                        value="단위 기준"
                    )

                submitted_add_ingredient = st.form_submit_button("필요 재료 추가", type="primary")

                if submitted_add_ingredient:
                    if required_quantity <= 0:
                        st.error("필요 수량은 0보다 커야 합니다.")
                    else:
                        is_success = add_recipe_ingredient(
                            recipe_id=recipe_id,
                            ingredient_id=selected_ingredient_id,
                            required_quantity=required_quantity,
                            note=note
                        )

                        if is_success:
                            st.success("필요 재료가 추가되었습니다.")
                            st.rerun()

    st.divider()

    render_section_header("필요 재료 목록")

    ingredients_df = load_recipe_ingredients(recipe_id)

    if ingredients_df.empty:
        render_empty_state("등록된 필요 재료 데이터가 없습니다.")
        return

    display_df = ingredients_df.drop(columns=["id"]).rename(
        columns={
            "ingredient_name": "재료명",
            "unit": "단위",
            "required_quantity": "필요 수량",
            "unit_price": "기준 단가",
            "expected_cost": "예상 비용",
            "note": "비고"
        }
    )

    display_df["예상 비용"] = display_df["예상 비용"].round(0).astype(int)

    st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True
    )

    st.info(
        "필요 수량은 재료 마스터의 단위를 기준으로 계산합니다. "
        "예를 들어 단위가 100g이고 필요 수량이 5이면 총 500g이 필요합니다."
    )

    st.divider()

    render_section_header("필요 재료 수정 및 삭제")

    with st.expander("필요 재료 수정 또는 삭제하기"):
        ingredient_edit_label_map = {}

        for _, ingredient_row in ingredients_df.iterrows():
            ingredient_edit_label_map[ingredient_row["id"]] = (
                f"{ingredient_row['ingredient_name']} / "
                f"필요 수량: {ingredient_row['required_quantity']} {ingredient_row['unit']}"
            )

        selected_recipe_ingredient_id = st.selectbox(
            "수정 또는 삭제할 필요 재료 선택",
            options=list(ingredient_edit_label_map.keys()),
            format_func=lambda recipe_ingredient_id: ingredient_edit_label_map[recipe_ingredient_id]
        )

        selected_ingredient = ingredients_df[
            ingredients_df["id"] == selected_recipe_ingredient_id
        ].iloc[0]

        with st.form("update_recipe_ingredient_form"):
            edit_col1, edit_col2 = st.columns(2)

            with edit_col1:
                updated_required_quantity = st.number_input(
                    "수정할 필요 수량",
                    min_value=0.0,
                    value=float(selected_ingredient["required_quantity"]),
                    step=0.1
                )

            with edit_col2:
                current_note = ""

                if pd.notna(selected_ingredient["note"]):
                    current_note = selected_ingredient["note"]

                updated_note = st.text_input(
                    "수정할 비고",
                    value=current_note
                )

            submitted_update_ingredient = st.form_submit_button("필요 재료 수정", type="primary")

            if submitted_update_ingredient:
                if updated_required_quantity <= 0:
                    st.error("필요 수량은 0보다 커야 합니다.")
                else:
                    is_success = update_recipe_ingredient(
                        recipe_ingredient_id=selected_recipe_ingredient_id,
                        required_quantity=updated_required_quantity,
                        note=updated_note
                    )

                    if is_success:
                        st.success("필요 재료 정보가 수정되었습니다.")
                        st.rerun()

        danger_notice(
            "필요 재료 삭제",
            "선택한 재료를 이 레시피에서 제거합니다. 삭제한 정보는 복구하기 어렵습니다.",
        )

        confirm_delete = st.checkbox(
            "위 필요 재료를 삭제하는 것에 동의합니다.",
            key=f"confirm_delete_recipe_ingredient_{selected_recipe_ingredient_id}"
        )

        if st.button("선택한 필요 재료 삭제", disabled=not confirm_delete):
            is_success = delete_recipe_ingredient(selected_recipe_ingredient_id)

            if is_success:
                st.success("필요 재료가 삭제되었습니다.")
                st.rerun()