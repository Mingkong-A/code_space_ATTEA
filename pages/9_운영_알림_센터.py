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
    page_title="ASBO Action Center",
    page_icon="!",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Action Center")
render_top_nav("Action Center")

render_page_header(
    "운영 알림 센터",
    "재고, 발주, 세션 준비와 최근 중요 거래를 한곳에서 확인하고 오늘의 운영 우선순위를 정리합니다.",
)

TRANSACTION_DATE_COLUMNS = (
    "created_at",
    "transaction_date",
    "date",
    "occurred_at",
)
STATUS_LABELS = {
    "planned": "예정",
    "completed": "완료",
    "cancelled": "취소",
}


def has_column(table_name, column_name):
    result_df = run_query(
        f"""
        SELECT EXISTS (
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = '{table_name}'
              AND column_name = '{column_name}'
        ) AS column_exists;
        """,
        f"{table_name}.{column_name} 컬럼을 확인하는 중 오류가 발생했습니다.",
    )
    if result_df.empty:
        return False
    return bool(result_df.loc[0, "column_exists"])


def get_transaction_date_column():
    candidates = ", ".join(
        f"'{column}'" for column in TRANSACTION_DATE_COLUMNS
    )
    priority = " ".join(
        f"WHEN '{column}' THEN {index}"
        for index, column in enumerate(
            TRANSACTION_DATE_COLUMNS,
            start=1,
        )
    )
    result_df = run_query(
        f"""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'transactions'
          AND column_name IN ({candidates})
        ORDER BY CASE column_name {priority} ELSE 99 END
        LIMIT 1;
        """,
        "거래 날짜 컬럼을 확인하는 중 오류가 발생했습니다.",
    )
    if result_df.empty:
        return None
    return str(result_df.loc[0, "column_name"])


def load_stock_alerts():
    return run_query(
        """
        SELECT
            batches.id AS stock_batch_id,
            ingredients.name AS ingredient_name,
            batches.expiration_date,
            batches.current_quantity,
            ingredients.unit,
            CASE
                WHEN batches.expiration_date < CURRENT_DATE
                    THEN '유통기한 지남'
                WHEN batches.expiration_date
                    <= CURRENT_DATE + INTERVAL '7 days'
                    THEN '유통기한 임박'
                ELSE '정상'
            END AS stock_status
        FROM stock_batches batches
        JOIN ingredient_master ingredients
            ON batches.ingredient_id = ingredients.id
        WHERE batches.current_quantity > 0
        ORDER BY
            CASE
                WHEN batches.expiration_date < CURRENT_DATE THEN 0
                WHEN batches.expiration_date
                    <= CURRENT_DATE + INTERVAL '7 days' THEN 1
                ELSE 2
            END,
            batches.expiration_date ASC,
            batches.id ASC;
        """,
        "재고 알림을 불러오는 중 오류가 발생했습니다.",
    )


def load_reorder_ingredients(has_is_essential):
    essential_expression = (
        "COALESCE(ingredients.is_essential, FALSE)"
        if has_is_essential
        else "FALSE"
    )
    return run_query(
        f"""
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
            ingredients.unit,
            {essential_expression} AS is_essential,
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
                WHEN COALESCE(stock.usable_quantity, 0) <= 0
                    THEN '사용 가능한 재고가 없어 발주 필요'
                ELSE '사용 가능한 재고가 최소 재고 기준보다 적어 발주 검토'
            END AS recommendation_reason,
            CASE
                WHEN COALESCE(stock.usable_quantity, 0) <= 0
                    THEN '발주 필요'
                ELSE '발주 검토'
            END AS reorder_status
        FROM ingredient_master ingredients
        LEFT JOIN usable_stock stock
            ON ingredients.id = stock.ingredient_id
        WHERE COALESCE(stock.usable_quantity, 0) <= 0
           OR COALESCE(stock.usable_quantity, 0)
                < COALESCE(ingredients.min_stock_quantity, 0)
        ORDER BY
            CASE
                WHEN COALESCE(stock.usable_quantity, 0) <= 0 THEN 0
                ELSE 1
            END,
            ingredients.name;
        """,
        "발주 필요 재료를 불러오는 중 오류가 발생했습니다.",
    )

