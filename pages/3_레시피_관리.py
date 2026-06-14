import pandas as pd
import streamlit as st
from google import genai
from sqlalchemy import text

from activity_log import log_activity
from db_utils import get_connection, run_query
from recipe_detail.recipe_detail import show_recipe_detail
from auth import require_login, has_role, PERMISSION_MSG
from ui_style import apply_global_style, render_page_header, render_grouped_sidebar_nav, render_top_nav, render_section_header


st.set_page_config(
    page_title="ASBO Recipes",
    page_icon="📖",
    layout="wide"
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Recipes")
render_top_nav("Recipes")

RECIPE_CATEGORY_LABELS = {
    "bread": "빵",
    "pastry": "페이스트리",
    "cookie": "쿠키",
    "cake": "케이크",
    "etc": "기타",
}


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
        "레시피 데이터를 불러오는 중 오류가 발생했습니다.",
    )


GEMINI_RECOMMENDATION_MODEL = "gemini-3.5-flash"
RECOMMENDATION_STATUS_ORDER = {
    "바로 가능": 0,
    "거의 가능": 1,
    "구매 필요": 2,
}


def load_recipe_recommendation_data():
    query = """
        WITH usable_stock AS (
            SELECT
                ingredient_id,
                SUM(current_quantity) AS usable_stock_quantity
            FROM stock_batches
            WHERE current_quantity > 0
              AND expiration_date >= CURRENT_DATE
            GROUP BY ingredient_id
        )
        SELECT
            r.id AS recipe_id,
            r.name AS recipe_name,
            r.category,
            r.base_unit_count,
            r.unit_type,
            ri.ingredient_id,
            im.name AS ingredient_name,
            im.unit,
            COALESCE(im.unit_price, 0) AS unit_price,
            ri.required_quantity,
            COALESCE(stock.usable_stock_quantity, 0)
                AS usable_stock_quantity
        FROM recipes r
        LEFT JOIN recipe_ingredients ri
            ON r.id = ri.recipe_id
        LEFT JOIN ingredient_master im
            ON ri.ingredient_id = im.id
        LEFT JOIN usable_stock stock
            ON ri.ingredient_id = stock.ingredient_id
        ORDER BY r.name, im.name;
    """

    return run_query(
        query,
        "현재 재고 기반 레시피 추천 정보를 불러오는 중 오류가 발생했습니다.",
    )


def calculate_recipe_recommendations(recommendation_data_df):
    summary_columns = [
        "recipe_id",
        "recipe_name",
        "category",
        "base_unit_count",
        "unit_type",
        "total_ingredient_count",
        "covered_ingredient_count",
        "shortage_ingredient_count",
        "estimated_shortage_cost",
        "coverage_rate",
        "recommendation_status",
        "status_order",
    ]
    detail_columns = [
        "recipe_id",
        "ingredient_name",
        "required_quantity",
        "usable_stock_quantity",
        "shortage_quantity",
        "unit",
        "estimated_shortage_cost",
    ]

    ingredient_rows = recommendation_data_df[
        recommendation_data_df["ingredient_id"].notna()
    ].copy()

    if ingredient_rows.empty:
        return (
            pd.DataFrame(columns=summary_columns),
            pd.DataFrame(columns=detail_columns),
        )

    numeric_columns = [
        "required_quantity",
        "usable_stock_quantity",
        "unit_price",
    ]
    for column in numeric_columns:
        ingredient_rows[column] = pd.to_numeric(
            ingredient_rows[column],
            errors="coerce",
        ).fillna(0.0)

    ingredient_rows["shortage_quantity"] = (
        ingredient_rows["required_quantity"]
        - ingredient_rows["usable_stock_quantity"]
    ).clip(lower=0.0)
    ingredient_rows["is_covered"] = (
        ingredient_rows["shortage_quantity"] <= 1e-9
    )
    ingredient_rows["estimated_shortage_cost"] = (
        ingredient_rows["shortage_quantity"]
        * ingredient_rows["unit_price"]
    )

    summary_rows = []
    for recipe_id, recipe_rows in ingredient_rows.groupby(
        "recipe_id",
        sort=False,
    ):
        recipe = recipe_rows.iloc[0]
        total_count = len(recipe_rows)
        covered_count = int(recipe_rows["is_covered"].sum())
        shortage_count = total_count - covered_count
        coverage_rate = (
            covered_count / total_count * 100
            if total_count
            else 0.0
        )

        if shortage_count == 0:
            status = "바로 가능"
        elif coverage_rate >= 70:
            status = "거의 가능"
        else:
            status = "구매 필요"

        summary_rows.append(
            {
                "recipe_id": int(recipe_id),
                "recipe_name": recipe["recipe_name"],
                "category": recipe["category"],
                "base_unit_count": recipe["base_unit_count"],
                "unit_type": recipe["unit_type"],
                "total_ingredient_count": total_count,
                "covered_ingredient_count": covered_count,
                "shortage_ingredient_count": shortage_count,
                "estimated_shortage_cost": recipe_rows[
                    "estimated_shortage_cost"
                ].sum(),
                "coverage_rate": coverage_rate,
                "recommendation_status": status,
                "status_order": RECOMMENDATION_STATUS_ORDER[status],
            }
        )

    summary_df = pd.DataFrame(summary_rows, columns=summary_columns)
    summary_df = summary_df.sort_values(
        by=[
            "status_order",
            "coverage_rate",
            "estimated_shortage_cost",
            "recipe_name",
        ],
        ascending=[True, False, True, True],
    ).reset_index(drop=True)

    detail_df = ingredient_rows.rename(
        columns={"recipe_name": "recipe_name"}
    )[detail_columns].copy()

    return summary_df, detail_df


