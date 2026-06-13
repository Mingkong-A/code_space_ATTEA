from html import escape
from pathlib import Path

import streamlit as st


def apply_global_style():
    st.set_page_config(
        layout="wide",
        initial_sidebar_state="expanded",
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

        html,
        body,
        [class*="css"] {
            font-family:
                Pretendard,
                "Noto Sans KR",
                "Apple SD Gothic Neo",
                Inter,
                "Segoe UI",
                sans-serif;
        }

        .stApp {
            background: var(--asbo-bg);
            color: var(--asbo-text);
        }

        main [data-testid="stMainBlockContainer"],
        .block-container {
            max-width: 1240px;
            padding: 1.25rem 2rem 5rem;
        }

        main [data-testid="stMainBlockContainer"] {
            animation: asbo-page-enter 0.18s ease-out;
        }

        @keyframes asbo-page-enter {
            from {
                opacity: 0;
                transform: translateY(3px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }

        #MainMenu,
        footer {
            display: none !important;
        }

        header[data-testid="stHeader"] {
            background: rgba(248, 250, 252, 0.92);
            height: 3.25rem;
        }

        [data-testid="stSidebarCollapsedControl"],
        [data-testid="stSidebarCollapseButton"] {
            display: flex !important;
            visibility: visible !important;
        }

        section[data-testid="stSidebar"] {
            background: #ffffff;
            border-right: 1px solid var(--asbo-border);
        }

        section[data-testid="stSidebar"] [data-testid="stSidebarNav"] {
            display: none !important;
        }

        section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
            padding-top: 0.75rem;
        }

        .asbo-sidebar-brand {
            background: var(--asbo-navy);
            border: 1px solid var(--asbo-navy);
            border-radius: 14px;
            box-shadow: var(--asbo-shadow);
            margin: 0.2rem 0 1rem;
            padding: 1rem;
        }

        .asbo-sidebar-brand strong {
            color: #ffffff;
            display: block;
            font-size: 1.32rem;
            font-weight: 800;
            letter-spacing: -0.02em;
        }

        .asbo-sidebar-brand span {
            color: #bfdbfe;
            display: block;
            font-size: 0.72rem;
            line-height: 1.4;
            margin-top: 0.24rem;
        }

        section[data-testid="stSidebar"] [data-testid="stExpander"] {
            background: transparent;
            border: 0 !important;
            border-bottom: 1px solid var(--asbo-border) !important;
            border-radius: 0 !important;
            box-shadow: none;
            margin-bottom: 0.25rem;
        }

        section[data-testid="stSidebar"] [data-testid="stExpander"] summary {
            color: #374151;
            font-size: 0.78rem;
            font-weight: 800;
            letter-spacing: 0.02em;
            padding: 0.35rem 0;
        }

        section[data-testid="stSidebar"] [data-testid="stPageLink"] a {
            border-left: 3px solid transparent;
            overflow-wrap: anywhere;
            white-space: normal;
            border-radius: 8px;
            color: #4b5563;
            font-size: 0.86rem;
            font-weight: 650;
            margin: 0.08rem 0;
            min-height: 2.2rem;
            padding: 0.44rem 0.62rem;
            transition:
                background-color 0.14s ease,
                border-color 0.14s ease,
                color 0.14s ease;
        }

        section[data-testid="stSidebar"] [data-testid="stPageLink"] a:hover {
            background: var(--asbo-primary-soft);
            border-left-color: #93c5fd;
            color: var(--asbo-primary-dark);
        }

        .asbo-top-nav {
            align-items: center;
            background: rgba(255, 255, 255, 0.94);
            backdrop-filter: blur(14px);
            border: 1px solid var(--asbo-border);
            border-radius: 14px;
            box-shadow: var(--asbo-shadow);
            display: flex;
            gap: 1rem;
            justify-content: space-between;
            margin: 0 0 1.5rem;
            padding: 0.68rem 0.8rem;
            position: sticky;
            top: 0.55rem;
            z-index: 999;
        }

        .asbo-brand {
            align-items: center;
            color: var(--asbo-text) !important;
            display: flex;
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
            height: 2.2rem;
            justify-content: center;
            width: 2.2rem;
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
            background: var(--asbo-primary-soft);
            border: 1px solid #bfdbfe;
            border-radius: 8px;
            color: var(--asbo-primary-dark);
            font-size: 0.8rem;
            font-weight: 750;
            padding: 0.42rem 0.68rem;
            white-space: nowrap;
        }

        .asbo-hero {
            background:
                linear-gradient(120deg, #172554 0%, #1e3a8a 58%, #2563eb 100%);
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

        .asbo-section-header {
            margin: 2.1rem 0 0.9rem;
        }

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

        div[data-testid="stMetric"],
        .asbo-metric-card,
        .asbo-info-card {
            background: var(--asbo-surface);
            border: 1px solid var(--asbo-border);
            border-radius: 14px;
            box-shadow: var(--asbo-shadow);
            min-height: 116px;
            padding: 1rem 1.1rem;
            transition:
                border-color 0.16s ease,
                box-shadow 0.16s ease,
                transform 0.16s ease;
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

        div[data-testid="stForm"] {
            background: var(--asbo-surface);
            border: 1px solid var(--asbo-border);
            border-radius: 14px;
            box-shadow: var(--asbo-shadow);
            padding: 1.1rem;
        }

        div[data-testid="stForm"] > div {
            gap: 0.8rem;
        }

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
            font-family:
                Pretendard,
                "Noto Sans KR",
                "Apple SD Gothic Neo",
                sans-serif !important;
        }

        div[data-testid="stTable"] thead tr th {
            background: #f3f4f6;
            color: #374151;
        }

        div[data-testid="stTable"] tbody tr:nth-child(even) {
            background: var(--asbo-surface-subtle);
        }

        div[data-testid="stAlert"] {
            border-radius: 10px;
            box-shadow: none;
            margin: 0.65rem 0;
        }

        div[data-testid="stAlert"] p {
            color: var(--asbo-text);
            font-size: 0.88rem;
            font-weight: 550;
            line-height: 1.5;
        }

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

        .asbo-danger strong {
            color: #991b1b;
            display: block;
            font-size: 0.96rem;
            margin-bottom: 0.24rem;
        }

        .asbo-danger p {
            color: #7f1d1d;
            line-height: 1.5;
            margin: 0;
        }

        div[data-testid="stCheckbox"] {
            background: var(--asbo-surface-subtle);
            border: 1px solid var(--asbo-border);
            border-radius: 9px;
            margin: 0.35rem 0;
            padding: 0.4rem 0.65rem;
        }

        div[data-testid="stWidgetLabel"] p {
            color: #374151;
            font-size: 0.84rem;
            font-weight: 650;
        }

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
            transition:
                background-color 0.14s ease,
                border-color 0.14s ease,
                box-shadow 0.14s ease,
                color 0.14s ease,
                transform 0.14s ease;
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

        button[kind="primary"] {
            background: var(--asbo-primary);
            border-color: var(--asbo-primary);
            color: #ffffff;
        }

        button[kind="primary"]:hover {
            background: var(--asbo-primary-dark);
            border-color: var(--asbo-primary-dark);
            color: #ffffff;
        }

        [data-testid="stHorizontalBlock"] {
            gap: 0.9rem;
        }

        [data-testid="stCaptionContainer"] {
            color: var(--asbo-muted);
            font-size: 0.8rem;
            line-height: 1.5;
        }

        div[data-testid="stVerticalBlockBorderWrapper"] {
            border-radius: 14px;
        }

        hr {
            border: 0;
            border-top: 1px solid var(--asbo-border);
            margin: 1.8rem 0;
        }

        @media (max-width: 700px) {
            main [data-testid="stMainBlockContainer"],
            .block-container {
                padding: 0.7rem 0.9rem 3.5rem;
            }

            .asbo-top-nav {
                align-items: flex-start;
                border-radius: 12px;
                flex-direction: column;
                gap: 0.6rem;
                padding: 0.7rem;
                top: 0.3rem;
            }

            .asbo-brand-tagline {
                display: none;
            }

            .asbo-hero,
            .asbo-page-header {
                border-radius: 14px;
                padding: 1.35rem;
            }

            .asbo-section-description {
                margin-left: 0;
            }

            div[data-testid="stMetric"],
            .asbo-metric-card,
            .asbo-info-card {
                min-height: 104px;
            }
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
                (
                    "User Guide",
                    "사용 가이드",
                    "pages/18_사용_가이드.py",
                    "/사용_가이드",
                ),
                (
                    "Global Search",
                    "통합 검색",
                    "pages/12_통합_검색.py",
                    "/통합_검색",
                ),
            ],
        ),
        (
            "기본 관리",
            [
                (
                    "Members",
                    "부원 관리",
                    "pages/1_부원_관리.py",
                    "/부원_관리",
                ),
                (
                    "Ingredients",
                    "재료·재고 관리",
                    "pages/2_재료_및_재고_관리.py",
                    "/재료_및_재고_관리",
                ),
                (
                    "Recipes",
                    "레시피 관리",
                    "pages/3_레시피_관리.py",
                    "/레시피_관리",
                ),
            ],
        ),
        (
            "세션 운영",
            [
                (
                    "Sessions",
                    "세션 관리",
                    "pages/4_세션_관리.py",
                    "/세션_관리",
                ),
                (
                    "Recipe Scaling Calculator",
                    "레시피 배합 계산기",
                    "pages/16_레시피_배합_계산기.py",
                    "/레시피_배합_계산기",
                ),
                (
                    "Operation Calendar",
                    "운영 캘린더",
                    "pages/15_운영_캘린더.py",
                    "/운영_캘린더",
                ),
                (
                    "Session Inventory Conflict",
                    "세션 재고 충돌 분석",
                    "pages/18_세션_재고_충돌_분석.py",
                    "/세션_재고_충돌_분석",
                ),
            ],
        ),
        (
            "재고·구매",
            [
                (
                    "Inventory Analytics",
                    "재고 사용 분석",
                    "pages/7_재고_사용_분석.py",
                    "/재고_사용_분석",
                ),
                (
                    "Purchase Plan",
                    "구매 계획",
                    "pages/13_구매_계획.py",
                    "/구매_계획",
                ),
                (
                    "Data Quality",
                    "데이터 품질 점검",
                    "pages/14_데이터_품질_점검.py",
                    "/데이터_품질_점검",
                ),
            ],
        ),
        (
            "예산·리포트",
            [
                (
                    "Budget",
                    "예산·지출 분석",
                    "pages/5_예산_및_지출_분석.py",
                    "/예산_및_지출_분석",
                ),
                (
                    "Monthly Report",
                    "월간 운영 리포트",
                    "pages/8_월간_운영_리포트.py",
                    "/월간_운영_리포트",
                ),
                (
                    "Recipe Cost Analysis",
                    "레시피 원가 분석",
                    "pages/11_레시피_원가_분석.py",
                    "/레시피_원가_분석",
                ),
            ],
        ),
        (
            "운영 도구",
            [
                (
                    "Action Center",
                    "운영 알림 센터",
                    "pages/9_운영_알림_센터.py",
                    "/운영_알림_센터",
                ),
                (
                    "Export Center",
                    "데이터 내보내기",
                    "pages/10_데이터_내보내기.py",
                    "/데이터_내보내기",
                ),
                (
                    "Member Analytics",
                    "부원 활동 분석",
                    "pages/6_부원_활동_분석.py",
                    "/부원_활동_분석",
                ),
            ],
        ),
    ]


def render_grouped_sidebar_nav(active_page: str):
    project_root = Path(__file__).resolve().parent
    st.sidebar.markdown(
        """
        <div class="asbo-sidebar-brand">
            <strong>ASBO</strong>
            <span>Smart Baking Operation System</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    page_link_available = hasattr(st, "page_link")
    for group_name, items in _grouped_navigation_items():
        available_items = [
            item
            for item in items
            if (project_root / item[2]).exists()
        ]
        if not available_items:
            continue

        contains_active_page = any(
            active_key == active_page
            for active_key, _, _, _ in available_items
        )
        with st.sidebar.expander(
            group_name,
            expanded=contains_active_page or group_name == "홈",
        ):
            for active_key, label, page_path, fallback_url in available_items:
                is_active = active_key == active_page
                display_label = f"● {label}" if is_active else label
                if page_link_available:
                    st.page_link(
                        page_path,
                        label=display_label,
                    )
                else:
                    active_style = (
                        "font-weight:800;color:#1d4ed8;"
                        if is_active
                        else "font-weight:650;color:#4b5563;"
                    )
                    st.markdown(
                        f'<a href="{fallback_url}" target="_self" '
                        f'style="{active_style}text-decoration:none;">'
                        f'{escape(display_label)}</a>',
                        unsafe_allow_html=True,
                    )


def render_top_nav(active_page):
    label_map = {
        active_key: label
        for _, items in _grouped_navigation_items()
        for active_key, label, _, _ in items
    }
    current_label = label_map.get(active_page, "ASBO")
    st.markdown(
        f"""
        <nav class="asbo-top-nav" aria-label="ASBO page header">
            <a class="asbo-brand" href="/" target="_self">
                <span class="asbo-brand-mark">AS</span>
                <span class="asbo-brand-copy">
                    <span class="asbo-brand-name">ASBO</span>
                    <span class="asbo-brand-tagline">
                        Smart Baking Operation System
                    </span>
                </span>
            </a>
            <span class="asbo-current-page">
                {escape(current_label)}
            </span>
        </nav>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(title, subtitle=None):
    subtitle_html = (
        f"<p>{escape(str(subtitle))}</p>"
        if subtitle
        else ""
    )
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
        f'<p class="asbo-section-description">'
        f'{escape(str(description))}</p>'
        if description
        else ""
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


def safe_dataframe(dataframe, message=None, **kwargs):
    """Render a dataframe consistently and handle empty results safely."""
    if dataframe is None or getattr(dataframe, "empty", True):
        if message:
            st.info(message)
        return False

    options = {
        "use_container_width": True,
        "hide_index": True,
    }
    options.update(kwargs)
    st.dataframe(dataframe, **options)
    return True



def render_metric_card(title, value, caption=None):
    caption_html = (
        f'<div class="asbo-metric-card-caption">'
        f'{escape(str(caption))}</div>'
        if caption
        else ""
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