def load_sessions_needing_action():
    return run_query(
        """
        WITH recipe_counts AS (
            SELECT
                session_id,
                COUNT(*) AS recipe_count
            FROM session_recipes
            GROUP BY session_id
        ),
        member_counts AS (
            SELECT
                session_id,
                COUNT(*) AS member_count
            FROM session_members
            GROUP BY session_id
        ),
        required_by_ingredient AS (
            SELECT
                session_recipes.session_id,
                recipe_ingredients.ingredient_id,
                SUM(
                    recipe_ingredients.required_quantity
                    * (
                        session_recipes.target_quantity::numeric
                        / NULLIF(recipes.base_unit_count, 0)
                    )
                ) AS required_quantity
            FROM session_recipes
            JOIN recipes
                ON session_recipes.recipe_id = recipes.id
            JOIN recipe_ingredients
                ON session_recipes.recipe_id = recipe_ingredients.recipe_id
            GROUP BY
                session_recipes.session_id,
                recipe_ingredients.ingredient_id
        ),
        usable_stock AS (
            SELECT
                ingredient_id,
                SUM(current_quantity) AS usable_quantity
            FROM stock_batches
            WHERE current_quantity > 0
              AND expiration_date >= CURRENT_DATE
            GROUP BY ingredient_id
        ),
        shortage_summary AS (
            SELECT
                required.session_id,
                COUNT(*) FILTER (
                    WHERE COALESCE(stock.usable_quantity, 0)
                        < required.required_quantity
                ) AS shortage_ingredient_count,
                COALESCE(
                    SUM(
                        GREATEST(
                            required.required_quantity
                            - COALESCE(stock.usable_quantity, 0),
                            0
                        ) * COALESCE(ingredients.unit_price, 0)
                    ),
                    0
                ) AS estimated_shortage_cost
            FROM required_by_ingredient required
            JOIN ingredient_master ingredients
                ON required.ingredient_id = ingredients.id
            LEFT JOIN usable_stock stock
                ON required.ingredient_id = stock.ingredient_id
            GROUP BY required.session_id
        ),
        session_summary AS (
            SELECT
                sessions.id AS session_id,
                sessions.title AS session_title,
                sessions.session_date,
                sessions.status,
                COALESCE(recipes.recipe_count, 0) AS recipe_count,
                COALESCE(members.member_count, 0) AS member_count,
                COALESCE(shortages.shortage_ingredient_count, 0)
                    AS shortage_ingredient_count,
                COALESCE(shortages.estimated_shortage_cost, 0)
                    AS estimated_shortage_cost
            FROM baking_sessions sessions
            LEFT JOIN recipe_counts recipes
                ON sessions.id = recipes.session_id
            LEFT JOIN member_counts members
                ON sessions.id = members.session_id
            LEFT JOIN shortage_summary shortages
                ON sessions.id = shortages.session_id
            WHERE sessions.status = 'planned'
        )
        SELECT
            session_id,
            session_title,
            session_date,
            status,
            recipe_count,
            member_count,
            shortage_ingredient_count,
            estimated_shortage_cost,
            CONCAT_WS(
                ', ',
                CASE
                    WHEN recipe_count <= 0 THEN '레시피 미등록'
                END,
                CASE
                    WHEN member_count <= 0 THEN '부원 배정 필요'
                END,
                CASE
                    WHEN shortage_ingredient_count > 0
                        THEN '재료 구매 필요'
                END
            ) AS action_reason
        FROM session_summary
        WHERE recipe_count <= 0
           OR member_count <= 0
           OR shortage_ingredient_count > 0
        ORDER BY session_date ASC, session_id ASC;
        """,
        "준비 확인이 필요한 세션을 불러오는 중 오류가 발생했습니다.",
    )