def build_recipe_recommendation_prompt(summary_df, detail_df):
    recommendation_lines = []

    for _, recipe in summary_df.head(5).iterrows():
        recipe_details = detail_df[
            detail_df["recipe_id"] == recipe["recipe_id"]
        ]
        shortages = recipe_details[
            recipe_details["shortage_quantity"] > 1e-9
        ]

        if shortages.empty:
            shortage_text = "부족 재료 없음"
        else:
            shortage_text = ", ".join(
                (
                    f"{row['ingredient_name']} "
                    f"{row['shortage_quantity']:.2f}{row['unit']}"
                )
                for _, row in shortages.iterrows()
            )

        recommendation_lines.append(
            (
                f"- {recipe['recipe_name']} / "
                f"상태: {recipe['recommendation_status']} / "
                f"재고 충족률: {recipe['coverage_rate']:.1f}% / "
                f"예상 추가 구매 비용: "
                f"{recipe['estimated_shortage_cost']:,.0f}원 / "
                f"{shortage_text}"
            )
        )

    return f"""
당신은 대학 베이킹 동아리의 재고 기반 레시피 추천 도우미입니다.
아래 계산 결과만 사용하여 간결하고 실용적인 한국어 추천을 작성하세요.

상위 추천 결과:
{chr(10).join(recommendation_lines)}

다음 내용을 포함하세요:
1. 현재 재고로 바로 만들 수 있는 레시피
2. 부족 재료가 적어 거의 만들 수 있는 레시피
3. 우선 구매할 재료
4. 동아리 운영을 위한 실용적인 추천

재고가 실제로 차감되거나 구매가 완료되었다고 가정하지 마세요.
각 항목은 짧은 불릿으로 작성하세요.
""".strip()


def generate_recipe_recommendation_reason(
    api_key,
    summary_df,
    detail_df,
):
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=GEMINI_RECOMMENDATION_MODEL,
        contents=build_recipe_recommendation_prompt(
            summary_df,
            detail_df,
        ),
    )
    result = (response.text or "").strip()

    if not result:
        raise RuntimeError("Gemini returned an empty response.")

    return result


def get_safe_gemini_error_message(error, api_key=None):
    error_message = str(error).strip()
    if api_key:
        error_message = error_message.replace(str(api_key), "[REDACTED]")

    status_code = getattr(error, "status_code", None)
    error_code = getattr(error, "code", None)
    error_text = error_message.lower()

    if status_code in (401, 403) or error_code in (401, 403):
        return "Gemini API 인증 또는 사용 권한을 확인해 주세요."
    if status_code == 429 or error_code == 429:
        return "Gemini API 사용 한도에 도달했습니다. 잠시 후 다시 시도해 주세요."
    if status_code == 404 or error_code == 404:
        return "현재 프로젝트에서 요청한 Gemini 모델을 사용할 수 없습니다."
    if status_code == 400 or error_code == 400:
        return "Gemini API 요청이 올바르지 않습니다. 키와 프로젝트 설정을 확인해 주세요."

    safe_message = error_message.replace("\n", " ")[:500]
    if "resource_exhausted" in error_text:
        return "Gemini API 사용 한도에 도달했습니다. 잠시 후 다시 시도해 주세요."
    if safe_message:
        return f"Gemini 추천 이유 생성에 실패했습니다: {safe_message}"

    return "Gemini 추천 이유를 생성하는 중 오류가 발생했습니다."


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


