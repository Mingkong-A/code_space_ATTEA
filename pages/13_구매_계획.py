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
    page_title="ASBO 구매 계획",
    page_icon="🛒",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Purchase Plan")
render_top_nav("Purchase Plan")

render_page_header(
    "구매 계획 / 발주 계획",
    "재료별 최소 재고 기준과 현재 사용 가능한 재고를 비교해 구매 우선순위와 예상 비용을 확인합니다.",
)


def load_purchase_plan():
    return run_query(
        """
        WITH usable_stock AS (
            SELECT
                ingredient_id,
                SUM(current_quantity) AS usable_quantity
            FROM stock_batches
            WHERE current_quantity > 0
              AND expiration_date >= CURRENT_DATE
            GROUP BY ingredient_id
        )
        SELECT
            ingredients.id AS ingredient_id,
            ingredients.name AS ingredient_name,
            ingredients.category,
            ingredients.unit,
            ingredients.is_essential,
            COALESCE(ingredients.unit_price, 0) AS unit_price,
            COALESCE(stock.usable_quantity, 0) AS usable_quantity,
            COALESCE(ingredients.min_stock_quantity, 0)
                AS min_stock_quantity,
            COALESCE(ingredients.reorder_quantity, 0)
                AS reorder_quantity,
            GREATEST(
                COALESCE(ingredients.min_stock_quantity, 0)
                - COALESCE(stock.usable_quantity, 0),
                0
            ) AS threshold_shortage_quantity,
            CASE
                WHEN COALESCE(ingredients.reorder_quantity, 0) > 0
                    THEN COALESCE(ingredients.reorder_quantity, 0)
                ELSE GREATEST(
                    COALESCE(ingredients.min_stock_quantity, 0)
                    - COALESCE(stock.usable_quantity, 0),
                    0
                )
            END AS suggested_purchase_quantity,
            CASE
                WHEN COALESCE(stock.usable_quantity, 0) <= 0
                    THEN '발주 필요'
                WHEN COALESCE(stock.usable_quantity, 0)
                    < COALESCE(ingredients.min_stock_quantity, 0)
                    THEN '발주 검토'
                ELSE '재고 충분'
            END AS reorder_status
        FROM ingredient_master ingredients
        LEFT JOIN usable_stock stock
            ON ingredients.id = stock.ingredient_id
        ORDER BY
            CASE
                WHEN COALESCE(stock.usable_quantity, 0) <= 0 THEN 0
                WHEN COALESCE(stock.usable_quantity, 0)
                    < COALESCE(ingredients.min_stock_quantity, 0)
                    THEN 1
                ELSE 2
            END,
            ingredients.is_essential DESC,
            ingredients.category,
            ingredients.name;
        """,
        "구매 계획 데이터를 불러오는 중 오류가 발생했습니다.",
    )


def dataframe_to_csv(dataframe):
    return dataframe.to_csv(index=False).encode("utf-8-sig")


def build_purchase_priority_prompt(purchase_plan_df):
    plan_lines = []
    for _, row in purchase_plan_df.head(25).iterrows():
        essential_label = (
            "필수 재료" if bool(row["is_essential"]) else "일반 재료"
        )
        plan_lines.append(
            (
                f"- {row['ingredient_name']} / {row['reorder_status']} / "
                f"사용 가능 {format_ingredient_quantity(row['usable_quantity'], row['unit'])} / "
                f"최소 기준 {format_ingredient_quantity(row['min_stock_quantity'], row['unit'])} / "
                f"제안 구매 {format_ingredient_quantity(row['suggested_purchase_quantity'], row['unit'])} / "
                f"예상 비용 {float(row['estimated_purchase_cost']):,.0f}원 / "
                f"{essential_label}"
            )
        )

    total_cost = float(
        purchase_plan_df["estimated_purchase_cost"].sum()
    )

    return f"""
당신은 대학 베이킹 동아리 ASBO의 재료 구매 계획을 돕는 운영 조언자입니다.
아래 발주 계획 요약만 사용하여 간결한 한국어 구매 우선순위 조언을 작성하세요.
실제 구매나 재고 등록이 이미 실행되었다고 표현하지 마세요.

예상 총 구매 비용: {total_cost:,.0f}원

구매 계획:
{chr(10).join(plan_lines) if plan_lines else "- 발주 대상 없음"}

다음 내용을 짧은 제목과 불릿으로 포함하세요:
1. 가장 먼저 구매할 재료와 이유
2. 필수 재료 중 우선 확인할 항목
3. 재고 또는 기준을 고려할 때 구매를 미뤄도 되는 항목
4. 예상 예산과 관련한 주의사항

권장 발주 수량은 운영 참고값이며 실제 구매 전 보관 공간과 예정 세션을 확인하라고 안내하세요.
""".strip()