def load_recent_important_transactions(date_column):
    date_select = (
        f', "{date_column}" AS transaction_date'
        if date_column
        else ""
    )
    date_order = (
        f'"{date_column}" DESC, '
        if date_column
        else ""
    )
    return run_query(
        f"""
        SELECT
            type,
            amount,
            description
            {date_select}
        FROM transactions
        WHERE type IN ('expense', 'loss', '지출', '손실')
        ORDER BY {date_order}id DESC
        LIMIT 30;
        """,
        "최근 중요 거래를 불러오는 중 오류가 발생했습니다.",
    )


def build_action_center_prompt(
    metrics,
    stock_issue_df,
    reorder_df,
    session_action_df,
    transaction_df,
):
    stock_lines = [
        (
            f"- {row['ingredient_name']} / {row['stock_status']} / "
            f"배치 {int(row['stock_batch_id'])} / "
            f"{format_ingredient_quantity(row['current_quantity'], row['unit'])}"
        )
        for _, row in stock_issue_df.head(15).iterrows()
    ]
    reorder_lines = [
        (
            f"- {row['ingredient_name']} / {row['reorder_status']} / "
            f"사용 가능 {format_ingredient_quantity(row['usable_quantity'], row['unit'])} / "
            f"최소 기준 {format_ingredient_quantity(row['min_stock_quantity'], row['unit'])} / "
            f"권장 발주 {format_ingredient_quantity(row['reorder_quantity'], row['unit'])} / "
            f"{row['recommendation_reason']}"
        )
        for _, row in reorder_df.head(15).iterrows()
    ]
    session_lines = [
        (
            f"- {row['session_title']} / {row['session_date']} / "
            f"{row['action_reason']} / 부족 재료 "
            f"{int(row['shortage_ingredient_count'])}개 / "
            f"예상 구매 {float(row['estimated_shortage_cost']):,.0f}원"
        )
        for _, row in session_action_df.head(15).iterrows()
    ]
    transaction_lines = [
        (
            f"- {row['type']} / {float(row['amount']):,.0f}원 / "
            f"{row['description']}"
        )
        for _, row in transaction_df.head(10).iterrows()
    ]

    return f"""
당신은 대학 베이킹 동아리 ASBO의 운영 관리 조언자입니다.
아래 운영 알림 요약만 사용하여 오늘 처리할 우선순위를 간결한 한국어로 작성하세요.
구매, 폐기, 재고 차감이 이미 실행되었다고 표현하지 마세요.

오늘의 지표:
- 유통기한 지난 재고: {metrics['expired_stock_count']}건
- 7일 이내 유통기한 임박 재고: {metrics['expiring_stock_count']}건
- 발주 필요 또는 검토 재료: {metrics['reorder_count']}개
- 준비 확인 필요 세션: {metrics['session_action_count']}건

주의 재고:
{chr(10).join(stock_lines) if stock_lines else "- 없음"}

발주 필요 재료:
{chr(10).join(reorder_lines) if reorder_lines else "- 없음"}

준비 확인 필요 세션:
{chr(10).join(session_lines) if session_lines else "- 없음"}

최근 중요 거래:
{chr(10).join(transaction_lines) if transaction_lines else "- 없음"}

다음 내용을 짧은 제목과 불릿으로 포함하세요:
1. 가장 먼저 처리할 일
2. 주의가 필요한 재고
3. 준비가 필요한 세션
4. 먼저 구매를 검토할 재료
""".strip()


def generate_action_priority(api_key, prompt):
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=GEMINI_SUMMARY_MODEL,
        contents=prompt,
    )
    advice = (response.text or "").strip()
    if not advice:
        raise RuntimeError("Gemini returned an empty response.")
    return advice


