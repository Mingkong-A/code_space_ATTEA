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
    page_title="ASBO Inventory Analytics",
    page_icon="📦",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Inventory Analytics")
render_top_nav("Inventory Analytics")

render_page_header(
    "재고 사용 분석 및 발주 추천",
    "실제 차감 이력과 현재 사용 가능한 재고를 바탕으로 재료 사용 흐름과 발주 검토 항목을 확인합니다.",
)


def has_is_essential_column():
    column_df = run_query(
        """
        SELECT EXISTS (
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = 'ingredient_master'
              AND column_name = 'is_essential'
        ) AS has_is_essential;
        """,
        "필수 재료 컬럼을 확인하는 중 오류가 발생했습니다.",
    )
    if column_df.empty:
        return False
    return bool(column_df.loc[0, "has_is_essential"])


def load_inventory_usage_summary():
    essential_expression = (
        "COALESCE(im.is_essential, FALSE)"
        if has_is_essential_column()
        else "FALSE"
    )
    return run_query(
        f"""
        WITH usage_summary AS (
            SELECT
                ingredient_id,
                SUM(deducted_quantity) AS total_used_quantity,
                COUNT(*) AS usage_record_count,
                MAX(created_at) AS latest_used_at,
                COALESCE(
                    SUM(deducted_quantity) FILTER (
                        WHERE created_at >= CURRENT_DATE - INTERVAL '90 days'
                    ),
                    0
                ) AS recent_used_quantity
            FROM stock_deduction_logs
            GROUP BY ingredient_id
        ),
        usable_stock AS (
            SELECT
                ingredient_id,
                SUM(current_quantity) AS usable_stock_quantity
            FROM stock_batches
            WHERE current_quantity > 0
              AND expiration_date >= CURRENT_DATE
            GROUP BY ingredient_id
        )
        SELECT
            im.id AS ingredient_id,
            im.name AS ingredient_name,
            im.category,
            im.unit,
            COALESCE(im.unit_price, 0) AS unit_price,
            {essential_expression} AS is_essential,
            COALESCE(usage.total_used_quantity, 0) AS total_used_quantity,
            COALESCE(usage.usage_record_count, 0) AS usage_record_count,
            usage.latest_used_at,
            COALESCE(usage.recent_used_quantity, 0) AS recent_used_quantity,
            COALESCE(stock.usable_stock_quantity, 0) AS usable_stock_quantity,
            COALESCE(im.min_stock_quantity, 0) AS min_stock_quantity,
            COALESCE(im.reorder_quantity, 0) AS reorder_quantity,
            GREATEST(
                COALESCE(im.min_stock_quantity, 0)
                - COALESCE(stock.usable_stock_quantity, 0),
                0
            ) AS threshold_shortage_quantity,
            COALESCE(stock.usable_stock_quantity, 0)
                * COALESCE(im.unit_price, 0) AS usable_stock_value,
            CASE
                WHEN COALESCE(stock.usable_stock_quantity, 0) <= 0
                    THEN '발주 필요'
                WHEN COALESCE(stock.usable_stock_quantity, 0)
                    < COALESCE(im.min_stock_quantity, 0)
                    THEN '발주 검토'
                ELSE '재고 충분'
            END AS reorder_status
        FROM ingredient_master im
        LEFT JOIN usage_summary usage
            ON im.id = usage.ingredient_id
        LEFT JOIN usable_stock stock
            ON im.id = stock.ingredient_id
        ORDER BY im.category, im.name;
        """,
        "재고 사용 분석 데이터를 불러오는 중 오류가 발생했습니다.",
    )