def generate_purchase_priority(api_key, purchase_plan_df):
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=GEMINI_SUMMARY_MODEL,
        contents=build_purchase_priority_prompt(purchase_plan_df),
    )
    advice = (response.text or "").strip()
    if not advice:
        raise RuntimeError("Gemini returned an empty response.")
    return advice


purchase_plan_df = load_purchase_plan()

if purchase_plan_df.empty:
    st.info("등록된 재료가 없어 구매 계획을 표시할 수 없습니다.")
else:
    numeric_columns = [
        "unit_price",
        "usable_quantity",
        "min_stock_quantity",
        "reorder_quantity",
        "threshold_shortage_quantity",
        "suggested_purchase_quantity",
    ]
    for column in numeric_columns:
        purchase_plan_df[column] = pd.to_numeric(
            purchase_plan_df[column],
            errors="coerce",
        ).fillna(0)
    purchase_plan_df["is_essential"] = purchase_plan_df[
        "is_essential"
    ].fillna(False).astype(bool)
    purchase_plan_df["estimated_purchase_cost"] = (
        purchase_plan_df["suggested_purchase_quantity"]
        * purchase_plan_df["unit_price"]
    )

    action_plan_df = purchase_plan_df[
        purchase_plan_df["reorder_status"].isin(
            ["발주 필요", "발주 검토"]
        )
    ].copy()

    required_count = int(
        (action_plan_df["reorder_status"] == "발주 필요").sum()
    )
    review_count = int(
        (action_plan_df["reorder_status"] == "발주 검토").sum()
    )
    total_estimated_cost = float(
        action_plan_df["estimated_purchase_cost"].sum()
    )
    essential_shortage_count = int(
        action_plan_df["is_essential"].sum()
    )

    metric_columns = st.columns(4)
    with metric_columns[0]:
        st.metric("발주 필요 재료 수", f"{required_count}개")
    with metric_columns[1]:
        st.metric("발주 검토 재료 수", f"{review_count}개")
    with metric_columns[2]:
        st.metric(
            "예상 총 구매 비용",
            f"{total_estimated_cost:,.0f}원",
        )
    with metric_columns[3]:
        st.metric(
            "필수 재료 중 부족한 재료 수",
            f"{essential_shortage_count}개",
        )

    st.divider()
    render_section_header("구매 계획 필터")
    filter_col1, filter_col2 = st.columns(2)
    with filter_col1:
        selected_status = st.selectbox(
            "발주 상태",
            options=["전체", "발주 필요", "발주 검토"],
        )
    with filter_col2:
        essential_only = st.checkbox(
            "필수 재료만 보기",
            value=False,
        )

    filtered_plan_df = action_plan_df.copy()
    if selected_status != "전체":
        filtered_plan_df = filtered_plan_df[
            filtered_plan_df["reorder_status"] == selected_status
        ].copy()
    if essential_only:
        filtered_plan_df = filtered_plan_df[
            filtered_plan_df["is_essential"]
        ].copy()

    st.divider()
    render_section_header("재료 구매 계획")

    if filtered_plan_df.empty:
        st.success("선택한 조건에 해당하는 구매 계획이 없습니다.")
    else:
        filtered_plan_df = filtered_plan_df.sort_values(
            ["reorder_status", "is_essential", "estimated_purchase_cost"],
            ascending=[True, False, False],
        )
        display_df = filtered_plan_df.copy()
        display_df["is_essential"] = display_df[
            "is_essential"
        ].map(lambda value: "필수" if bool(value) else "일반")
        display_df = display_df.rename(
            columns={
                "ingredient_name": "재료명",
                "category": "카테고리",
                "usable_quantity": "현재 사용 가능 재고",
                "min_stock_quantity": "최소 재고 기준",
                "reorder_quantity": "권장 발주 수량",
                "suggested_purchase_quantity": "제안 구매 수량",
                "unit": "단위",
                "estimated_purchase_cost": "예상 구매 비용",
                "is_essential": "필수 재료 여부",
                "reorder_status": "발주 상태",
            }
        )
        export_columns = [
            "재료명",
            "카테고리",
            "현재 사용 가능 재고",
            "최소 재고 기준",
            "권장 발주 수량",
            "제안 구매 수량",
            "단위",
            "예상 구매 비용",
            "필수 재료 여부",
            "발주 상태",
        ]
        st.dataframe(
            display_df[export_columns],
            use_container_width=True,
            hide_index=True,
            column_config={
                "현재 사용 가능 재고": st.column_config.NumberColumn(
                    format="%.2f"
                ),
                "최소 재고 기준": st.column_config.NumberColumn(
                    format="%.2f"
                ),
                "권장 발주 수량": st.column_config.NumberColumn(
                    format="%.2f"
                ),
                "제안 구매 수량": st.column_config.NumberColumn(
                    format="%.2f"
                ),
                "예상 구매 비용": st.column_config.NumberColumn(
                    format="₩ %.0f"
                ),
            },
        )
        st.download_button(
            "구매 계획 CSV 다운로드",
            data=dataframe_to_csv(display_df[export_columns]),
            file_name="asbo_purchase_plan.csv",
            mime="text/csv",
            key="download_purchase_plan",
        )

        st.divider()
        render_section_header("구매 등록으로 전달")
        st.info(
            "선택한 재료의 제안 구매 수량과 예상 비용만 구매 등록 폼에 전달합니다. "
            "재고와 거래는 재료·재고 관리 페이지에서 직접 제출하기 전까지 생성되지 않습니다."
        )

        ingredient_label_map = {
            int(row["ingredient_id"]): (
                f"{row['ingredient_name']} "
                f"({row['reorder_status']} / "
                f"{format_ingredient_quantity(row['suggested_purchase_quantity'], row['unit'])})"
            )
            for _, row in filtered_plan_df.iterrows()
        }
        selected_ingredient_id = st.selectbox(
            "구매 등록으로 보낼 재료",
            options=list(ingredient_label_map.keys()),
            format_func=lambda ingredient_id: ingredient_label_map[
                ingredient_id
            ],
            key="purchase_plan_selected_ingredient",
        )
        selected_ingredient = filtered_plan_df[
            filtered_plan_df["ingredient_id"]
            == selected_ingredient_id
        ].iloc[0]

        if st.button(
            "이 재료 구매 등록으로 보내기",
            type="primary",
            key="send_purchase_plan_prefill",
        ):
            st.session_state["prefill_purchase_ingredient_id"] = int(
                selected_ingredient["ingredient_id"]
            )
            st.session_state["prefill_purchase_ingredient_name"] = str(
                selected_ingredient["ingredient_name"]
            )
            st.session_state["prefill_purchase_quantity"] = float(
                selected_ingredient["suggested_purchase_quantity"]
            )
            st.session_state[
                "prefill_purchase_estimated_cost"
            ] = float(selected_ingredient["estimated_purchase_cost"])
            st.success(
                "구매 등록 정보가 재료·재고 관리 페이지로 전달되었습니다. "
                "해당 페이지에서 수량과 비용을 확인한 뒤 직접 등록해 주세요."
            )

        st.page_link(
            "pages/2_재료_및_재고_관리.py",
            label="재료·재고 관리 페이지로 이동",
            icon="➡️",
        )

    st.divider()
    render_section_header("Gemini 구매 우선순위")
    st.info(
        "버튼을 누를 때만 발주 필요·검토 재료의 요약 정보가 Gemini에 전달됩니다."
    )

    gemini_state_key = "gemini_purchase_plan_priority"
    if st.button(
        "Gemini로 구매 우선순위 생성",
        type="primary",
        key="generate_purchase_plan_priority",
        disabled=action_plan_df.empty,
    ):
        try:
            api_key = str(
                st.secrets.get("GEMINI_API_KEY", "")
            ).strip()
        except Exception:
            api_key = ""

        if not api_key:
            st.warning(
                "GEMINI_API_KEY가 설정되지 않아 구매 우선순위를 생성할 수 없습니다."
            )
        else:
            try:
                with st.spinner(
                    "Gemini가 구매 우선순위를 정리하고 있습니다."
                ):
                    st.session_state[gemini_state_key] = (
                        generate_purchase_priority(
                            api_key,
                            action_plan_df,
                        )
                    )
            except Exception as error:
                st.error(
                    get_gemini_error_message(error, api_key)
                )

    if st.session_state.get(gemini_state_key):
        st.markdown(st.session_state[gemini_state_key])
