"""Top navigation bar for ASBO.

Renders the grouped popover navigation and the user/logout menu.
recipe_detail and session_detail are internal feature modules and are never
listed here, so they never appear in Streamlit navigation.
"""
from html import escape
from pathlib import Path

import streamlit as st

from asbo.core.activity_logger import log_activity

# The project root (where app.py and the pages/ directory live).
_PROJECT_ROOT = Path(__file__).resolve().parents[3]

_NAV_ROLE_LABELS = {"admin": "관리자", "manager": "운영진", "viewer": "열람"}


def _grouped_navigation_items():
    return [
        (
            "홈",
            [
                ("Dashboard", "대시보드", "app.py", "/"),
                ("User Guide", "사용 가이드", "pages/18_사용_가이드.py", "/사용_가이드"),
                ("Global Search", "통합 검색", "pages/12_통합_검색.py", "/통합_검색"),
            ],
        ),
        (
            "기본 관리",
            [
                ("Members", "부원 관리", "pages/1_부원_관리.py", "/부원_관리"),
                ("Ingredients", "재료·재고 관리", "pages/2_재료_및_재고_관리.py", "/재료_및_재고_관리"),
                ("Recipes", "레시피 관리", "pages/3_레시피_관리.py", "/레시피_관리"),
            ],
        ),
        (
            "세션 운영",
            [
                ("Sessions", "세션 관리", "pages/4_세션_관리.py", "/세션_관리"),
                ("Recipe Scaling Calculator", "레시피 배합 계산기", "pages/16_레시피_배합_계산기.py", "/레시피_배합_계산기"),
                ("Operation Calendar", "운영 캘린더", "pages/15_운영_캘린더.py", "/운영_캘린더"),
                ("Session Inventory Conflict", "세션 재고 충돌 분석", "pages/18_세션_재고_충돌_분석.py", "/세션_재고_충돌_분석"),
            ],
        ),
        (
            "재고·구매",
            [
                ("Inventory Analytics", "재고 사용 분석", "pages/7_재고_사용_분석.py", "/재고_사용_분석"),
                ("Purchase Plan", "구매 계획", "pages/13_구매_계획.py", "/구매_계획"),
                ("Data Quality", "데이터 품질 점검", "pages/14_데이터_품질_점검.py", "/데이터_품질_점검"),
            ],
        ),
        (
            "예산·리포트",
            [
                ("Budget", "예산·지출 분석", "pages/5_예산_및_지출_분석.py", "/예산_및_지출_분석"),
                ("Monthly Report", "월간 운영 리포트", "pages/8_월간_운영_리포트.py", "/월간_운영_리포트"),
                ("Recipe Cost Analysis", "레시피 원가 분석", "pages/11_레시피_원가_분석.py", "/레시피_원가_분석"),
            ],
        ),
        (
            "운영 도구",
            [
                ("Action Center", "운영 알림 센터", "pages/9_운영_알림_센터.py", "/운영_알림_센터"),
                ("Export Center", "데이터 내보내기", "pages/10_데이터_내보내기.py", "/데이터_내보내기"),
                ("Member Analytics", "부원 활동 분석", "pages/6_부원_활동_분석.py", "/부원_활동_분석"),
            ],
        ),
    ]


def _admin_navigation_items():
    """Navigation groups shown only to admin users."""
    return [
        (
            "시스템 관리",
            [
                (
                    "User Management",
                    "사용자 관리",
                    "pages/20_사용자_관리.py",
                    "/사용자_관리",
                ),
                (
                    "Activity Log",
                    "활동 로그",
                    "pages/21_활동_로그.py",
                    "/활동_로그",
                ),
            ],
        ),
    ]


def render_grouped_top_nav(active_page: str):
    """Top nav: st.popover click-dropdowns + st.page_link routing (Streamlit-native)."""
    project_root = _PROJECT_ROOT

    is_logged_in = "user_id" in st.session_state
    is_admin = st.session_state.get("role") == "admin"
    _nav_source = (
        _grouped_navigation_items()
        + (_admin_navigation_items() if is_admin else [])
    )

    label_map = {
        key: label
        for _, items in _nav_source
        for key, label, _, _ in items
    }
    if is_logged_in:
        label_map["My Account"] = "내 계정"
    current_label = label_map.get(active_page, "ASBO")

    # Only include groups that have at least one existing page file
    available_groups = []
    for group_name, items in _nav_source:
        reachable = [
            (k, l, p) for k, l, p, _ in items
            if (project_root / p).exists()
        ]
        if reachable:
            available_groups.append((group_name, reachable))

    n = len(available_groups)

    # Layout: brand(2) | n group popovers(1.2 each) | badge(1.6) | user(1.4 if logged in)
    if is_logged_in:
        cols = st.columns([2] + [1.2] * n + [1.6, 1.4])
    else:
        cols = st.columns([2] + [1.2] * n + [2.2])

    # Brand — also embeds #asbo-nav-row so CSS :has() can target this block
    with cols[0]:
        st.markdown(
            '<div id="asbo-nav-row"></div>'
            '<a class="asbo-brand" href="/" target="_self">'
            '<span class="asbo-brand-mark">AS</span>'
            '<span class="asbo-brand-copy">'
            '<span class="asbo-brand-name">ASBO</span>'
            '<span class="asbo-brand-tagline">Smart Baking</span>'
            '</span>'
            '</a>',
            unsafe_allow_html=True,
        )

    # One st.popover per group; st.page_link handles routing reliably
    for i, (group_name, items) in enumerate(available_groups):
        with cols[i + 1]:
            with st.popover(group_name, use_container_width=True):
                for active_key, label, page_path in items:
                    st.page_link(
                        page_path,
                        label=("● " + label) if active_key == active_page else label,
                    )

    # Current page badge
    badge_col = cols[-2] if is_logged_in else cols[-1]
    with badge_col:
        st.markdown(
            '<div class="asbo-nav-badge-wrap">'
            f'<span class="asbo-current-page">{escape(current_label)}</span>'
            '</div>',
            unsafe_allow_html=True,
        )

    # User info + logout popover (only when logged in)
    if is_logged_in:
        display_name = st.session_state.get("display_name", "사용자")
        role = st.session_state.get("role", "viewer")
        role_label = _NAV_ROLE_LABELS.get(role, role)
        with cols[-1]:
            with st.popover(display_name[:12], use_container_width=True):
                st.caption(f"역할: {role_label}")
                if (project_root / "pages/22_내_계정.py").exists():
                    st.page_link("pages/22_내_계정.py", label="내 계정")
                if is_admin and (project_root / "pages/20_사용자_관리.py").exists():
                    st.page_link("pages/20_사용자_관리.py", label="사용자 관리")
                st.divider()
                if st.button(
                    "로그아웃",
                    key="asbo_nav_logout",
                    use_container_width=True,
                ):
                    log_activity(
                        "logout",
                        target_table="app_users",
                        description=f"{st.session_state.get('display_name', '')} 로그아웃",
                    )
                    try:
                        from asbo.core.remember import revoke_remember_on_logout
                        revoke_remember_on_logout(st.session_state.get("user_id"))
                    except Exception:
                        pass
                    for key in ("user_id", "username", "display_name", "role", "member_id", "login_at"):
                        st.session_state.pop(key, None)
                    st.session_state["_remember_checked"] = True
                    st.rerun()


def render_grouped_sidebar_nav(active_page: str):
    """Backward-compatible alias — renders the horizontal top nav."""
    render_grouped_top_nav(active_page)


def render_top_nav(active_page):
    """No-op: top nav already rendered by render_grouped_sidebar_nav."""
    pass
