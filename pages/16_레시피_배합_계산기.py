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
    page_title="ASBO Recipe Scaling Calculator",
    page_icon="₩",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Recipe Scaling Calculator")
render_top_nav("Recipe Scaling Calculator")

render_page_header(
    "레시피 배합 계산기",
    "목표 생산량에 맞춰 재료 배합량, 사용 가능 재고, 부족 수량과 예상 원가를 계산합니다.",
)


def load_recipes():
    return run_query(
        """
        SELECT
            id AS recipe_id,
            name AS recipe_name,
            category,
            base_unit_count,
            unit_type
        FROM recipes
        ORDER BY category, name;
        """,
        "레시피 목록을 불러오는 중 오류가 발생했습니다.",
    )


def load_recipe_ingredients(recipe_id):
    return run_query(
        f"""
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
            ri.ingredient_id,
            im.name AS ingredient_name,
            ri.required_quantity,
            im.unit,
            im.unit_price,
            ri.note,
            COALESCE(us.usable_stock_quantity, 0)
                AS usable_stock_quantity,
            CASE
                WHEN im.unit_price IS NULL THEN TRUE
                ELSE FALSE
            END AS missing_unit_price
        FROM recipe_ingredients AS ri
        LEFT JOIN ingredient_master AS im
          ON im.id = ri.ingredient_id
        LEFT JOIN usable_stock AS us
          ON us.ingredient_id = ri.ingredient_id
        WHERE ri.recipe_id = {int(recipe_id)}
        ORDER BY im.name, ri.id;
        """,
        "레시피 재료와 사용 가능 재고를 불러오는 중 오류가 발생했습니다.",
    )


def calculate_scaled_ingredients(ingredient_df, scale_factor):
    columns = [
        "ingredient_name",
        "base_required_quantity",
        "target_required_quantity",
        "unit",
        "usable_stock_quantity",
        "shortage_quantity",
        "unit_price",
        "estimated_cost",
        "note",
        "missing_unit_price",
    ]
    if ingredient_df.empty:
        return pd.DataFrame(columns=columns)

    result = ingredient_df.copy()
    numeric_columns = [
        "required_quantity",
        "usable_stock_quantity",
        "unit_price",
    ]
    for column in numeric_columns:
        result[column] = pd.to_numeric(
            result[column],
            errors="coerce",
        )

    result["base_required_quantity"] = result[
        "required_quantity"
    ].fillna(0)
    result["target_required_quantity"] = (
        result["base_required_quantity"] * float(scale_factor)
    )
    result["usable_stock_quantity"] = result[
        "usable_stock_quantity"
    ].fillna(0)
    result["shortage_quantity"] = (
        result["target_required_quantity"]
        - result["usable_stock_quantity"]
    ).clip(lower=0)
    result["unit_price"] = result["unit_price"].fillna(0)
    result["estimated_cost"] = (
        result["target_required_quantity"] * result["unit_price"]
    )
    result["missing_unit_price"] = result[
        "missing_unit_price"
    ].fillna(False).astype(bool)
    result["ingredient_name"] = result["ingredient_name"].fillna(
        "재료 정보 없음"
    )
    result["unit"] = result["unit"].fillna("")
    result["note"] = result["note"].fillna("")

    return result[columns]


def format_money(value):
    return f"{float(value or 0):,.0f}원"


def format_quantity(value):
    number = float(value or 0)
    formatted = f"{number:,.3f}".rstrip("0").rstrip(".")
    return formatted or "0"


def build_scaling_advice_prompt(
    recipe_row,
    target_quantity,
    scale_factor,
    scaled_df,
    total_cost,
    unit_cost,
):
    ingredient_lines = []
    for _, row in scaled_df.iterrows():
        shortage_note = (
            f", 부족 {format_ingredient_quantity(row['shortage_quantity'], row['unit'])}"
            if float(row["shortage_quantity"]) > 0
            else ", 재고 충분"
        )
        price_note = (
            "단가 미등록"
            if bool(row["missing_unit_price"])
            else f"기준 단가 {format_money(row['unit_price'])}"
        )
        ingredient_lines.append(
            (
                f"- {row['ingredient_name']}: 목표 "
                f"{format_ingredient_quantity(row['target_required_quantity'], row['unit'])}, "
                f"사용 가능 재고 "
                f"{format_ingredient_quantity(row['usable_stock_quantity'], row['unit'])}"
                f"{shortage_note}, "
                f"예상 비용 {format_money(row['estimated_cost'])}, "
                f"{price_note}, 비고 {row['note'] or '없음'}"
            )
        )

    shortage_count = int(
        (scaled_df["shortage_quantity"] > 0).sum()
    )
    return f"""
당신은 대학 베이킹 동아리의 생산 준비를 돕는 조언자입니다.
아래 계산 결과만 사용해 간결하고 실용적인 한국어 조언을 작성하세요.

레시피: {recipe_row['recipe_name']}
카테고리: {recipe_row['category'] or '미분류'}
기준 생산량: {format_quantity(recipe_row['base_unit_count'])}{recipe_row['unit_type'] or ''}
목표 생산량: {format_quantity(target_quantity)}{recipe_row['unit_type'] or ''}
배율: {float(scale_factor):.3f}배
총 예상 재료비: {format_money(total_cost)}
1개당 예상 원가: {format_money(unit_cost)}
부족 재료 수: {shortage_count}개

목표 배합 및 재고:
{chr(10).join(ingredient_lines)}

다음 항목을 짧은 제목과 불릿으로 작성하세요:
1. 준비 체크리스트
2. 부족 재료 대응 순서
3. 비용 비중이 큰 재료와 구매 시 주의점
4. 배율 변경 시 계량, 혼합, 발효 또는 굽기 과정의 주의사항

레시피에 명시되지 않은 조리 시간이나 온도를 임의로 단정하지 마세요.
단가 미등록 재료가 있다면 예상 원가가 실제와 다를 수 있다고 알려주세요.
""".strip()


