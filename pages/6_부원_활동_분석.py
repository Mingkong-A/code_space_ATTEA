import pandas as pd
import streamlit as st
from google import genai

from db_utils import run_query
from session_detail.session_detail import (
    GEMINI_SUMMARY_MODEL,
    get_gemini_error_message,
)
from auth import require_login
from ui_style import apply_global_style, render_page_header, render_grouped_sidebar_nav, render_top_nav, render_section_header


st.set_page_config(
    page_title="ASBO Member Analytics",
    page_icon="👥",
    layout="wide",
)

apply_global_style()
require_login()
render_grouped_sidebar_nav(active_page="Member Analytics")
render_top_nav("Member Analytics")

render_page_header(
    "부원 활동 분석 및 역할 추천",
    "세션 참여 기록과 제과·제빵 숙련도를 바탕으로 균형 있는 역할 배정을 지원합니다.",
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


def score_value(value):
    return 0.0 if pd.isna(value) else float(value)


def recommend_role(base_role, pastry_score, bakery_score):
    pastry = score_value(pastry_score)
    bakery = score_value(bakery_score)
    leadership_roles = {"회장", "부회장", "운영진"}
    leadership_note = (
        " 및 역할 균형 조정"
        if str(base_role).strip() in leadership_roles
        else ""
    )

    if pastry >= 70 and bakery >= 70:
        return f"메인 진행 보조 또는 조장{leadership_note}"
    if bakery >= 70 and bakery > pastry:
        return f"반죽/발효/오븐 관리{leadership_note}"
    if pastry >= 70 and pastry > bakery:
        return f"크림/데코/마무리 작업{leadership_note}"
    if pastry >= 50 and bakery >= 50:
        return f"공정 보조 및 작업 연결{leadership_note}"
    return f"보조 작업 및 재료 준비{leadership_note}"


def load_member_activity_summary():
    return run_query(
        """
        WITH participation AS (
            SELECT
                sm.member_id,
                COUNT(DISTINCT sm.session_id) AS participation_count,
                MAX(bs.session_date) AS latest_session_date,
                COUNT(
                    DISTINCT CASE
                        WHEN bs.session_date >= CURRENT_DATE - INTERVAL '30 days'
                        THEN sm.session_id
                    END
                ) AS recent_participation_count
            FROM session_members sm
            JOIN baking_sessions bs
                ON sm.session_id = bs.id
            GROUP BY sm.member_id
        )
        SELECT
            m.id AS member_id,
            m.name AS member_name,
            m.role AS base_role,
            m.pastry_score,
            m.bakery_score,
            COALESCE(p.participation_count, 0) AS participation_count,
            p.latest_session_date,
            COALESCE(p.recent_participation_count, 0)
                AS recent_participation_count
        FROM members m
        LEFT JOIN participation p
            ON m.id = p.member_id
        ORDER BY m.name;
        """,
        "부원 활동 요약을 불러오는 중 오류가 발생했습니다.",
    )


def load_member_role_history():
    return run_query(
        """
        SELECT
            m.name AS member_name,
            bs.title AS session_title,
            bs.session_date,
            sm.role AS session_role,
            bs.status AS session_status
        FROM session_members sm
        JOIN members m
            ON sm.member_id = m.id
        JOIN baking_sessions bs
            ON sm.session_id = bs.id
        ORDER BY bs.session_date DESC, bs.id DESC, m.name;
        """,
        "부원별 담당 역할 기록을 불러오는 중 오류가 발생했습니다.",
    )


def load_sessions():
    return run_query(
        """
        SELECT id, title, session_date, status
        FROM baking_sessions
        ORDER BY session_date DESC, id DESC;
        """,
        "세션 목록을 불러오는 중 오류가 발생했습니다.",
    )


def load_session_team(session_id):
    session_id = int(session_id)
    return run_query(
        f"""
        WITH participation AS (
            SELECT
                member_id,
                COUNT(DISTINCT session_id) AS participation_count
            FROM session_members
            GROUP BY member_id
        )
        SELECT
            m.id AS member_id,
            m.name AS member_name,
            m.role AS base_role,
            sm.role AS session_role,
            m.pastry_score,
            m.bakery_score,
            COALESCE(p.participation_count, 0) AS participation_count
        FROM session_members sm
        JOIN members m
            ON sm.member_id = m.id
        LEFT JOIN participation p
            ON m.id = p.member_id
        WHERE sm.session_id = {session_id}
        ORDER BY m.name;
        """,
        "선택한 세션의 참여 부원 정보를 불러오는 중 오류가 발생했습니다.",
    )


def build_team_advice_prompt(baking_session, team_df):
    session_date = pd.to_datetime(
        baking_session["session_date"],
        errors="coerce",
    )
    session_date_text = (
        session_date.strftime("%Y-%m-%d")
        if not pd.isna(session_date)
        else "날짜 정보 없음"
    )
    member_lines = []
    for _, row in team_df.iterrows():
        member_lines.append(
            (
                f"- {row['member_name']}: 기본 역할 {row['base_role']}, "
                f"세션 역할 {SESSION_ROLE_LABELS.get(row['session_role'], row['session_role'])}, "
                f"제과 {score_value(row['pastry_score']):.0f}점, "
                f"제빵 {score_value(row['bakery_score']):.0f}점, "
                f"총 참여 {int(row['participation_count'])}회, "
                f"규칙 기반 제안 {row['recommended_role']}"
            )
        )

    return f"""
당신은 대학 베이킹 동아리의 팀 운영을 돕는 조언자입니다.
아래 기록만 사용해 구성원을 존중하는 간결한 한국어 역할 배정 조언을 작성하세요.
점수나 참여 횟수로 구성원을 서열화하거나 부정적으로 평가하지 마세요.
숙련도가 낮거나 참여 기록이 적은 경우에는 보조 작업, 학습 지원, 참여 기회 확대라는 중립적인 표현을 사용하세요.

세션명: {baking_session['title']}
세션 날짜: {session_date_text}

참여 부원:
{chr(10).join(member_lines)}

다음 내용을 포함하세요:
1. 추천 역할 분배
2. 초보자 친화적인 지원 방법
3. 업무량을 균형 있게 나누는 방법
4. 짧은 운영 주의사항

실제 역할 확정이 아닌 운영 참고 제안임을 분명히 하고 짧은 불릿으로 작성하세요.
""".strip()


def generate_team_advice(api_key, baking_session, team_df):
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=GEMINI_SUMMARY_MODEL,
        contents=build_team_advice_prompt(baking_session, team_df),
    )
    advice = (response.text or "").strip()
    if not advice:
        raise RuntimeError("Gemini returned an empty response.")
    return advice