if "recipe_add_success" in st.session_state:
    st.success(st.session_state["recipe_add_success"])
    del st.session_state["recipe_add_success"]


selected_recipe_id = st.session_state.get("selected_recipe_id")


if selected_recipe_id is not None:
    show_recipe_detail(int(selected_recipe_id))

else:
    render_page_header(
        "레시피 마스터 관리",
        "ATTEA 베이킹 레시피와 기준 생산량, 필요 재료 정보를 관리합니다."
    )

    render_section_header("신규 레시피 추가")

    if not has_role("admin", "manager"):
        st.info(PERMISSION_MSG)
    else:
        with st.expander("새 레시피 등록하기"):
            with st.form("add_recipe_form", clear_on_submit=True):
                recipe_name = st.text_input("레시피명")

                recipe_category = st.selectbox(
                    "분류",
                    ["bread", "pastry", "cookie", "cake", "etc"],
                    format_func=lambda category: RECIPE_CATEGORY_LABELS[category],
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

                submitted_add_recipe = st.form_submit_button("레시피 추가", type="primary")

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
                            log_activity(
                                "recipe_created",
                                target_table="recipes",
                                description=f"'{recipe_name.strip()}' 레시피 추가 ({recipe_category})",
                            )
                            st.session_state["recipe_add_success"] = "신규 레시피가 추가되었습니다."
                            st.rerun()

    st.divider()

    recipes_df = load_recipes()

    if recipes_df.empty:
        st.info("조회된 레시피 데이터가 없습니다.")

    else:
        render_section_header("레시피 현황")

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

        render_section_header("레시피 필터")

        filter_col1, filter_col2 = st.columns(2)

        with filter_col1:
            category_options = sorted(recipes_df["category"].dropna().unique().tolist())
            selected_categories = st.multiselect(
                "레시피 분류 필터",
                options=category_options,
                default=category_options,
                format_func=lambda category: RECIPE_CATEGORY_LABELS.get(
                    category,
                    category,
                ),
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

        render_section_header("레시피 목록")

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
                    st.write(RECIPE_CATEGORY_LABELS.get(row["category"], row["category"]))

                with col3:
                    st.write(row["base_unit_count"])

                with col4:
                    st.write(row["unit_type"])

                with col5:
                    if st.button("상세 보기", key=f"recipe_detail_{row['id']}"):
                        st.session_state["selected_recipe_id"] = int(row["id"])
                        st.rerun()

    st.divider()
    render_section_header("현재 재고 기반 레시피 추천")

    recommendation_data_df = load_recipe_recommendation_data()
    recommendation_summary_df, recommendation_detail_df = (
        calculate_recipe_recommendations(recommendation_data_df)
    )

    if recommendation_data_df.empty:
        st.info("추천을 계산할 레시피 데이터가 없습니다.")
    elif recommendation_summary_df.empty:
        st.info(
            "레시피별 필요 재료가 등록되지 않아 현재 재고 기반 추천을 계산할 수 없습니다."
        )
    else:
        if (
            recommendation_detail_df["usable_stock_quantity"].sum()
            <= 1e-9
        ):
            st.warning(
                "현재 사용 가능한 재고가 없습니다. 모든 레시피를 부족 재료 기준으로 표시합니다."
            )

        recommendation_filter_col1, recommendation_filter_col2 = (
            st.columns(2)
        )

        with recommendation_filter_col1:
            recommendation_categories = sorted(
                recommendation_summary_df["category"]
                .dropna()
                .unique()
                .tolist()
            )
            selected_recommendation_categories = st.multiselect(
                "추천 레시피 분류",
                options=recommendation_categories,
                default=recommendation_categories,
                format_func=lambda category: RECIPE_CATEGORY_LABELS.get(
                    category,
                    category,
                ),
                key="recipe_recommendation_categories",
            )

        with recommendation_filter_col2:
            show_immediately_possible_only = st.checkbox(
                "바로 가능한 레시피만 보기",
                key="show_immediately_possible_recipes_only",
            )

        filtered_recommendation_df = recommendation_summary_df.copy()

        if selected_recommendation_categories:
            filtered_recommendation_df = filtered_recommendation_df[
                filtered_recommendation_df["category"].isin(
                    selected_recommendation_categories
                )
            ].copy()
        else:
            filtered_recommendation_df = (
                filtered_recommendation_df.iloc[0:0].copy()
            )

        if show_immediately_possible_only:
            filtered_recommendation_df = filtered_recommendation_df[
                filtered_recommendation_df[
                    "recommendation_status"
                ] == "바로 가능"
            ].copy()

        if filtered_recommendation_df.empty:
            st.info("선택한 조건에 맞는 추천 레시피가 없습니다.")
        else:
            recommendation_display_df = filtered_recommendation_df.copy()
            recommendation_display_df["base_quantity"] = (
                recommendation_display_df["base_unit_count"].astype(str)
                + recommendation_display_df["unit_type"].fillna("")
            )
            recommendation_display_df = recommendation_display_df.rename(
                columns={
                    "recipe_name": "레시피명",
                    "category": "카테고리",
                    "base_quantity": "기준 생산량",
                    "coverage_rate": "재고 충족률",
                    "shortage_ingredient_count": "부족 재료 수",
                    "estimated_shortage_cost": "예상 추가 구매 비용",
                    "recommendation_status": "추천 상태",
                }
            )
            recommendation_display_df["카테고리"] = (
                recommendation_display_df["카테고리"].map(
                    lambda category: RECIPE_CATEGORY_LABELS.get(
                        category,
                        category,
                    )
                )
            )

            st.dataframe(
                recommendation_display_df[
                    [
                        "레시피명",
                        "카테고리",
                        "기준 생산량",
                        "재고 충족률",
                        "부족 재료 수",
                        "예상 추가 구매 비용",
                        "추천 상태",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "재고 충족률": st.column_config.ProgressColumn(
                        format="%.1f%%",
                        min_value=0,
                        max_value=100,
                    ),
                    "부족 재료 수": st.column_config.NumberColumn(
                        format="%d개",
                    ),
                    "예상 추가 구매 비용": st.column_config.NumberColumn(
                        format="₩ %.0f",
                    ),
                },
            )

            render_section_header("추천 레시피 재료 상세")

            for _, recipe in filtered_recommendation_df.iterrows():
                recipe_details = recommendation_detail_df[
                    recommendation_detail_df["recipe_id"]
                    == recipe["recipe_id"]
                ].copy()
                recipe_details = recipe_details.rename(
                    columns={
                        "ingredient_name": "재료명",
                        "required_quantity": "필요 수량",
                        "usable_stock_quantity": "사용 가능 재고 수량",
                        "shortage_quantity": "부족 수량",
                        "unit": "단위",
                        "estimated_shortage_cost": "예상 부족 비용",
                    }
                )

                with st.expander(
                    (
                        f"{recipe['recipe_name']} · "
                        f"{recipe['recommendation_status']} · "
                        f"충족률 {recipe['coverage_rate']:.1f}%"
                    )
                ):
                    st.dataframe(
                        recipe_details[
                            [
                                "재료명",
                                "필요 수량",
                                "사용 가능 재고 수량",
                                "부족 수량",
                                "단위",
                                "예상 부족 비용",
                            ]
                        ],
                        use_container_width=True,
                        hide_index=True,
                        column_config={
                            "필요 수량": st.column_config.NumberColumn(
                                format="%.2f",
                            ),
                            "사용 가능 재고 수량": (
                                st.column_config.NumberColumn(format="%.2f")
                            ),
                            "부족 수량": st.column_config.NumberColumn(
                                format="%.2f",
                            ),
                            "예상 부족 비용": (
                                st.column_config.NumberColumn(format="₩ %.0f")
                            ),
                        },
                    )

        ai_recommendation_key = "recipe_inventory_ai_recommendation"

        try:
            gemini_api_key = st.secrets.get("GEMINI_API_KEY")
        except Exception:
            gemini_api_key = None

        gemini_key_available = bool(gemini_api_key)

        if not gemini_key_available:
            st.warning(
                "GEMINI_API_KEY가 설정되지 않아 추천 이유를 생성할 수 없습니다."
            )

        if st.button(
            "Gemini로 추천 이유 생성",
            disabled=not gemini_key_available,
            key="generate_recipe_inventory_recommendation",
        ):
            with st.spinner("Gemini가 현재 재고 기반 추천 이유를 작성하고 있습니다."):
                try:
                    st.session_state[ai_recommendation_key] = (
                        generate_recipe_recommendation_reason(
                            gemini_api_key,
                            recommendation_summary_df,
                            recommendation_detail_df,
                        )
                    )
                except Exception as error:
                    st.error(
                        get_safe_gemini_error_message(
                            error,
                            gemini_api_key,
                        )
                    )

        if ai_recommendation_key in st.session_state:
            st.markdown(st.session_state[ai_recommendation_key])

