import _asbo_bootstrap  # noqa: F401  (puts src/ on sys.path)
import pandas as pd
import streamlit as st

from asbo.core.database import run_query
from asbo.core.auth import require_login
from asbo.ui.layout import render_page_header, render_section_header
from asbo.ui.navigation import render_grouped_sidebar_nav, render_top_nav
from asbo.ui.styles import apply_global_style


st.set_page_config(
    page_title="ASBO 데이터 품질 점검",
    page_icon="✅",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Data Quality")
render_top_nav("Data Quality")

render_page_header(
    "데이터 품질 점검 센터",
    "누락되거나 일관성이 낮은 데이터를 읽기 전용으로 점검해 운영·원가·재고 분석의 신뢰도를 확인합니다.",
)

CHECK_RULE_COUNT = 22
SEVERITY_ORDER = {
    "긴급": 0,
    "경고": 1,
    "확인": 2,
}


def load_data_quality_issues():
    return run_query(
        """
        SELECT *
        FROM (
            SELECT
                'ingredient_unit_price' AS issue_code,
                '재료' AS issue_category,
                '경고' AS severity,
                '기준 단가가 없거나 0입니다.' AS issue_content,
                CONCAT(
                    '재료 ID ', id,
                    ' / ', COALESCE(name, '(이름 없음)')
                ) AS related_data,
                '정확한 원가 분석과 구매 계획을 위해 기준 단가를 등록하세요.'
                    AS recommended_action
            FROM ingredient_master
            WHERE unit_price IS NULL OR unit_price = 0

            UNION ALL

            SELECT
                'ingredient_unit',
                '재료',
                '확인',
                '단위가 비어 있습니다.',
                CONCAT(
                    '재료 ID ', id,
                    ' / ', COALESCE(name, '(이름 없음)')
                ),
                '재고와 레시피 수량을 해석할 수 있도록 단위를 입력하세요.'
            FROM ingredient_master
            WHERE unit IS NULL OR BTRIM(unit) = ''

            UNION ALL

            SELECT
                'ingredient_category',
                '재료',
                '확인',
                '카테고리가 비어 있습니다.',
                CONCAT(
                    '재료 ID ', id,
                    ' / ', COALESCE(name, '(이름 없음)')
                ),
                '검색과 분석 분류를 위해 카테고리를 지정하세요.'
            FROM ingredient_master
            WHERE category IS NULL OR BTRIM(category) = ''

            UNION ALL

            SELECT
                'ingredient_min_stock',
                '재료',
                '확인',
                '최소 재고 기준이 NULL입니다.',
                CONCAT(
                    '재료 ID ', id,
                    ' / ', COALESCE(name, '(이름 없음)')
                ),
                '발주 검토 기준을 명확히 하려면 최소 재고 기준을 등록하세요.'
            FROM ingredient_master
            WHERE min_stock_quantity IS NULL

            UNION ALL

            SELECT
                'ingredient_reorder_quantity',
                '재료',
                '확인',
                '권장 발주 수량이 NULL입니다.',
                CONCAT(
                    '재료 ID ', id,
                    ' / ', COALESCE(name, '(이름 없음)')
                ),
                '구매 계획의 제안 수량을 위해 권장 발주 수량을 등록하세요.'
            FROM ingredient_master
            WHERE reorder_quantity IS NULL

            UNION ALL

            SELECT
                'stock_negative_quantity',
                '재고',
                '긴급',
                '현재 재고 수량이 음수입니다.',
                CONCAT(
                    '배치 ID ', batches.id,
                    ' / 재료 ID ', batches.ingredient_id,
                    ' / 수량 ', batches.current_quantity
                ),
                '재고 차감·조정 이력을 확인하고 실제 수량과 일치하도록 수정하세요.'
            FROM stock_batches batches
            WHERE batches.current_quantity < 0

            UNION ALL

            SELECT
                'stock_zero_quantity',
                '재고',
                '확인',
                '현재 재고 수량이 0입니다.',
                CONCAT(
                    '배치 ID ', batches.id,
                    ' / 재료 ID ', batches.ingredient_id
                ),
                '사용 완료된 배치인지 확인하고 운영상 필요한 정리를 검토하세요.'
            FROM stock_batches batches
            WHERE batches.current_quantity = 0

            UNION ALL

            SELECT
                'stock_missing_expiration',
                '재고',
                '경고',
                '유통기한이 등록되지 않았습니다.',
                CONCAT(
                    '배치 ID ', batches.id,
                    ' / 재료 ID ', batches.ingredient_id
                ),
                '사용 가능 재고와 FEFO 판단을 위해 유통기한을 입력하세요.'
            FROM stock_batches batches
            WHERE batches.expiration_date IS NULL

            UNION ALL

            SELECT
                'stock_expired',
                '재고',
                '경고',
                '유통기한이 지난 재고가 남아 있습니다.',
                CONCAT(
                    '배치 ID ', batches.id,
                    ' / ', COALESCE(ingredients.name, '재료 정보 없음'),
                    ' / 유통기한 ', batches.expiration_date,
                    ' / 수량 ', batches.current_quantity
                ),
                '사용하지 않도록 확인하고 재고 폐기 및 조정 기능을 검토하세요.'
            FROM stock_batches batches
            LEFT JOIN ingredient_master ingredients
                ON batches.ingredient_id = ingredients.id
            WHERE batches.expiration_date < CURRENT_DATE
              AND batches.current_quantity > 0

            UNION ALL

            SELECT
                'stock_missing_ingredient',
                '재고',
                '긴급',
                '연결된 재료 마스터를 찾을 수 없습니다.',
                CONCAT(
                    '배치 ID ', batches.id,
                    ' / 재료 ID ', batches.ingredient_id
                ),
                '재료 참조 관계와 원본 데이터를 확인하세요.'
            FROM stock_batches batches
            LEFT JOIN ingredient_master ingredients
                ON batches.ingredient_id = ingredients.id
            WHERE ingredients.id IS NULL

            UNION ALL

            SELECT
                'recipe_without_ingredients',
                '레시피',
                '경고',
                '필요 재료가 등록되지 않은 레시피입니다.',
                CONCAT(
                    '레시피 ID ', recipes.id,
                    ' / ', COALESCE(recipes.name, '(이름 없음)')
                ),
                '레시피 상세에서 필요 재료와 수량을 등록하세요.'
            FROM recipes
            LEFT JOIN recipe_ingredients
                ON recipes.id = recipe_ingredients.recipe_id
            WHERE recipe_ingredients.recipe_id IS NULL

            UNION ALL

            SELECT
                'recipe_ingredient_missing_ingredient',
                '레시피',
                '긴급',
                '레시피 필요 재료가 재료 마스터와 연결되지 않습니다.',
                CONCAT(
                    '레시피 재료 ID ', recipe_ingredients.id,
                    ' / 재료 ID ', recipe_ingredients.ingredient_id
                ),
                '레시피 재료의 ingredient_id 참조를 확인하세요.'
            FROM recipe_ingredients
            LEFT JOIN ingredient_master ingredients
                ON recipe_ingredients.ingredient_id = ingredients.id
            WHERE ingredients.id IS NULL

            UNION ALL

            SELECT
                'recipe_ingredient_invalid_quantity',
                '레시피',
                '경고',
                '필요 재료 수량이 0 이하입니다.',
                CONCAT(
                    '레시피 재료 ID ', recipe_ingredients.id,
                    ' / 레시피 ID ', recipe_ingredients.recipe_id,
                    ' / 수량 ', recipe_ingredients.required_quantity
                ),
                '필요 수량을 0보다 큰 값으로 수정하세요.'
            FROM recipe_ingredients
            WHERE recipe_ingredients.required_quantity <= 0

            UNION ALL

            SELECT
                'recipe_invalid_base_count',
                '레시피',
                '긴급',
                '기준 생산량이 0 이하입니다.',
                CONCAT(
                    '레시피 ID ', recipes.id,
                    ' / ', COALESCE(recipes.name, '(이름 없음)'),
                    ' / 기준 생산량 ', recipes.base_unit_count
                ),
                '원가와 세션 필요량 계산을 위해 기준 생산량을 0보다 크게 수정하세요.'
            FROM recipes
            WHERE recipes.base_unit_count <= 0

            UNION ALL

            SELECT
                'planned_session_without_recipes',
                '세션',
                '경고',
                '예정 세션에 레시피가 등록되지 않았습니다.',
                CONCAT(
                    '세션 ID ', sessions.id,
                    ' / ', COALESCE(sessions.title, '(제목 없음)'),
                    ' / ', sessions.session_date
                ),
                '세션 상세에서 진행할 레시피를 등록하세요.'
            FROM baking_sessions sessions
            LEFT JOIN session_recipes
                ON sessions.id = session_recipes.session_id
            WHERE sessions.status = 'planned'
            GROUP BY
                sessions.id,
                sessions.title,
                sessions.session_date
            HAVING COUNT(session_recipes.recipe_id) = 0

            UNION ALL

            SELECT
                'planned_session_without_members',
                '세션',
                '경고',
                '예정 세션에 참여 부원이 배정되지 않았습니다.',
                CONCAT(
                    '세션 ID ', sessions.id,
                    ' / ', COALESCE(sessions.title, '(제목 없음)'),
                    ' / ', sessions.session_date
                ),
                '세션 상세에서 참여 부원과 역할을 배정하세요.'
            FROM baking_sessions sessions
            LEFT JOIN session_members
                ON sessions.id = session_members.session_id
            WHERE sessions.status = 'planned'
            GROUP BY
                sessions.id,
                sessions.title,
                sessions.session_date
            HAVING COUNT(session_members.member_id) = 0

            UNION ALL

            SELECT
                'completed_session_without_logs',
                '세션',
                '긴급',
                '완료 세션에 재고 차감 이력이 없습니다.',
                CONCAT(
                    '세션 ID ', sessions.id,
                    ' / ', COALESCE(sessions.title, '(제목 없음)'),
                    ' / ', sessions.session_date
                ),
                '실제 재고 차감 여부와 세션 완료 처리 과정을 확인하세요.'
            FROM baking_sessions sessions
            LEFT JOIN stock_deduction_logs logs
                ON sessions.id = logs.session_id
            WHERE sessions.status = 'completed'
            GROUP BY
                sessions.id,
                sessions.title,
                sessions.session_date
            HAVING COUNT(logs.id) = 0

            UNION ALL

            SELECT
                'session_recipe_invalid_target',
                '세션',
                '경고',
                '세션 레시피 목표 생산량이 0 이하입니다.',
                CONCAT(
                    '세션 ID ', session_recipes.session_id,
                    ' / 레시피 ID ', session_recipes.recipe_id,
                    ' / 목표 수량 ', session_recipes.target_quantity
                ),
                '세션 상세에서 목표 생산량을 0보다 큰 값으로 수정하세요.'
            FROM session_recipes
            WHERE session_recipes.target_quantity <= 0

            UNION ALL

            SELECT
                'session_missing_memo',
                '세션',
                '확인',
                '세션 메모가 비어 있습니다.',
                CONCAT(
                    '세션 ID ', sessions.id,
                    ' / ', COALESCE(sessions.title, '(제목 없음)'),
                    ' / ', sessions.session_date
                ),
                '준비 사항이나 운영 특이사항이 있다면 메모를 입력하세요.'
            FROM baking_sessions sessions
            WHERE sessions.memo IS NULL OR BTRIM(sessions.memo) = ''

            UNION ALL

            SELECT
                'transaction_invalid_amount',
                '거래',
                '경고',
                '거래 금액이 0 이하입니다.',
                CONCAT(
                    '거래 ID ', transactions.id,
                    ' / 금액 ', transactions.amount
                ),
                '거래 금액과 입력 목적을 확인하세요.'
            FROM transactions
            WHERE transactions.amount <= 0

            UNION ALL

            SELECT
                'transaction_empty_description',
                '거래',
                '확인',
                '거래 설명이 비어 있습니다.',
                CONCAT(
                    '거래 ID ', transactions.id,
                    ' / 유형 ', COALESCE(transactions.type, '(없음)')
                ),
                '거래 목적을 추적할 수 있도록 설명을 입력하세요.'
            FROM transactions
            WHERE transactions.description IS NULL
               OR BTRIM(transactions.description) = ''

            UNION ALL

            SELECT
                'transaction_missing_type',
                '거래',
                '경고',
                '거래 유형이 비어 있습니다.',
                CONCAT('거래 ID ', transactions.id),
                '수입, 지출 또는 손실 등 올바른 거래 유형을 확인하세요.'
            FROM transactions
            WHERE transactions.type IS NULL
               OR BTRIM(transactions.type) = ''
        ) issues
        ORDER BY
            CASE severity
                WHEN '긴급' THEN 0
                WHEN '경고' THEN 1
                ELSE 2
            END,
            issue_category,
            issue_code,
            related_data;
        """,
        "데이터 품질 점검 중 오류가 발생했습니다.", ttl=90)


def dataframe_to_csv(dataframe):
    return dataframe.to_csv(index=False).encode("utf-8-sig")


def render_recommendation_summary(issue_df):
    render_section_header("권장 조치 요약")

    if issue_df.empty:
        st.success("현재 주요 데이터 품질 문제가 발견되지 않았습니다.")
        return

    issue_codes = set(issue_df["issue_code"].tolist())

    if "ingredient_unit_price" in issue_codes:
        st.warning(
            "단가가 없는 재료는 원가 분석과 구매 계획 정확도를 낮춥니다. "
            "재료·재고 관리에서 기준 단가를 우선 확인하세요."
        )
    if {
        "recipe_without_ingredients",
        "recipe_ingredient_missing_ingredient",
        "recipe_ingredient_invalid_quantity",
    } & issue_codes:
        st.warning(
            "필요 재료가 없거나 연결이 잘못된 레시피는 세션 준비율과 원가 계산에서 "
            "정확하게 반영되지 않을 수 있습니다."
        )
    if "recipe_invalid_base_count" in issue_codes:
        st.error(
            "기준 생산량이 0 이하인 레시피는 필요 재료 배율과 1개당 원가를 계산할 수 없습니다."
        )
    if "completed_session_without_logs" in issue_codes:
        st.error(
            "완료 세션에 차감 로그가 없으면 실제 재고 사용 내역과 완료 처리 과정을 확인해야 합니다."
        )
    if {
        "stock_negative_quantity",
        "stock_expired",
        "stock_missing_expiration",
        "stock_missing_ingredient",
    } & issue_codes:
        st.warning(
            "재고 수량·유통기한·재료 연결 문제는 사용 가능 재고와 FEFO 판단에 직접 영향을 줍니다."
        )
    if {
        "planned_session_without_recipes",
        "planned_session_without_members",
    } & issue_codes:
        st.info(
            "예정 세션의 레시피와 참여 부원을 미리 등록하면 준비 상태 보드의 정확도가 높아집니다."
        )
    if {
        "transaction_invalid_amount",
        "transaction_empty_description",
        "transaction_missing_type",
    } & issue_codes:
        st.info(
            "거래 금액, 유형, 설명을 보완하면 예산 및 월간 지출 분석을 더 정확하게 확인할 수 있습니다."
        )


issue_df = load_data_quality_issues()

if issue_df.empty:
    issue_df = pd.DataFrame(
        columns=[
            "issue_code",
            "issue_category",
            "severity",
            "issue_content",
            "related_data",
            "recommended_action",
        ]
    )

problem_count = len(issue_df)
urgent_count = int((issue_df["severity"] == "긴급").sum())
warning_count = int((issue_df["severity"] == "경고").sum())

render_section_header("점검 요약")
metric_columns = st.columns(4)
with metric_columns[0]:
    st.metric("점검 항목 수", f"{CHECK_RULE_COUNT}개")
with metric_columns[1]:
    st.metric("발견된 문제 수", f"{problem_count}건")
with metric_columns[2]:
    st.metric("긴급 확인 필요 수", f"{urgent_count}건")
with metric_columns[3]:
    st.metric("경고 항목 수", f"{warning_count}건")

if problem_count == 0:
    st.success("현재 주요 데이터 품질 문제가 발견되지 않았습니다.")

st.divider()
render_section_header("데이터 품질 문제 목록")

severity_filter_col, category_filter_col = st.columns(2)
with severity_filter_col:
    selected_severity = st.selectbox(
        "심각도 필터",
        options=["전체", "긴급", "경고", "확인"],
    )
with category_filter_col:
    category_options = sorted(
        issue_df["issue_category"].dropna().unique().tolist()
    )
    selected_categories = st.multiselect(
        "구분 필터",
        options=category_options,
        default=category_options,
    )

filtered_issue_df = issue_df.copy()
if selected_severity != "전체":
    filtered_issue_df = filtered_issue_df[
        filtered_issue_df["severity"] == selected_severity
    ].copy()

if category_options:
    if selected_categories:
        filtered_issue_df = filtered_issue_df[
            filtered_issue_df["issue_category"].isin(
                selected_categories
            )
        ].copy()
    else:
        filtered_issue_df = filtered_issue_df.iloc[0:0].copy()

filtered_issue_df["severity_order"] = filtered_issue_df[
    "severity"
].map(SEVERITY_ORDER).fillna(99)
filtered_issue_df = filtered_issue_df.sort_values(
    ["severity_order", "issue_category", "issue_code"]
)

if filtered_issue_df.empty:
    st.info("선택한 조건에 해당하는 데이터 품질 문제가 없습니다.")
else:
    display_df = filtered_issue_df.rename(
        columns={
            "issue_category": "구분",
            "severity": "심각도",
            "issue_content": "문제 내용",
            "related_data": "관련 데이터",
            "recommended_action": "권장 조치",
        }
    )
    export_columns = [
        "구분",
        "심각도",
        "문제 내용",
        "관련 데이터",
        "권장 조치",
    ]
    st.dataframe(
        display_df[export_columns],
        use_container_width=True,
        hide_index=True,
    )
    st.download_button(
        "데이터 품질 문제 CSV 다운로드",
        data=dataframe_to_csv(display_df[export_columns]),
        file_name="asbo_data_quality_issues.csv",
        mime="text/csv",
        key="download_data_quality_issues",
    )

st.divider()
render_recommendation_summary(issue_df)