essential_column_exists = has_column(
    "ingredient_master",
    "is_essential",
)
transaction_date_column = get_transaction_date_column()

stock_alert_df = load_stock_alerts()
reorder_df = load_reorder_ingredients(essential_column_exists)
session_action_df = load_sessions_needing_action()
transaction_df = load_recent_important_transactions(
    transaction_date_column
)

expired_stock_count = (
    int((stock_alert_df["stock_status"] == "유통기한 지남").sum())
    if not stock_alert_df.empty
    else 0
)
expiring_stock_count = (
    int((stock_alert_df["stock_status"] == "유통기한 임박").sum())
    if not stock_alert_df.empty
    else 0
)
reorder_count = len(reorder_df)
session_action_count = len(session_action_df)

metrics = {
    "expired_stock_count": expired_stock_count,
    "expiring_stock_count": expiring_stock_count,
    "reorder_count": reorder_count,
    "session_action_count": session_action_count,
}

render_section_header("오늘의 관리 요약")
metric_columns = st.columns(4)
with metric_columns[0]:
    st.metric("유통기한 지난 재고 수", f"{expired_stock_count}건")
with metric_columns[1]:
    st.metric(
        "7일 이내 유통기한 임박 재고 수",
        f"{expiring_stock_count}건",
    )
with metric_columns[2]:
    st.metric("발주 필요 재료 수", f"{reorder_count}개")
with metric_columns[3]:
    st.metric("준비 확인 필요 세션 수", f"{session_action_count}건")

has_immediate_issue = any(
    [
        expired_stock_count > 0,
        expiring_stock_count > 0,
        reorder_count > 0,
        session_action_count > 0,
    ]
)
if not has_immediate_issue:
    st.success("현재 즉시 처리해야 할 주요 운영 이슈가 없습니다.")

st.divider()
render_section_header("재고 알림")
if stock_alert_df.empty:
    st.info("현재 수량이 남아 있는 재고 배치가 없습니다.")
else:
    stock_display_df = stock_alert_df.rename(
        columns={
            "ingredient_name": "재료명",
            "stock_batch_id": "재고 배치 ID",
            "expiration_date": "유통기한",
            "current_quantity": "현재 수량",
            "unit": "단위",
            "stock_status": "상태",
        }
    )
    st.dataframe(
        stock_display_df[
            [
                "재료명",
                "재고 배치 ID",
                "유통기한",
                "현재 수량",
                "단위",
                "상태",
            ]
        ],
        use_container_width=True,
        hide_index=True,
        column_config={
            "재고 배치 ID": st.column_config.NumberColumn(format="%d"),
            "유통기한": st.column_config.DateColumn(format="YYYY-MM-DD"),
            "현재 수량": st.column_config.NumberColumn(format="%.2f"),
        },
    )

st.divider()
render_section_header("발주 필요 재료")
if reorder_df.empty:
    st.success("현재 기준으로 발주가 필요하거나 검토가 필요한 재료가 없습니다.")
