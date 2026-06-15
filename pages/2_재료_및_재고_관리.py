import _asbo_bootstrap  # noqa: F401  (puts src/ on sys.path)
from datetime import date

import pandas as pd
import streamlit as st
from sqlalchemy import text

from asbo.core.activity_logger import log_activity
from asbo.core.database import clear_data_caches, get_connection, run_query
from asbo.core.auth import require_login
from asbo.core.permissions import PERMISSION_MSG, has_role
from asbo.ui.components import danger_notice
from asbo.ui.layout import render_page_header, render_section_header
from asbo.ui.navigation import render_grouped_sidebar_nav, render_top_nav
from asbo.ui.styles import apply_global_style
from asbo.utils.formatters import format_ingredient_quantity


st.set_page_config(
    page_title="ASBO Ingredients",
    page_icon="🥣",
    layout="wide"
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Ingredients")
render_top_nav("Ingredients")

render_page_header(
    "재료 및 재고 관리",
    "재료 마스터와 재고 배치, 유통기한과 현재 수량을 한곳에서 관리합니다."
)


PREFILL_PURCHASE_KEYS = (
    "prefill_purchase_ingredient_id",
    "prefill_purchase_ingredient_name",
    "prefill_purchase_quantity",
    "prefill_purchase_estimated_cost",
    "prefill_purchase_source_session_id",
    "prefill_purchase_source_session_title",
)


def clear_purchase_prefill(clear_widget_state=False):
    for key in PREFILL_PURCHASE_KEYS:
        st.session_state.pop(key, None)
    st.session_state.pop("_purchase_prefill_signature", None)

    if clear_widget_state:
        for key in (
            "purchase_ingredient_selectbox",
            "purchased_quantity",
            "purchase_cost_input_type",
            "total_purchase_cost",
        ):
            st.session_state.pop(key, None)


def load_ingredient_master():
    query = """
        SELECT
            id,
            name,
            unit,
            unit_price,
            is_essential,
            category,
            COALESCE(min_stock_quantity, 0) AS min_stock_quantity,
            COALESCE(reorder_quantity, 0) AS reorder_quantity
        FROM ingredient_master
        ORDER BY category, name;
    """

    return run_query(
        query,
        "재료 마스터 데이터를 불러오는 중 오류가 발생했습니다."
    )


def load_ingredient_reorder_thresholds():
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
                    THEN '발주 필요'
                WHEN COALESCE(stock.usable_quantity, 0)
                    < COALESCE(ingredients.min_stock_quantity, 0)
                    THEN '발주 검토'
                ELSE '재고 충분'
            END AS reorder_status
        FROM ingredient_master ingredients
        LEFT JOIN usable_stock stock
            ON ingredients.id = stock.ingredient_id
        ORDER BY ingredients.category, ingredients.name;
        """,
        "재료별 발주 기준을 불러오는 중 오류가 발생했습니다.",
    )


def update_ingredient_reorder_threshold(
    ingredient_id,
    min_stock_quantity,
    reorder_quantity,
):
    query = text("""
        UPDATE ingredient_master
        SET
            min_stock_quantity = :min_stock_quantity,
            reorder_quantity = :reorder_quantity
        WHERE id = :ingredient_id;
    """)

    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                query,
                {
                    "ingredient_id": int(ingredient_id),
                    "min_stock_quantity": float(min_stock_quantity),
                    "reorder_quantity": float(reorder_quantity),
                },
            )
            session.commit()
            clear_data_caches()
        return True
    except Exception:
        st.error(
            "발주 기준을 저장하는 중 오류가 발생했습니다. "
            "입력값과 DB 연결 상태를 확인해 주세요."
        )
        return False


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
            clear_data_caches()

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
        f"수량 {format_ingredient_quantity(purchased_quantity, unit)} / "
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
                clear_data_caches()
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


def adjust_stock_batch(
    stock_batch_id,
    adjustment_quantity,
    reason,
    memo,
):
    lock_query = text("""
        SELECT
            sb.current_quantity,
            COALESCE(im.unit_price, 0) AS unit_price,
            im.name AS ingredient_name,
            im.unit
        FROM stock_batches sb
        JOIN ingredient_master im
            ON sb.ingredient_id = im.id
        WHERE sb.id = :stock_batch_id
        FOR UPDATE;
    """)
    update_query = text("""
        UPDATE stock_batches
        SET current_quantity = current_quantity - :adjustment_quantity
        WHERE id = :stock_batch_id
          AND current_quantity >= :adjustment_quantity;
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

    try:
        conn = get_connection()

        with conn.session as session:
            try:
                batch = session.execute(
                    lock_query,
                    {"stock_batch_id": stock_batch_id},
                ).mappings().first()

                if batch is None:
                    raise ValueError("stock batch not found")

                current_quantity = float(batch["current_quantity"])
                adjustment_quantity = float(adjustment_quantity)

                if (
                    current_quantity <= 0
                    or adjustment_quantity <= 0
                    or adjustment_quantity > current_quantity
                ):
                    raise ValueError("invalid adjustment quantity")

                unit_price = float(batch["unit_price"] or 0)
                adjustment_amount = adjustment_quantity * unit_price
                description = (
                    f"재고 폐기: {batch['ingredient_name']} / "
                    f"수량 {format_ingredient_quantity(adjustment_quantity, batch['unit'])} / "
                    f"사유 {reason} / 배치 ID {stock_batch_id}"
                )
                if memo.strip():
                    description = f"{description} / 메모: {memo.strip()}"

                update_result = session.execute(
                    update_query,
                    {
                        "stock_batch_id": stock_batch_id,
                        "adjustment_quantity": adjustment_quantity,
                    },
                )
                if update_result.rowcount != 1:
                    raise ValueError("stock quantity changed")

                session.execute(
                    transaction_query,
                    {
                        "amount": adjustment_amount,
                        "description": description,
                    },
                )
                session.commit()
                clear_data_caches()
            except Exception:
                session.rollback()
                raise

        return True, adjustment_amount

    except ValueError:
        st.error(
            "재고 수량이 변경되었거나 조정 가능한 수량을 초과했습니다. "
            "페이지를 새로고침한 뒤 현재 재고를 다시 확인해 주세요."
        )
        return False, 0.0
    except Exception:
        st.error(
            "재고 폐기 및 조정 처리 중 오류가 발생했습니다. "
            "재고 수량과 지출 내역은 모두 저장되지 않았습니다."
        )
        return False, 0.0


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
            clear_data_caches()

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
            clear_data_caches()

        return True

    except Exception:
        st.error("재고 배치 정보를 삭제하는 중 오류가 발생했습니다. DB 연결 상태를 확인해 주세요.")
        return False

if "reorder_threshold_success" in st.session_state:
    st.success(st.session_state.pop("reorder_threshold_success"))

if "purchase_registration_success" in st.session_state:
    st.success(st.session_state.pop("purchase_registration_success"))

if "stock_adjustment_success" in st.session_state:
    st.success(st.session_state.pop("stock_adjustment_success"))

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

_can_write = has_role("admin", "manager")

render_section_header("재료별 발주 기준 관리")
if not _can_write:
    st.info(PERMISSION_MSG)
st.info(
    "재료별 최소 재고 기준과 구매 시 권장 발주 수량을 관리합니다. "
    "사용 가능 재고는 수량이 0보다 크고 유통기한이 지나지 않은 배치만 합산합니다."
)

reorder_threshold_df = load_ingredient_reorder_thresholds()

if reorder_threshold_df.empty:
    st.info("발주 기준을 관리할 재료 데이터가 없습니다.")
else:
    threshold_display_df = reorder_threshold_df.copy()
    threshold_display_df["is_essential"] = threshold_display_df[
        "is_essential"
    ].map(lambda value: "필수" if bool(value) else "일반")
    threshold_display_df = threshold_display_df.rename(
        columns={
            "ingredient_name": "재료명",
            "category": "카테고리",
            "unit": "단위",
            "is_essential": "필수 재료 여부",
            "usable_quantity": "현재 사용 가능 재고",
            "min_stock_quantity": "최소 재고 기준",
            "reorder_quantity": "권장 발주 수량",
            "threshold_shortage_quantity": "부족 기준 수량",
            "reorder_status": "발주 상태",
        }
    )
    st.dataframe(
        threshold_display_df[
            [
                "재료명",
                "카테고리",
                "단위",
                "필수 재료 여부",
                "현재 사용 가능 재고",
                "최소 재고 기준",
                "권장 발주 수량",
                "부족 기준 수량",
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
        },
    )

    threshold_label_map = {
        int(row["ingredient_id"]): (
            f"{row['ingredient_name']} ({row['unit']})"
        )
        for _, row in reorder_threshold_df.iterrows()
    }
    selected_threshold_ingredient_id = st.selectbox(
        "발주 기준을 수정할 재료",
        options=list(threshold_label_map.keys()),
        format_func=lambda ingredient_id: threshold_label_map[
            ingredient_id
        ],
        key="reorder_threshold_ingredient",
    )
    selected_threshold_row = reorder_threshold_df[
        reorder_threshold_df["ingredient_id"]
        == selected_threshold_ingredient_id
    ].iloc[0]

    with st.form(
        f"reorder_threshold_form_{selected_threshold_ingredient_id}"
    ):
        threshold_col1, threshold_col2 = st.columns(2)
        with threshold_col1:
            edited_min_stock_quantity = st.number_input(
                "최소 재고 기준",
                min_value=0.0,
                value=float(
                    selected_threshold_row["min_stock_quantity"] or 0
                ),
                step=0.1,
            )
        with threshold_col2:
            edited_reorder_quantity = st.number_input(
                "권장 발주 수량",
                min_value=0.0,
                value=float(
                    selected_threshold_row["reorder_quantity"] or 0
                ),
                step=0.1,
            )

        submitted_threshold = st.form_submit_button(
            "발주 기준 저장",
            type="primary",
            disabled=not _can_write,
        )
        if submitted_threshold and _can_write:
            if update_ingredient_reorder_threshold(
                selected_threshold_ingredient_id,
                edited_min_stock_quantity,
                edited_reorder_quantity,
            ):
                log_activity(
                    "reorder_threshold_updated",
                    target_table="ingredient_master",
                    target_id=str(selected_threshold_ingredient_id),
                    description=f"{selected_threshold_row['ingredient_name']} 발주 기준 저장 (최소: {edited_min_stock_quantity}, 권장: {edited_reorder_quantity})",
                )
                st.session_state["reorder_threshold_success"] = (
                    "재료의 최소 재고 기준과 권장 발주 수량이 저장되었습니다."
                )
                st.rerun()

st.divider()

render_section_header("재료 구매 등록")
if not _can_write:
    st.info(PERMISSION_MSG)
st.info(
    "새로 구매한 재료를 재고에 추가하고 동일한 금액을 지출 거래로 기록합니다."
)

prefill_purchase_ingredient_id = st.session_state.get(
    "prefill_purchase_ingredient_id"
)
prefill_is_available = prefill_purchase_ingredient_id is not None

if prefill_is_available:
    source_session_title = st.session_state.get(
        "prefill_purchase_source_session_title"
    )
    source_message = (
        f" 출처 세션: {source_session_title}"
        if source_session_title
        else ""
    )
    st.info(
        "세션 장보기 리스트에서 전달된 구매 등록 정보입니다."
        f"{source_message}"
    )
    if st.button(
        "전달된 구매 정보 초기화",
        key="clear_purchase_prefill",
    ):
        clear_purchase_prefill(clear_widget_state=True)
        st.rerun()

if ingredient_raw_df.empty:
    st.info("구매를 등록하려면 먼저 재료 마스터 데이터가 필요합니다.")
else:
    purchase_ingredient_label_map = {
        row["id"]: f"{row['name']} ({row['unit']})"
        for _, row in ingredient_raw_df.iterrows()
    }

    valid_purchase_ingredient_ids = set(
        purchase_ingredient_label_map.keys()
    )
    prefill_is_valid = (
        prefill_is_available
        and prefill_purchase_ingredient_id
        in valid_purchase_ingredient_ids
    )

    if prefill_is_available and not prefill_is_valid:
        st.warning(
            "전달된 재료를 현재 재료 마스터에서 찾을 수 없습니다. "
            "전달 정보를 초기화하거나 재료 데이터를 확인해 주세요."
        )

    if prefill_is_valid:
        prefill_quantity = max(
            float(
                st.session_state.get(
                    "prefill_purchase_quantity",
                    1.0,
                )
                or 1.0
            ),
            0.01,
        )
        prefill_estimated_cost = max(
            float(
                st.session_state.get(
                    "prefill_purchase_estimated_cost",
                    0.0,
                )
                or 0.0
            ),
            0.0,
        )
        prefill_signature = (
            int(prefill_purchase_ingredient_id),
            prefill_quantity,
            prefill_estimated_cost,
            st.session_state.get(
                "prefill_purchase_source_session_id"
            ),
        )

        if (
            st.session_state.get("_purchase_prefill_signature")
            != prefill_signature
        ):
            st.session_state["purchase_ingredient_selectbox"] = (
                prefill_purchase_ingredient_id
            )
            st.session_state["purchased_quantity"] = prefill_quantity
            if prefill_estimated_cost > 0:
                st.session_state["purchase_cost_input_type"] = (
                    "총 구매 비용 입력"
                )
                st.session_state["total_purchase_cost"] = (
                    prefill_estimated_cost
                )
            st.session_state["_purchase_prefill_signature"] = (
                prefill_signature
            )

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

    if _can_write and st.button(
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
                log_activity(
                    "purchase_registered",
                    target_table="stock_batches",
                    description=(
                        f"{selected_purchase_ingredient['name']} "
                        f"{purchased_quantity}{selected_purchase_ingredient['unit']} 구매, "
                        f"금액: {total_purchase_cost:,.0f}원"
                    ),
                )
                clear_purchase_prefill()
                st.session_state["purchase_registration_success"] = (
                    "재고 배치와 구매 지출 내역이 함께 등록되었습니다."
                )
                st.rerun()

st.divider()

render_section_header("재고 배치 등록 및 수정")
if not _can_write:
    st.info(PERMISSION_MSG)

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

            submitted_add_stock = st.form_submit_button("재고 등록", type="primary", disabled=not _can_write)

            if submitted_add_stock and _can_write:
                is_success = add_stock_batch(
                    ingredient_id=selected_ingredient_id,
                    expiration_date=new_expiration_date,
                    current_quantity=new_current_quantity
                )

                if is_success:
                    log_activity(
                        "stock_added",
                        target_table="stock_batches",
                        description=(
                            f"{ingredient_label_map.get(selected_ingredient_id, str(selected_ingredient_id))} "
                            f"재고 추가, 수량: {new_current_quantity}, 유통기한: {new_expiration_date}"
                        ),
                    )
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

                submitted_update_stock = st.form_submit_button("재고 수정", type="primary", disabled=not _can_write)

                if submitted_update_stock and _can_write:
                    is_success = update_stock_batch(
                        stock_id=selected_stock_id,
                        expiration_date=updated_expiration_date,
                        current_quantity=updated_current_quantity
                    )

                    if is_success:
                        log_activity(
                            "stock_updated",
                            target_table="stock_batches",
                            target_id=str(selected_stock_id),
                            description=(
                                f"{selected_stock['ingredient_name']} 재고 수정, "
                                f"수량: {updated_current_quantity}, 유통기한: {updated_expiration_date}"
                            ),
                        )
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

            if _can_write and st.button("선택한 재고 배치 삭제", disabled=not confirm_delete_stock):
                is_deleted = delete_stock_batch(selected_delete_stock_id)

                if is_deleted:
                    log_activity(
                        "stock_deleted",
                        target_table="stock_batches",
                        target_id=str(selected_delete_stock_id),
                        description=f"{selected_delete_stock['ingredient_name']} 재고 배치 삭제",
                    )
                    st.session_state["stock_delete_success"] = "재고 배치 정보가 삭제되었습니다."
                    st.rerun()
st.divider()

render_section_header("재고 폐기 및 조정")
if not _can_write:
    st.info(PERMISSION_MSG)
st.warning(
    "유통기한 경과, 손상, 오염 또는 재고 실사 차이로 폐기할 수량만 "
    "직접 조정합니다. 이 작업은 세션 FEFO 차감과 별개입니다."
)

adjustable_stock_df = stock_raw_df[
    pd.to_numeric(
        stock_raw_df.get("current_quantity", pd.Series(dtype=float)),
        errors="coerce",
    ).fillna(0) > 0
].copy()

if adjustable_stock_df.empty:
    st.info("현재 수량이 남아 있는 조정 가능한 재고 배치가 없습니다.")
else:
    adjustment_filter = st.selectbox(
        "조정 대상 필터",
        options=["전체", "유통기한 지남", "유통기한 임박", "정상"],
        key="stock_adjustment_filter",
    )

    adjustment_status_map = {
        "유통기한 지남": "유통기한 지남",
        "임박": "유통기한 임박",
        "정상": "정상",
    }
    adjustable_stock_df["adjustment_status"] = adjustable_stock_df[
        "expiration_status"
    ].map(adjustment_status_map).fillna("정상")

    filtered_adjustable_stock_df = adjustable_stock_df.copy()
    if adjustment_filter != "전체":
        filtered_adjustable_stock_df = filtered_adjustable_stock_df[
            filtered_adjustable_stock_df["adjustment_status"]
            == adjustment_filter
        ].copy()

    if filtered_adjustable_stock_df.empty:
        st.info("선택한 상태에 해당하는 조정 가능한 재고가 없습니다.")
    else:
        adjustment_table_df = filtered_adjustable_stock_df[
            [
                "id",
                "ingredient_name",
                "expiration_date",
                "current_quantity",
                "unit",
                "unit_price",
                "adjustment_status",
            ]
        ].copy()
        adjustment_table_df["expiration_date"] = pd.to_datetime(
            adjustment_table_df["expiration_date"],
            errors="coerce",
        ).dt.strftime("%Y-%m-%d")
        adjustment_table_df = adjustment_table_df.rename(
            columns={
                "id": "재고 배치 ID",
                "ingredient_name": "재료명",
                "expiration_date": "유통기한",
                "current_quantity": "현재 수량",
                "unit": "단위",
                "unit_price": "기준 단가",
                "adjustment_status": "재고 상태",
            }
        )
        st.dataframe(
            adjustment_table_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "현재 수량": st.column_config.NumberColumn(format="%.2f"),
                "기준 단가": st.column_config.NumberColumn(format="%.0f원"),
            },
        )

        adjustment_batch_label_map = {
            int(row["id"]): (
                f"#{int(row['id'])} / {row['ingredient_name']} / "
                f"유통기한 {row['expiration_date']} / "
                f"현재 {float(row['current_quantity']):.2f}{row['unit']}"
            )
            for _, row in filtered_adjustable_stock_df.iterrows()
        }
        selected_adjustment_batch_id = st.selectbox(
            "조정할 재고 배치 선택",
            options=list(adjustment_batch_label_map.keys()),
            format_func=lambda batch_id: adjustment_batch_label_map[batch_id],
            key="stock_adjustment_batch",
        )
        selected_adjustment_batch = filtered_adjustable_stock_df[
            filtered_adjustable_stock_df["id"]
            == selected_adjustment_batch_id
        ].iloc[0]

        selected_current_quantity = float(
            selected_adjustment_batch["current_quantity"]
        )
        selected_unit_price = (
            0.0
            if pd.isna(selected_adjustment_batch["unit_price"])
            else float(selected_adjustment_batch["unit_price"])
        )
        selected_current_value = (
            selected_current_quantity * selected_unit_price
        )

        detail_col1, detail_col2, detail_col3, detail_col4 = st.columns(4)
        with detail_col1:
            st.metric("선택 재료", selected_adjustment_batch["ingredient_name"])
        with detail_col2:
            st.metric(
                "현재 수량",
                f"{selected_current_quantity:,.2f}"
                f"{selected_adjustment_batch['unit']}",
            )
        with detail_col3:
            st.metric(
                "유통기한",
                str(selected_adjustment_batch["expiration_date"]),
            )
        with detail_col4:
            st.metric("현재 예상 가치", f"{selected_current_value:,.0f}원")

        adjustment_col1, adjustment_col2 = st.columns(2)
        with adjustment_col1:
            adjustment_quantity = st.number_input(
                f"조정 수량 ({selected_adjustment_batch['unit']})",
                min_value=0.0,
                max_value=selected_current_quantity,
                value=0.0,
                step=0.1,
                key=(
                    f"stock_adjustment_quantity_"
                    f"{selected_adjustment_batch_id}"
                ),
            )
            adjustment_reason = st.selectbox(
                "조정 사유",
                options=[
                    "유통기한 경과",
                    "손상/오염",
                    "실수로 소모",
                    "재고 실사 조정",
                    "기타",
                ],
                key=(
                    f"stock_adjustment_reason_"
                    f"{selected_adjustment_batch_id}"
                ),
            )

        with adjustment_col2:
            adjustment_memo = st.text_input(
                "조정 메모 (선택)",
                key=(
                    f"stock_adjustment_memo_"
                    f"{selected_adjustment_batch_id}"
                ),
            )
            estimated_adjustment_value = (
                float(adjustment_quantity) * selected_unit_price
            )
            st.metric(
                "예상 폐기·조정 금액",
                f"{estimated_adjustment_value:,.0f}원",
            )

        danger_notice(
            "재고 수량 감소",
            "확정하면 선택한 배치의 현재 수량이 감소하고 동일 금액이 "
            "지출 거래로 기록됩니다. 자동으로 되돌릴 수 없습니다.",
        )
        confirm_stock_adjustment = st.checkbox(
            "선택한 수량만큼 재고를 감소시키고 지출 내역을 기록하는 것에 동의합니다.",
            key=(
                f"confirm_stock_adjustment_"
                f"{selected_adjustment_batch_id}"
            ),
        )
        adjustment_is_valid = (
            selected_current_quantity > 0
            and float(adjustment_quantity) > 0
            and float(adjustment_quantity) <= selected_current_quantity
        )

        if _can_write and st.button(
            "재고 폐기 및 조정 확정",
            type="primary",
            disabled=not (
                confirm_stock_adjustment and adjustment_is_valid
            ),
            key="submit_stock_adjustment",
        ):
            if selected_current_quantity <= 0:
                st.error("현재 수량이 0인 재고 배치는 조정할 수 없습니다.")
            elif adjustment_quantity <= 0:
                st.error("조정 수량은 0보다 커야 합니다.")
            elif adjustment_quantity > selected_current_quantity:
                st.error("조정 수량은 현재 재고 수량을 초과할 수 없습니다.")
            else:
                is_adjusted, recorded_amount = adjust_stock_batch(
                    stock_batch_id=int(selected_adjustment_batch_id),
                    adjustment_quantity=float(adjustment_quantity),
                    reason=adjustment_reason,
                    memo=adjustment_memo,
                )
                if is_adjusted:
                    log_activity(
                        "stock_adjusted",
                        target_table="stock_batches",
                        target_id=str(selected_adjustment_batch_id),
                        description=(
                            f"{selected_adjustment_batch['ingredient_name']} "
                            f"{adjustment_quantity}{selected_adjustment_batch['unit']} 폐기·조정, "
                            f"사유: {adjustment_reason}, 금액: {recorded_amount:,.0f}원"
                        ),
                    )
                    st.session_state["stock_adjustment_success"] = (
                        "재고 수량이 조정되고 "
                        f"{recorded_amount:,.0f}원이 지출 내역에 기록되었습니다."
                    )
                    st.rerun()

st.divider()
render_section_header("재료 마스터 요약")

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


render_section_header("재료 마스터 조회 조건")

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

    render_section_header("재료 마스터 목록")

    if filtered_ingredient_df.empty:
        st.info("조회된 데이터가 없습니다.")
    else:
        st.dataframe(
            filtered_ingredient_df,
            use_container_width=True,
            hide_index=True
        )


st.divider()


render_section_header("재고 배치 요약")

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


render_section_header("재고 배치 조회 조건")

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

    render_section_header("재고 배치 목록")

    if filtered_stock_df.empty:
        st.info("조회된 데이터가 없습니다.")
    else:
        st.dataframe(
            filtered_stock_df,
            use_container_width=True,
            hide_index=True
        )

st.divider()
render_section_header("전체 재고 차감 이력")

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