def generate_scaling_advice(api_key, prompt):
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=GEMINI_SUMMARY_MODEL,
        contents=prompt,
    )
    advice = (response.text or "").strip()
    if not advice:
        raise RuntimeError("Gemini returned an empty response.")
    return advice


recipes_df = load_recipes()

if recipes_df.empty:
    st.info("등록된 레시피가 없어 배합 계산기를 사용할 수 없습니다.")
else:
    recipes_df = recipes_df.copy()
    recipes_df["base_unit_count"] = pd.to_numeric(
        recipes_df["base_unit_count"],
        errors="coerce",
    ).fillna(0)
    recipes_df["recipe_label"] = recipes_df.apply(
        lambda row: (
            f"{row['recipe_name']} · "
            f"{'미분류' if pd.isna(row['category']) or not str(row['category']).strip() else row['category']}"
        ),
        axis=1,
    )
    recipe_label_map = recipes_df.set_index("recipe_id")[
        "recipe_label"
    ].to_dict()

    selected_recipe_id = st.selectbox(
        "레시피 선택",
        options=recipes_df["recipe_id"].astype(int).tolist(),
        format_func=lambda recipe_id: recipe_label_map[recipe_id],
    )
    selected_recipe = recipes_df[
        recipes_df["recipe_id"] == selected_recipe_id
    ].iloc[0]
    selected_recipe_id = int(selected_recipe_id)
    base_unit_count = float(selected_recipe["base_unit_count"])
    category = (
        ""
        if pd.isna(selected_recipe["category"])
        else str(selected_recipe["category"]).strip()
    )
    unit_type = (
        ""
        if pd.isna(selected_recipe["unit_type"])
        else str(selected_recipe["unit_type"]).strip()
    )

    render_section_header("레시피 기본 정보")
    info_columns = st.columns(4)
    with info_columns[0]:
        st.metric("레시피명", selected_recipe["recipe_name"])
    with info_columns[1]:
        st.metric("카테고리", category or "미분류")
    with info_columns[2]:
        st.metric(
            "기준 생산량",
            f"{format_quantity(base_unit_count)}{unit_type}",
        )
    with info_columns[3]:
        st.metric("단위", unit_type or "미등록")

    if base_unit_count <= 0:
        st.error(
            "기준 생산량이 0 이하이므로 배합을 계산할 수 없습니다. "
            "레시피 관리에서 기준 생산량을 확인해 주세요."
        )
        st.stop()

    target_quantity = st.number_input(
        "목표 생산량",
        min_value=0.01,
        value=float(base_unit_count),
        step=max(float(base_unit_count) / 10, 1.0),
        help="선택한 레시피로 실제 만들고 싶은 생산량을 입력합니다.",
    )
    scale_factor = float(target_quantity) / base_unit_count

    ingredient_df = load_recipe_ingredients(selected_recipe_id)
    scaled_df = calculate_scaled_ingredients(
        ingredient_df,
        scale_factor,
    )

    st.caption(f"기준 레시피 대비 {scale_factor:,.3f}배 배합입니다.")

    if scaled_df.empty:
        st.info(
            "선택한 레시피에 등록된 필요 재료가 없어 "
            "배합 결과를 표시할 수 없습니다."
        )
    else:
        total_cost = float(scaled_df["estimated_cost"].sum())
        unit_cost = (
            total_cost / float(target_quantity)
            if float(target_quantity) > 0
            else 0.0
        )
        shortage_count = int(
            (scaled_df["shortage_quantity"] > 0).sum()
        )
        missing_price_count = int(
            scaled_df["missing_unit_price"].sum()
        )

        render_section_header("배합 계산 결과")
        metric_columns = st.columns(4)
        with metric_columns[0]:
            st.metric(
                "목표 생산량",
                f"{format_quantity(target_quantity)}{unit_type}",
            )
        with metric_columns[1]:
            st.metric("총 예상 재료비", format_money(total_cost))
        with metric_columns[2]:
            st.metric("1개당 예상 원가", format_money(unit_cost))
        with metric_columns[3]:
            st.metric("부족 재료 수", f"{shortage_count}개")

        if shortage_count == 0:
            st.success("현재 사용 가능 재고로 모든 재료를 준비할 수 있습니다.")
        else:
            st.warning(
                f"목표 생산량 기준으로 {shortage_count}개 재료가 부족합니다. "
                "생산 전 구매 계획을 확인해 주세요."
            )

        if missing_price_count > 0:
            st.info(
                f"기준 단가가 없는 재료가 {missing_price_count}개 있어 "
                "예상 비용이 실제 비용보다 낮게 계산될 수 있습니다."
            )

        display_df = scaled_df.copy()
        quantity_columns = [
            "base_required_quantity",
            "target_required_quantity",
            "usable_stock_quantity",
            "shortage_quantity",
        ]
        for column in quantity_columns:
            display_df[column] = display_df[column].map(
                format_quantity
            )
        display_df["unit_price"] = display_df["unit_price"].map(
            format_money
        )
        display_df["estimated_cost"] = display_df[
            "estimated_cost"
        ].map(format_money)
        display_df = display_df.rename(
            columns={
                "ingredient_name": "재료명",
                "base_required_quantity": "기준 필요 수량",
                "target_required_quantity": "목표 필요 수량",
                "unit": "단위",
                "usable_stock_quantity": "현재 사용 가능 재고",
                "shortage_quantity": "부족 수량",
                "unit_price": "기준 단가",
                "estimated_cost": "예상 비용",
                "note": "비고",
            }
        )
        display_columns = [
            "재료명",
            "기준 필요 수량",
            "목표 필요 수량",
            "단위",
            "현재 사용 가능 재고",
            "부족 수량",
            "기준 단가",
            "예상 비용",
            "비고",
        ]
        st.dataframe(
            display_df[display_columns],
            use_container_width=True,
            hide_index=True,
        )

        csv_df = scaled_df.rename(
            columns={
                "ingredient_name": "재료명",
                "base_required_quantity": "기준 필요 수량",
                "target_required_quantity": "목표 필요 수량",
                "unit": "단위",
                "usable_stock_quantity": "현재 사용 가능 재고",
                "shortage_quantity": "부족 수량",
                "unit_price": "기준 단가",
                "estimated_cost": "예상 비용",
                "note": "비고",
            }
        )[display_columns]
        st.download_button(
            "배합 계산 결과 CSV 다운로드",
            data=csv_df.to_csv(index=False).encode("utf-8-sig"),
            file_name=(
                f"recipe_scaling_{selected_recipe_id}_"
                f"{format_quantity(target_quantity).replace(',', '_')}.csv"
            ),
            mime="text/csv",
        )

        st.divider()
        render_section_header("세션 계획으로 보내기")
        st.info(
            "현재 배합의 레시피와 목표 생산량을 신규 세션 등록에 전달합니다. "
            "이 단계에서는 세션이나 재고 데이터가 저장되지 않습니다."
        )
        if st.button(
            "이 배합으로 세션 계획 만들기",
            type="primary",
            key=f"send_scaling_to_session_{selected_recipe_id}",
        ):
            st.session_state["prefill_session_recipe_id"] = (
                selected_recipe_id
            )
            st.session_state["prefill_session_recipe_name"] = str(
                selected_recipe["recipe_name"]
            )
            st.session_state["prefill_session_target_quantity"] = float(
                target_quantity
            )
            st.session_state["prefill_session_unit_type"] = unit_type
            st.session_state["prefill_session_estimated_cost"] = total_cost
            st.session_state["prefill_session_shortage_count"] = (
                shortage_count
            )
            st.success(
                "세션 생성 정보가 세션 관리 페이지로 전달되었습니다."
            )
            st.caption(
                "상단의 세션 관리 메뉴에서 신규 세션 등록 내용을 "
                "확인하고 직접 제출해 주세요."
            )

        st.divider()
        render_section_header("Gemini 배합 및 준비 조언")
        st.caption(
            "버튼을 클릭할 때만 선택한 레시피의 배합, 재고 부족과 "
            "비용 요약이 Gemini에 전달됩니다."
        )

        advice_state_key = (
            f"recipe_scaling_advice_{selected_recipe_id}_"
            f"{float(target_quantity):.4f}"
        )
        if st.button(
            "Gemini로 배합 및 준비 조언 생성",
            type="primary",
        ):
            try:
                api_key = str(
                    st.secrets.get("GEMINI_API_KEY", "")
                ).strip()
            except Exception:
                api_key = ""

            if not api_key:
                st.warning(
                    "GEMINI_API_KEY가 설정되지 않아 조언을 생성할 수 없습니다."
                )
            else:
                prompt = build_scaling_advice_prompt(
                    selected_recipe,
                    target_quantity,
                    scale_factor,
                    scaled_df,
                    total_cost,
                    unit_cost,
                )
                try:
                    with st.spinner(
                        "Gemini가 배합 및 준비 조언을 작성하고 있습니다."
                    ):
                        st.session_state[advice_state_key] = (
                            generate_scaling_advice(
                                api_key,
                                prompt,
                            )
                        )
                except Exception as error:
                    st.error(
                        get_gemini_error_message(error, api_key)
                    )

        if st.session_state.get(advice_state_key):
            st.markdown(st.session_state[advice_state_key])
