import _asbo_bootstrap  # noqa: F401  (puts src/ on sys.path)
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from asbo.core.database import run_query
from asbo.core.auth import require_login
from asbo.ui.layout import render_page_header, render_section_header
from asbo.ui.navigation import render_grouped_sidebar_nav, render_top_nav
from asbo.ui.styles import apply_global_style


st.set_page_config(
    page_title="ASBO Session Inventory Conflict Analysis",
    page_icon="!",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Session Inventory Conflict")
render_top_nav("Session Inventory Conflict")

render_page_header(
    "세션 재고 충돌 분석",
    "선택 기간의 예정 세션들이 같은 재고를 함께 사용할 때 발생할 수 있는 부족과 구매 필요 금액을 분석합니다.",
)


def load_planned_sessions(start_date, end_date):
    return run_query(
        f"""
        SELECT
            bs.id AS session_id,
            bs.title AS session_title,
            bs.session_date,
            bs.status,
            COUNT(DISTINCT sr.recipe_id) AS recipe_count,
            COUNT(DISTINCT sm.member_id) AS member_count
        FROM baking_sessions AS bs
        LEFT JOIN session_recipes AS sr
          ON sr.session_id = bs.id
        LEFT JOIN session_members AS sm
          ON sm.session_id = bs.id
        WHERE bs.status = 'planned'
          AND bs.session_date >= DATE '{start_date.isoformat()}'
          AND bs.session_date <= DATE '{end_date.isoformat()}'
        GROUP BY
            bs.id,
            bs.title,
            bs.session_date,
            bs.status
        ORDER BY bs.session_date, bs.id;
        """,
        "분석 대상 예정 세션을 불러오는 중 오류가 발생했습니다.", ttl=90)


def load_session_ingredient_requirements(start_date, end_date):
    return run_query(
        f"""
        SELECT
            bs.id AS session_id,
            bs.title AS session_title,
            bs.session_date,
            ri.ingredient_id,
            im.name AS ingredient_name,
            im.unit,
            im.unit_price,
            SUM(
                CASE
                    WHEN r.base_unit_count > 0
                     AND sr.target_quantity > 0
                     AND ri.required_quantity > 0
                    THEN ri.required_quantity
                        * (
                            sr.target_quantity::numeric
                            / r.base_unit_count
                        )
                    ELSE 0
                END
            ) AS required_quantity,
            BOOL_OR(
                r.base_unit_count IS NULL
                OR r.base_unit_count <= 0
                OR sr.target_quantity IS NULL
                OR sr.target_quantity <= 0
                OR ri.required_quantity IS NULL
                OR ri.required_quantity <= 0
                OR im.id IS NULL
            ) AS needs_check
        FROM baking_sessions AS bs
        JOIN session_recipes AS sr
          ON sr.session_id = bs.id
        JOIN recipes AS r
          ON r.id = sr.recipe_id
        JOIN recipe_ingredients AS ri
          ON ri.recipe_id = r.id
        LEFT JOIN ingredient_master AS im
          ON im.id = ri.ingredient_id
        WHERE bs.status = 'planned'
          AND bs.session_date >= DATE '{start_date.isoformat()}'
          AND bs.session_date <= DATE '{end_date.isoformat()}'
        GROUP BY
            bs.id,
            bs.title,
            bs.session_date,
            ri.ingredient_id,
            im.name,
            im.unit,
            im.unit_price
        ORDER BY bs.session_date, bs.id, im.name;
        """,
        "세션별 필요 재료를 불러오는 중 오류가 발생했습니다.", ttl=90)


def load_usable_stock():
    return run_query(
        """
        SELECT
            ingredient_id,
            SUM(current_quantity) AS usable_stock_quantity
        FROM stock_batches
        WHERE current_quantity > 0
          AND expiration_date >= CURRENT_DATE
        GROUP BY ingredient_id;
        """,
        "현재 사용 가능한 재고를 불러오는 중 오류가 발생했습니다.", ttl=90)


def format_quantity(value):
    number = float(value or 0)
    return f"{number:,.3f}".rstrip("0").rstrip(".") or "0"


def format_money(value):
    return f"{float(value or 0):,.0f}원"


def build_conflict_analysis(requirements_df, stock_df):
    columns = [
        "ingredient_id",
        "ingredient_name",
        "unit",
        "usable_stock_quantity",
        "total_required_quantity",
        "shortage_quantity",
        "unit_price",
        "estimated_purchase_cost",
        "status",
    ]
    if requirements_df.empty:
        return pd.DataFrame(columns=columns)

    requirements = requirements_df.copy()
    requirements["required_quantity"] = pd.to_numeric(
        requirements["required_quantity"],
        errors="coerce",
    ).fillna(0)
    requirements["unit_price"] = pd.to_numeric(
        requirements["unit_price"],
        errors="coerce",
    ).fillna(0)
    requirements["needs_check"] = requirements[
        "needs_check"
    ].fillna(False).astype(bool)
    requirements["ingredient_name"] = requirements[
        "ingredient_name"
    ].fillna("재료 정보 없음")
    requirements["unit"] = requirements["unit"].fillna("")

    if stock_df.empty:
        stock_map = {}
    else:
        stock = stock_df.copy()
        stock["usable_stock_quantity"] = pd.to_numeric(
            stock["usable_stock_quantity"],
            errors="coerce",
        ).fillna(0)
        stock_map = stock.set_index("ingredient_id")[
            "usable_stock_quantity"
        ].to_dict()

    rows = []
    for ingredient_id, group in requirements.groupby(
        "ingredient_id",
        dropna=False,
        sort=False,
    ):
        first = group.iloc[0]
        total_required = float(group["required_quantity"].sum())
        usable_stock = float(stock_map.get(ingredient_id, 0) or 0)
        shortage = max(total_required - usable_stock, 0)
        unit_price = float(group["unit_price"].max() or 0)
        needs_check = bool(group["needs_check"].any())
        needs_check = (
            needs_check
            or pd.isna(ingredient_id)
            or not str(first["ingredient_name"]).strip()
            or total_required <= 0
        )

        if needs_check:
            status = "확인 필요"
        elif shortage > 0:
            status = "부족"
        else:
            status = "충분"

        rows.append(
            {
                "ingredient_id": ingredient_id,
                "ingredient_name": first["ingredient_name"],
                "unit": first["unit"],
                "usable_stock_quantity": usable_stock,
                "total_required_quantity": total_required,
                "shortage_quantity": shortage,
                "unit_price": unit_price,
                "estimated_purchase_cost": shortage * unit_price,
                "status": status,
            }
        )

    result = pd.DataFrame(rows, columns=columns)
    status_order = {"부족": 0, "확인 필요": 1, "충분": 2}
    result["_status_order"] = result["status"].map(status_order).fillna(9)
    result = result.sort_values(
        ["_status_order", "estimated_purchase_cost", "ingredient_name"],
        ascending=[True, False, True],
    ).drop(columns="_status_order")
    return result.reset_index(drop=True)


def build_session_summary(sessions_df, requirements_df, analysis_df):
    if sessions_df.empty:
        return pd.DataFrame()

    result = sessions_df.copy()
    numeric_columns = ["recipe_count", "member_count"]
    for column in numeric_columns:
        result[column] = pd.to_numeric(
            result[column],
            errors="coerce",
        ).fillna(0).astype(int)

    if requirements_df.empty:
        required_counts = {}
    else:
        valid_requirements = requirements_df.copy()
        valid_requirements["required_quantity"] = pd.to_numeric(
            valid_requirements["required_quantity"],
            errors="coerce",
        ).fillna(0)
        required_counts = (
            valid_requirements[
                valid_requirements["required_quantity"] > 0
            ]
            .groupby("session_id")["ingredient_id"]
            .nunique()
            .to_dict()
        )

    shortage_ids = set(
        analysis_df.loc[
            analysis_df["status"] == "부족",
            "ingredient_id",
        ].tolist()
    )
    if requirements_df.empty or not shortage_ids:
        affected_sessions = set()
    else:
        affected_sessions = set(
            requirements_df.loc[
                requirements_df["ingredient_id"].isin(shortage_ids),
                "session_id",
            ].tolist()
        )

    result["required_ingredient_count"] = result["session_id"].map(
        required_counts
    ).fillna(0).astype(int)
    result["has_shortage"] = result["session_id"].map(
        lambda session_id: (
            "있음" if session_id in affected_sessions else "없음"
        )
    )
    return result


today = date.today()
date_columns = st.columns(2)
with date_columns[0]:
    start_date = st.date_input(
        "시작 날짜",
        value=today,
        key="session_conflict_start_date",
    )
with date_columns[1]:
    end_date = st.date_input(
        "종료 날짜",
        value=today + timedelta(days=30),
        key="session_conflict_end_date",
    )

if start_date > end_date:
    st.error("종료 날짜는 시작 날짜보다 빠를 수 없습니다.")
    st.stop()

sessions_df = load_planned_sessions(start_date, end_date)

if sessions_df.empty:
    st.info("선택한 기간에 분석할 예정 세션이 없습니다.")
else:
    requirements_df = load_session_ingredient_requirements(
        start_date,
        end_date,
    )
    stock_df = load_usable_stock()
    analysis_df = build_conflict_analysis(
        requirements_df,
        stock_df,
    )
    session_summary_df = build_session_summary(
        sessions_df,
        requirements_df,
        analysis_df,
    )

    session_count = int(len(sessions_df))
    required_ingredient_count = int(
        (
            analysis_df["total_required_quantity"] > 0
        ).sum()
    ) if not analysis_df.empty else 0
    conflict_count = int(
        (analysis_df["status"] == "부족").sum()
    ) if not analysis_df.empty else 0
    estimated_purchase_cost = float(
        analysis_df["estimated_purchase_cost"].sum()
    ) if not analysis_df.empty else 0.0

    render_section_header("기간 전체 재고 충돌 요약")
    metric_columns = st.columns(4)
    with metric_columns[0]:
        st.metric("분석 대상 세션 수", f"{session_count}개")
    with metric_columns[1]:
        st.metric(
            "총 필요 재료 종류 수",
            f"{required_ingredient_count}개",
        )
    with metric_columns[2]:
        st.metric("재고 충돌 재료 수", f"{conflict_count}개")
    with metric_columns[3]:
        st.metric(
            "예상 추가 구매 비용",
            format_money(estimated_purchase_cost),
        )

    if conflict_count > 0:
        st.warning(
            "선택한 기간의 예정 세션을 모두 진행하려면 일부 재료 구매가 필요합니다."
        )
    elif analysis_df.empty:
        st.info(
            "예정 세션은 있지만 등록된 필요 재료가 없어 "
            "재고 충돌을 계산할 수 없습니다."
        )
    else:
        st.success(
            "선택한 기간의 예정 세션은 현재 재고로 진행 가능합니다."
        )

    render_section_header("재료별 충돌 분석")
    if analysis_df.empty:
        st.info("선택한 세션에 계산 가능한 필요 재료가 없습니다.")
    else:
        display_df = analysis_df.copy()
        for column in (
            "usable_stock_quantity",
            "total_required_quantity",
            "shortage_quantity",
        ):
            display_df[column] = display_df[column].map(
                format_quantity
            )
        for column in (
            "unit_price",
            "estimated_purchase_cost",
        ):
            display_df[column] = display_df[column].map(
                format_money
            )
        display_df = display_df.rename(
            columns={
                "ingredient_name": "재료명",
                "unit": "단위",
                "usable_stock_quantity": "현재 사용 가능 재고",
                "total_required_quantity": "선택 기간 총 필요 수량",
                "shortage_quantity": "부족 수량",
                "unit_price": "기준 단가",
                "estimated_purchase_cost": "예상 추가 구매 비용",
                "status": "상태",
            }
        )
        display_columns = [
            "재료명",
            "단위",
            "현재 사용 가능 재고",
            "선택 기간 총 필요 수량",
            "부족 수량",
            "기준 단가",
            "예상 추가 구매 비용",
            "상태",
        ]
        st.dataframe(
            display_df[display_columns],
            use_container_width=True,
            hide_index=True,
        )

        csv_df = analysis_df.rename(
            columns={
                "ingredient_name": "재료명",
                "unit": "단위",
                "usable_stock_quantity": "현재 사용 가능 재고",
                "total_required_quantity": "선택 기간 총 필요 수량",
                "shortage_quantity": "부족 수량",
                "unit_price": "기준 단가",
                "estimated_purchase_cost": "예상 추가 구매 비용",
                "status": "상태",
            }
        )[display_columns]
        st.download_button(
            "재고 충돌 분석 CSV 다운로드",
            data=csv_df.to_csv(index=False).encode("utf-8-sig"),
            file_name=(
                f"session_inventory_conflict_"
                f"{start_date.isoformat()}_{end_date.isoformat()}.csv"
            ),
            mime="text/csv",
        )

    st.divider()
    render_section_header("세션별 영향 현황")
    session_display_df = session_summary_df.copy()
    session_display_df["session_date"] = pd.to_datetime(
        session_display_df["session_date"],
        errors="coerce",
    ).dt.strftime("%Y-%m-%d")
    session_display_df = session_display_df.rename(
        columns={
            "session_title": "세션명",
            "session_date": "세션 날짜",
            "recipe_count": "레시피 수",
            "member_count": "참여 부원 수",
            "required_ingredient_count": "필요 재료 수",
            "has_shortage": "부족 발생 여부",
        }
    )
    st.dataframe(
        session_display_df[
            [
                "세션명",
                "세션 날짜",
                "레시피 수",
                "참여 부원 수",
                "필요 재료 수",
                "부족 발생 여부",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )
    st.caption(
        "부족 발생 여부는 기간 전체 합산 기준으로 부족한 재료를 "
        "해당 세션이 사용하는지 보여줍니다."
    )

    shortage_df = analysis_df[
        analysis_df["status"] == "부족"
    ].copy()
    if not shortage_df.empty:
        st.divider()
        render_section_header("부족 재료별 세션 상세")
        for _, shortage_row in shortage_df.iterrows():
            ingredient_id = shortage_row["ingredient_id"]
            ingredient_name = shortage_row["ingredient_name"]
            unit = shortage_row["unit"]
            with st.expander(
                f"{ingredient_name} · 부족 "
                f"{format_quantity(shortage_row['shortage_quantity'])}"
                f"{unit}"
            ):
                ingredient_sessions_df = requirements_df[
                    requirements_df["ingredient_id"] == ingredient_id
                ].copy()
                ingredient_sessions_df["session_date"] = pd.to_datetime(
                    ingredient_sessions_df["session_date"],
                    errors="coerce",
                ).dt.strftime("%Y-%m-%d")
                ingredient_sessions_df["required_quantity"] = pd.to_numeric(
                    ingredient_sessions_df["required_quantity"],
                    errors="coerce",
                ).fillna(0).map(format_quantity)
                ingredient_sessions_df = ingredient_sessions_df.rename(
                    columns={
                        "session_title": "세션명",
                        "session_date": "세션 날짜",
                        "required_quantity": "필요 수량",
                    }
                )
                st.dataframe(
                    ingredient_sessions_df[
                        ["세션명", "세션 날짜", "필요 수량"]
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

                detail_columns = st.columns(3)
                with detail_columns[0]:
                    st.metric(
                        "기간 총 필요 수량",
                        f"{format_quantity(shortage_row['total_required_quantity'])}"
                        f"{unit}",
                    )
                with detail_columns[1]:
                    st.metric(
                        "사용 가능 재고",
                        f"{format_quantity(shortage_row['usable_stock_quantity'])}"
                        f"{unit}",
                    )
                with detail_columns[2]:
                    st.metric(
                        "부족 수량",
                        f"{format_quantity(shortage_row['shortage_quantity'])}"
                        f"{unit}",
                    )
