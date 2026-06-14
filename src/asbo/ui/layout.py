"""Page-level layout helpers for ASBO (headers, hero, section titles)."""
from html import escape

import streamlit as st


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
