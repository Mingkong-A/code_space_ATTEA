import pandas as pd
import streamlit as st
from google import genai
from sqlalchemy import text

from activity_log import log_activity
from auth import has_role, PERMISSION_MSG
from db_utils import get_connection, run_query
from ui_style import (
    danger_notice,
    format_ingredient_quantity,
    render_page_header,
    render_section_header,
)


STATUS_LABELS = {
    "planned": "예정",
    "completed": "완료",
    "cancelled": "취소",
}

SESSION_ROLE_LABELS = {
    "participant": "참여자",
    "leader": "리더",
    "assistant": "보조",
}


def load_session(session_id: int):
    session_id = int(session_id)
    query = f"""
        SELECT id, session_date, title, status, memo
        FROM baking_sessions
        WHERE id = {session_id};
    """
    return run_query(query, "베이킹 세션 기본 정보를 불러오는 중 오류가 발생했습니다.")


def load_session_members(session_id: int):
    session_id = int(session_id)
    query = f"""
        SELECT sm.member_id, sm.role, m.name, m.student_id
        FROM session_members sm
        JOIN members m ON sm.member_id = m.id
        WHERE sm.session_id = {session_id}
        ORDER BY m.name;
    """
    return run_query(query, "세션 참여 부원 정보를 불러오는 중 오류가 발생했습니다.")


def load_members():
    query = """
        SELECT id, name, student_id, role
        FROM members
        ORDER BY name;
    """
    return run_query(query, "부원 데이터를 불러오는 중 오류가 발생했습니다.")


def load_session_recipes(session_id: int):
    session_id = int(session_id)
    query = f"""
        SELECT
            sr.recipe_id,
            sr.target_quantity,
            r.name,
            r.category,
            r.base_unit_count,
            r.unit_type
        FROM session_recipes sr
        JOIN recipes r ON sr.recipe_id = r.id
        WHERE sr.session_id = {session_id}
        ORDER BY r.name;
    """
    return run_query(query, "세션 레시피 정보를 불러오는 중 오류가 발생했습니다.")


def load_recipes():
    query = """
        SELECT id, name, category, base_unit_count, unit_type
        FROM recipes
        ORDER BY category, name;
    """
    return run_query(query, "레시피 데이터를 불러오는 중 오류가 발생했습니다.")


def load_required_ingredients(session_id: int):
    session_id = int(session_id)
    query = f"""
        WITH required_ingredients AS (
            SELECT
                ri.ingredient_id,
                SUM(
                    ri.required_quantity
                    * (
                        sr.target_quantity::numeric
                        / NULLIF(r.base_unit_count, 0)
                    )
                ) AS required_quantity
            FROM session_recipes sr
            JOIN recipes r
                ON sr.recipe_id = r.id
            JOIN recipe_ingredients ri
                ON sr.recipe_id = ri.recipe_id
            WHERE sr.session_id = {session_id}
            GROUP BY ri.ingredient_id
        ),
        usable_stock AS (
            SELECT
                ingredient_id,
                SUM(current_quantity) AS current_usable_stock_quantity
            FROM stock_batches
            WHERE current_quantity > 0
              AND expiration_date >= CURRENT_DATE
            GROUP BY ingredient_id
        )
        SELECT
            required.ingredient_id,
            im.name AS ingredient_name,
            required.required_quantity,
            im.unit,
            COALESCE(im.unit_price, 0) AS unit_price,
            COALESCE(stock.current_usable_stock_quantity, 0) AS current_usable_stock_quantity,
            GREATEST(
                required.required_quantity
                - COALESCE(stock.current_usable_stock_quantity, 0),
                0
            ) AS shortage_quantity,
            CASE
                WHEN COALESCE(stock.current_usable_stock_quantity, 0)
                    >= required.required_quantity
                THEN 'sufficient'
                ELSE 'shortage'
            END AS stock_status,
            COALESCE(required.required_quantity * im.unit_price, 0)
                AS estimated_cost
        FROM required_ingredients required
        JOIN ingredient_master im
            ON required.ingredient_id = im.id
        LEFT JOIN usable_stock stock
            ON required.ingredient_id = stock.ingredient_id
        ORDER BY
            CASE
                WHEN COALESCE(stock.current_usable_stock_quantity, 0)
                    >= required.required_quantity
                THEN 1
                ELSE 0
            END,
            im.name;
    """
    return run_query(
        query,
        "세션 필요 재료를 계산하는 중 오류가 발생했습니다.",
    )


def build_fefo_deduction_plan(required_df, stock_df):
    preview_columns = [
        "ingredient_id",
        "ingredient_name",
        "stock_batch_id",
        "expiration_date",
        "available_quantity",
        "planned_deduction_quantity",
        "remaining_quantity",
        "unit",
    ]
    preview_rows = []
    shortage_details = []

    for _, ingredient in required_df.iterrows():
        ingredient_id = ingredient["ingredient_id"]
        ingredient_name = ingredient["ingredient_name"]
        unit = ingredient["unit"]
        remaining_required = float(ingredient["required_quantity"])

        if stock_df.empty:
            ingredient_batches = stock_df
        else:
            ingredient_batches = stock_df[
                stock_df["ingredient_id"].astype(str) == str(ingredient_id)
            ]

        for _, batch in ingredient_batches.iterrows():
            if remaining_required <= 1e-9:
                break

            available_quantity = float(batch["available_quantity"])
            planned_deduction = min(available_quantity, remaining_required)

            preview_rows.append(
                {
                    "ingredient_id": ingredient_id,
                    "ingredient_name": ingredient_name,
                    "stock_batch_id": batch["stock_batch_id"],
                    "expiration_date": batch["expiration_date"],
                    "available_quantity": available_quantity,
                    "planned_deduction_quantity": planned_deduction,
                    "remaining_quantity": available_quantity - planned_deduction,
                    "unit": unit,
                }
            )
            remaining_required -= planned_deduction

        if remaining_required > 1e-9:
            shortage_details.append(
                {
                    "ingredient_id": ingredient_id,
                    "ingredient_name": ingredient_name,
                    "shortage_quantity": remaining_required,
                    "unit": unit,
                }
            )

            if ingredient_batches.empty:
                preview_rows.append(
                    {
                        "ingredient_id": ingredient_id,
                        "ingredient_name": ingredient_name,
                        "stock_batch_id": None,
                        "expiration_date": None,
                        "available_quantity": 0.0,
                        "planned_deduction_quantity": 0.0,
                        "remaining_quantity": 0.0,
                        "unit": unit,
                    }
                )

    return pd.DataFrame(preview_rows, columns=preview_columns), shortage_details