def load_recent_usage_history():
    return run_query(
        """
        SELECT
            logs.created_at,
            sessions.title AS session_title,
            sessions.session_date,
            ingredients.name AS ingredient_name,
            ingredients.category,
            ingredients.unit,
            logs.stock_batch_id,
            logs.deducted_quantity,
            logs.deducted_quantity
                * COALESCE(ingredients.unit_price, 0) AS estimated_used_cost
        FROM stock_deduction_logs logs
        JOIN ingredient_master ingredients
            ON logs.ingredient_id = ingredients.id
        LEFT JOIN baking_sessions sessions
            ON logs.session_id = sessions.id
        ORDER BY logs.created_at DESC, logs.id DESC
        LIMIT 100;
        """,
        "최근 재료 사용 이력을 불러오는 중 오류가 발생했습니다.",
    )


def build_reorder_priority_prompt(reorder_df, top_usage_df):
    reorder_lines = []
    for _, row in reorder_df.head(20).iterrows():
        essential_label = "필수 재료" if bool(row["is_essential"]) else "일반 재료"
        reorder_lines.append(
            (
                f"- {row['ingredient_name']} / {row['reorder_status']} / "
                f"사용 가능 재고 {format_ingredient_quantity(row['usable_stock_quantity'], row['unit'])} / "
                f"최근 90일 사용량 {format_ingredient_quantity(row['recent_used_quantity'], row['unit'])} / "
                f"{essential_label}"
            )
        )

    usage_lines = []
    for _, row in top_usage_df.head(10).iterrows():
        usage_lines.append(
            (
                f"- {row['ingredient_name']}: 최근 90일 "
                f"{format_ingredient_quantity(row['recent_used_quantity'], row['unit'])} 사용"
            )
        )

    return f"""
당신은 대학 베이킹 동아리의 재고 발주를 돕는 운영 조언자입니다.
아래 집계 데이터만 사용하여 간결한 한국어 발주 우선순위 안내를 작성하세요.
실제 구매를 실행하거나 재고 수량을 변경한다고 표현하지 마세요.

발주 검토 재료:
{chr(10).join(reorder_lines) if reorder_lines else "- 없음"}

최근 많이 사용한 재료:
{chr(10).join(usage_lines) if usage_lines else "- 사용 기록 없음"}

다음 내용을 짧은 불릿으로 포함하세요:
1. 가장 먼저 발주를 검토할 재료와 이유
2. 필수 재료 중 재고 확인이 필요한 항목
3. 최근 사용량을 고려한 실무적인 구매 순서
4. 과잉 구매를 피하기 위한 짧은 주의사항
""".strip()


def generate_reorder_priority(api_key, reorder_df, top_usage_df):
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=GEMINI_SUMMARY_MODEL,
        contents=build_reorder_priority_prompt(reorder_df, top_usage_df),
    )
    advice = (response.text or "").strip()
    if not advice:
        raise RuntimeError("Gemini returned an empty response.")
    return advice


inventory_df = load_inventory_usage_summary()
usage_history_df = load_recent_usage_history()

if inventory_df.empty:
    st.info("등록된 재료 정보가 없어 재고 사용 분석을 표시할 수 없습니다.")
