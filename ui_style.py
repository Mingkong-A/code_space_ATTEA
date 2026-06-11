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

        section[data-testid="stSidebar"] {
            background: linear-gradient(180deg, #fff4e3 0%, #fffaf4 100%);
            border-right: 1px solid var(--asbo-border);
        }

        section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"] {
            border-radius: 10px;
            margin: 0.15rem 0.5rem;
        }

        section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"] {
            background-color: #f6d7ad;
            font-weight: 700;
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
                padding-top: 1rem;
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