def load_fefo_deduction_preview(session_id: int):
    session_id = int(session_id)

    required_query = f"""
        SELECT
            ri.ingredient_id,
            im.name AS ingredient_name,
            im.unit,
            SUM(
                ri.required_quantity
                * (
                    sr.target_quantity::numeric
                    / NULLIF(r.base_unit_count, 0)
                )
            ) AS required_quantity
        FROM session_recipes sr
        JOIN recipes r
            ON sr.recipe_id = r.id
        JOIN recipe_ingredients ri
            ON sr.recipe_id = ri.recipe_id
        JOIN ingredient_master im
            ON ri.ingredient_id = im.id
        WHERE sr.session_id = {session_id}
        GROUP BY ri.ingredient_id, im.name, im.unit
        ORDER BY im.name;
    """
    required_df = run_query(
        required_query,
        "FEFO 미리보기에 필요한 재료 정보를 불러오는 중 오류가 발생했습니다.",
    )

    if required_df.empty:
        return build_fefo_deduction_plan(required_df, pd.DataFrame())

    stock_query = """
        SELECT
            id AS stock_batch_id,
            ingredient_id,
            expiration_date,
            current_quantity AS available_quantity
        FROM stock_batches
        WHERE current_quantity > 0
          AND expiration_date >= CURRENT_DATE
        ORDER BY ingredient_id, expiration_date ASC, id ASC;
    """
    stock_df = run_query(
        stock_query,
        "FEFO 미리보기에 필요한 재고 배치를 불러오는 중 오류가 발생했습니다.",
    )

    return build_fefo_deduction_plan(required_df, stock_df)


def session_has_deduction_logs(session_id: int):
    query = f"""
        SELECT COUNT(*) AS deduction_log_count
        FROM stock_deduction_logs
        WHERE session_id = {int(session_id)};
    """
    logs_df = run_query(
        query,
        "재고 차감 이력을 확인하는 중 오류가 발생했습니다.",
    )

    if logs_df.empty:
        return None

    return int(logs_df.loc[0, "deduction_log_count"]) > 0


def load_session_deduction_history(session_id: int):
    session_id = int(session_id)
    query = f"""
        SELECT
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
        WHERE sessions.id = {session_id}
        ORDER BY logs.created_at DESC, logs.id DESC;
    """
    return run_query(
        query,
        "재고 차감 이력을 불러오는 중 오류가 발생했습니다.",
    )


def execute_fefo_deduction(session_id: int):
    session_id = int(session_id)
    conn = get_connection()

    session_status_query = text("""
        SELECT status
        FROM baking_sessions
        WHERE id = :session_id
        FOR UPDATE;
    """)
    log_check_query = text("""
        SELECT COUNT(*) AS deduction_log_count
        FROM stock_deduction_logs
        WHERE session_id = :session_id;
    """)
    required_query = text("""
        SELECT
            ri.ingredient_id,
            im.name AS ingredient_name,
            im.unit,
            SUM(
                ri.required_quantity
                * (
                    sr.target_quantity::numeric
                    / NULLIF(r.base_unit_count, 0)
                )
            ) AS required_quantity
        FROM session_recipes sr
        JOIN recipes r
            ON sr.recipe_id = r.id
        JOIN recipe_ingredients ri
            ON sr.recipe_id = ri.recipe_id
        JOIN ingredient_master im
            ON ri.ingredient_id = im.id
        WHERE sr.session_id = :session_id
        GROUP BY ri.ingredient_id, im.name, im.unit
        ORDER BY im.name;
    """)
    stock_query = text("""
        SELECT
            sb.id AS stock_batch_id,
            sb.ingredient_id,
            sb.expiration_date,
            sb.current_quantity AS available_quantity
        FROM stock_batches sb
        WHERE sb.current_quantity > 0
          AND sb.expiration_date >= CURRENT_DATE
          AND sb.ingredient_id IN (
              SELECT DISTINCT ri.ingredient_id
              FROM session_recipes sr
              JOIN recipe_ingredients ri
                  ON sr.recipe_id = ri.recipe_id
              WHERE sr.session_id = :session_id
          )
        ORDER BY sb.ingredient_id, sb.expiration_date ASC, sb.id ASC
        FOR UPDATE OF sb;
    """)
    update_stock_query = text("""
        UPDATE stock_batches
        SET current_quantity = current_quantity - :deducted_quantity
        WHERE id = :stock_batch_id
          AND current_quantity >= :deducted_quantity;
    """)
    insert_log_query = text("""
        INSERT INTO stock_deduction_logs (
            session_id,
            stock_batch_id,
            ingredient_id,
            deducted_quantity
        )
        VALUES (
            :session_id,
            :stock_batch_id,
            :ingredient_id,
            :deducted_quantity
        );
    """)
    complete_session_query = text("""
        UPDATE baking_sessions
        SET status = 'completed'
        WHERE id = :session_id
          AND status <> 'completed';
    """)

    try:
        with conn.session as session:
            try:
                session_row = session.execute(
                    session_status_query,
                    {"session_id": session_id},
                ).mappings().first()
    
                if session_row is None:
                    session.rollback()
                    return False, "선택한 베이킹 세션을 찾을 수 없습니다."
    
                if session_row["status"] == "completed":
                    session.rollback()
                    return False, "이미 완료된 세션은 재고를 차감할 수 없습니다."
    
                deduction_log_count = session.execute(
                    log_check_query,
                    {"session_id": session_id},
                ).scalar_one()
    
                if int(deduction_log_count) > 0:
                    session.rollback()
                    return False, "이미 재고 차감 이력이 있는 세션입니다."
    
                required_rows = session.execute(
                    required_query,
                    {"session_id": session_id},
                ).mappings().all()
                required_df = pd.DataFrame(required_rows)
    
                if required_df.empty:
                    session.rollback()
                    return False, "차감할 필요 재료 정보가 없습니다."
    
                stock_rows = session.execute(
                    stock_query,
                    {"session_id": session_id},
                ).mappings().all()
                stock_df = pd.DataFrame(stock_rows)
    
                deduction_plan, shortages = build_fefo_deduction_plan(
                    required_df,
                    stock_df,
                )
    
                if shortages:
                    session.rollback()
                    shortage_text = ", ".join(
                        (
                            f"{item['ingredient_name']} "
                            f"{format_ingredient_quantity(item['shortage_quantity'], item['unit'])} 부족"
                        )
                        for item in shortages
                    )
                    return False, f"사용 가능 재고가 부족합니다: {shortage_text}"
    
                deduction_rows = deduction_plan[
                    deduction_plan["planned_deduction_quantity"] > 1e-9
                ]
    
                for _, deduction in deduction_rows.iterrows():
                    parameters = {
                        "session_id": session_id,
                        "stock_batch_id": int(deduction["stock_batch_id"]),
                        "ingredient_id": int(deduction["ingredient_id"]),
                        "deducted_quantity": float(
                            deduction["planned_deduction_quantity"]
                        ),
                    }
                    update_result = session.execute(
                        update_stock_query,
                        parameters,
                    )
    
                    if update_result.rowcount != 1:
                        raise RuntimeError(
                            "재고 배치 수량이 변경되어 차감을 완료할 수 없습니다."
                        )
    
                    session.execute(insert_log_query, parameters)
    
                complete_result = session.execute(
                    complete_session_query,
                    {"session_id": session_id},
                )
    
                if complete_result.rowcount != 1:
                    raise RuntimeError(
                        "세션 상태가 변경되어 완료 처리할 수 없습니다."
                    )
    
                session.commit()
            except Exception:
                session.rollback()
                raise

        return True, "FEFO 방식으로 재고를 차감하고 세션을 완료했습니다."

    except Exception:
        st.error(
            "FEFO 재고 차감 중 오류가 발생했습니다. "
            "모든 변경 사항이 취소되었습니다."
        )
        return False, None


