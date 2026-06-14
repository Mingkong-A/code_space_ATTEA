import pandas as pd
import streamlit as st
from google import genai

from db_utils import run_query
from session_detail.session_detail import (
    GEMINI_SUMMARY_MODEL,
    get_gemini_error_message,
)
from auth import require_login
from ui_style import apply_global_style, format_ingredient_quantity, render_page_header, render_grouped_sidebar_nav, render_top_nav, render_section_header


st.set_page_config(
    page_title="ASBO Recipe Cost Analysis",
    page_icon="₩",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Recipe Cost Analysis")
render_top_nav("Recipe Cost Analysis")

render_page_header(
    "레시피 원가 분석",
    "레시피별 예상 재료비와 1개당 원가를 비교하고 주요 원가 구성 재료를 확인합니다.",
)


def load_recipe_cost_data():
    return run_query(
        """
        SELECT
            recipes.id AS recipe_id,
            recipes.name AS recipe_name,
            recipes.category,
            recipes.base_unit_count,
            recipes.unit_type,
            recipe_ingredients.id AS recipe_ingredient_id,
            ingredients.id AS ingredient_id,
            ingredients.name AS ingredient_name,
            ingredients.category AS ingredient_category,
            ingredients.unit,
            ingredients.unit_price,
            recipe_ingredients.required_quantity,
            COALESCE(
                recipe_ingredients.required_quantity
                    * ingredients.unit_price,
                0
            ) AS estimated_ingredient_cost,
            CASE
                WHEN recipe_ingredients.id IS NOT NULL
                 AND ingredients.unit_price IS NULL
                    THEN TRUE
                ELSE FALSE
            END AS missing_unit_price
        FROM recipes
        LEFT JOIN recipe_ingredients
            ON recipes.id = recipe_ingredients.recipe_id
        LEFT JOIN ingredient_master ingredients
            ON recipe_ingredients.ingredient_id = ingredients.id
        ORDER BY recipes.category, recipes.name, ingredients.name;
        """,
        "레시피 원가 분석 데이터를 불러오는 중 오류가 발생했습니다.",
    )


def calculate_recipe_costs(cost_data_df):
    summary_columns = [
        "recipe_id",
        "recipe_name",
        "category",
        "base_unit_count",
        "unit_type",
        "total_estimated_cost",
        "unit_estimated_cost",
        "ingredient_count",
        "missing_price_count",
        "cost_calculable",
    ]
    if cost_data_df.empty:
        return pd.DataFrame(columns=summary_columns), cost_data_df

    detail_df = cost_data_df.copy()
    numeric_columns = [
        "base_unit_count",
        "unit_price",
        "required_quantity",
        "estimated_ingredient_cost",
    ]
    for column in numeric_columns:
        detail_df[column] = pd.to_numeric(
            detail_df[column],
            errors="coerce",
        )
    detail_df["unit_price"] = detail_df["unit_price"].fillna(0)
    detail_df["required_quantity"] = detail_df[
        "required_quantity"
    ].fillna(0)
    detail_df["estimated_ingredient_cost"] = detail_df[
        "estimated_ingredient_cost"
    ].fillna(0)
    detail_df["missing_unit_price"] = detail_df[
        "missing_unit_price"
    ].fillna(False).astype(bool)

    summary_rows = []
    for recipe_id, recipe_rows in detail_df.groupby(
        "recipe_id",
        sort=False,
    ):
        first_row = recipe_rows.iloc[0]
        ingredient_rows = recipe_rows[
            recipe_rows["recipe_ingredient_id"].notna()
        ].copy()
        base_unit_count = first_row["base_unit_count"]
        base_unit_count = (
            0.0
            if pd.isna(base_unit_count)
            else float(base_unit_count)
        )
        total_cost = float(
            ingredient_rows["estimated_ingredient_cost"].sum()
        )
        ingredient_count = int(
            ingredient_rows["ingredient_id"].nunique()
        )
        missing_price_count = int(
            ingredient_rows["missing_unit_price"].sum()
        )
        cost_calculable = (
            ingredient_count > 0
            and base_unit_count > 0
        )
        unit_cost = (
            total_cost / base_unit_count
            if cost_calculable
            else 0.0
        )
        summary_rows.append(
            {
                "recipe_id": int(recipe_id),
                "recipe_name": first_row["recipe_name"],
                "category": first_row["category"],
                "base_unit_count": base_unit_count,
                "unit_type": first_row["unit_type"],
                "total_estimated_cost": total_cost,
                "unit_estimated_cost": unit_cost,
                "ingredient_count": ingredient_count,
                "missing_price_count": missing_price_count,
                "cost_calculable": cost_calculable,
            }
        )

    summary_df = pd.DataFrame(summary_rows, columns=summary_columns)

    recipe_total_map = summary_df.set_index("recipe_id")[
        "total_estimated_cost"
    ].to_dict()
    detail_df["recipe_total_cost"] = detail_df["recipe_id"].map(
        recipe_total_map
    )
    detail_df["cost_share_percent"] = detail_df.apply(
        lambda row: (
            float(row["estimated_ingredient_cost"])
            / float(row["recipe_total_cost"])
            * 100
        )
        if float(row["recipe_total_cost"] or 0) > 0
        else 0.0,
        axis=1,
    )
    return summary_df, detail_df


def build_cost_saving_prompt(recipe_row, ingredient_df):
    ingredient_lines = []
    for _, ingredient in ingredient_df.iterrows():
        price_note = (
            "단가 미등록"
            if bool(ingredient["missing_unit_price"])
            else f"기준 단가 {float(ingredient['unit_price']):,.0f}원"
        )
        ingredient_lines.append(
            (
                f"- {ingredient['ingredient_name']}: "
                f"{format_ingredient_quantity(ingredient['required_quantity'], ingredient['unit'])}, "
                f"예상 비용 {float(ingredient['estimated_ingredient_cost']):,.0f}원, "
                f"원가 비중 {float(ingredient['cost_share_percent']):.1f}%, "
                f"{price_note}"
            )
        )

    return f"""
당신은 대학 베이킹 동아리의 레시피 원가 관리를 돕는 조언자입니다.
아래 원가 데이터만 사용해 간결한 한국어 원가 절감 조언을 작성하세요.
맛, 안전성, 제품 품질을 해칠 수 있는 과도한 재료 감축은 권하지 마세요.

레시피명: {recipe_row['recipe_name']}
카테고리: {recipe_row['category']}
기준 생산량: {format_ingredient_quantity(recipe_row['base_unit_count'], recipe_row['unit_type'])}
총 예상 재료비: {float(recipe_row['total_estimated_cost']):,.0f}원
1개당 예상 원가: {float(recipe_row['unit_estimated_cost']):,.0f}원

재료별 원가:
{chr(10).join(ingredient_lines) if ingredient_lines else "- 등록된 재료 없음"}

다음 내용을 짧은 제목과 불릿으로 작성하세요:
1. 주요 원가 상승 재료
2. 검토 가능한 현실적인 원가 절감 아이디어
3. 품질을 위해 지나치게 줄이지 말아야 할 재료
4. 베이킹 동아리를 위한 구매 및 운영 조언

단가 미등록 재료가 있다면 정확한 원가 판단 전 단가 등록이 필요하다고 명시하세요.
""".strip()


def generate_cost_saving_advice(api_key, prompt):
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=GEMINI_SUMMARY_MODEL,
        contents=prompt,
    )
    advice = (response.text or "").strip()
    if not advice:
        raise RuntimeError("Gemini returned an empty response.")
    return advice