else:
    numeric_columns = [
        "unit_price",
        "total_used_quantity",
        "usage_record_count",
        "recent_used_quantity",
        "usable_stock_quantity",
        "min_stock_quantity",
        "reorder_quantity",
        "threshold_shortage_quantity",
        "usable_stock_value",
    ]
    for column in numeric_columns:
        inventory_df[column] = pd.to_numeric(
            inventory_df[column],
            errors="coerce",
        ).fillna(0)

    used_ingredient_count = int(
        (inventory_df["usage_record_count"] > 0).sum()
    )
    total_usage_record_count = int(
        inventory_df["usage_record_count"].sum()
    )
    usable_stock_value = float(inventory_df["usable_stock_value"].sum())
    reorder_df = inventory_df[
        inventory_df["reorder_status"].isin(["발주 필요", "발주 검토"])
    ].copy()
    reorder_review_count = len(reorder_df)

    metric_col1, metric_col2, metric_col3, metric_col4 = st.columns(4)
    with metric_col1:
        st.metric("총 사용 재료 수", f"{used_ingredient_count}개")
    with metric_col2:
        st.metric("총 사용 기록 수", f"{total_usage_record_count}건")
    with metric_col3:
        st.metric("현재 사용 가능 재고 가치", f"{usable_stock_value:,.0f}원")
    with metric_col4:
        st.metric("발주 검토 필요 재료 수", f"{reorder_review_count}개")

    st.divider()
    render_section_header("재료별 사용량 요약")
    usage_summary_df = inventory_df[
        inventory_df["usage_record_count"] > 0
    ].copy()
    if usage_summary_df.empty:
        st.info("아직 stock_deduction_logs에 기록된 실제 사용 이력이 없습니다.")
    else:
        usage_summary_df = usage_summary_df.sort_values(
            ["total_used_quantity", "usage_record_count"],
            ascending=[False, False],
        )
        usage_display_df = usage_summary_df.rename(
            columns={
                "ingredient_name": "재료명",
                "category": "카테고리",
                "unit": "단위",
                "total_used_quantity": "누적 사용량",
                "usage_record_count": "사용 기록 수",
                "recent_used_quantity": "최근 90일 사용량",
                "latest_used_at": "최근 사용 일시",
                "usable_stock_quantity": "사용 가능 재고",
                "reorder_status": "발주 상태",
            }
        )
        st.dataframe(
            usage_display_df[
                [
                    "재료명",
                    "카테고리",
                    "누적 사용량",
                    "최근 90일 사용량",
                    "단위",
                    "사용 기록 수",
                    "최근 사용 일시",
                    "사용 가능 재고",
                    "발주 상태",
                ]
            ],
            use_container_width=True,
            hide_index=True,
            column_config={
                "누적 사용량": st.column_config.NumberColumn(format="%.2f"),
                "최근 90일 사용량": st.column_config.NumberColumn(format="%.2f"),
                "사용 가능 재고": st.column_config.NumberColumn(format="%.2f"),
                "사용 기록 수": st.column_config.NumberColumn(format="%d"),
                "최근 사용 일시": st.column_config.DatetimeColumn(
                    format="YYYY-MM-DD HH:mm"
                ),
            },
        )

    st.divider()
    render_section_header("최근 많이 사용한 재료 TOP 10")
    top_usage_df = inventory_df[
        inventory_df["recent_used_quantity"] > 0
    ].nlargest(10, "recent_used_quantity")
    if top_usage_df.empty:
        st.info("최근 90일 내 실제 재료 사용 기록이 없습니다.")
    else:
        top_usage_display_df = top_usage_df.rename(
            columns={
                "ingredient_name": "재료명",
                "category": "카테고리",
                "recent_used_quantity": "최근 90일 사용량",
                "total_used_quantity": "누적 사용량",
                "unit": "단위",
                "usable_stock_quantity": "사용 가능 재고",
            }
        )
        st.dataframe(
            top_usage_display_df[
                [
                    "재료명",
                    "카테고리",
                    "최근 90일 사용량",
                    "누적 사용량",
                    "사용 가능 재고",
                    "단위",
                ]
            ],
            use_container_width=True,
            hide_index=True,
            column_config={
                "최근 90일 사용량": st.column_config.NumberColumn(format="%.2f"),
                "누적 사용량": st.column_config.NumberColumn(format="%.2f"),
                "사용 가능 재고": st.column_config.NumberColumn(format="%.2f"),
            },
        )

    st.divider()
    render_section_header("발주 검토 재료")
    if reorder_df.empty:
        st.success("현재 기준으로 발주 검토가 필요한 재료가 없습니다.")
    else:
        reorder_priority = {"발주 필요": 0, "발주 검토": 1}
        reorder_df["reorder_priority"] = reorder_df["reorder_status"].map(
            reorder_priority
        )
        reorder_df = reorder_df.sort_values(
            ["reorder_priority", "is_essential", "recent_used_quantity"],
            ascending=[True, False, False],
        )
        reorder_display_df = reorder_df.copy()
        reorder_display_df["is_essential"] = reorder_display_df[
            "is_essential"
        ].map(lambda value: "필수" if bool(value) else "일반")
        reorder_display_df = reorder_display_df.rename(
            columns={
                "ingredient_name": "재료명",
                "category": "카테고리",
                "unit": "단위",
                "is_essential": "재료 구분",
                "usable_stock_quantity": "현재 사용 가능 재고",
                "min_stock_quantity": "최소 재고 기준",
                "reorder_quantity": "권장 발주 수량",
                "threshold_shortage_quantity": "부족 기준 수량",
                "recent_used_quantity": "최근 90일 사용량",
                "unit_price": "기준 단가",
                "reorder_status": "발주 상태",
            }
        )
        st.dataframe(
            reorder_display_df[
                [
                    "재료명",
                    "카테고리",
                    "재료 구분",
                    "현재 사용 가능 재고",
                    "최소 재고 기준",
                    "권장 발주 수량",
                    "부족 기준 수량",
                    "최근 90일 사용량",
                    "단위",
                    "기준 단가",
                    "발주 상태",
                ]
            ],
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
                "부족 기준 수량": st.column_config.NumberColumn(
                    format="%.2f"
                ),
                "최근 90일 사용량": st.column_config.NumberColumn(format="%.2f"),
                "기준 단가": st.column_config.NumberColumn(format="₩ %.0f"),
            },
        )

    st.divider()
    render_section_header("최근 재료 사용 이력")
    if usage_history_df.empty:
        st.info("표시할 재료 사용 이력이 없습니다.")
    else:
        history_display_df = usage_history_df.rename(
            columns={
                "created_at": "사용 일시",
                "session_title": "세션명",
                "session_date": "세션 날짜",
                "ingredient_name": "재료명",
                "category": "카테고리",
                "unit": "단위",
                "stock_batch_id": "재고 배치 ID",
                "deducted_quantity": "사용 수량",
                "estimated_used_cost": "예상 사용 비용",
            }
        )
        st.dataframe(
            history_display_df[
                [
                    "사용 일시",
                    "세션명",
                    "세션 날짜",
                    "재료명",
                    "카테고리",
                    "재고 배치 ID",
                    "사용 수량",
                    "단위",
                    "예상 사용 비용",
                ]
            ],
            use_container_width=True,
            hide_index=True,
            column_config={
                "사용 일시": st.column_config.DatetimeColumn(
                    format="YYYY-MM-DD HH:mm"
                ),
                "세션 날짜": st.column_config.DateColumn(format="YYYY-MM-DD"),
                "사용 수량": st.column_config.NumberColumn(format="%.2f"),
                "예상 사용 비용": st.column_config.NumberColumn(format="₩ %.0f"),
            },
        )

    st.divider()
    render_section_header("Gemini 발주 우선순위 조언")
    st.info(
        "버튼을 누를 때만 발주 검토 항목과 최근 사용량 요약을 Gemini에 전달합니다."
    )
    if st.button(
        "Gemini로 발주 우선순위 생성",
        type="primary",
        key="generate_inventory_reorder_priority",
    ):
        try:
            api_key = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
        except Exception:
            api_key = ""

        if not api_key:
            st.warning(
                "GEMINI_API_KEY가 설정되지 않아 발주 우선순위를 생성할 수 없습니다."
            )
        else:
            try:
                with st.spinner("Gemini가 발주 우선순위를 정리하고 있습니다."):
                    st.session_state["gemini_inventory_reorder_priority"] = (
                        generate_reorder_priority(
                            api_key,
                            reorder_df,
                            top_usage_df,
                        )
                    )
            except Exception as error:
                st.error(get_gemini_error_message(error, api_key))

    if st.session_state.get("gemini_inventory_reorder_priority"):
        st.markdown(st.session_state["gemini_inventory_reorder_priority"])
