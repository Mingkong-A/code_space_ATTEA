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


def render_empty_state(message):
    """Friendly, theme-aware empty-state box (replaces bare st.info for no-data)."""
    st.markdown(
        f'<div class="asbo-empty-state">{escape(str(message))}</div>',
        unsafe_allow_html=True,
    )


def render_section_card(title, description=None):
    """A titled card to introduce a section/subsection with an optional subtitle."""
    desc_html = (
        f'<p class="asbo-section-card-desc">{escape(str(description))}</p>'
        if description else ""
    )
    st.markdown(
        f"""
        <div class="asbo-section-card">
            <div class="asbo-section-card-title">{escape(str(title))}</div>
            {desc_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_warning_card(title, message):
    """Amber warning card for non-blocking cautions (e.g., 부족 재료 안내)."""
    st.markdown(
        f"""
        <div class="asbo-warning-card">
            <strong>{escape(str(title))}</strong>
            <p>{escape(str(message))}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_action_area(title, description):
    """Visually emphasized box for a final/important action (e.g., FEFO 실제 차감)."""
    st.markdown(
        f"""
        <div class="asbo-action-area">
            <div class="asbo-action-area-title">{escape(str(title))}</div>
            <p>{escape(str(description))}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _status_badge_class(status: str) -> str:
    """Map a Korean status label to a badge color class (neutral default)."""
    text = str(status)
    if any(k in text for k in ("초과", "지난", "지남", "부족", "필요", "실패", "위험", "오류")):
        return "danger"
    if any(k in text for k in ("주의", "임박", "검토", "대기", "보류")):
        return "warning"
    if any(k in text for k in ("여유", "충분", "완료", "활성", "정상", "가능")):
        return "success"
    return "neutral"


def status_badge_html(status) -> str:
    """Return an inline status-badge HTML snippet (for embedding in markdown)."""
    cls = _status_badge_class(status)
    return f'<span class="asbo-badge asbo-badge-{cls}">{escape(str(status))}</span>'


def render_status_badge(status):
    """Render a standalone colored status badge."""
    st.markdown(status_badge_html(status), unsafe_allow_html=True)