cost_data_df = load_recipe_cost_data()
summary_df, detail_df = calculate_recipe_costs(cost_data_df)

if summary_df.empty:
    st.info("등록된 레시피가 없어 원가 분석을 표시할 수 없습니다.")
else:
    registered_recipe_count = len(summary_df)
    calculable_recipe_count = int(
        summary_df["cost_calculable"].sum()
    )
    calculable_df = summary_df[
        summary_df["cost_calculable"]
    ].copy()
    average_recipe_cost = (
        float(calculable_df["total_estimated_cost"].mean())
        if not calculable_df.empty
        else 0.0
    )
    most_expensive_row = (
        calculable_df.loc[
            calculable_df["total_estimated_cost"].idxmax()
        ]
        if not calculable_df.empty
        else None
    )

    metric_columns = st.columns(4)
    with metric_columns[0]:
        st.metric("등록된 레시피 수", f"{registered_recipe_count}개")
    with metric_columns[1]:
        st.metric(
            "원가 계산 가능한 레시피 수",
            f"{calculable_recipe_count}개",
        )
    with metric_columns[2]:
        st.metric(
            "평균 레시피 재료비",
            f"{average_recipe_cost:,.0f}원",
        )
    with metric_columns[3]:
        if most_expensive_row is None:
            st.metric("가장 비싼 레시피", "계산 불가")
        else:
            st.metric(
                "가장 비싼 레시피",
                str(most_expensive_row["recipe_name"]),
                f"{float(most_expensive_row['total_estimated_cost']):,.0f}원",
            )

    missing_price_recipe_count = int(
        (summary_df["missing_price_count"] > 0).sum()
    )
    if missing_price_recipe_count > 0:
        st.warning(
            f"{missing_price_recipe_count}개 레시피에 단가가 등록되지 않은 재료가 있습니다. "
            "해당 재료는 0원으로 계산되어 실제 원가가 더 높을 수 있습니다."
        )

    st.divider()
    render_section_header("레시피 원가 요약")

    filter_col1, filter_col2 = st.columns(2)
    category_options = sorted(
        summary_df["category"].dropna().unique().tolist()
    )
    with filter_col1:
        selected_categories = st.multiselect(
            "카테고리 필터",
            options=category_options,
            default=category_options,
        )
    with filter_col2:
        sort_option = st.selectbox(
            "정렬 기준",
            options=["총 예상 재료비", "1개당 예상 원가"],
        )

    filtered_summary_df = summary_df.copy()
    if category_options:
        if selected_categories:
            filtered_summary_df = filtered_summary_df[
                filtered_summary_df["category"].isin(
                    selected_categories
                )
            ].copy()
        else:
            filtered_summary_df = filtered_summary_df.iloc[0:0].copy()

    sort_column = (
        "total_estimated_cost"
        if sort_option == "총 예상 재료비"
        else "unit_estimated_cost"
    )
    filtered_summary_df = filtered_summary_df.sort_values(
        [sort_column, "recipe_name"],
        ascending=[False, True],
    )

    if filtered_summary_df.empty:
        st.info("선택한 카테고리에 해당하는 레시피가 없습니다.")
    else:
        summary_display_df = filtered_summary_df.rename(
            columns={
                "recipe_name": "레시피명",
                "category": "카테고리",
                "base_unit_count": "기준 생산량",
                "unit_type": "생산 단위",
                "total_estimated_cost": "총 예상 재료비",
                "unit_estimated_cost": "1개당 예상 원가",
                "ingredient_count": "필요 재료 수",
                "missing_price_count": "단가 미등록 재료 수",
            }
        )
        st.dataframe(
            summary_display_df[
                [
                    "레시피명",
                    "카테고리",
                    "기준 생산량",
                    "생산 단위",
                    "총 예상 재료비",
                    "1개당 예상 원가",
                    "필요 재료 수",
                    "단가 미등록 재료 수",
                ]
            ],
            use_container_width=True,
            hide_index=True,
            column_config={
                "기준 생산량": st.column_config.NumberColumn(
                    format="%.2f"
                ),
                "총 예상 재료비": st.column_config.NumberColumn(
                    format="₩ %.0f"
                ),
                "1개당 예상 원가": st.column_config.NumberColumn(
                    format="₩ %.0f"
                ),
                "필요 재료 수": st.column_config.NumberColumn(
                    format="%d"
                ),
                "단가 미등록 재료 수": st.column_config.NumberColumn(
                    format="%d"
                ),
            },
        )

        chart_df = filtered_summary_df[
            ["recipe_name", "total_estimated_cost"]
        ].set_index("recipe_name")
        chart_df = chart_df.rename(
            columns={"total_estimated_cost": "총 예상 재료비"}
        )
        st.bar_chart(chart_df)

    st.divider()
    render_section_header("선택 레시피 재료별 원가")

    recipe_option_ids = filtered_summary_df["recipe_id"].tolist()
    if not recipe_option_ids:
        st.info("상세 분석을 표시할 레시피가 없습니다.")
    else:
        recipe_label_map = {
            int(row["recipe_id"]): (
                f"{row['recipe_name']} ({row['category']})"
            )
            for _, row in filtered_summary_df.iterrows()
        }
        selected_recipe_id = st.selectbox(
            "레시피 선택",
            options=recipe_option_ids,
            format_func=lambda recipe_id: recipe_label_map[
                int(recipe_id)
            ],
            key="recipe_cost_selected_recipe",
        )
        selected_recipe_row = summary_df[
            summary_df["recipe_id"] == int(selected_recipe_id)
        ].iloc[0]
        selected_ingredient_df = detail_df[
            (detail_df["recipe_id"] == int(selected_recipe_id))
            & detail_df["recipe_ingredient_id"].notna()
        ].copy()

        detail_metric_col1, detail_metric_col2 = st.columns(2)
        with detail_metric_col1:
            st.metric(
                "선택 레시피 총 예상 재료비",
                f"{float(selected_recipe_row['total_estimated_cost']):,.0f}원",
            )
        with detail_metric_col2:
            st.metric(
                "선택 레시피 1개당 예상 원가",
                f"{float(selected_recipe_row['unit_estimated_cost']):,.0f}원",
            )

        if selected_ingredient_df.empty:
            st.info(
                "선택한 레시피에 등록된 필요 재료가 없어 원가 상세를 표시할 수 없습니다."
            )
        else:
            if selected_ingredient_df["missing_unit_price"].any():
                missing_names = selected_ingredient_df.loc[
                    selected_ingredient_df["missing_unit_price"],
                    "ingredient_name",
                ].dropna().tolist()
                st.info(
                    "다음 재료는 기준 단가가 없어 0원으로 계산되었습니다: "
                    + ", ".join(missing_names)
                )

            ingredient_display_df = selected_ingredient_df.rename(
                columns={
                    "ingredient_name": "재료명",
                    "required_quantity": "필요 수량",
                    "unit": "단위",
                    "unit_price": "기준 단가",
                    "estimated_ingredient_cost": "예상 비용",
                    "cost_share_percent": "원가 비중 %",
                }
            )
            st.dataframe(
                ingredient_display_df[
                    [
                        "재료명",
                        "필요 수량",
                        "단위",
                        "기준 단가",
                        "예상 비용",
                        "원가 비중 %",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "필요 수량": st.column_config.NumberColumn(
                        format="%.2f"
                    ),
                    "기준 단가": st.column_config.NumberColumn(
                        format="₩ %.0f"
                    ),
                    "예상 비용": st.column_config.NumberColumn(
                        format="₩ %.0f"
                    ),
                    "원가 비중 %": st.column_config.NumberColumn(
                        format="%.1f%%"
                    ),
                },
            )

            ingredient_chart_df = selected_ingredient_df[
                ["ingredient_name", "estimated_ingredient_cost"]
            ].set_index("ingredient_name")
            ingredient_chart_df = ingredient_chart_df.rename(
                columns={
                    "estimated_ingredient_cost": "예상 비용"
                }
            )
            st.bar_chart(ingredient_chart_df)

        st.divider()
        render_section_header("Gemini 원가 절감 조언")
        st.info(
            "버튼을 누를 때만 선택한 레시피의 원가 상세가 Gemini에 전달됩니다."
        )
        gemini_state_key = (
            f"gemini_recipe_cost_advice_{int(selected_recipe_id)}"
        )
        if st.button(
            "Gemini로 원가 절감 조언 생성",
            type="primary",
            key=f"generate_{gemini_state_key}",
            disabled=selected_ingredient_df.empty,
        ):
            try:
                api_key = str(
                    st.secrets.get("GEMINI_API_KEY", "")
                ).strip()
            except Exception:
                api_key = ""

            if not api_key:
                st.warning(
                    "GEMINI_API_KEY가 설정되지 않아 원가 절감 조언을 생성할 수 없습니다."
                )
            else:
                prompt = build_cost_saving_prompt(
                    selected_recipe_row,
                    selected_ingredient_df,
                )
                try:
                    with st.spinner(
                        "Gemini가 원가 절감 조언을 작성하고 있습니다."
                    ):
                        st.session_state[gemini_state_key] = (
                            generate_cost_saving_advice(
                                api_key,
                                prompt,
                            )
                        )
                except Exception as error:
                    st.error(
                        get_gemini_error_message(error, api_key)
                    )

        if st.session_state.get(gemini_state_key):
            st.markdown(st.session_state[gemini_state_key])
