"""Reusable Streamlit UI components for ASBO (cards, tables, notices)."""
from html import escape

import streamlit as st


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
