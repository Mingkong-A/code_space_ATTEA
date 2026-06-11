from html import escape

import streamlit as st


def apply_custom_style():
    st.markdown(
        """
        <style>
        :root {
            --asbo-ink: #2f241b;
            --asbo-muted: #74675d;
            --asbo-border: #ead7bf;
            --asbo-surface: rgba(255, 255, 255, 0.96);
            --asbo-accent: #d9772f;
            --asbo-danger: #b42318;
            --asbo-danger-soft: #fff1f0;
        }

        .stApp {
            background:
                radial-gradient(circle at top right, rgba(247, 200, 115, 0.22), transparent 32rem),
                linear-gradient(180deg, #fff9f1 0%, #ffffff 42%);
            color: var(--asbo-ink);
        }

        .block-container {
            max-width: 1200px;
            padding-top: 2rem;
            padding-bottom: 4rem;
        }

        section[data-testid="stSidebar"],
        [data-testid="collapsedControl"] {
            display: none !important;
        }

        header[data-testid="stHeader"] {
            background: transparent;
        }

        .asbo-top-nav {
            align-items: center;
            backdrop-filter: blur(14px);
            background: rgba(255, 255, 255, 0.92);
            border: 1px solid var(--asbo-border);
            border-radius: 18px;
            box-shadow: 0 8px 24px rgba(105, 69, 34, 0.10);
            display: flex;
            gap: 1.5rem;
            justify-content: space-between;
            margin-bottom: 1.5rem;
            padding: 0.75rem 0.85rem 0.75rem 1rem;
            position: sticky;
            top: 0.75rem;
            z-index: 999;
        }

        .asbo-brand {
            align-items: center;
            color: var(--asbo-ink) !important;
            display: flex;
            flex: 0 0 auto;
            gap: 0.7rem;
            text-decoration: none !important;
        }

        .asbo-brand-mark {
            align-items: center;
            background: linear-gradient(135deg, #f8d48d 0%, #e98b43 100%);
            border-radius: 11px;
            color: #4a2b12;
            display: inline-flex;
            font-size: 0.82rem;
            font-weight: 900;
            height: 2.35rem;
            justify-content: center;
            letter-spacing: -0.03em;
            width: 2.35rem;
        }

        .asbo-brand-copy {
            display: flex;
            flex-direction: column;
            line-height: 1.15;
        }

        .asbo-brand-name {
            font-size: 1rem;
            font-weight: 900;
            letter-spacing: -0.02em;
        }

        .asbo-brand-tagline {
            color: var(--asbo-muted);
            font-size: 0.68rem;
            font-weight: 650;
            margin-top: 0.2rem;
        }

        .asbo-nav-links {
            align-items: center;
            display: flex;
            gap: 0.25rem;
            overflow-x: auto;
            scrollbar-width: none;
        }

        .asbo-nav-links::-webkit-scrollbar {
            display: none;
        }

        .asbo-nav-link {
            border-radius: 10px;
            color: #67584c !important;
            flex: 0 0 auto;
            font-size: 0.88rem;
            font-weight: 750;
            padding: 0.68rem 0.88rem;
            text-decoration: none !important;
            transition: background-color 0.16s ease, color 0.16s ease;
        }

        .asbo-nav-link:hover {
            background: #fff1df;
            color: #9a4c16 !important;
        }

        .asbo-nav-link.is-active {
            background: var(--asbo-accent);
            color: #ffffff !important;
            box-shadow: 0 4px 12px rgba(217, 119, 47, 0.24);
        }

        .asbo-hero,
        .asbo-page-header {
            color: var(--asbo-ink);
            box-shadow: 0 10px 28px rgba(105, 69, 34, 0.12);
            margin-bottom: 1.5rem;
        }

        .asbo-hero {
            background: linear-gradient(135deg, #f8d48d 0%, #f3a45f 100%);
            padding: 2.2rem 2.4rem;
            border: 1px solid rgba(138, 83, 30, 0.12);
            border-radius: 24px;
        }

        .asbo-page-header {
            background: var(--asbo-surface);
            border: 1px solid var(--asbo-border);
            border-left: 7px solid var(--asbo-accent);
            padding: 1.55rem 1.8rem;
            border-radius: 18px;
        }

        .asbo-hero h1,
        .asbo-page-header h1 {
            color: var(--asbo-ink);
            letter-spacing: -0.04em;
            margin: 0 0 0.45rem;
        }

        .asbo-hero h1 {
            font-size: clamp(2rem, 5vw, 2.7rem);
        }

        .asbo-page-header h1 {
            font-size: clamp(1.75rem, 4vw, 2.2rem);
        }

        .asbo-hero p,
        .asbo-page-header p {
            color: #4f4238;
            font-size: 1rem;
            line-height: 1.7;
            margin: 0;
        }

        .asbo-kicker {
            color: #684219;
            font-size: 0.78rem;
            font-weight: 800;
            letter-spacing: 0.11rem;
            margin-bottom: 0.55rem;
            text-transform: uppercase;
        }

        .section-title {
            align-items: center;
            color: var(--asbo-ink);
            display: flex;
            font-size: 1.25rem;
            font-weight: 800;
            gap: 0.65rem;
            letter-spacing: -0.02em;
            margin: 1.35rem 0 0.85rem;
        }

        .section-title::before {
            background: var(--asbo-accent);
            border-radius: 999px;
            content: "";
            display: inline-block;
            height: 1.1rem;
            width: 0.32rem;
        }

        .asbo-danger {
            background: var(--asbo-danger-soft);
            border: 1px solid #f0b7b2;
            border-left: 5px solid var(--asbo-danger);
            border-radius: 12px;
            color: #6d1c16;
            margin: 0.8rem 0;
            padding: 0.9rem 1rem;
        }

        .asbo-danger strong {
            display: block;
            margin-bottom: 0.25rem;
        }

        .asbo-danger p {
            margin: 0;
        }

        div[data-testid="stMetric"] {
            background: var(--asbo-surface);
            border: 1px solid var(--asbo-border);
            border-radius: 16px;
            box-shadow: 0 6px 18px rgba(105, 69, 34, 0.08);
            min-height: 116px;
            padding: 1.05rem 1.15rem;
        }

        div[data-testid="stMetricLabel"] {
            color: var(--asbo-muted);
            font-weight: 700;
        }

        div[data-testid="stMetricValue"] {
            color: var(--asbo-ink);
            font-size: 1.75rem;
            font-weight: 800;
        }

        div[data-testid="stExpander"],
        div[data-testid="stDataFrame"] {
            border-radius: 14px;
            overflow: hidden;
        }

        div[data-testid="stForm"] {
            background: rgba(255, 250, 244, 0.72);
            border: 1px solid var(--asbo-border);
            border-radius: 14px;
            padding: 1rem;
        }

        div[data-testid="stWidgetLabel"] p {
            color: var(--asbo-ink);
            font-weight: 650;
        }

        .stButton > button,
        .stFormSubmitButton > button {
            border-radius: 10px;
            font-weight: 700;
            min-height: 2.5rem;
        }

        .stButton > button:hover,
        .stFormSubmitButton > button:hover {
            border-color: var(--asbo-accent);
            color: #9a4c16;
        }

        button[kind="primary"] {
            background-color: var(--asbo-accent);
            border-color: var(--asbo-accent);
        }

        div[data-testid="stAlert"] p {
            color: var(--asbo-ink);
            font-weight: 550;
        }

        hr {
            border-color: #efe1d0;
            margin: 1.5rem 0;
        }

        @media (max-width: 700px) {
            .block-container {
                padding-left: 1rem;
                padding-right: 1rem;
                padding-top: 0.75rem;
            }

            .asbo-top-nav {
                align-items: flex-start;
                flex-direction: column;
                gap: 0.65rem;
                padding: 0.8rem;
                top: 0.35rem;
            }

            .asbo-brand-tagline {
                display: none;
            }

            .asbo-nav-links {
                max-width: 100%;
                width: 100%;
            }

            .asbo-nav-link {
                font-size: 0.82rem;
                padding: 0.58rem 0.72rem;
            }

            .asbo-hero,
            .asbo-page-header {
                padding: 1.45rem;
                border-radius: 16px;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_top_nav(active_page):
    nav_items = [
        ("Dashboard", "/"),
        ("Members", "/Members"),
        ("Ingredients", "/Ingredients"),
        ("Recipes", "/Recipes"),
        ("Sessions", "/Sessions"),
    ]

    nav_links = []
    for label, url in nav_items:
        active_class = " is-active" if label == active_page else ""
        aria_current = ' aria-current="page"' if label == active_page else ""
        nav_links.append(
            f'<a class="asbo-nav-link{active_class}" href="{url}" '
            f'target="_self"{aria_current}>{escape(label)}</a>'
        )

    st.markdown(
        f"""
        <nav class="asbo-top-nav" aria-label="ASBO main navigation">
            <a class="asbo-brand" href="/" target="_self">
                <span class="asbo-brand-mark">AS</span>
                <span class="asbo-brand-copy">
                    <span class="asbo-brand-name">ASBO</span>
                    <span class="asbo-brand-tagline">ATTEA Baking Club Manager</span>
                </span>
            </a>
            <div class="asbo-nav-links">
                {"".join(nav_links)}
            </div>
        </nav>
        """,
        unsafe_allow_html=True,
    )


def hero_header(title, description, kicker="ATTEA Smart Baking Optimizer"):
    st.markdown(
        f"""
        <div class="asbo-hero">
            <div class="asbo-kicker">{escape(kicker)}</div>
            <h1>{escape(title)}</h1>
            <p>{escape(description)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def page_header(title, description):
    st.markdown(
        f"""
        <div class="asbo-page-header">
            <h1>{escape(title)}</h1>
            <p>{escape(description)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def section_title(title):
    st.markdown(
        f'<div class="section-title">{escape(title)}</div>',
        unsafe_allow_html=True,
    )


def danger_notice(title, description):
    st.markdown(
        f"""
        <div class="asbo-danger">
            <strong>{escape(title)}</strong>
            <p>{escape(description)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
