import re
from html import escape
from pathlib import Path

import streamlit as st
from activity_log import log_activity


def apply_global_style():
    st.set_page_config(
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    st.markdown(
        """
        <style>
        :root {
            --asbo-bg: #f8fafc;
            --asbo-surface: #ffffff;
            --asbo-surface-subtle: #f9fafb;
            --asbo-text: #111827;
            --asbo-muted: #6b7280;
            --asbo-border: #e5e7eb;
            --asbo-border-strong: #d1d5db;
            --asbo-primary: #2563eb;
            --asbo-primary-dark: #1d4ed8;
            --asbo-primary-soft: #eff6ff;
            --asbo-navy: #172554;
            --asbo-success: #16a34a;
            --asbo-success-soft: #f0fdf4;
            --asbo-warning: #f59e0b;
            --asbo-warning-soft: #fffbeb;
            --asbo-danger: #dc2626;
            --asbo-danger-soft: #fef2f2;
            --asbo-shadow: 0 1px 3px rgba(15, 23, 42, 0.06),
                0 1px 2px rgba(15, 23, 42, 0.04);
            --asbo-shadow-raised: 0 10px 24px rgba(15, 23, 42, 0.08);
        }

        html, body, [class*="css"] {
            font-family:
                Pretendard, "Noto Sans KR", "Apple SD Gothic Neo",
                Inter, "Segoe UI", sans-serif;
        }

        .stApp {
            background: var(--asbo-bg);
            color: var(--asbo-text);
        }

        /* Content area — modest top padding; nav is in the flow */
        main [data-testid="stMainBlockContainer"],
        .block-container {
            max-width: 1240px;
            padding: 1rem 2rem 5rem;
        }

        /* Fade-in only — NO transform so position:sticky is not broken */
        main [data-testid="stMainBlockContainer"] {
            animation: asbo-fade 0.18s ease-out;
        }

        @keyframes asbo-fade {
            from { opacity: 0; }
            to   { opacity: 1; }
        }

        /* ── Hide Streamlit chrome ── */
        #MainMenu, footer { display: none !important; }

        header[data-testid="stHeader"] { display: none !important; }

        section[data-testid="stSidebar"],
        [data-testid="stSidebarCollapsedControl"],
        [data-testid="stSidebarCollapseButton"] { display: none !important; }

        /* ── Popover-based top nav ── */
        /* :has(#asbo-nav-row) finds the columns block that contains our sentinel div */
        /* Sticky bar — 56px, items vertically centred */
        [data-testid="stHorizontalBlock"]:has(#asbo-nav-row) {
            align-items: center;
            background: rgba(255, 255, 255, 0.97);
            backdrop-filter: blur(14px);
            border-bottom: 1px solid var(--asbo-border);
            box-shadow: 0 1px 4px rgba(15, 23, 42, 0.07);
            flex-wrap: nowrap;
            gap: 0;
            height: 56px;
            margin: -1rem -2rem 0.75rem;
            padding: 0 1.5rem;
            position: sticky;
            top: 0;
            z-index: 999;
            /* NO overflow:hidden — that would clip the popover dropdown overlay */
        }

        /* Remove Streamlit's default bottom margin on widgets inside the nav bar.
           Targets only the widget-level containers, NOT the popover content panel
           (which is rendered in a separate overlay by Streamlit). */
        [data-testid="stHorizontalBlock"]:has(#asbo-nav-row) [data-testid="stMarkdownContainer"],
        [data-testid="stHorizontalBlock"]:has(#asbo-nav-row) [data-testid="stPopover"] {
            margin: 0 !important;
            padding: 0 !important;
        }

        /* Nav trigger buttons: fixed 40px height, nowrap Korean labels */
        [data-testid="stHorizontalBlock"]:has(#asbo-nav-row) button {
            align-items: center !important;
            background: transparent !important;
            border: 1px solid transparent !important;
            border-radius: 7px !important;
            box-shadow: none !important;
            color: #4b5563 !important;
            display: flex !important;
            font-size: 0.82rem !important;
            font-weight: 700 !important;
            height: 40px !important;
            justify-content: center !important;
            letter-spacing: 0.01em !important;
            line-height: 1 !important;
            padding: 0 0.8rem !important;
            transition: background 0.14s, color 0.14s !important;
            white-space: nowrap !important;
            width: 100% !important;
        }

        [data-testid="stHorizontalBlock"]:has(#asbo-nav-row) button:hover {
            background: var(--asbo-primary-soft) !important;
            border-color: #bfdbfe !important;
            color: var(--asbo-primary-dark) !important;
        }

        /* Badge wrapper: right-aligns the current page chip */
        .asbo-nav-badge-wrap {
            align-items: center;
            display: flex;
            justify-content: flex-end;
            width: 100%;
        }

        /* Hidden sentinel — only used as a CSS :has() anchor */
        #asbo-nav-row { display: none; }

        /* ── Brand ── */
        .asbo-brand {
            align-items: center;
            color: var(--asbo-text) !important;
            display: flex;
            flex-shrink: 0;
            gap: 0.68rem;
            text-decoration: none !important;
        }

        .asbo-brand-mark {
            align-items: center;
            background: var(--asbo-primary);
            border-radius: 9px;
            color: #ffffff;
            display: inline-flex;
            font-size: 0.72rem;
            font-weight: 850;
            height: 2rem;
            justify-content: center;
            width: 2rem;
        }

        .asbo-brand-copy {
            display: flex;
            flex-direction: column;
            line-height: 1.1;
        }

        .asbo-brand-name {
            color: var(--asbo-navy);
            font-size: 1rem;
            font-weight: 800;
            letter-spacing: -0.01em;
        }

        .asbo-brand-tagline {
            color: var(--asbo-muted);
            font-size: 0.64rem;
            font-weight: 600;
            margin-top: 0.22rem;
        }

        .asbo-current-page {
            align-self: center;
            background: var(--asbo-primary-soft);
            border: 1px solid #bfdbfe;
            border-radius: 8px;
            color: var(--asbo-primary-dark);
            flex-shrink: 0;
            font-size: 0.8rem;
            font-weight: 750;
            padding: 0.38rem 0.68rem;
            white-space: nowrap;
        }

        /* ── Hero banner ── */
        .asbo-hero {
            background: linear-gradient(120deg, #172554 0%, #1e3a8a 58%, #2563eb 100%);
            border: 1px solid #1e3a8a;
            border-radius: 18px;
            box-shadow: 0 12px 30px rgba(30, 58, 138, 0.16);
            color: #ffffff;
            margin-bottom: 1.75rem;
            overflow: hidden;
            padding: 2.1rem 2.2rem;
            position: relative;
        }

        .asbo-hero::after {
            background: rgba(255, 255, 255, 0.06);
            border: 1px solid rgba(255, 255, 255, 0.12);
            border-radius: 999px;
            content: "";
            height: 13rem;
            position: absolute;
            right: -4rem;
            top: -5rem;
            width: 13rem;
        }

        .asbo-kicker {
            background: rgba(255, 255, 255, 0.1);
            border: 1px solid rgba(255, 255, 255, 0.16);
            border-radius: 6px;
            color: #dbeafe;
            display: inline-flex;
            font-size: 0.66rem;
            font-weight: 750;
            letter-spacing: 0.08em;
            margin-bottom: 0.72rem;
            padding: 0.3rem 0.5rem;
            position: relative;
            text-transform: uppercase;
            z-index: 1;
        }

        .asbo-hero h1 {
            color: #ffffff;
            font-size: clamp(2rem, 4vw, 2.7rem);
            font-weight: 800;
            letter-spacing: -0.045em;
            margin: 0 0 0.55rem;
            position: relative;
            z-index: 1;
        }

        .asbo-hero p {
            color: #dbeafe;
            font-size: 0.96rem;
            line-height: 1.7;
            margin: 0;
            max-width: 760px;
            position: relative;
            z-index: 1;
        }

        /* ── Page header card ── */
        .asbo-page-header {
            background: var(--asbo-surface);
            border: 1px solid var(--asbo-border);
            border-radius: 16px;
            box-shadow: var(--asbo-shadow);
            margin-bottom: 1.6rem;
            overflow: hidden;
            padding: 1.55rem 1.7rem;
            position: relative;
        }

        .asbo-page-header::before {
            background: var(--asbo-primary);
            bottom: 0;
            content: "";
            left: 0;
            position: absolute;
            top: 0;
            width: 4px;
        }

        .asbo-page-eyebrow {
            color: var(--asbo-primary);
            font-size: 0.68rem;
            font-weight: 800;
            letter-spacing: 0.09em;
            margin-bottom: 0.42rem;
            text-transform: uppercase;
        }

        .asbo-page-header h1 {
            color: var(--asbo-text);
            font-size: clamp(1.55rem, 3vw, 2rem);
            font-weight: 800;
            letter-spacing: -0.035em;
            margin: 0 0 0.42rem;
        }

        .asbo-page-header p {
            color: var(--asbo-muted);
            font-size: 0.92rem;
            line-height: 1.65;
            margin: 0;
            max-width: 800px;
        }

        /* ── Section headers ── */
        .asbo-section-header { margin: 2.1rem 0 0.9rem; }

        .section-title {
            align-items: center;
            color: var(--asbo-text);
            display: flex;
            font-size: 1.12rem;
            font-weight: 780;
            gap: 0.6rem;
            letter-spacing: -0.02em;
            margin: 0;
        }

        .section-title::before {
            background: var(--asbo-primary);
            border-radius: 2px;
            content: "";
            display: inline-block;
            height: 1rem;
            width: 3px;
        }

        .section-title::after {
            background: var(--asbo-border);
            content: "";
            flex: 1;
            height: 1px;
            margin-left: 0.2rem;
        }

        .asbo-section-description {
            color: var(--asbo-muted);
            font-size: 0.86rem;
            line-height: 1.55;
            margin: 0.38rem 0 0 0.62rem;
            max-width: 820px;
        }

        /* ── Metric / info cards ── */
        div[data-testid="stMetric"],
        .asbo-metric-card,
        .asbo-info-card {
            background: var(--asbo-surface);
            border: 1px solid var(--asbo-border);
            border-radius: 14px;
            box-shadow: var(--asbo-shadow);
            min-height: 116px;
            padding: 1rem 1.1rem;
            transition: border-color 0.16s ease, box-shadow 0.16s ease, transform 0.16s ease;
        }

        div[data-testid="stMetric"]:hover,
        .asbo-metric-card:hover,
        .asbo-info-card:hover {
            border-color: #bfdbfe;
            box-shadow: var(--asbo-shadow-raised);
            transform: translateY(-1px);
        }

        div[data-testid="stMetricLabel"],
        .asbo-metric-card-title,
        .asbo-info-card-title {
            color: var(--asbo-muted);
            font-size: 0.79rem;
            font-weight: 700;
        }

        div[data-testid="stMetricValue"],
        .asbo-metric-card-value,
        .asbo-info-card-value {
            color: var(--asbo-text);
            font-size: 1.62rem;
            font-weight: 800;
            letter-spacing: -0.035em;
            margin-top: 0.3rem;
        }

        .asbo-metric-card-caption,
        .asbo-info-card-caption {
            color: var(--asbo-muted);
            font-size: 0.74rem;
            line-height: 1.45;
            margin-top: 0.34rem;
        }

        /* ── Forms ── */
        div[data-testid="stForm"] {
            background: var(--asbo-surface);
            border: 1px solid var(--asbo-border);
            border-radius: 14px;
            box-shadow: var(--asbo-shadow);
            padding: 1.1rem;
        }

        div[data-testid="stForm"] > div { gap: 0.8rem; }

        /* ── Expanders ── */
        div[data-testid="stExpander"] {
            background: var(--asbo-surface);
            border: 1px solid var(--asbo-border) !important;
            border-radius: 12px !important;
            box-shadow: var(--asbo-shadow);
            overflow: hidden;
        }

        div[data-testid="stExpander"] summary {
            color: #374151;
            font-weight: 700;
        }

        /* ── Tabs ── */
        div[data-testid="stTabs"] [data-baseweb="tab-list"] {
            background: #f3f4f6;
            border-radius: 10px;
            gap: 0.2rem;
            padding: 0.25rem;
        }

        div[data-testid="stTabs"] [data-baseweb="tab"] {
            border-radius: 7px;
            color: var(--asbo-muted);
            font-weight: 700;
            padding-left: 0.9rem;
            padding-right: 0.9rem;
        }

        div[data-testid="stTabs"] [aria-selected="true"] {
            background: #ffffff;
            box-shadow: var(--asbo-shadow);
            color: var(--asbo-primary-dark);
        }

        /* ── Data tables ── */
        div[data-testid="stDataFrame"],
        div[data-testid="stTable"] {
            background: var(--asbo-surface);
            border: 1px solid var(--asbo-border);
            border-radius: 12px;
            box-shadow: var(--asbo-shadow);
            margin: 0.35rem 0 0.8rem;
            overflow: hidden;
            padding: 0.2rem;
        }

        div[data-testid="stDataFrame"] [data-testid="stDataFrameResizable"] {
            border-radius: 9px;
            overflow: hidden;
        }

        div[data-testid="stDataFrame"] canvas {
            font-family: Pretendard, "Noto Sans KR", "Apple SD Gothic Neo", sans-serif !important;
        }

        div[data-testid="stTable"] thead tr th { background: #f3f4f6; color: #374151; }
        div[data-testid="stTable"] tbody tr:nth-child(even) { background: var(--asbo-surface-subtle); }

        /* ── Alerts ── */
        div[data-testid="stAlert"] { border-radius: 10px; box-shadow: none; margin: 0.65rem 0; }
        div[data-testid="stAlert"] p { color: var(--asbo-text); font-size: 0.88rem; font-weight: 550; line-height: 1.5; }

        /* ── Danger notice ── */
        .asbo-danger {
            background: var(--asbo-danger-soft);
            border: 1px solid #fecaca;
            border-left: 4px solid var(--asbo-danger);
            border-radius: 10px;
            color: #991b1b;
            margin: 0.85rem 0;
            padding: 0.9rem 1rem;
        }

        .asbo-danger-label {
            color: var(--asbo-danger);
            font-size: 0.66rem;
            font-weight: 800;
            letter-spacing: 0.08em;
            margin-bottom: 0.3rem;
            text-transform: uppercase;
        }

        .asbo-danger strong { color: #991b1b; display: block; font-size: 0.96rem; margin-bottom: 0.24rem; }
        .asbo-danger p { color: #7f1d1d; line-height: 1.5; margin: 0; }

        /* ── Checkboxes / inputs / buttons ── */
        div[data-testid="stCheckbox"] {
            background: var(--asbo-surface-subtle);
            border: 1px solid var(--asbo-border);
            border-radius: 9px;
            margin: 0.35rem 0;
            padding: 0.4rem 0.65rem;
        }

        div[data-testid="stWidgetLabel"] p { color: #374151; font-size: 0.84rem; font-weight: 650; }

        div[data-baseweb="input"],
        div[data-baseweb="select"] > div,
        textarea {
            background-color: #ffffff !important;
            border-color: var(--asbo-border-strong) !important;
            border-radius: 9px !important;
        }

        div[data-baseweb="input"]:focus-within,
        div[data-baseweb="select"] > div:focus-within,
        textarea:focus {
            border-color: var(--asbo-primary) !important;
            box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.1) !important;
        }

        .stButton > button,
        .stFormSubmitButton > button,
        .stDownloadButton > button {
            background: #ffffff;
            border: 1px solid var(--asbo-border-strong);
            border-radius: 9px;
            box-shadow: var(--asbo-shadow);
            color: #374151;
            font-weight: 700;
            min-height: 2.45rem;
            padding-left: 0.95rem;
            padding-right: 0.95rem;
            transition: background-color 0.14s ease, border-color 0.14s ease,
                box-shadow 0.14s ease, color 0.14s ease, transform 0.14s ease;
        }

        .stButton > button:hover,
        .stFormSubmitButton > button:hover,
        .stDownloadButton > button:hover {
            background: var(--asbo-primary-soft);
            border-color: #93c5fd;
            box-shadow: var(--asbo-shadow-raised);
            color: var(--asbo-primary-dark);
            transform: translateY(-1px);
        }

        .stButton > button:disabled,
        .stFormSubmitButton > button:disabled {
            background: #f3f4f6;
            border-color: var(--asbo-border);
            box-shadow: none;
            color: #9ca3af;
            opacity: 0.9;
            transform: none;
        }

        button[kind="primary"] { background: var(--asbo-primary); border-color: var(--asbo-primary); color: #ffffff; }
        button[kind="primary"]:hover { background: var(--asbo-primary-dark); border-color: var(--asbo-primary-dark); color: #ffffff; }

        /* ── Layout ── */
        [data-testid="stHorizontalBlock"] { gap: 0.9rem; }
        [data-testid="stCaptionContainer"] { color: var(--asbo-muted); font-size: 0.8rem; line-height: 1.5; }
        div[data-testid="stVerticalBlockBorderWrapper"] { border-radius: 14px; }
        hr { border: 0; border-top: 1px solid var(--asbo-border); margin: 1.8rem 0; }

        /* ── Mobile ── */
        @media (max-width: 700px) {
            main [data-testid="stMainBlockContainer"],
            .block-container { padding: 0.5rem 0.9rem 3.5rem; }

            [data-testid="stHorizontalBlock"]:has(#asbo-nav-row) {
                margin: -0.5rem -0.9rem 0.5rem !important;
                padding: 0 0.75rem !important;
            }
            .asbo-brand-tagline { display: none; }
            .asbo-brand-name { font-size: 0.9rem; }

            .asbo-hero, .asbo-page-header { border-radius: 14px; padding: 1.35rem; }
            .asbo-section-description { margin-left: 0; }
            div[data-testid="stMetric"], .asbo-metric-card, .asbo-info-card { min-height: 104px; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def apply_custom_style():
    """Backward-compatible alias used by existing pages."""
    apply_global_style()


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


_NAV_ROLE_LABELS = {"admin": "관리자", "manager": "운영진", "viewer": "열람"}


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
    project_root = Path(__file__).resolve().parent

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
                    for key in ("user_id", "username", "display_name", "role", "member_id"):
                        st.session_state.pop(key, None)
                    st.rerun()


def render_grouped_sidebar_nav(active_page: str):
    """Backward-compatible alias — renders the horizontal top nav."""
    render_grouped_top_nav(active_page)


def render_top_nav(active_page):
    """No-op: top nav already rendered by render_grouped_sidebar_nav."""
    pass


def render_page_header(title, subtitle=None):
    subtitle_html = f"<p>{escape(str(subtitle))}</p>" if subtitle else ""
    st.markdown(
        f"""
        <div class="asbo-page-header">
            <div class="asbo-page-eyebrow">ASBO Management</div>
            <h1>{escape(str(title))}</h1>
            {subtitle_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_section_header(title, description=None):
    description_html = (
        f'<p class="asbo-section-description">{escape(str(description))}</p>'
        if description else ""
    )
    st.markdown(
        f"""
        <div class="asbo-section-header">
            <div class="section-title">{escape(str(title))}</div>
            {description_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def format_money(value):
    try:
        amount = float(value or 0)
    except (TypeError, ValueError):
        amount = 0.0
    return f"{amount:,.0f}원"


def format_ingredient_quantity(quantity, unit):
    """Return a human-readable quantity string that accounts for numeric unit prefixes.

    ASBO stores ingredient quantities as counts of the stored unit.
    If the unit string starts with a number (e.g. '100g', '1개'),
    the display value is quantity × that prefix; the text part is the unit label.
    If the unit string has no numeric prefix (e.g. 'g', 'ml', '개', 'kg'),
    the value is shown as-is with the unit appended.

    Examples:
        (5.0,  '100g')  -> '500g'
        (2.5,  '100ml') -> '250ml'
        (3,    '1개')   -> '3개'
        (0.12, '100g')  -> '12g'
        (5,    'g')     -> '5g'
        (1.5,  'kg')    -> '1.5kg'
        (2,    '개')    -> '2개'
    """
    try:
        qty = float(quantity or 0)
    except (TypeError, ValueError):
        qty = 0.0

    unit_str = str(unit or "").strip()

    m = re.match(r'^(\d+(?:\.\d+)?)(.*)', unit_str)
    if m and float(m.group(1)) > 0:
        display_val = qty * float(m.group(1))
        text_unit = m.group(2).strip()
    else:
        display_val = qty
        text_unit = unit_str

    # Strip trailing zeros: 500.0 -> '500', 12.5 -> '12.5'
    if display_val == int(display_val):
        num_str = str(int(display_val))
    else:
        num_str = f"{display_val:.4f}".rstrip("0").rstrip(".")

    return f"{num_str}{text_unit}"


def safe_dataframe(dataframe, message=None, **kwargs):
    """Render a dataframe consistently and handle empty results safely."""
    if dataframe is None or getattr(dataframe, "empty", True):
        if message:
            st.info(message)
        return False
    options = {"use_container_width": True, "hide_index": True}
    options.update(kwargs)
    st.dataframe(dataframe, **options)
    return True


def render_metric_card(title, value, caption=None):
    caption_html = (
        f'<div class="asbo-metric-card-caption">{escape(str(caption))}</div>'
        if caption else ""
    )
    st.markdown(
        f"""
        <div class="asbo-metric-card">
            <div class="asbo-metric-card-title">{escape(str(title))}</div>
            <div class="asbo-metric-card-value">{escape(str(value))}</div>
            {caption_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_info_card(title, value, caption=None):
    """Backward-compatible alias for the shared metric card."""
    render_metric_card(title, value, caption)


def hero_header(title, description, kicker="ATTEA Smart Baking Optimizer"):
    st.markdown(
        f"""
        <div class="asbo-hero">
            <div class="asbo-kicker">{escape(str(kicker))}</div>
            <h1>{escape(str(title))}</h1>
            <p>{escape(str(description))}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def page_header(title, description=None):
    """Backward-compatible page header alias."""
    render_page_header(title, description)


def section_title(title):
    """Backward-compatible section header alias."""
    render_section_header(title)


def danger_notice(title, description):
    st.markdown(
        f"""
        <div class="asbo-danger">
            <div class="asbo-danger-label">확인이 필요한 작업</div>
            <strong>{escape(title)}</strong>
            <p>{escape(description)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
