from datetime import date

import pandas as pd
import streamlit as st
from sqlalchemy import text

from db_utils import get_connection, run_query
from ui_style import (
    apply_custom_style,
    danger_notice,
    page_header,
    render_top_nav,
    section_title,
)


st.set_page_config(
    page_title="ASBO Ingredients",
    page_icon="🥣",
    layout="wide"
)

apply_custom_style()
render_top_nav("Ingredients")

page_header(
    "재료 및 재고 관리",
    "재료 마스터와 재고 배치, 유통기한과 현재 수량을 한곳에서 관리합니다."
)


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
            im.unit_price,
            sb.expiration_date,
            sb.current_quantity,
            CASE
                WHEN sb.expiration_date < CURRENT_DATE THEN '유통기한 지남'
                WHEN sb.expiration_date BETWEEN CURRENT_DATE AND CURRENT_DATE + INTERVAL '7 days' THEN '임박'
                ELSE '정상'
            END AS expiration_status,
            CASE
                WHEN sb.current_quantity <= 0 THEN '재고 없음'
                WHEN sb.current_quantity <= 5 THEN '재고 부족'
                ELSE '재고 충분'
            END AS stock_status,
            COALESCE(sb.current_quantity * im.unit_price, 0) AS estimated_stock_value
        FROM stock_batches sb
        LEFT JOIN ingredient_master im
            ON sb.ingredient_id = im.id
        ORDER BY sb.expiration_date ASC, im.name ASC;
    """

    return run_query(
        query,
        "재고 배치 데이터를 불러오는 중 오류가 발생했습니다."
    )


def load_stock_deduction_history():
    query = """
        SELECT
            logs.session_id,
            sessions.title AS session_title,
            sessions.session_date,
            logs.ingredient_id,
            im.name AS ingredient_name,
            logs.stock_batch_id,
            sb.expiration_date,
            logs.deducted_quantity,
            logs.created_at
        FROM stock_deduction_logs logs
        JOIN baking_sessions sessions
            ON logs.session_id = sessions.id
        JOIN ingredient_master im
            ON logs.ingredient_id = im.id
        JOIN stock_batches sb
            ON logs.stock_batch_id = sb.id
        ORDER BY logs.created_at DESC, logs.id DESC
        LIMIT 500;
    """

    return run_query(
        query,
        "전체 재고 차감 이력을 불러오는 중 오류가 발생했습니다.",
    )


def add_stock_batch(ingredient_id, expiration_date, current_quantity):
    query = text("""
        INSERT INTO stock_batches (
            ingredient_id,
            expiration_date,
            current_quantity
        )
        VALUES (
            :ingredient_id,
            :expiration_date,
            :current_quantity
        );
    """)

    try:
        conn = get_connection()

        with conn.session as session:
            session.execute(
                query,
                {
                    "ingredient_id": ingredient_id,
                    "expiration_date": expiration_date,
                    "current_quantity": current_quantity
                }
            )
            session.commit()

        return True

    except Exception:
        st.error("재고 배치 정보를 등록하는 중 오류가 발생했습니다. 입력값과 DB 연결 상태를 확인해 주세요.")
        return False

def register_ingredient_purchase(
    ingredient_id,
    ingredient_name,
    unit,
    purchased_quantity,
    expiration_date,
    total_purchase_cost,
    memo,
):
    stock_query = text("""
        INSERT INTO stock_batches (
            ingredient_id,
            expiration_date,
            current_quantity
        )
        VALUES (
            :ingredient_id,
            :expiration_date,
            :current_quantity
        );
    """)
    transaction_query = text("""
        INSERT INTO transactions (
            type,
            amount,
            description
        )
        VALUES (
            'expense',
            :amount,
            :description
        );
    """)

    description = (
        f"재료 구매: {ingredient_name} / "
        f"수량 {purchased_quantity:.2f}{unit} / "
        f"유통기한 {expiration_date.isoformat()}"
    )
    if memo.strip():
        description = f"{description} / 메모: {memo.strip()}"

    try:
        conn = get_connection()

        with conn.session as session:
            try:
                session.execute(
                    stock_query,
                    {
                        "ingredient_id": ingredient_id,
                        "expiration_date": expiration_date,
                        "current_quantity": purchased_quantity,
                    },
                )
                session.execute(
                    transaction_query,
                    {
                        "amount": total_purchase_cost,
                        "description": description,
                    },
                )
                session.commit()
            except Exception:
                session.rollback()
                raise

        return True

    except Exception:
        st.error(
            "재료 구매 등록 중 오류가 발생했습니다. "
            "재고와 지출 내역은 모두 저장되지 않았습니다."
        )
        return False


def update_stock_batch(stock_id, expiration_date, current_quantity):
    query = text("""
        UPDATE stock_batches
        SET
            expiration_date = :expiration_date,
            current_quantity = :current_quantity
        WHERE id = :stock_id;
    """)

    try:
        conn = get_connection()

        with conn.session as session:
            session.execute(
                query,
                {
                    "stock_id": stock_id,
                    "expiration_date": expiration_date,
                    "current_quantity": current_quantity
                }
            )
            session.commit()

        return True

    except Exception:
        st.error("재고 배치 정보를 수정하는 중 오류가 발생했습니다. 입력값과 DB 연결 상태를 확인해 주세요.")
        return False

def delete_stock_batch(stock_id):
    query = text("""
        DELETE FROM stock_batches
        WHERE id = :stock_id;
    """)

    try:
        conn = get_connection()

        with conn.session as session:
            session.execute(
                query,
                {
                    "stock_id": stock_id
                }
            )
            session.commit()

        return True

    except Exception:
        st.error("재고 배치 정보를 삭제하는 중 오류가 발생했습니다. DB 연결 상태를 확인해 주세요.")
        return False

if "purchase_registration_success" in st.session_state:
    st.success(st.session_state.pop("purchase_registration_success"))

if "stock_add_success" in st.session_state:
    st.success(st.session_state["stock_add_success"])
    del st.session_state["stock_add_success"]

if "stock_update_success" in st.session_state:
    st.success(st.session_state["stock_update_success"])
    del st.session_state["stock_update_success"]

if "stock_delete_success" in st.session_state:
    st.success(st.session_state["stock_delete_success"])
    del st.session_state["stock_delete_success"]

ingredient_raw_df = load_ingredient_master()
stock_raw_df = load_stock_batches()

section_title("재료 구매 등록")
st.info(
    "새로 구매한 재료를 재고에 추가하고 동일한 금액을 지출 거래로 기록합니다."
)

if ingredient_raw_df.empty:
    st.info("구매를 등록하려면 먼저 재료 마스터 데이터가 필요합니다.")
else:
    purchase_ingredient_label_map = {
        row["id"]: f"{row['name']} ({row['unit']})"
        for _, row in ingredient_raw_df.iterrows()
    }
    selected_purchase_ingredient_id = st.selectbox(
        "구매 재료 선택",
        options=list(purchase_ingredient_label_map.keys()),
        format_func=lambda ingredient_id: (
            purchase_ingredient_label_map[ingredient_id]
        ),
        key="purchase_ingredient_selectbox",
    )
    selected_purchase_ingredient = ingredient_raw_df[
        ingredient_raw_df["id"] == selected_purchase_ingredient_id
    ].iloc[0]

    purchase_col1, purchase_col2 = st.columns(2)

    with purchase_col1:
        purchased_quantity = st.number_input(
            f"구매 수량 ({selected_purchase_ingredient['unit']})",
            min_value=0.01,
            value=1.0,
            step=1.0,
            key="purchased_quantity",
        )
        purchase_expiration_date = st.date_input(
            "구매 재료 유통기한",
            value=date.today(),
            key="purchase_expiration_date",
        )

    with purchase_col2:
        purchase_cost_input_type = st.radio(
            "구매 비용 입력 방식",
            options=["단가 입력", "총 구매 비용 입력"],
            horizontal=True,
            key="purchase_cost_input_type",
        )

        if purchase_cost_input_type == "단가 입력":
            ingredient_unit_price = selected_purchase_ingredient[
                "unit_price"
            ]
            default_unit_price = (
                0.0
                if pd.isna(ingredient_unit_price)
                else float(ingredient_unit_price)
            )
            purchase_unit_price = st.number_input(
                "실제 구매 단가",
                min_value=0.0,
                value=default_unit_price,
                step=100.0,
                key="purchase_unit_price",
            )
            total_purchase_cost = (
                float(purchased_quantity) * float(purchase_unit_price)
            )
        else:
            total_purchase_cost = st.number_input(
                "총 구매 비용",
                min_value=0.0,
                value=0.0,
                step=1000.0,
                key="total_purchase_cost",
            )

        purchase_memo = st.text_input(
            "구매 메모 (선택)",
            key="purchase_memo",
        )

    st.metric(
        "기록될 총 구매 비용",
        f"{float(total_purchase_cost):,.0f}원",
    )

    if st.button(
        "재고 및 지출 내역 함께 등록",
        type="primary",
        key="register_ingredient_purchase",
    ):
        if purchased_quantity <= 0:
            st.error("구매 수량은 0보다 커야 합니다.")
        elif total_purchase_cost <= 0:
            st.error("총 구매 비용은 0보다 커야 합니다.")
        else:
            is_success = register_ingredient_purchase(
                ingredient_id=int(selected_purchase_ingredient_id),
                ingredient_name=selected_purchase_ingredient["name"],
                unit=selected_purchase_ingredient["unit"],
                purchased_quantity=float(purchased_quantity),
                expiration_date=purchase_expiration_date,
                total_purchase_cost=float(total_purchase_cost),
                memo=purchase_memo,
            )

            if is_success:
                st.session_state["purchase_registration_success"] = (
                    "재고 배치와 구매 지출 내역이 함께 등록되었습니다."
                )
                st.rerun()

st.divider()

section_title("재고 배치 등록 및 수정")

if ingredient_raw_df.empty:
    st.info("재고를 등록하려면 먼저 재료 마스터 데이터가 필요합니다.")
else:
    tab_add_stock, tab_update_stock, tab_delete_stock = st.tabs(
    ["재고 추가", "재고 수정", "재고 삭제"]
)

    with tab_add_stock:
        with st.form("add_stock_form", clear_on_submit=True):
            ingredient_label_map = {}

            for _, row in ingredient_raw_df.iterrows():
                ingredient_label_map[row["id"]] = f"{row['name']} ({row['unit']})"

            selected_ingredient_id = st.selectbox(
                "재료 선택",
                options=list(ingredient_label_map.keys()),
                format_func=lambda ingredient_id: ingredient_label_map[ingredient_id]
            )

            input_col1, input_col2 = st.columns(2)

            with input_col1:
                new_expiration_date = st.date_input(
                    "유통기한",
                    value=date.today()
                )

            with input_col2:
                new_current_quantity = st.number_input(
                    "현재 수량",
                    min_value=0.0,
                    value=0.0,
                    step=1.0
                )

            submitted_add_stock = st.form_submit_button("재고 등록", type="primary")

            if submitted_add_stock:
                is_success = add_stock_batch(
                    ingredient_id=selected_ingredient_id,
                    expiration_date=new_expiration_date,
                    current_quantity=new_current_quantity
                )

                if is_success:
                    st.session_state["stock_add_success"] = "신규 재고 배치가 등록되었습니다."
                    st.rerun()

    with tab_update_stock:
        if stock_raw_df.empty:
            st.info("수정할 재고 배치 데이터가 없습니다.")
        else:
            stock_label_map = {}

            for _, row in stock_raw_df.iterrows():
                stock_label_map[row["id"]] = (
                    f"{row['ingredient_name']} / 유통기한: {row['expiration_date']} / "
                    f"수량: {row['current_quantity']}"
                )

            selected_stock_id = st.selectbox(
                "수정할 재고 배치 선택",
                options=list(stock_label_map.keys()),
                format_func=lambda stock_id: stock_label_map[stock_id]
            )

            selected_stock = stock_raw_df[stock_raw_df["id"] == selected_stock_id].iloc[0]

            with st.form("update_stock_form"):
                update_col1, update_col2 = st.columns(2)

                with update_col1:
                    updated_expiration_date = st.date_input(
                        "수정할 유통기한",
                        value=pd.to_datetime(selected_stock["expiration_date"]).date()
                    )

                with update_col2:
                    updated_current_quantity = st.number_input(
                        "수정할 현재 수량",
                        min_value=0.0,
                        value=float(selected_stock["current_quantity"]),
                        step=1.0
                    )

                submitted_update_stock = st.form_submit_button("재고 수정", type="primary")

                if submitted_update_stock:
                    is_success = update_stock_batch(
                        stock_id=selected_stock_id,
                        expiration_date=updated_expiration_date,
                        current_quantity=updated_current_quantity
                    )

                    if is_success:
                        st.session_state["stock_update_success"] = "재고 배치 정보가 수정되었습니다."
                        st.rerun()
   
    with tab_delete_stock:
        if stock_raw_df.empty:
            st.info("삭제할 재고 배치 데이터가 없습니다.")
        else:
            stock_label_map = {}

            for _, row in stock_raw_df.iterrows():
                stock_label_map[row["id"]] = (
                    f"{row['ingredient_name']} / 유통기한: {row['expiration_date']} / "
                    f"수량: {row['current_quantity']}"
                )

            selected_delete_stock_id = st.selectbox(
                "삭제할 재고 배치 선택",
                options=list(stock_label_map.keys()),
                format_func=lambda stock_id: stock_label_map[stock_id],
                key="delete_stock_selectbox"
            )

            selected_delete_stock = stock_raw_df[
                stock_raw_df["id"] == selected_delete_stock_id
            ].iloc[0]

            danger_notice(
                "재고 배치 삭제",
                f"{selected_delete_stock['ingredient_name']} 재고 배치를 삭제합니다. 삭제한 데이터는 복구하기 어렵습니다.",
            )

            confirm_delete_stock = st.checkbox(
                "위 재고 배치 정보를 삭제하는 것에 동의합니다.",
                key="confirm_delete_stock"
            )

            if st.button("선택한 재고 배치 삭제", disabled=not confirm_delete_stock):
                is_deleted = delete_stock_batch(selected_delete_stock_id)

                if is_deleted:
                    st.session_state["stock_delete_success"] = "재고 배치 정보가 삭제되었습니다."
                    st.rerun()  
st.divider()

section_title("재료 마스터 요약")

if ingredient_raw_df.empty:
    st.info("조회된 재료 마스터 데이터가 없습니다.")
else:
    total_ingredients = len(ingredient_raw_df)
    essential_count = int(ingredient_raw_df["is_essential"].sum())
    optional_count = total_ingredients - essential_count
    avg_unit_price = ingredient_raw_df["unit_price"].mean()

    metric_col1, metric_col2, metric_col3, metric_col4 = st.columns(4)

    with metric_col1:
        st.metric("전체 재료 수", f"{total_ingredients}개")

    with metric_col2:
        st.metric("필수 재료 수", f"{essential_count}개")

    with metric_col3:
        st.metric("선택 재료 수", f"{optional_count}개")

    with metric_col4:
        st.metric("평균 기준 단가", f"{avg_unit_price:,.0f}원")


section_title("재료 마스터 조회 조건")

if ingredient_raw_df.empty:
    st.info("조회된 데이터가 없습니다.")
else:
    ingredient_df = ingredient_raw_df.rename(
        columns={
            "id": "재료 ID",
            "name": "재료명",
            "unit": "단위",
            "unit_price": "기준 단가",
            "is_essential": "필수 재료 여부",
            "category": "분류"
        }
    )

    filter_col1, filter_col2, filter_col3 = st.columns(3)

    with filter_col1:
        category_options = sorted(ingredient_df["분류"].dropna().unique().tolist())
        selected_categories = st.multiselect(
            "재료 분류 필터",
            options=category_options,
            default=category_options
        )

    with filter_col2:
        essential_filter = st.selectbox(
            "필수 재료 여부",
            ["전체", "필수 재료만", "선택 재료만"]
        )

    with filter_col3:
        ingredient_sort_option = st.selectbox(
            "재료 정렬 기준",
            [
                "재료명 오름차순",
                "기준 단가 높은 순",
                "기준 단가 낮은 순"
            ]
        )

    filtered_ingredient_df = ingredient_df.copy()

    if selected_categories:
        filtered_ingredient_df = filtered_ingredient_df[
            filtered_ingredient_df["분류"].isin(selected_categories)
        ].copy()
    else:
        filtered_ingredient_df = filtered_ingredient_df.iloc[0:0].copy()

    if essential_filter == "필수 재료만":
        filtered_ingredient_df = filtered_ingredient_df[
            filtered_ingredient_df["필수 재료 여부"] == True
        ].copy()
    elif essential_filter == "선택 재료만":
        filtered_ingredient_df = filtered_ingredient_df[
            filtered_ingredient_df["필수 재료 여부"] == False
        ].copy()

    if ingredient_sort_option == "재료명 오름차순":
        filtered_ingredient_df = filtered_ingredient_df.sort_values(
            by="재료명",
            ascending=True
        )
    elif ingredient_sort_option == "기준 단가 높은 순":
        filtered_ingredient_df = filtered_ingredient_df.sort_values(
            by="기준 단가",
            ascending=False
        )
    elif ingredient_sort_option == "기준 단가 낮은 순":
        filtered_ingredient_df = filtered_ingredient_df.sort_values(
            by="기준 단가",
            ascending=True
        )

    st.divider()

    section_title("재료 마스터 목록")

    if filtered_ingredient_df.empty:
        st.info("조회된 데이터가 없습니다.")
    else:
        st.dataframe(
            filtered_ingredient_df,
            use_container_width=True,
            hide_index=True
        )


st.divider()


section_title("재고 배치 요약")

if stock_raw_df.empty:
    st.info("조회된 재고 배치 데이터가 없습니다.")
else:
    total_batches = len(stock_raw_df)
    expiring_count = len(stock_raw_df[stock_raw_df["expiration_status"] == "임박"])
    expired_count = len(stock_raw_df[stock_raw_df["expiration_status"] == "유통기한 지남"])
    normal_count = len(stock_raw_df[stock_raw_df["expiration_status"] == "정상"])
    low_stock_count = len(stock_raw_df[stock_raw_df["stock_status"] == "재고 부족"])
    empty_stock_count = len(stock_raw_df[stock_raw_df["stock_status"] == "재고 없음"])
    total_stock_value = stock_raw_df["estimated_stock_value"].sum()

    stock_metric_col1, stock_metric_col2, stock_metric_col3, stock_metric_col4, stock_metric_col5 = st.columns(5)

    with stock_metric_col1:
        st.metric("전체 재고 배치 수", f"{total_batches}건")

    with stock_metric_col2:
        st.metric("정상 재고", f"{normal_count}건")

    with stock_metric_col3:
        st.metric("임박 재고", f"{expiring_count}건")

    with stock_metric_col4:
        st.metric("재고 부족", f"{low_stock_count + empty_stock_count}건")

    with stock_metric_col5:
        st.metric("예상 재고 가치", f"{total_stock_value:,.0f}원")

    if low_stock_count > 0:
        st.warning(f"현재 수량이 부족한 재고 배치가 {low_stock_count}건 있습니다.")

    if empty_stock_count > 0:
        st.error(f"현재 수량이 0인 재고 배치가 {empty_stock_count}건 있습니다.")

    if expiring_count > 0:
        st.warning(f"유통기한이 7일 이내로 임박한 재고 배치가 {expiring_count}건 있습니다.")

    if expired_count > 0:
        st.error(f"유통기한이 지난 재고 배치가 {expired_count}건 있습니다. 확인해 주세요.")


section_title("재고 배치 조회 조건")

if stock_raw_df.empty:
    st.info("조회된 데이터가 없습니다.")
else:
    stock_df = stock_raw_df.rename(
    columns={
        "id": "재고 ID",
        "ingredient_id": "재료 ID",
        "ingredient_name": "재료명",
        "unit": "단위",
        "unit_price": "기준 단가",
        "expiration_date": "유통기한",
        "current_quantity": "현재 수량",
        "expiration_status": "유통기한 상태",
        "stock_status": "재고 상태",
        "estimated_stock_value": "예상 재고 가치"
    }
)

    stock_filter_col1, stock_filter_col2 = st.columns(2)

    with stock_filter_col1:
        status_options = sorted(stock_df["유통기한 상태"].dropna().unique().tolist())
        selected_statuses = st.multiselect(
            "유통기한 상태 필터",
            options=status_options,
            default=status_options
        )

    with stock_filter_col2:
        stock_sort_option = st.selectbox(
    "재고 정렬 기준",
    [
        "유통기한 빠른 순",
        "현재 수량 많은 순",
        "현재 수량 적은 순",
        "예상 재고 가치 높은 순",
        "재료명 오름차순"
    ]
)

    filtered_stock_df = stock_df.copy()

    if selected_statuses:
        filtered_stock_df = filtered_stock_df[
            filtered_stock_df["유통기한 상태"].isin(selected_statuses)
        ].copy()
    else:
        filtered_stock_df = filtered_stock_df.iloc[0:0].copy()

    if stock_sort_option == "유통기한 빠른 순":
        filtered_stock_df = filtered_stock_df.sort_values(
            by="유통기한",
            ascending=True
        )
    elif stock_sort_option == "현재 수량 많은 순":
        filtered_stock_df = filtered_stock_df.sort_values(
            by="현재 수량",
            ascending=False
        )
    elif stock_sort_option == "현재 수량 적은 순":
        filtered_stock_df = filtered_stock_df.sort_values(
            by="현재 수량",
            ascending=True
        )
    elif stock_sort_option == "재료명 오름차순":
        filtered_stock_df = filtered_stock_df.sort_values(
            by="재료명",
            ascending=True
        )
    elif stock_sort_option == "예상 재고 가치 높은 순":
        filtered_stock_df = filtered_stock_df.sort_values(
            by="예상 재고 가치",
            ascending=False
    )

    st.divider()

    section_title("재고 배치 목록")

    if filtered_stock_df.empty:
        st.info("조회된 데이터가 없습니다.")
    else:
        st.dataframe(
            filtered_stock_df,
            use_container_width=True,
            hide_index=True
        )

st.divider()
section_title("전체 재고 차감 이력")

deduction_history_df = load_stock_deduction_history()

if deduction_history_df.empty:
    st.info("등록된 재고 차감 이력이 없습니다.")
else:
    ingredient_label_map = {
        row["ingredient_id"]: row["ingredient_name"]
        for _, row in deduction_history_df[
            ["ingredient_id", "ingredient_name"]
        ].drop_duplicates().iterrows()
    }
    session_label_map = {
        row["session_id"]: (
            f"{row['session_title']} ({row['session_date']} / #{row['session_id']})"
        )
        for _, row in deduction_history_df[
            ["session_id", "session_title", "session_date"]
        ].drop_duplicates().iterrows()
    }

    history_filter_col1, history_filter_col2 = st.columns(2)

    with history_filter_col1:
        selected_history_ingredient = st.selectbox(
            "재료 필터",
            options=[None] + sorted(
                ingredient_label_map.keys(),
                key=lambda ingredient_id: ingredient_label_map[ingredient_id],
            ),
            format_func=lambda ingredient_id: (
                "전체 재료"
                if ingredient_id is None
                else ingredient_label_map[ingredient_id]
            ),
            key="deduction_history_ingredient_filter",
        )

    with history_filter_col2:
        selected_history_session = st.selectbox(
            "세션 필터",
            options=[None] + sorted(
                session_label_map.keys(),
                key=lambda session_id: session_label_map[session_id],
            ),
            format_func=lambda session_id: (
                "전체 세션"
                if session_id is None
                else session_label_map[session_id]
            ),
            key="deduction_history_session_filter",
        )

    filtered_history_df = deduction_history_df.copy()

    if selected_history_ingredient is not None:
        filtered_history_df = filtered_history_df[
            filtered_history_df["ingredient_id"] == selected_history_ingredient
        ].copy()

    if selected_history_session is not None:
        filtered_history_df = filtered_history_df[
            filtered_history_df["session_id"] == selected_history_session
        ].copy()

    if filtered_history_df.empty:
        st.info("선택한 조건에 맞는 재고 차감 이력이 없습니다.")
    else:
        filtered_history_df["created_at"] = pd.to_datetime(
            filtered_history_df["created_at"],
            errors="coerce",
        )
        filtered_history_df = filtered_history_df.sort_values(
            by="created_at",
            ascending=False,
        )
        filtered_history_df["expiration_date"] = pd.to_datetime(
            filtered_history_df["expiration_date"],
            errors="coerce",
        ).dt.strftime("%Y-%m-%d")
        filtered_history_df["created_at"] = filtered_history_df[
            "created_at"
        ].dt.strftime("%Y-%m-%d %H:%M:%S")

        history_display_df = filtered_history_df.rename(
            columns={
                "session_title": "세션명",
                "ingredient_name": "재료명",
                "stock_batch_id": "재고 배치 ID",
                "expiration_date": "유통기한",
                "deducted_quantity": "차감 수량",
                "created_at": "차감 일시",
            }
        )

        st.dataframe(
            history_display_df[
                [
                    "세션명",
                    "재료명",
                    "재고 배치 ID",
                    "유통기한",
                    "차감 수량",
                    "차감 일시",
                ]
            ],
            use_container_width=True,
            hide_index=True,
            column_config={
                "차감 수량": st.column_config.NumberColumn(format="%.2f"),
            },
        )

