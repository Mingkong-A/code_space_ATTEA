"""Global CSS and page styling for ASBO (Streamlit)."""
import streamlit as st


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

        /* ── Reusable readability components ──
           Built entirely on --asbo-* variables, so the dark-mode block below
           (which flips those variables) makes them readable in dark mode too. */
        .asbo-empty-state {
            background: var(--asbo-surface-subtle);
            border: 1px dashed var(--asbo-border-strong);
            border-radius: 12px;
            color: var(--asbo-muted);
            font-size: 0.9rem;
            margin: 0.4rem 0 0.8rem;
            padding: 1.1rem 1.2rem;
            text-align: center;
        }

        .asbo-section-card {
            background: var(--asbo-surface);
            border: 1px solid var(--asbo-border);
            border-left: 4px solid var(--asbo-primary);
            border-radius: 12px;
            box-shadow: var(--asbo-shadow);
            margin: 0.6rem 0 1rem;
            padding: 0.95rem 1.15rem;
        }
        .asbo-section-card-title {
            color: var(--asbo-text);
            font-size: 1.02rem;
            font-weight: 780;
            letter-spacing: -0.02em;
        }
        .asbo-section-card-desc {
            color: var(--asbo-muted);
            font-size: 0.85rem;
            line-height: 1.55;
            margin: 0.3rem 0 0;
        }

        .asbo-warning-card {
            background: var(--asbo-warning-soft);
            border: 1px solid var(--asbo-warning);
            border-left: 4px solid var(--asbo-warning);
            border-radius: 10px;
            margin: 0.7rem 0;
            padding: 0.85rem 1rem;
        }
        .asbo-warning-card strong {
            color: var(--asbo-text);
            display: block;
            font-size: 0.95rem;
            margin-bottom: 0.2rem;
        }
        .asbo-warning-card p { color: var(--asbo-text); line-height: 1.5; margin: 0; }

        .asbo-action-area {
            background: var(--asbo-primary-soft);
            border: 1px solid var(--asbo-primary);
            border-left: 5px solid var(--asbo-primary);
            border-radius: 12px;
            margin: 1.1rem 0 0.6rem;
            padding: 1rem 1.2rem;
        }
        .asbo-action-area-title {
            color: var(--asbo-primary-dark);
            font-size: 1.05rem;
            font-weight: 800;
            letter-spacing: -0.02em;
        }
        .asbo-action-area p {
            color: var(--asbo-text);
            font-size: 0.88rem;
            line-height: 1.55;
            margin: 0.32rem 0 0;
        }

        .asbo-badge {
            border-radius: 999px;
            display: inline-block;
            font-size: 0.74rem;
            font-weight: 750;
            padding: 0.16rem 0.6rem;
            white-space: nowrap;
        }
        .asbo-badge-neutral { background: var(--asbo-primary-soft); color: var(--asbo-primary-dark); }
        .asbo-badge-success { background: var(--asbo-success-soft); color: var(--asbo-success); }
        .asbo-badge-warning { background: var(--asbo-warning-soft); color: var(--asbo-warning); }
        .asbo-badge-danger  { background: var(--asbo-danger-soft);  color: var(--asbo-danger); }

        /* ── Dark mode: keep text readable, flip surfaces + text together ──
           Follows the browser/OS theme (Streamlit's default "Use system setting").
           Only adjusts color/contrast — no layout or design changes. */
        @media (prefers-color-scheme: dark) {
            :root {
                --asbo-bg: #0e1117;
                --asbo-surface: #1b2230;
                --asbo-surface-subtle: #161b26;
                --asbo-text: #e6e8eb;
                --asbo-muted: #9aa4b2;
                --asbo-border: #2b3344;
                --asbo-border-strong: #3b4658;
                --asbo-primary: #3b82f6;
                --asbo-primary-dark: #93c5fd;
                --asbo-primary-soft: #1e293b;
                --asbo-navy: #e2e8f0;
                --asbo-success: #22c55e;
                --asbo-success-soft: #0c2a1c;
                --asbo-warning: #fbbf24;
                --asbo-warning-soft: #2a2410;
                --asbo-danger: #f87171;
                --asbo-danger-soft: #2a1517;
                --asbo-shadow: 0 1px 3px rgba(0, 0, 0, 0.5),
                    0 1px 2px rgba(0, 0, 0, 0.4);
                --asbo-shadow-raised: 0 10px 24px rgba(0, 0, 0, 0.55);
            }

            /* Sticky nav bar */
            [data-testid="stHorizontalBlock"]:has(#asbo-nav-row) {
                background: rgba(17, 21, 28, 0.95);
                border-bottom-color: var(--asbo-border);
                box-shadow: 0 1px 4px rgba(0, 0, 0, 0.5);
            }
            [data-testid="stHorizontalBlock"]:has(#asbo-nav-row) button {
                color: #cbd5e1 !important;
            }
            .asbo-current-page { border-color: #1e3a8a; }

            /* Inputs / selects / textareas (were hardcoded white) */
            div[data-baseweb="input"],
            div[data-baseweb="select"] > div,
            textarea {
                background-color: var(--asbo-surface) !important;
                color: var(--asbo-text) !important;
            }
            div[data-baseweb="input"] input,
            div[data-baseweb="select"] div,
            textarea {
                color: var(--asbo-text) !important;
            }

            /* Buttons (were hardcoded white) */
            .stButton > button,
            .stFormSubmitButton > button,
            .stDownloadButton > button {
                background: var(--asbo-surface);
                border-color: var(--asbo-border-strong);
                color: var(--asbo-text);
            }
            .stButton > button:disabled,
            .stFormSubmitButton > button:disabled {
                background: #161b26;
                border-color: var(--asbo-border);
                color: #6b7280;
            }

            /* Tabs */
            div[data-testid="stTabs"] [data-baseweb="tab-list"] {
                background: var(--asbo-surface-subtle);
            }
            div[data-testid="stTabs"] [aria-selected="true"] {
                background: var(--asbo-surface);
                color: var(--asbo-primary-dark);
            }

            /* Tables */
            div[data-testid="stTable"] thead tr th {
                background: var(--asbo-surface-subtle);
                color: var(--asbo-text);
            }

            /* Form labels, captions, expander summaries, small secondary text */
            div[data-testid="stWidgetLabel"] p { color: var(--asbo-text); }
            div[data-testid="stExpander"] summary { color: var(--asbo-text); }
            [data-testid="stCaptionContainer"] { color: var(--asbo-muted); }

            /* Danger notice text (was hardcoded dark red) */
            .asbo-danger,
            .asbo-danger p { color: #fca5a5; }
            .asbo-danger strong { color: #fecaca; }

            /* Login screen brand text (was hardcoded navy on dark) */
            .asbo-login-brand-name { color: #e2e8f0 !important; }
            .asbo-login-brand-sub { color: #9aa4b2 !important; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def apply_custom_style():
    """Backward-compatible alias used by existing pages."""
    apply_global_style()