else:
    reorder_display_df = reorder_df.copy()
    reorder_display_df["is_essential"] = reorder_display_df[
        "is_essential"
    ].map(lambda value: "필수" if bool(value) else "일반")
    reorder_display_df = reorder_display_df.rename(
        columns={
            "ingredient_name": "재료명",
            "usable_quantity": "현재 사용 가능 재고",
            "min_stock_quantity": "최소 재고 기준",
            "reorder_quantity": "권장 발주 수량",
            "threshold_shortage_quantity": "부족 기준 수량",
            "unit": "단위",
            "is_essential": "필수 재료 여부",
            "recommendation_reason": "추천 사유",
            "reorder_status": "발주 상태",
        }
    )
    st.dataframe(
        reorder_display_df[
            [
                "재료명",
                "현재 사용 가능 재고",
                "최소 재고 기준",
                "권장 발주 수량",
                "부족 기준 수량",
                "단위",
                "필수 재료 여부",
                "발주 상태",
                "추천 사유",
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
        },
    )

st.divider()
render_section_header("준비 확인 필요 세션")
if session_action_df.empty:
    st.success("현재 준비 확인이 필요한 예정 세션이 없습니다.")
else:
    session_display_df = session_action_df.copy()
    session_display_df["status"] = session_display_df["status"].map(
        lambda value: STATUS_LABELS.get(value, value)
    )
    session_display_df = session_display_df.rename(
        columns={
            "session_title": "세션명",
            "session_date": "세션 날짜",
            "status": "상태",
            "recipe_count": "레시피 수",
            "member_count": "참여 부원 수",
            "shortage_ingredient_count": "부족 재료 수",
            "estimated_shortage_cost": "예상 추가 구매 비용",
            "action_reason": "조치 필요 사유",
        }
    )
    st.dataframe(
        session_display_df[
            [
                "세션명",
                "세션 날짜",
                "상태",
                "레시피 수",
                "참여 부원 수",
                "부족 재료 수",
                "예상 추가 구매 비용",
                "조치 필요 사유",
            ]
        ],
        use_container_width=True,
        hide_index=True,
        column_config={
            "세션 날짜": st.column_config.DateColumn(format="YYYY-MM-DD"),
            "레시피 수": st.column_config.NumberColumn(format="%d"),
            "참여 부원 수": st.column_config.NumberColumn(format="%d"),
            "부족 재료 수": st.column_config.NumberColumn(format="%d"),
            "예상 추가 구매 비용": st.column_config.NumberColumn(
                format="₩ %.0f"
            ),
        },
    )

st.divider()
render_section_header("최근 중요 거래")
if transaction_df.empty:
    st.info("표시할 최근 지출 또는 손실 거래가 없습니다.")
else:
    transaction_display_df = transaction_df.rename(
        columns={
            "type": "거래 유형",
            "amount": "금액",
            "description": "설명",
            "transaction_date": "거래 일시",
        }
    )
    transaction_columns = ["거래 유형", "금액", "설명"]
    if transaction_date_column:
        transaction_columns.append("거래 일시")
    st.dataframe(
        transaction_display_df[transaction_columns],
        use_container_width=True,
        hide_index=True,
        column_config={
            "금액": st.column_config.NumberColumn(format="₩ %.0f"),
            "거래 일시": st.column_config.DatetimeColumn(
                format="YYYY-MM-DD HH:mm"
            ),
        },
    )
    if not transaction_date_column:
        st.info(
            "transactions에 날짜 컬럼이 없어 최근 등록 순서로 거래를 표시합니다."
        )

st.divider()
render_section_header("Gemini 오늘의 운영 우선순위")
st.info(
    "버튼을 누를 때만 운영 알림 센터의 요약 정보가 Gemini에 전달됩니다."
)
gemini_state_key = "gemini_action_center_priority"
if st.button(
    "Gemini로 오늘의 운영 우선순위 생성",
    type="primary",
    key="generate_action_center_priority",
):
    try:
        api_key = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
    except Exception:
        api_key = ""

    if not api_key:
        st.warning(
            "GEMINI_API_KEY가 설정되지 않아 운영 우선순위를 생성할 수 없습니다."
        )
    else:
        stock_issue_df = stock_alert_df[
            stock_alert_df["stock_status"].isin(
                ["유통기한 지남", "유통기한 임박"]
            )
        ].copy()
        prompt = build_action_center_prompt(
            metrics,
            stock_issue_df,
            reorder_df,
            session_action_df,
            transaction_df,
        )
        try:
            with st.spinner("Gemini가 오늘의 운영 우선순위를 정리하고 있습니다."):
                st.session_state[gemini_state_key] = (
                    generate_action_priority(api_key, prompt)
                )
        except Exception as error:
            st.error(get_gemini_error_message(error, api_key))

if st.session_state.get(gemini_state_key):
    st.markdown(st.session_state[gemini_state_key])