member_activity_df = load_member_activity_summary()
role_history_df = load_member_role_history()
sessions_df = load_sessions()

if member_activity_df.empty:
    st.info("등록된 부원 정보가 없어 활동 분석을 표시할 수 없습니다.")
else:
    member_activity_df = member_activity_df.copy()
    member_activity_df["recommended_role"] = member_activity_df.apply(
        lambda row: recommend_role(
            row["base_role"],
            row["pastry_score"],
            row["bakery_score"],
        ),
        axis=1,
    )

    total_member_count = len(member_activity_df)
    active_member_count = int(
        (member_activity_df["participation_count"] > 0).sum()
    )
    average_participation = float(
        member_activity_df["participation_count"].mean()
    )
    recent_member_count = int(
        (member_activity_df["recent_participation_count"] > 0).sum()
    )

    render_section_header("활동 핵심 지표")
    metric_columns = st.columns(4)
    with metric_columns[0]:
        st.metric("전체 부원 수", f"{total_member_count}명")
    with metric_columns[1]:
        st.metric("세션 참여 기록이 있는 부원 수", f"{active_member_count}명")
    with metric_columns[2]:
        st.metric("평균 세션 참여 횟수", f"{average_participation:.1f}회")
    with metric_columns[3]:
        st.metric("최근 30일 내 참여 부원 수", f"{recent_member_count}명")

    st.divider()
    render_section_header("부원별 활동 요약")

    activity_display_df = member_activity_df.copy()
    activity_display_df["latest_session_date"] = pd.to_datetime(
        activity_display_df["latest_session_date"],
        errors="coerce",
    ).dt.strftime("%Y-%m-%d")
    activity_display_df["latest_session_date"] = activity_display_df[
        "latest_session_date"
    ].fillna("참여 기록 없음")
    activity_display_df = activity_display_df.rename(
        columns={
            "member_name": "부원명",
            "base_role": "기본 역할",
            "pastry_score": "제과 점수",
            "bakery_score": "제빵 점수",
            "participation_count": "총 참여 세션 수",
            "latest_session_date": "최근 참여 세션일",
            "recommended_role": "추천 역할",
        }
    )
    st.dataframe(
        activity_display_df[
            [
                "부원명",
                "기본 역할",
                "제과 점수",
                "제빵 점수",
                "총 참여 세션 수",
                "최근 참여 세션일",
                "추천 역할",
            ]
        ],
        use_container_width=True,
        hide_index=True,
        column_config={
            "제과 점수": st.column_config.NumberColumn(format="%.0f"),
            "제빵 점수": st.column_config.NumberColumn(format="%.0f"),
            "총 참여 세션 수": st.column_config.NumberColumn(format="%d회"),
        },
    )
    st.caption(
        "추천 역할은 점수와 기본 역할을 함께 고려한 운영 참고용 제안이며, "
        "실제 배정은 부원의 희망과 세션 상황을 우선해 주세요."
    )

    st.divider()
    render_section_header("부원별 담당 역할 기록")

    if role_history_df.empty:
        st.info("등록된 세션 참여 및 담당 역할 기록이 없습니다.")
    else:
        role_display_df = role_history_df.copy()
        role_display_df["session_date"] = pd.to_datetime(
            role_display_df["session_date"],
            errors="coerce",
        ).dt.strftime("%Y-%m-%d")
        role_display_df["session_role"] = role_display_df[
            "session_role"
        ].map(lambda value: SESSION_ROLE_LABELS.get(value, value))
        role_display_df["session_status"] = role_display_df[
            "session_status"
        ].map(lambda value: STATUS_LABELS.get(value, value))
        role_display_df = role_display_df.rename(
            columns={
                "member_name": "부원명",
                "session_title": "세션명",
                "session_date": "세션 날짜",
                "session_role": "담당 역할",
                "session_status": "세션 상태",
            }
        )
        st.dataframe(
            role_display_df,
            use_container_width=True,
            hide_index=True,
        )

    st.divider()
    render_section_header("참여 기회가 적었던 부원")

    participation_median = float(
        member_activity_df["participation_count"].median()
    )
    opportunity_df = member_activity_df[
        member_activity_df["participation_count"] <= participation_median
    ].copy()
    opportunity_df = opportunity_df.sort_values(
        by=["participation_count", "member_name"],
        ascending=[True, True],
    )
    opportunity_df["latest_session_date"] = pd.to_datetime(
        opportunity_df["latest_session_date"],
        errors="coerce",
    ).dt.strftime("%Y-%m-%d")
    opportunity_df["latest_session_date"] = opportunity_df[
        "latest_session_date"
    ].fillna("참여 기록 없음")
    opportunity_display_df = opportunity_df.rename(
        columns={
            "member_name": "부원명",
            "base_role": "기본 역할",
            "participation_count": "총 참여 세션 수",
            "latest_session_date": "최근 참여 세션일",
            "recommended_role": "참여 역할 제안",
        }
    )
    st.info(
        "참여 횟수가 전체 중앙값 이하인 부원을 표시합니다. "
        "평가 목적이 아니라 다음 세션에서 참여 기회를 고르게 제공하기 위한 참고 자료입니다."
    )
    st.dataframe(
        opportunity_display_df[
            [
                "부원명",
                "기본 역할",
                "총 참여 세션 수",
                "최근 참여 세션일",
                "참여 역할 제안",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )

st.divider()
render_section_header("Gemini 팀 운영 조언")
st.info(
    "선택한 세션의 참여 부원 정보만 사용해 역할 균형과 지원 방법을 제안합니다. "
    "버튼을 누르기 전에는 Gemini API를 호출하지 않습니다."
)

if sessions_df.empty:
    st.info("역할 배정 조언을 생성할 수 있는 세션이 없습니다.")
else:
    session_label_map = {
        int(row["id"]): (
            f"{row['title']} ({row['session_date']} / "
            f"{STATUS_LABELS.get(row['status'], row['status'])})"
        )
        for _, row in sessions_df.iterrows()
    }
    selected_session_id = st.selectbox(
        "분석할 세션 선택",
        options=list(session_label_map.keys()),
        format_func=lambda session_id: session_label_map[session_id],
        key="member_analytics_session",
    )
    selected_session = sessions_df[
        sessions_df["id"] == selected_session_id
    ].iloc[0]
    selected_team_df = load_session_team(selected_session_id)

    if selected_team_df.empty:
        st.info("선택한 세션에 등록된 참여 부원이 없습니다.")
    else:
        selected_team_df = selected_team_df.copy()
        selected_team_df["recommended_role"] = selected_team_df.apply(
            lambda row: recommend_role(
                row["base_role"],
                row["pastry_score"],
                row["bakery_score"],
            ),
            axis=1,
        )
        team_display_df = selected_team_df.rename(
            columns={
                "member_name": "부원명",
                "base_role": "기본 역할",
                "session_role": "현재 세션 역할",
                "pastry_score": "제과 점수",
                "bakery_score": "제빵 점수",
                "participation_count": "총 참여 세션 수",
                "recommended_role": "규칙 기반 추천 역할",
            }
        )
        team_display_df["현재 세션 역할"] = team_display_df[
            "현재 세션 역할"
        ].map(lambda value: SESSION_ROLE_LABELS.get(value, value))
        st.dataframe(
            team_display_df[
                [
                    "부원명",
                    "기본 역할",
                    "현재 세션 역할",
                    "제과 점수",
                    "제빵 점수",
                    "총 참여 세션 수",
                    "규칙 기반 추천 역할",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

        advice_key = f"gemini_team_advice_{selected_session_id}"
        if st.button(
            "Gemini로 역할 배정 조언 생성",
            type="primary",
            key=f"generate_team_advice_{selected_session_id}",
        ):
            api_key = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
            if not api_key:
                st.warning(
                    "GEMINI_API_KEY가 설정되지 않아 역할 배정 조언을 생성할 수 없습니다."
                )
            else:
                try:
                    with st.spinner("Gemini가 팀 운영 조언을 작성하고 있습니다."):
                        st.session_state[advice_key] = generate_team_advice(
                            api_key,
                            selected_session,
                            selected_team_df,
                        )
                except Exception as error:
                    st.error(get_gemini_error_message(error, api_key))

        if st.session_state.get(advice_key):
            st.markdown(st.session_state[advice_key])