def update_session(session_id, session_date, title, status, memo):
    query = text("""
        UPDATE baking_sessions
        SET
            session_date = :session_date,
            title = :title,
            status = :status,
            memo = :memo
        WHERE id = :session_id;
    """)

    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                query,
                {
                    "session_id": session_id,
                    "session_date": session_date,
                    "title": title,
                    "status": status,
                    "memo": memo,
                },
            )
            session.commit()
        return True
    except Exception:
        st.error("베이킹 세션 기본 정보를 수정하는 중 오류가 발생했습니다.")
        return False


def mark_session_completed(session_id: int):
    query = text("""
        UPDATE baking_sessions
        SET status = 'completed'
        WHERE id = :session_id
          AND status <> 'completed';
    """)

    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                query,
                {
                    "session_id": int(session_id),
                },
            )
            session.commit()
        return True
    except Exception:
        st.error("베이킹 세션을 완료 처리하는 중 오류가 발생했습니다.")
        return False


def add_session_member(session_id, member_id, role):
    query = text("""
        INSERT INTO session_members (session_id, member_id, role)
        VALUES (:session_id, :member_id, :role);
    """)

    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                query,
                {
                    "session_id": session_id,
                    "member_id": member_id,
                    "role": role,
                },
            )
            session.commit()
        return True
    except Exception:
        st.error("참여 부원을 추가하는 중 오류가 발생했습니다.")
        return False


def remove_session_member(session_id, member_id):
    query = text("""
        DELETE FROM session_members
        WHERE session_id = :session_id
          AND member_id = :member_id;
    """)

    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                query,
                {
                    "session_id": session_id,
                    "member_id": member_id,
                },
            )
            session.commit()
        return True
    except Exception:
        st.error("참여 부원을 제거하는 중 오류가 발생했습니다.")
        return False


def add_session_recipe(session_id, recipe_id, target_quantity):
    query = text("""
        INSERT INTO session_recipes (session_id, recipe_id, target_quantity)
        VALUES (:session_id, :recipe_id, :target_quantity);
    """)

    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                query,
                {
                    "session_id": session_id,
                    "recipe_id": recipe_id,
                    "target_quantity": target_quantity,
                },
            )
            session.commit()
        return True
    except Exception:
        st.error("세션 레시피를 추가하는 중 오류가 발생했습니다.")
        return False


def remove_session_recipe(session_id, recipe_id):
    query = text("""
        DELETE FROM session_recipes
        WHERE session_id = :session_id
          AND recipe_id = :recipe_id;
    """)

    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                query,
                {
                    "session_id": session_id,
                    "recipe_id": recipe_id,
                },
            )
            session.commit()
        return True
    except Exception:
        st.error("세션 레시피를 제거하는 중 오류가 발생했습니다.")
        return False


GEMINI_SUMMARY_MODEL = "gemini-3.5-flash"


def build_session_preparation_prompt(
    baking_session,
    session_recipes_df,
    required_ingredients_df,
):
    recipe_lines = [
        (
            f"- {row['name']}: 목표 {row['target_quantity']}"
            f"{row['unit_type']} (기준 {row['base_unit_count']}{row['unit_type']})"
        )
        for _, row in session_recipes_df.iterrows()
    ]

    ingredient_lines = []
    shopping_lines = []

    for _, row in required_ingredients_df.iterrows():
        required_quantity = float(row["required_quantity"])
        usable_quantity = float(row["current_usable_stock_quantity"])
        shortage_quantity = float(row["shortage_quantity"])
        unit_price = float(row["unit_price"])
        unit = row["unit"]

        ingredient_lines.append(
            (
                f"- {row['ingredient_name']}: 필요 {format_ingredient_quantity(required_quantity, unit)}, "
                f"사용 가능 재고 {format_ingredient_quantity(usable_quantity, unit)}, "
                f"부족 {format_ingredient_quantity(shortage_quantity, unit)}"
            )
        )

        if shortage_quantity > 0:
            shopping_lines.append(
                (
                    f"- {row['ingredient_name']}: {format_ingredient_quantity(shortage_quantity, unit)}, "
                    f"예상 구매 비용 {shortage_quantity * unit_price:,.0f}원"
                )
            )

    if not shopping_lines:
        shopping_lines.append("- 추가 구매가 필요한 재료 없음")

    session_date = pd.to_datetime(
        baking_session["session_date"]
    ).strftime("%Y-%m-%d")

    return f"""
당신은 대학 베이킹 동아리의 세션 준비 도우미입니다.
아래 데이터만 사용해 간결하고 실용적인 한국어 준비 요약을 작성하세요.
재고 차감이나 구매가 이미 실행되었다고 가정하지 마세요.

세션명: {baking_session['title']}
세션 날짜: {session_date}

선택 레시피:
{chr(10).join(recipe_lines)}

필요 재료와 사용 가능 재고:
{chr(10).join(ingredient_lines)}

부족 재료 및 장보기:
{chr(10).join(shopping_lines)}

다음 제목을 포함하세요:
1. 세션 개요
2. 반드시 구매할 재료
3. 구매 우선순위
4. 준비 체크리스트
5. 재고 및 부족 주의사항

각 항목은 짧은 불릿으로 작성하고, 데이터에 없는 내용을 추측하지 마세요.
""".strip()


def generate_session_preparation_summary(
    api_key,
    baking_session,
    session_recipes_df,
    required_ingredients_df,
):
    client = genai.Client(api_key=api_key)
    prompt = build_session_preparation_prompt(
        baking_session,
        session_recipes_df,
        required_ingredients_df,
    )
    response = client.models.generate_content(
        model=GEMINI_SUMMARY_MODEL,
        contents=prompt,
    )
    summary = (response.text or "").strip()

    if not summary:
        raise RuntimeError("Gemini returned an empty response.")

    return summary


def get_gemini_error_message(error, api_key=None):
    error_message = str(error).strip()
    if api_key:
        error_message = error_message.replace(str(api_key), "[REDACTED]")
    error_text = error_message.lower()
    status_code = getattr(error, "status_code", None)
    error_code = getattr(error, "code", None)

    if status_code in (401, 403) or error_code in (401, 403):
        return (
            "Gemini API 인증 또는 사용 권한을 확인할 수 없습니다. "
            "Google AI Studio에서 키가 활성 상태인지 확인하고, "
            "노출된 키라면 새 키로 교체해 주세요."
        )

    if status_code == 429 or error_code == 429 or "resource_exhausted" in error_text:
        return (
            "Gemini API 사용 한도에 도달했습니다. "
            "잠시 후 다시 시도하거나 프로젝트 할당량을 확인해 주세요."
        )

    if status_code == 404 or error_code == 404 or "not_found" in error_text:
        return (
            "현재 프로젝트에서 요청한 Gemini 모델을 사용할 수 없습니다. "
            "모델 접근 권한과 지원 지역을 확인해 주세요."
        )

    if (
        status_code == 400
        or error_code == 400
        or "api key not valid" in error_text
        or "invalid_argument" in error_text
    ):
        return (
            "Gemini API 키가 유효하지 않거나 요청 설정이 올바르지 않습니다. "
            "Google AI Studio에서 새 키를 발급해 다시 설정해 주세요."
        )

    safe_error_message = error_message.replace("\n", " ")[:500]
    if safe_error_message:
        return f"Gemini API 호출에 실패했습니다: {safe_error_message}"

    return "Gemini API 호출에 실패했습니다. 잠시 후 다시 시도해 주세요."


