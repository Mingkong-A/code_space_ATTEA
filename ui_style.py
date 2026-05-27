import streamlit as st


def apply_custom_style():
    st.markdown(
        """
        <style>
        .stApp {
            background: linear-gradient(180deg, #fff8ef 0%, #ffffff 45%);
            color: #111111;
        }

        .block-container {
            padding-top: 2rem;
            padding-bottom: 3rem;
            max-width: 1200px;
        }

        section[data-testid="stSidebar"] {
            background-color: #fff3df;
            border-right: 1px solid #f1d8b5;
        }

        section[data-testid="stSidebar"] div {
            color: #111111;
        }

        .asbo-hero {
            background: linear-gradient(135deg, #f7c873 0%, #f4a261 100%);
            padding: 2rem 2.2rem;
            border-radius: 24px;
            color: #111111;
            box-shadow: 0 8px 24px rgba(120, 72, 24, 0.18);
            margin-bottom: 1.5rem;
        }

        .asbo-hero h1 {
            font-size: 2.2rem;
            margin-bottom: 0.4rem;
            color: #111111;
        }

        .asbo-hero p {
            font-size: 1.05rem;
            line-height: 1.7;
            margin-bottom: 0;
            color: #111111;
        }

        .asbo-kicker {
            font-size: 0.9rem;
            font-weight: 700;
            letter-spacing: 0.08rem;
            text-transform: uppercase;
            margin-bottom: 0.4rem;
            color: #111111;
            opacity: 0.9;
        }

        .asbo-page-header {
            background-color: #ffffff;
            border: 1px solid #f0dcc2;
            border-left: 8px solid #f4a261;
            padding: 1.5rem 1.7rem;
            border-radius: 20px;
            box-shadow: 0 6px 18px rgba(130, 90, 45, 0.10);
            margin-bottom: 1.5rem;
        }

        .asbo-page-header h1 {
            font-size: 2rem;
            margin-bottom: 0.5rem;
            color: #111111;
        }

        .asbo-page-header p {
            font-size: 1rem;
            line-height: 1.7;
            color: #111111;
            margin-bottom: 0;
        }

        div[data-testid="stMetric"] {
            background-color: #ffffff;
            border: 1px solid #f0dcc2;
            padding: 1.2rem 1.3rem;
            border-radius: 18px;
            box-shadow: 0 6px 18px rgba(130, 90, 45, 0.10);
            color: #111111;
        }

        div[data-testid="stMetric"] div {
            color: #111111;
        }

        div[data-testid="stMetricLabel"] {
            color: #111111;
            font-weight: 600;
        }

        div[data-testid="stMetricValue"] {
            color: #111111;
            font-weight: 700;
            font-size: 1.8rem;
        }

        div[data-testid="stAlert"] {
            color: #111111;
        }

        div[data-testid="stAlert"] div {
            color: #111111;
        }

        div[data-testid="stAlert"] p {
            color: #111111;
            font-weight: 500;
        }

        .section-title {
            font-size: 1.25rem;
            font-weight: 700;
            color: #111111;
            margin-top: 1.2rem;
            margin-bottom: 0.8rem;
        }
        </style>
        """,
        unsafe_allow_html=True
    )


def page_header(title, description):
    st.markdown(
        f"""
        <div class="asbo-page-header">
            <h1>{title}</h1>
            <p>{description}</p>
        </div>
        """,
        unsafe_allow_html=True
    )


def section_title(title):
    st.markdown(
        f'<div class="section-title">{title}</div>',
        unsafe_allow_html=True
    )