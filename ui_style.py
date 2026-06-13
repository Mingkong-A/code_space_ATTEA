from html import escape
from pathlib import Path

import streamlit as st


def apply_global_style():
    st.markdown(
        """
        <style>
        :root {
            --asbo-cream: #f7f1e8;
            --asbo-cream-deep: #efe3d3;
            --asbo-surface: #ffffff;
            --asbo-surface-soft: #fffaf4;
            --asbo-ink: #30251e;
            --asbo-muted: #796b60;
            --asbo-border: #e7d8c5;
            --asbo-border-strong: #d9c2a7;
            --asbo-caramel: #c87832;
            --asbo-caramel-dark: #9b5422;
            --asbo-caramel-soft: #f8e6d2;
            --asbo-coffee: #61442f;
            --asbo-danger: #b9382f;
            --asbo-danger-soft: #fff3f1;
            --asbo-shadow: 0 10px 30px rgba(76, 50, 31, 0.08);
            --asbo-shadow-hover: 0 14px 36px rgba(76, 50, 31, 0.13);
        }

        html,
        body,
        [class*="css"] {
            font-family:
                Pretendard,
                "Noto Sans KR",
                "Apple SD Gothic Neo",
                "Segoe UI",
                sans-serif;
        }

        .stApp {
            background:
                radial-gradient(circle at 92% 0%, rgba(222, 171, 111, 0.18), transparent 28rem),
                radial-gradient(circle at 4% 32%, rgba(244, 220, 188, 0.28), transparent 24rem),
                var(--asbo-cream);
            color: var(--asbo-ink);
        }

        .block-container {
            max-width: 1180px;
            padding: 1.15rem 1.5rem 5rem;
        }

        #MainMenu,
        footer,
        [data-testid="stToolbar"] {
            display: none !important;
        }

        section[data-testid="stSidebar"] {
            background:
                linear-gradient(180deg, #fffaf4 0%, #f4eadf 100%);
            border-right: 1px solid var(--asbo-border);
        }

        section[data-testid="stSidebar"] [data-testid="stSidebarNav"] {
            display: none !important;
        }

        section[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
            padding-top: 0.7rem;
        }

        section[data-testid="stSidebar"] [data-testid="stExpander"] {
            background: rgba(255, 255, 255, 0.68);
            border: 1px solid var(--asbo-border);
            border-radius: 14px;
            margin-bottom: 0.55rem;
            overflow: hidden;
        }

        section[data-testid="stSidebar"] [data-testid="stPageLink"] a {
            border-radius: 10px;
            color: var(--asbo-ink);
            font-weight: 650;
            margin: 0.12rem 0;
            padding: 0.45rem 0.6rem;
        }

        section[data-testid="stSidebar"] [data-testid="stPageLink"] a:hover {
            background: var(--asbo-caramel-soft);
            color: var(--asbo-caramel-dark);
        }

        .asbo-sidebar-brand {
            background: linear-gradient(145deg, #ffffff, #f7eadc);
            border: 1px solid var(--asbo-border-strong);
            border-radius: 18px;
            box-shadow: var(--asbo-shadow);
            margin: 0.2rem 0 1rem;
            padding: 1rem;
        }

        .asbo-sidebar-brand strong {
            color: var(--asbo-coffee);
            display: block;
            font-family: Georgia, "Times New Roman", serif;
            font-size: 1.55rem;
            letter-spacing: 0.08em;
        }

        .asbo-sidebar-brand span {
            color: var(--asbo-muted);
            display: block;
            font-size: 0.76rem;
            line-height: 1.35;
            margin-top: 0.22rem;
        }

        .asbo-current-page {
            background: var(--asbo-caramel-soft);
            border: 1px solid #edc99f;
            border-radius: 999px;
            color: var(--asbo-caramel-dark);
            font-size: 0.82rem;
            font-weight: 800;
            padding: 0.45rem 0.75rem;
            white-space: nowrap;
        }

        header[data-testid="stHeader"] {
            background: transparent;
            height: 0;
        }

        .asbo-top-nav {
            align-items: center;
            backdrop-filter: blur(18px);
            background: rgba(255, 252, 247, 0.94);
            border: 1px solid rgba(217, 194, 167, 0.88);
            border-radius: 20px;
            box-shadow: var(--asbo-shadow);
            display: flex;
            gap: 1.5rem;
            justify-content: space-between;
            margin: 0 0 1.6rem;
            padding: 0.72rem 0.82rem 0.72rem 1rem;
            position: sticky;
            top: 0.65rem;
            z-index: 999;
        }

        .asbo-brand {
            align-items: center;
            color: var(--asbo-ink) !important;
            display: flex;
            flex: 0 0 auto;
            gap: 0.72rem;
            text-decoration: none !important;
        }

        .asbo-brand-mark {
            align-items: center;
            background: linear-gradient(145deg, #e7aa66 0%, #bd6829 100%);
            border: 1px solid rgba(112, 61, 24, 0.18);
            border-radius: 12px;
            box-shadow: 0 5px 13px rgba(155, 84, 34, 0.22);
            color: #ffffff;
            display: inline-flex;
            font-size: 0.78rem;
            font-weight: 900;
            height: 2.45rem;
            justify-content: center;
            letter-spacing: 0.01em;
            width: 2.45rem;
        }

        .asbo-brand-copy {
            display: flex;
            flex-direction: column;
            line-height: 1.1;
        }

        .asbo-brand-name {
            color: var(--asbo-coffee);
            font-family: Georgia, "Times New Roman", serif;
            font-size: 1.08rem;
            font-weight: 800;
            letter-spacing: 0.05em;
        }

        .asbo-brand-tagline {
            color: var(--asbo-muted);
            font-size: 0.66rem;
            font-weight: 650;
            margin-top: 0.25rem;
        }

        .asbo-nav-links {
            align-items: center;
            display: flex;
            gap: 0.22rem;
            overflow-x: auto;
            scrollbar-width: none;
        }

        .asbo-nav-links::-webkit-scrollbar {
            display: none;
        }

        .asbo-nav-link {
            border: 1px solid transparent;
            border-radius: 11px;
            color: #68584b !important;
            flex: 0 0 auto;
            font-size: 0.87rem;
            font-weight: 750;
            padding: 0.68rem 0.9rem;
            text-decoration: none !important;
            transition:
                background-color 0.16s ease,
                border-color 0.16s ease,
                color 0.16s ease,
                transform 0.16s ease;
        }

        .asbo-nav-link:hover {
            background: var(--asbo-caramel-soft);
            border-color: #edcfac;
            color: var(--asbo-caramel-dark) !important;
            transform: translateY(-1px);
        }

        .asbo-nav-link.is-active {
            background: linear-gradient(135deg, #d98a44 0%, #bd6829 100%);
            border-color: #b66025;
            box-shadow: 0 5px 14px rgba(155, 84, 34, 0.25);
            color: #ffffff !important;
        }

        .asbo-hero,
        .asbo-page-header {
            overflow: hidden;
            position: relative;
        }

        .asbo-hero::after,
        .asbo-page-header::after {
            border: 1px solid rgba(255, 255, 255, 0.42);
            border-radius: 999px;
            content: "";
            height: 11rem;
            position: absolute;
            right: -3rem;
            top: -4rem;
            width: 11rem;
        }

        .asbo-hero {
            background:
                linear-gradient(120deg, rgba(255, 255, 255, 0.20), transparent 45%),
                linear-gradient(135deg, #e5ae72 0%, #c97834 100%);
            border: 1px solid rgba(126, 70, 29, 0.14);
            border-radius: 26px;
            box-shadow: 0 16px 38px rgba(105, 62, 28, 0.18);
            color: #ffffff;
            margin-bottom: 2rem;
            padding: 2.35rem 2.5rem;
        }

        .asbo-page-header {
            background:
                linear-gradient(110deg, rgba(255, 248, 239, 0.95), rgba(255, 255, 255, 0.98));
            border: 1px solid var(--asbo-border);
            border-radius: 22px;
            box-shadow: var(--asbo-shadow);
            margin-bottom: 1.8rem;
            padding: 1.75rem 2rem;
        }

        .asbo-page-header::before {
            background: linear-gradient(180deg, #db914f, #a85c29);
            border-radius: 0 999px 999px 0;
            bottom: 1.35rem;
            content: "";
            left: 0;
            position: absolute;
            top: 1.35rem;
            width: 5px;
        }

        .asbo-page-eyebrow {
            color: var(--asbo-caramel-dark);
            font-size: 0.7rem;
            font-weight: 850;
            letter-spacing: 0.12em;
            margin-bottom: 0.48rem;
            text-transform: uppercase;
        }

        .asbo-hero h1,
        .asbo-page-header h1 {
            letter-spacing: -0.04em;
            margin: 0 0 0.5rem;
            position: relative;
            z-index: 1;
        }

        .asbo-hero h1 {
            color: #ffffff;
            font-family: Georgia, "Times New Roman", serif;
            font-size: clamp(2.25rem, 5vw, 3rem);
            text-shadow: 0 2px 8px rgba(82, 43, 17, 0.16);
        }

        .asbo-page-header h1 {
            color: var(--asbo-coffee);
            font-size: clamp(1.7rem, 4vw, 2.15rem);
        }

        .asbo-hero p,
        .asbo-page-header p {
            font-size: 0.98rem;
            line-height: 1.75;
            margin: 0;
            max-width: 760px;
            position: relative;
            z-index: 1;
        }

        .asbo-hero p {
            color: rgba(255, 255, 255, 0.94);
        }

        .asbo-page-header p {
            color: #695b50;
        }

        .asbo-kicker {
            background: rgba(255, 255, 255, 0.17);
            border: 1px solid rgba(255, 255, 255, 0.30);
            border-radius: 999px;
            color: #ffffff;
            display: inline-flex;
            font-size: 0.68rem;
            font-weight: 850;
            letter-spacing: 0.11em;
            margin-bottom: 0.8rem;
            padding: 0.35rem 0.62rem;
            position: relative;
            text-transform: uppercase;
            z-index: 1;
        }

        .section-title {
            align-items: center;
            color: var(--asbo-coffee);
            display: flex;
            font-size: 1.22rem;
            font-weight: 850;
            gap: 0.72rem;
            letter-spacing: -0.025em;
            margin: 2.25rem 0 1rem;
        }

        .section-title::before {
            background: linear-gradient(180deg, #de9a58, #b66228);
            border-radius: 999px;
            box-shadow: 0 3px 8px rgba(155, 84, 34, 0.18);
            content: "";
            display: inline-block;
            height: 1.2rem;
            width: 0.34rem;
        }

        .section-title::after {
            background: linear-gradient(90deg, var(--asbo-border), transparent);
            content: "";
            flex: 1;
            height: 1px;
            margin-left: 0.2rem;
        }

        div[data-testid="stMetric"] {
            background:
                linear-gradient(145deg, #ffffff 0%, #fffaf4 100%);
            border: 1px solid var(--asbo-border);
            border-radius: 18px;
            box-shadow: var(--asbo-shadow);
            min-height: 122px;
            padding: 1.15rem 1.25rem;
            transition:
                border-color 0.18s ease,
                box-shadow 0.18s ease,
                transform 0.18s ease;
        }

        div[data-testid="stMetric"]:hover {
            border-color: var(--asbo-border-strong);
            box-shadow: var(--asbo-shadow-hover);
            transform: translateY(-2px);
        }

        div[data-testid="stMetricLabel"] {
            color: var(--asbo-muted);
            font-size: 0.83rem;
            font-weight: 750;
        }

        div[data-testid="stMetricValue"] {
            color: var(--asbo-coffee);
            font-size: 1.78rem;
            font-weight: 850;
            letter-spacing: -0.04em;
        }

        div[data-testid="stMetricDelta"] {
            font-weight: 700;
        }

        div[data-testid="stForm"] {
            background: rgba(255, 253, 249, 0.94);
            border: 1px solid var(--asbo-border);
            border-radius: 18px;
            box-shadow: 0 6px 20px rgba(76, 50, 31, 0.05);
            padding: 1.15rem;
        }

        div[data-testid="stExpander"] {
            background: rgba(255, 255, 255, 0.86);
            border: 1px solid var(--asbo-border) !important;
            border-radius: 16px !important;
            box-shadow: 0 6px 20px rgba(76, 50, 31, 0.05);
            overflow: hidden;
        }

        div[data-testid="stExpander"] summary {
            color: var(--asbo-coffee);
            font-weight: 750;
            padding-bottom: 0.15rem;
            padding-top: 0.15rem;
        }

        div[data-testid="stTabs"] {
            background: transparent;
        }

        div[data-testid="stTabs"] [data-baseweb="tab-list"] {
            background: #efe4d6;
            border-radius: 13px;
            gap: 0.25rem;
            padding: 0.3rem;
        }

        div[data-testid="stTabs"] [data-baseweb="tab"] {
            border-radius: 9px;
            color: #6f6054;
            font-weight: 750;
            padding-left: 1rem;
            padding-right: 1rem;
        }

        div[data-testid="stTabs"] [aria-selected="true"] {
            background: #ffffff;
            box-shadow: 0 3px 10px rgba(76, 50, 31, 0.10);
            color: var(--asbo-caramel-dark);
        }

        div[data-testid="stDataFrame"] {
            background: #ffffff;
            border: 1px solid var(--asbo-border);
            border-radius: 16px;
            box-shadow: var(--asbo-shadow);
            overflow: hidden;
            padding: 0.25rem;
        }

        div[data-testid="stDataFrame"] [data-testid="stDataFrameResizable"] {
            border-radius: 12px;
            overflow: hidden;
        }

        div[data-testid="stTable"] {
            background: #ffffff;
            border: 1px solid var(--asbo-border);
            border-radius: 16px;
            box-shadow: var(--asbo-shadow);
            overflow: hidden;
        }

        div[data-testid="stTable"] thead tr th {
            background: var(--asbo-caramel-soft);
            color: var(--asbo-coffee);
        }

        div[data-testid="stTable"] tbody tr:nth-child(even) {
            background: #fffaf5;
        }

        div[data-testid="stAlert"] {
            border: 1px solid rgba(135, 105, 79, 0.14);
            border-radius: 14px;
            box-shadow: 0 5px 16px rgba(76, 50, 31, 0.06);
            margin: 0.75rem 0;
        }

        div[data-testid="stAlert"] p {
            color: var(--asbo-ink);
            font-size: 0.92rem;
            font-weight: 600;
            line-height: 1.55;
        }

        .asbo-danger {
            background:
                linear-gradient(110deg, var(--asbo-danger-soft), #ffffff);
            border: 1px solid #edbbb6;
            border-left: 6px solid var(--asbo-danger);
            border-radius: 15px;
            box-shadow: 0 7px 20px rgba(150, 46, 39, 0.09);
            color: #74241f;
            margin: 0.95rem 0;
            padding: 1rem 1.1rem;
        }

        .asbo-danger-label {
            color: var(--asbo-danger);
            font-size: 0.68rem;
            font-weight: 900;
            letter-spacing: 0.1em;
            margin-bottom: 0.35rem;
            text-transform: uppercase;
        }

        .asbo-danger strong {
            color: #72231d;
            display: block;
            font-size: 1rem;
            margin-bottom: 0.28rem;
        }

        .asbo-danger p {
            color: #80443e;
            line-height: 1.55;
            margin: 0;
        }

        div[data-testid="stCheckbox"] {
            background: rgba(255, 255, 255, 0.68);
            border: 1px solid var(--asbo-border);
            border-radius: 11px;
            margin: 0.4rem 0;
            padding: 0.45rem 0.7rem;
        }

        div[data-testid="stWidgetLabel"] p {
            color: var(--asbo-ink);
            font-size: 0.88rem;
            font-weight: 700;
        }

        div[data-baseweb="input"],
        div[data-baseweb="select"] > div,
        textarea {
            background-color: #ffffff !important;
            border-color: var(--asbo-border-strong) !important;
            border-radius: 10px !important;
        }

        div[data-baseweb="input"]:focus-within,
        div[data-baseweb="select"] > div:focus-within,
        textarea:focus {
            border-color: var(--asbo-caramel) !important;
            box-shadow: 0 0 0 2px rgba(200, 120, 50, 0.12) !important;
        }

        .stButton > button,
        .stFormSubmitButton > button,
        .stDownloadButton > button {
            background: #ffffff;
            border: 1px solid var(--asbo-border-strong);
            border-radius: 11px;
            box-shadow: 0 3px 10px rgba(76, 50, 31, 0.06);
            color: var(--asbo-coffee);
            font-weight: 750;
            min-height: 2.55rem;
            padding-left: 1rem;
            padding-right: 1rem;
            transition:
                background-color 0.16s ease,
                border-color 0.16s ease,
                box-shadow 0.16s ease,
                color 0.16s ease,
                transform 0.16s ease;
        }

        .stButton > button:hover,
        .stFormSubmitButton > button:hover,
        .stDownloadButton > button:hover {
            background: var(--asbo-caramel-soft);
            border-color: var(--asbo-caramel);
            box-shadow: 0 6px 16px rgba(155, 84, 34, 0.14);
            color: var(--asbo-caramel-dark);
            transform: translateY(-1px);
        }

        .stButton > button:disabled,
        .stFormSubmitButton > button:disabled {
            background: #eee7df;
            border-color: #ded3c7;
            box-shadow: none;
            color: #9e9288;
            opacity: 0.85;
            transform: none;
        }

        button[kind="primary"] {
            background: linear-gradient(135deg, #d88a45, #b96429);
            border-color: #ad5924;
            color: #ffffff;
        }

        button[kind="primary"]:hover {
            background: linear-gradient(135deg, #c97936, #a75421);
            color: #ffffff;
        }

        [data-testid="stHorizontalBlock"] {
            gap: 1rem;
        }

        hr {
            border: 0;
            border-top: 1px solid var(--asbo-border);
            margin: 2rem 0;
        }

        @media (max-width: 700px) {
            .block-container {
                padding: 0.65rem 0.9rem 3.5rem;
            }

            .asbo-top-nav {
                align-items: flex-start;
                border-radius: 16px;
                flex-direction: column;
                gap: 0.7rem;
                padding: 0.75rem;
                top: 0.3rem;
            }

            .asbo-brand-tagline {
                display: none;
            }

            .asbo-nav-links {
                max-width: 100%;
                padding-bottom: 0.05rem;
                width: 100%;
            }

            .asbo-nav-link {
                font-size: 0.8rem;
                padding: 0.56rem 0.68rem;
            }

            .asbo-hero,
            .asbo-page-header {
                border-radius: 18px;
                padding: 1.45rem;
            }

            .asbo-hero {
                margin-bottom: 1.5rem;
            }

            .section-title {
                font-size: 1.08rem;
                margin-top: 1.8rem;
            }

            div[data-testid="stMetric"] {
                min-height: 108px;
            }
        }

        /* Shared management-system polish */
        main [data-testid="stMainBlockContainer"] {
            animation: asbo-page-enter 0.22s ease-out;
        }

        @keyframes asbo-page-enter {
            from {
                opacity: 0;
                transform: translateY(4px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }

        .asbo-page-header {
            isolation: isolate;
        }

        .asbo-page-header::after {
            background: rgba(231, 170, 102, 0.08);
            z-index: 0;
        }

        .asbo-section-header {
            margin: 2.35rem 0 1rem;
        }

        .asbo-section-header .section-title {
            margin: 0;
        }

        .asbo-section-description {
            color: var(--asbo-muted);
            font-size: 0.9rem;
            line-height: 1.6;
            margin: 0.42rem 0 0 1.08rem;
            max-width: 820px;
        }

        .asbo-info-card {
            background:
                linear-gradient(145deg, #ffffff 0%, #fffaf4 100%);
            border: 1px solid var(--asbo-border);
            border-radius: 18px;
            box-shadow: var(--asbo-shadow);
            min-height: 118px;
            padding: 1.15rem 1.25rem;
            transition:
                border-color 0.18s ease,
                box-shadow 0.18s ease,
                transform 0.18s ease;
        }

        .asbo-info-card:hover {
            border-color: var(--asbo-border-strong);
            box-shadow: var(--asbo-shadow-hover);
            transform: translateY(-2px);
        }

        .asbo-info-card-title {
            color: var(--asbo-muted);
            font-size: 0.8rem;
            font-weight: 760;
            letter-spacing: 0.01em;
        }

        .asbo-info-card-value {
            color: var(--asbo-coffee);
            font-size: 1.7rem;
            font-weight: 880;
            letter-spacing: -0.04em;
            margin-top: 0.35rem;
        }

        .asbo-info-card-caption {
            color: var(--asbo-muted);
            font-size: 0.76rem;
            line-height: 1.45;
            margin-top: 0.36rem;
        }

        [data-testid="stCaptionContainer"] {
            color: var(--asbo-muted);
            font-size: 0.82rem;
            line-height: 1.55;
        }

        div[data-testid="stForm"] > div {
            gap: 0.82rem;
        }

        div[data-testid="stDataFrame"] {
            margin: 0.35rem 0 0.8rem;
        }

        div[data-testid="stDataFrame"] canvas {
            font-family:
                Pretendard,
                "Noto Sans KR",
                "Apple SD Gothic Neo",
                sans-serif !important;
        }

        div[data-testid="stVerticalBlockBorderWrapper"] {
            border-radius: 18px;
        }

        section[data-testid="stSidebar"] hr {
            margin: 0.8rem 0;
        }

        section[data-testid="stSidebar"] [data-testid="stExpander"] summary {
            font-size: 0.88rem;
            letter-spacing: -0.01em;
        }

        section[data-testid="stSidebar"] [data-testid="stPageLink"] a {
            min-height: 2.2rem;
        }

        @media (max-width: 700px) {
            .asbo-section-description {
                margin-left: 0;
            }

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
            <span>ATTEA Smart Baking Optimizer</span>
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
                        "font-weight:800;color:#9b5422;"
                        if is_active
                        else "font-weight:650;color:#30251e;"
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
                        ATTEA Baking Club Manager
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


def render_info_card(title, value, caption=None):
    caption_html = (
        f'<div class="asbo-info-card-caption">'
        f'{escape(str(caption))}</div>'
        if caption
        else ""
    )
    st.markdown(
        f"""
        <div class="asbo-info-card">
            <div class="asbo-info-card-title">{escape(str(title))}</div>
            <div class="asbo-info-card-value">{escape(str(value))}</div>
            {caption_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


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