def load_session_completion_usage(session_id: int):
    session_id = int(session_id)
    query = f"""
        SELECT
            logs.ingredient_id,
            im.name AS ingredient_name,
            im.unit,
            COALESCE(im.unit_price, 0) AS unit_price,
            SUM(logs.deducted_quantity) AS total_deducted_quantity,
            SUM(
                logs.deducted_quantity * COALESCE(im.unit_price, 0)
            ) AS estimated_used_cost
        FROM stock_deduction_logs logs
        JOIN ingredient_master im
            ON logs.ingredient_id = im.id
        WHERE logs.session_id = {session_id}
        GROUP BY
            logs.ingredient_id,
            im.name,
            im.unit,
            im.unit_price
        ORDER BY estimated_used_cost DESC, im.name;
    """
    return run_query(
        query,
        "세션 완료 리포트의 재료 사용량을 불러오는 중 오류가 발생했습니다.",
    )


def build_session_completion_prompt(
    baking_session,
    session_members_df,
    session_recipes_df,
    used_ingredients_df,
    total_estimated_cost,
):
    session_date = pd.to_datetime(
        baking_session["session_date"]
    ).strftime("%Y-%m-%d")
    status_label = STATUS_LABELS.get(
        baking_session["status"],
        baking_session["status"],
    )
    memo = baking_session.get("memo")
    memo_text = "없음" if pd.isna(memo) or not str(memo).strip() else str(memo)

    if session_members_df.empty:
        member_lines = ["- 참여 부원 정보 없음"]
    else:
        member_lines = [
            (
                f"- {row['name']}: "
                f"{SESSION_ROLE_LABELS.get(row['role'], row['role'])}"
            )
            for _, row in session_members_df.iterrows()
        ]

    if session_recipes_df.empty:
        recipe_lines = ["- 선택 레시피 정보 없음"]
    else:
        recipe_lines = [
            (
                f"- {row['name']}: "
                f"{row['target_quantity']}{row['unit_type']}"
            )
            for _, row in session_recipes_df.iterrows()
        ]

    ingredient_lines = [
        (
            f"- {row['ingredient_name']}: "
            f"{float(row['total_deducted_quantity']):.2f}{row['unit']}, "
            f"예상 비용 {float(row['estimated_used_cost']):,.0f}원"
        )
        for _, row in used_ingredients_df.iterrows()
    ]

    return f"""
당신은 대학 베이킹 동아리의 세션 완료 리포트 작성 도우미입니다.
아래 기록만 사용하여 간결한 한국어 완료 요약을 작성하세요.

세션명: {baking_session['title']}
세션 날짜: {session_date}
상태: {status_label}
메모: {memo_text}

참여 부원:
{chr(10).join(member_lines)}

제작 레시피:
{chr(10).join(recipe_lines)}

사용 재료:
{chr(10).join(ingredient_lines)}

총 예상 재료비: {total_estimated_cost:,.0f}원

다음 내용을 포함하세요:
1. 제작한 품목
2. 참여 부원
3. 주요 사용 재료
4. 예상 재료비
5. 운영상 특이사항

데이터에 없는 사실을 추측하지 말고 짧은 불릿으로 작성하세요.
""".strip()


def generate_session_completion_summary(
    api_key,
    baking_session,
    session_members_df,
    session_recipes_df,
    used_ingredients_df,
    total_estimated_cost,
):
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=GEMINI_SUMMARY_MODEL,
        contents=build_session_completion_prompt(
            baking_session,
            session_members_df,
            session_recipes_df,
            used_ingredients_df,
            total_estimated_cost,
        ),
    )
    summary = (response.text or "").strip()

    if not summary:
        raise RuntimeError("Gemini returned an empty response.")

    return summary


def show_session_detail(session_id: int):
    session_id = int(session_id)

    if "session_detail_success" in st.session_state:
        st.success(st.session_state.pop("session_detail_success"))

    session_df = load_session(session_id)

    if session_df.empty:
        render_page_header("세션 상세 정보", "선택한 베이킹 세션 정보를 찾을 수 없습니다.")
        st.error("선택한 베이킹 세션이 존재하지 않습니다.")

        if st.button("세션 목록으로 이동"):
            st.session_state["selected_session_id"] = None
            st.rerun()
        return

    baking_session = session_df.iloc[0]

    render_page_header(
        f"{baking_session['title']} 상세 정보",
        "세션 기본 정보, 참여 부원, 진행 레시피와 필요 재료를 관리합니다.",
    )

    if st.button("세션 목록으로 이동"):
        st.session_state["selected_session_id"] = None
        st.rerun()

    _can_write = has_role("admin", "manager")

    session_members_df = load_session_members(session_id)
    session_recipes_df = load_session_recipes(session_id)

    render_section_header("세션 요약")
    summary_col1, summary_col2, summary_col3, summary_col4 = st.columns(4)

    with summary_col1:
        st.metric(
            "날짜",
            pd.to_datetime(baking_session["session_date"]).strftime("%Y-%m-%d"),
        )
    with summary_col2:
        st.metric(
            "상태",
            STATUS_LABELS.get(baking_session["status"], baking_session["status"]),
        )
    with summary_col3:
        st.metric("참여 부원", f"{len(session_members_df)}명")
    with summary_col4:
        st.metric("진행 레시피", f"{len(session_recipes_df)}개")


    if baking_session["status"] != "completed":
        st.divider()
        render_section_header("세션 완료 처리")
        if not _can_write:
            st.info(PERMISSION_MSG)
        else:
            danger_notice(
                "세션 완료 처리",
                "세션 상태만 완료로 변경합니다. 재고 차감과 거래 내역 생성은 수행되지 않습니다.",
            )
        confirm_completion = st.checkbox(
            "재고 차감 없이 세션 상태만 완료로 변경하는 것에 동의합니다.",
            key=f"confirm_session_completion_{session_id}",
            disabled=not _can_write,
        )

        if _can_write and st.button(
            "재고 차감 없이 세션 완료 처리",
            disabled=not confirm_completion,
            key=f"complete_session_{session_id}",
        ):
            if mark_session_completed(session_id):
                log_activity(
                    "session_completed",
                    target_table="baking_sessions",
                    target_id=str(session_id),
                    description=f"세션 #{session_id} 완료 처리 (재고 차감 없음)",
                )
                st.session_state["session_detail_success"] = (
                    "베이킹 세션이 완료 처리되었습니다. "
                    "재고는 변경되지 않았습니다."
                )
                st.rerun()

    st.divider()
    render_section_header("세션 기본 정보 수정")
    if not _can_write:
        st.info(PERMISSION_MSG)

    with st.expander("세션 기본 정보 수정하기"):
        status_options = list(STATUS_LABELS.keys())
        current_status = baking_session["status"]
        status_index = (
            status_options.index(current_status)
            if current_status in status_options
            else 0
        )

        with st.form("update_baking_session_form"):
            update_col1, update_col2 = st.columns(2)

            with update_col1:
                updated_date = st.date_input(
                    "세션 날짜",
                    value=pd.to_datetime(baking_session["session_date"]).date(),
                )
                updated_status = st.selectbox(
                    "상태",
                    options=status_options,
                    index=status_index,
                    format_func=lambda status: STATUS_LABELS[status],
                )

            with update_col2:
                updated_title = st.text_input(
                    "세션명",
                    value=baking_session["title"],
                )
                current_memo = ""
                if pd.notna(baking_session["memo"]):
                    current_memo = baking_session["memo"]
                updated_memo = st.text_area("메모", value=current_memo)

            submitted_update = st.form_submit_button("세션 기본 정보 수정", type="primary", disabled=not _can_write)

            if submitted_update and _can_write:
                if not updated_title.strip():
                    st.error("세션명을 입력해 주세요.")
                else:
                    is_success = update_session(
                        session_id=session_id,
                        session_date=updated_date,
                        title=updated_title.strip(),
                        status=updated_status,
                        memo=updated_memo.strip(),
                    )
                    if is_success:
                        log_activity(
                            "session_updated",
                            target_table="baking_sessions",
                            target_id=str(session_id),
                            description=f"세션 #{session_id} 기본 정보 수정: '{updated_title.strip()}'",
                        )
                        st.session_state["session_detail_success"] = (
                            "세션 기본 정보가 수정되었습니다."
                        )
                        st.rerun()

    st.divider()
    render_section_header("참여 부원 관리")
    if not _can_write:
        st.info(PERMISSION_MSG)

    all_members_df = load_members()
    assigned_member_ids = set()

    if session_members_df.empty:
        st.info("등록된 참여 부원이 없습니다.")
    else:
        assigned_member_ids = {
            str(member_id)
            for member_id in session_members_df["member_id"].tolist()
        }
        member_display_df = session_members_df.copy()
        member_display_df["role"] = member_display_df["role"].map(
            lambda role: SESSION_ROLE_LABELS.get(role, role)
        )
        member_display_df = member_display_df.rename(
            columns={
                "name": "이름",
                "student_id": "학번",
                "role": "세션 역할",
            },
        )[["이름", "학번", "세션 역할"]]
        st.dataframe(member_display_df, use_container_width=True, hide_index=True)

    member_tab_add, member_tab_remove = st.tabs(["참여 부원 추가", "참여 부원 제거"])

    with member_tab_add:
        available_members_df = all_members_df
        if not all_members_df.empty:
            available_members_df = all_members_df[
                ~all_members_df["id"].astype(str).isin(assigned_member_ids)
            ].copy()

        if available_members_df.empty:
            st.info("추가할 수 있는 부원이 없습니다.")
        else:
            member_label_map = {
                row["id"]: f"{row['name']} ({row['student_id']} / {row['role']})"
                for _, row in available_members_df.iterrows()
            }

            with st.form("add_session_member_form", clear_on_submit=True):
                selected_member_id = st.selectbox(
                    "추가할 부원",
                    options=list(member_label_map.keys()),
                    format_func=lambda member_id: member_label_map[member_id],
                )
                selected_member_role = st.selectbox(
                    "세션 역할",
                    options=list(SESSION_ROLE_LABELS.keys()),
                    format_func=lambda role: SESSION_ROLE_LABELS[role],
                )
                submitted_member = st.form_submit_button("참여 부원 추가", type="primary", disabled=not _can_write)

                if submitted_member and _can_write:
                    is_success = add_session_member(
                        session_id=session_id,
                        member_id=selected_member_id,
                        role=selected_member_role,
                    )
                    if is_success:
                        log_activity(
                            "session_member_added",
                            target_table="baking_session_members",
                            target_id=str(session_id),
                            description=f"세션 #{session_id}에 부원 추가: {member_label_map.get(selected_member_id, str(selected_member_id))}",
                        )
                        st.session_state["session_detail_success"] = (
                            "참여 부원이 추가되었습니다."
                        )
                        st.rerun()

    with member_tab_remove:
        if session_members_df.empty:
            st.info("제거할 참여 부원이 없습니다.")
        else:
            remove_member_label_map = {
                row["member_id"]: (
                    f"{row['name']} ({row['student_id']} / "
                    f"{SESSION_ROLE_LABELS.get(row['role'], row['role'])})"
                )
                for _, row in session_members_df.iterrows()
            }
            selected_remove_member_id = st.selectbox(
                "제거할 참여 부원",
                options=list(remove_member_label_map.keys()),
                format_func=lambda member_id: remove_member_label_map[member_id],
                key="remove_session_member_selectbox",
            )
            danger_notice(
                "참여 부원 제거",
                "선택한 부원을 이 세션의 참여 명단에서 제거합니다.",
            )
            confirm_remove_member = st.checkbox(
                "선택한 부원을 이 세션에서 제거하는 것에 동의합니다.",
                key=f"confirm_remove_session_member_{session_id}",
            )

            if _can_write and st.button(
                "선택한 참여 부원 제거",
                disabled=not confirm_remove_member,
                key="remove_session_member_button",
            ):
                is_success = remove_session_member(
                    session_id=session_id,
                    member_id=selected_remove_member_id,
                )
                if is_success:
                    log_activity(
                        "session_member_removed",
                        target_table="baking_session_members",
                        target_id=str(session_id),
                        description=f"세션 #{session_id}에서 부원 제거: {remove_member_label_map.get(selected_remove_member_id, str(selected_remove_member_id))}",
                    )
                    st.session_state["session_detail_success"] = (
                        "참여 부원이 제거되었습니다."
                    )
                    st.rerun()

    st.divider()
    render_section_header("세션 레시피 관리")
    if not _can_write:
        st.info(PERMISSION_MSG)

    all_recipes_df = load_recipes()
    assigned_recipe_ids = set()

    if session_recipes_df.empty:
        st.info("등록된 세션 레시피가 없습니다.")
    else:
        assigned_recipe_ids = {
            str(recipe_id)
            for recipe_id in session_recipes_df["recipe_id"].tolist()
        }
        recipe_display_df = session_recipes_df.rename(
            columns={
                "name": "레시피명",
                "category": "분류",
                "target_quantity": "계획 수량",
                "unit_type": "단위",
            },
        )[["레시피명", "분류", "계획 수량", "단위"]]
        st.dataframe(recipe_display_df, use_container_width=True, hide_index=True)

    recipe_tab_add, recipe_tab_remove = st.tabs(
        ["세션 레시피 추가", "세션 레시피 제거"]
    )

    with recipe_tab_add:
        available_recipes_df = all_recipes_df
        if not all_recipes_df.empty:
            available_recipes_df = all_recipes_df[
                ~all_recipes_df["id"].astype(str).isin(assigned_recipe_ids)
            ].copy()

        if available_recipes_df.empty:
            st.info("추가할 수 있는 레시피가 없습니다.")
        else:
            recipe_label_map = {
                row["id"]: (
                    f"{row['name']} ({row['category']} / "
                    f"기준 {row['base_unit_count']}{row['unit_type']})"
                )
                for _, row in available_recipes_df.iterrows()
            }

            with st.form("add_session_recipe_form", clear_on_submit=True):
                selected_recipe_id = st.selectbox(
                    "추가할 레시피",
                    options=list(recipe_label_map.keys()),
                    format_func=lambda recipe_id: recipe_label_map[recipe_id],
                )
                target_quantity = st.number_input(
                    "계획 생산 수량",
                    min_value=1,
                    value=1,
                    step=1,
                )
                submitted_recipe = st.form_submit_button("세션 레시피 추가", type="primary", disabled=not _can_write)

                if submitted_recipe and _can_write:
                    is_success = add_session_recipe(
                        session_id=session_id,
                        recipe_id=selected_recipe_id,
                        target_quantity=target_quantity,
                    )
                    if is_success:
                        log_activity(
                            "session_recipe_added",
                            target_table="session_recipes",
                            target_id=str(session_id),
                            description=f"세션 #{session_id}에 레시피 추가: {recipe_label_map.get(selected_recipe_id, str(selected_recipe_id))}",
                        )
                        st.session_state["session_detail_success"] = (
                            "세션 레시피가 추가되었습니다."
                        )
                        st.rerun()

    with recipe_tab_remove:
        if session_recipes_df.empty:
            st.info("제거할 세션 레시피가 없습니다.")
        else:
            remove_recipe_label_map = {
                row["recipe_id"]: (
                    f"{row['name']} / 계획 수량: "
                    f"{row['target_quantity']}{row['unit_type']}"
                )
                for _, row in session_recipes_df.iterrows()
            }
            selected_remove_recipe_id = st.selectbox(
                "제거할 세션 레시피",
                options=list(remove_recipe_label_map.keys()),
                format_func=lambda recipe_id: remove_recipe_label_map[recipe_id],
                key="remove_session_recipe_selectbox",
            )
            danger_notice(
                "세션 레시피 제거",
                "선택한 레시피와 계획 수량을 이 세션에서 제거합니다.",
            )
            confirm_remove_recipe = st.checkbox(
                "선택한 레시피를 이 세션에서 제거하는 것에 동의합니다.",
                key=f"confirm_remove_session_recipe_{session_id}",
            )

            if _can_write and st.button(
                "선택한 세션 레시피 제거",
                disabled=not confirm_remove_recipe,
                key="remove_session_recipe_button",
            ):
                is_success = remove_session_recipe(
                    session_id=session_id,
                    recipe_id=selected_remove_recipe_id,
                )
                if is_success:
                    log_activity(
                        "session_recipe_removed",
                        target_table="session_recipes",
                        target_id=str(session_id),
                        description=f"세션 #{session_id}에서 레시피 제거: {remove_recipe_label_map.get(selected_remove_recipe_id, str(selected_remove_recipe_id))}",
                    )
                    st.session_state["session_detail_success"] = (
                        "세션 레시피가 제거되었습니다."
                    )
                    st.rerun()


    st.divider()
    render_section_header("필요 재료 요약")

    required_ingredients_df = load_required_ingredients(session_id)

    if session_recipes_df.empty:
        st.info("필요 재료를 계산하려면 먼저 세션 레시피를 등록해 주세요.")
    elif required_ingredients_df.empty:
        st.info("등록된 세션 레시피에 필요한 재료 정보가 없습니다.")
    else:
        ingredient_summary_df = required_ingredients_df.copy()
        ingredient_summary_df["stock_status"] = ingredient_summary_df[
            "stock_status"
        ].map(
            {
                "sufficient": "충분",
                "shortage": "부족",
            }
        )
        ingredient_summary_df = ingredient_summary_df.rename(
            columns={
                "ingredient_name": "재료명",
                "required_quantity": "필요 수량",
                "unit": "단위",
                "current_usable_stock_quantity": "사용 가능 재고 수량",
                "shortage_quantity": "부족 수량",
                "stock_status": "재고 상태",
                "estimated_cost": "예상 비용",
            }
        )

        st.dataframe(
            ingredient_summary_df[
                [
                    "재료명",
                    "필요 수량",
                    "단위",
                    "사용 가능 재고 수량",
                    "부족 수량",
                    "재고 상태",
                    "예상 비용",
                ]
            ],
            use_container_width=True,
            hide_index=True,
            column_config={
                "필요 수량": st.column_config.NumberColumn(format="%.2f"),
                "사용 가능 재고 수량": st.column_config.NumberColumn(format="%.2f"),
                "부족 수량": st.column_config.NumberColumn(format="%.2f"),
                "예상 비용": st.column_config.NumberColumn(
                    format="₩ %.0f",
                ),
            },
        )

        shortage_count = int(
            (required_ingredients_df["stock_status"] == "shortage").sum()
        )
        total_estimated_cost = required_ingredients_df[
            "estimated_cost"
        ].sum()

        metric_col1, metric_col2 = st.columns(2)
        with metric_col1:
            st.metric("부족 재료", f"{shortage_count}개")
        with metric_col2:
            st.metric("총 예상 재료비", f"{total_estimated_cost:,.0f}원")

        if shortage_count > 0:
            st.warning(
                f"사용 가능 재고가 부족한 재료가 {shortage_count}개 있습니다."
            )
        else:
            st.success("사용 가능 재고로 필요한 재료를 모두 충당할 수 있습니다.")

    st.divider()
    render_section_header("장보기 리스트")

    if session_recipes_df.empty:
        st.info("장보기 리스트를 생성하려면 먼저 세션 레시피를 등록해 주세요.")
    elif required_ingredients_df.empty:
        st.info("등록된 세션 레시피에 필요한 재료 정보가 없습니다.")
    else:
        shopping_list_df = required_ingredients_df[
            required_ingredients_df["shortage_quantity"] > 0
        ].copy()

        if shopping_list_df.empty:
            st.success(
                "현재 재고로 세션 진행이 가능하므로 추가 구매가 필요하지 않습니다."
            )
        else:
            shopping_list_df["estimated_purchase_cost"] = (
                shopping_list_df["shortage_quantity"]
                * shopping_list_df["unit_price"]
            )
            total_purchase_cost = shopping_list_df[
                "estimated_purchase_cost"
            ].sum()

            shopping_display_df = shopping_list_df.rename(
                columns={
                    "ingredient_name": "재료명",
                    "shortage_quantity": "부족 수량",
                    "unit": "단위",
                    "unit_price": "기준 단가",
                    "estimated_purchase_cost": "예상 구매 비용",
                }
            )[
                ["재료명", "부족 수량", "단위", "기준 단가", "예상 구매 비용"]
            ]

            st.dataframe(
                shopping_display_df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "부족 수량": st.column_config.NumberColumn(format="%.2f"),
                    "기준 단가": st.column_config.NumberColumn(format="₩ %.0f"),
                    "예상 구매 비용": st.column_config.NumberColumn(
                        format="₩ %.0f",
                    ),
                },
            )
            st.metric(
                "총 예상 구매 비용",
                f"{total_purchase_cost:,.0f}원",
            )

            shopping_item_label_map = {
                int(row["ingredient_id"]): (
                    f"{row['ingredient_name']} / "
                    f"부족 {format_ingredient_quantity(row['shortage_quantity'], row['unit'])} / "
                    f"예상 {float(row['estimated_purchase_cost']):,.0f}원"
                )
                for _, row in shopping_list_df.iterrows()
            }
            selected_shopping_ingredient_id = st.selectbox(
                "구매 등록으로 보낼 재료 선택",
                options=list(shopping_item_label_map.keys()),
                format_func=lambda ingredient_id: (
                    shopping_item_label_map[ingredient_id]
                ),
                key=f"shopping_purchase_ingredient_{session_id}",
            )
            selected_shopping_item = shopping_list_df[
                shopping_list_df["ingredient_id"]
                == selected_shopping_ingredient_id
            ].iloc[0]

            if st.button(
                "이 재료 구매 등록으로 보내기",
                key=f"send_shopping_item_to_purchase_{session_id}",
            ):
                st.session_state["prefill_purchase_ingredient_id"] = int(
                    selected_shopping_item["ingredient_id"]
                )
                st.session_state["prefill_purchase_ingredient_name"] = str(
                    selected_shopping_item["ingredient_name"]
                )
                st.session_state["prefill_purchase_quantity"] = float(
                    selected_shopping_item["shortage_quantity"]
                )
                st.session_state[
                    "prefill_purchase_estimated_cost"
                ] = float(
                    selected_shopping_item["estimated_purchase_cost"]
                )
                st.session_state[
                    "prefill_purchase_source_session_id"
                ] = int(session_id)
                st.session_state[
                    "prefill_purchase_source_session_title"
                ] = str(baking_session["title"])
                st.success(
                    "구매 등록 정보가 Ingredients 페이지로 전달되었습니다."
                )
                st.info(
                    "상단 메뉴에서 Ingredients를 열면 재료, 부족 수량과 "
                    "예상 구매 비용이 구매 등록 영역에 미리 입력됩니다."
                )
                st.markdown(
                    "[Ingredients 페이지로 이동](/Ingredients)"
                )

            shopping_csv = shopping_display_df.to_csv(
                index=False,
                encoding="utf-8-sig",
            )
            st.download_button(
                "장보기 리스트 CSV 다운로드",
                data=shopping_csv.encode("utf-8-sig"),
                file_name=f"session_{session_id}_shopping_list.csv",
                mime="text/csv",
                key=f"download_shopping_list_{session_id}",
            )

    st.divider()
    render_section_header("AI 세션 준비 요약")

    ai_summary_key = f"ai_session_preparation_summary_{session_id}"

    if session_recipes_df.empty:
        st.info(
            "AI 세션 준비 요약을 생성하려면 먼저 세션 레시피를 등록해 주세요."
        )
    else:
        try:
            gemini_api_key = st.secrets.get("GEMINI_API_KEY")
        except Exception:
            gemini_api_key = None

        gemini_key_available = bool(gemini_api_key)

        if not gemini_key_available:
            st.warning(
                "GEMINI_API_KEY가 설정되지 않아 AI 요약을 생성할 수 없습니다."
            )

        if st.button(
            "Gemini로 세션 준비 요약 생성",
            disabled=not gemini_key_available,
            key=f"generate_ai_session_summary_{session_id}",
        ):
            with st.spinner("Gemini가 세션 준비 내용을 정리하고 있습니다."):
                try:
                    st.session_state[ai_summary_key] = (
                        generate_session_preparation_summary(
                            gemini_api_key,
                            baking_session,
                            session_recipes_df,
                            required_ingredients_df,
                        )
                    )
                except Exception as error:
                    st.error(
                        get_gemini_error_message(error, gemini_api_key)
                    )

        if ai_summary_key in st.session_state:
            st.markdown(st.session_state[ai_summary_key])

    st.divider()
    render_section_header("FEFO 재고 차감 미리보기")

    fefo_preview_df = pd.DataFrame()
    fefo_shortages = []

    if session_recipes_df.empty:
        st.info("FEFO 미리보기를 생성하려면 먼저 세션 레시피를 등록해 주세요.")
    elif required_ingredients_df.empty:
        st.info("등록된 세션 레시피에 필요한 재료 정보가 없어 FEFO 미리보기를 생성할 수 없습니다.")
    else:
        fefo_preview_df, fefo_shortages = load_fefo_deduction_preview(session_id)

        if fefo_preview_df.empty:
            st.info("FEFO 미리보기에 표시할 사용 가능 재고 배치가 없습니다.")
        else:
            fefo_display_df = fefo_preview_df.drop(
                columns=["ingredient_id"]
            ).rename(
                columns={
                    "ingredient_name": "재료명",
                    "stock_batch_id": "재고 배치 ID",
                    "expiration_date": "유통기한",
                    "available_quantity": "사용 가능 수량",
                    "planned_deduction_quantity": "예정 차감 수량",
                    "remaining_quantity": "차감 후 잔여 수량",
                    "unit": "단위",
                }
            )
            fefo_display_df["유통기한"] = pd.to_datetime(
                fefo_display_df["유통기한"],
                errors="coerce",
            ).dt.strftime("%Y-%m-%d")
            fefo_display_df["유통기한"] = fefo_display_df[
                "유통기한"
            ].fillna("-")
            fefo_display_df["재고 배치 ID"] = fefo_display_df[
                "재고 배치 ID"
            ].map(
                lambda batch_id: (
                    "-"
                    if pd.isna(batch_id)
                    else str(int(batch_id))
                )
            )

            st.dataframe(
                fefo_display_df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "사용 가능 수량": st.column_config.NumberColumn(
                        format="%.2f",
                    ),
                    "예정 차감 수량": st.column_config.NumberColumn(
                        format="%.2f",
                    ),
                    "차감 후 잔여 수량": st.column_config.NumberColumn(
                        format="%.2f",
                    ),
                },
            )

        if fefo_shortages:
            shortage_text = ", ".join(
                (
                    f"{item['ingredient_name']} "
                    f"{format_ingredient_quantity(item['shortage_quantity'], item['unit'])} 부족"
                )
                for item in fefo_shortages
            )
            st.warning(
                "사용 가능한 재고 배치만으로 충당할 수 없는 재료가 있습니다: "
                f"{shortage_text}"
            )
        else:
            st.success(
                "모든 필요 재료를 유통기한이 빠른 재고 배치부터 충당할 수 있습니다."
            )

    st.info(
        "FEFO 표는 읽기 전용 미리보기입니다. 재고 수량과 거래 내역은 변경되지 않습니다."
    )

    st.divider()
    render_section_header("FEFO 재고 차감 실행")
    if not _can_write:
        st.info(PERMISSION_MSG)

    deduction_log_status = session_has_deduction_logs(session_id)
    already_deducted = deduction_log_status is True
    log_check_failed = deduction_log_status is None
    session_completed = baking_session["status"] == "completed"
    deduction_blocked = (
        session_completed
        or already_deducted
        or log_check_failed
        or session_recipes_df.empty
        or required_ingredients_df.empty
        or fefo_preview_df.empty
        or bool(fefo_shortages)
    )

    if session_completed:
        st.info("이미 완료된 세션이므로 FEFO 재고 차감을 실행할 수 없습니다.")
    elif already_deducted:
        st.info("이미 재고 차감 이력이 있는 세션이므로 중복 차감할 수 없습니다.")
    elif log_check_failed:
        st.warning("재고 차감 이력을 확인할 수 없어 실행을 안전하게 중단했습니다.")
    elif session_recipes_df.empty:
        st.info("재고를 차감하려면 먼저 세션 레시피를 등록해 주세요.")
    elif required_ingredients_df.empty:
        st.info("차감할 필요 재료 정보가 없습니다.")
    elif fefo_preview_df.empty:
        st.warning("FEFO 차감 계획을 생성할 수 없어 실행을 중단했습니다.")
    elif fefo_shortages:
        st.warning("재고가 부족한 재료가 있어 FEFO 재고 차감을 실행할 수 없습니다.")
    else:
        danger_notice(
            "실제 재고 차감",
            (
                "미리보기의 FEFO 순서대로 실제 재고 수량을 차감하고 "
                "차감 로그를 기록한 뒤 세션을 완료 처리합니다."
            ),
        )

    confirm_fefo_deduction = st.checkbox(
        "실제 재고가 변경되며 이 작업을 되돌릴 수 없음을 확인했습니다.",
        disabled=not _can_write or deduction_blocked,
        key=f"confirm_fefo_deduction_{session_id}",
    )

    if _can_write and st.button(
        "FEFO 방식으로 재고 차감 및 세션 완료",
        disabled=deduction_blocked or not confirm_fefo_deduction,
        type="primary",
        key=f"execute_fefo_deduction_{session_id}",
    ):
        is_success, message = execute_fefo_deduction(session_id)

        if is_success:
            log_activity(
                "fefo_deducted",
                target_table="baking_sessions",
                target_id=str(session_id),
                description=f"세션 #{session_id} FEFO 재고 차감 실행 완료",
            )
            st.session_state["session_detail_success"] = message
            st.rerun()
        elif message:
            st.warning(message)


    st.divider()
    render_section_header("재고 차감 이력")

    deduction_history_df = load_session_deduction_history(session_id)

    if deduction_history_df.empty:
        st.info("이 세션의 재고 차감 이력이 없습니다.")
    else:
        history_display_df = deduction_history_df.copy()
        history_display_df["expiration_date"] = pd.to_datetime(
            history_display_df["expiration_date"],
            errors="coerce",
        ).dt.strftime("%Y-%m-%d")
        history_display_df["created_at"] = pd.to_datetime(
            history_display_df["created_at"],
            errors="coerce",
        ).dt.strftime("%Y-%m-%d %H:%M:%S")
        history_display_df = history_display_df.rename(
            columns={
                "ingredient_name": "재료명",
                "stock_batch_id": "재고 배치 ID",
                "expiration_date": "유통기한",
                "deducted_quantity": "차감 수량",
                "created_at": "차감 일시",
            }
        )

        st.dataframe(
            history_display_df[
                ["재료명", "재고 배치 ID", "유통기한", "차감 수량", "차감 일시"]
            ],
            use_container_width=True,
            hide_index=True,
            column_config={
                "차감 수량": st.column_config.NumberColumn(format="%.2f"),
            },
        )

    st.divider()
    render_section_header("세션 완료 리포트")

    if deduction_history_df.empty:
        st.info(
            "아직 재고 차감 이력이 없어 완료 리포트를 생성할 수 없습니다."
        )
    else:
        used_ingredients_df = load_session_completion_usage(session_id)
        total_estimated_cost = (
            0.0
            if used_ingredients_df.empty
            else float(used_ingredients_df["estimated_used_cost"].sum())
        )

        report_info_col1, report_info_col2 = st.columns(2)

        with report_info_col1:
            st.write(f"**세션명:** {baking_session['title']}")
            st.write(
                "**세션 날짜:** "
                f"{pd.to_datetime(baking_session['session_date']).strftime('%Y-%m-%d')}"
            )

        with report_info_col2:
            st.write(
                "**상태:** "
                f"{STATUS_LABELS.get(baking_session['status'], baking_session['status'])}"
            )
            session_memo = baking_session.get("memo")
            memo_display = (
                "없음"
                if pd.isna(session_memo) or not str(session_memo).strip()
                else str(session_memo)
            )
            st.write(f"**메모:** {memo_display}")

        report_member_col, report_recipe_col = st.columns(2)

        with report_member_col:
            st.markdown("**참여 부원**")
            if session_members_df.empty:
                st.info("등록된 참여 부원이 없습니다.")
            else:
                report_members_df = session_members_df.copy()
                report_members_df["role"] = report_members_df["role"].map(
                    lambda role: SESSION_ROLE_LABELS.get(role, role)
                )
                report_members_df = report_members_df.rename(
                    columns={
                        "name": "부원명",
                        "role": "역할",
                    }
                )
                st.dataframe(
                    report_members_df[["부원명", "역할"]],
                    use_container_width=True,
                    hide_index=True,
                )

        with report_recipe_col:
            st.markdown("**선택 레시피**")
            if session_recipes_df.empty:
                st.info("등록된 세션 레시피가 없습니다.")
            else:
                report_recipes_df = session_recipes_df.rename(
                    columns={
                        "name": "레시피명",
                        "target_quantity": "목표 수량",
                        "unit_type": "단위",
                    }
                )
                st.dataframe(
                    report_recipes_df[["레시피명", "목표 수량", "단위"]],
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "목표 수량": st.column_config.NumberColumn(
                            format="%.2f",
                        ),
                    },
                )

        st.markdown("**사용 재료 요약**")

        if used_ingredients_df.empty:
            st.info("집계할 재료 사용량이 없습니다.")
        else:
            used_ingredients_display_df = used_ingredients_df.rename(
                columns={
                    "ingredient_name": "재료명",
                    "total_deducted_quantity": "총 차감 수량",
                    "unit": "단위",
                    "estimated_used_cost": "예상 사용 비용",
                }
            )
            st.dataframe(
                used_ingredients_display_df[
                    [
                        "재료명",
                        "총 차감 수량",
                        "단위",
                        "예상 사용 비용",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "총 차감 수량": st.column_config.NumberColumn(
                        format="%.2f",
                    ),
                    "예상 사용 비용": st.column_config.NumberColumn(
                        format="₩ %.0f",
                    ),
                },
            )

        st.metric(
            "총 예상 재료비",
            f"{total_estimated_cost:,.0f}원",
        )

        st.markdown("**차감 재고 배치 상세**")
        report_batch_df = deduction_history_df.copy()
        report_batch_df["expiration_date"] = pd.to_datetime(
            report_batch_df["expiration_date"],
            errors="coerce",
        ).dt.strftime("%Y-%m-%d")
        report_batch_df["created_at"] = pd.to_datetime(
            report_batch_df["created_at"],
            errors="coerce",
        ).dt.strftime("%Y-%m-%d %H:%M:%S")
        report_batch_df = report_batch_df.rename(
            columns={
                "ingredient_name": "재료명",
                "stock_batch_id": "재고 배치 ID",
                "expiration_date": "유통기한",
                "deducted_quantity": "차감 수량",
                "created_at": "차감 일시",
            }
        )
        st.dataframe(
            report_batch_df[
                [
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

        completion_summary_key = (
            f"ai_session_completion_summary_{session_id}"
        )

        try:
            gemini_api_key = st.secrets.get("GEMINI_API_KEY")
        except Exception:
            gemini_api_key = None

        gemini_key_available = bool(gemini_api_key)

        if not gemini_key_available:
            st.warning(
                "GEMINI_API_KEY가 설정되지 않아 세션 완료 요약을 생성할 수 없습니다."
            )

        if st.button(
            "Gemini로 세션 완료 요약 생성",
            disabled=not gemini_key_available,
            key=f"generate_session_completion_summary_{session_id}",
        ):
            with st.spinner("Gemini가 세션 완료 리포트를 정리하고 있습니다."):
                try:
                    st.session_state[completion_summary_key] = (
                        generate_session_completion_summary(
                            gemini_api_key,
                            baking_session,
                            session_members_df,
                            session_recipes_df,
                            used_ingredients_df,
                            total_estimated_cost,
                        )
                    )
                except Exception as error:
                    st.error(
                        get_gemini_error_message(
                            error,
                            gemini_api_key,
                        )
                    )

        if completion_summary_key in st.session_state:
            st.markdown(st.session_state[completion_summary_key])

