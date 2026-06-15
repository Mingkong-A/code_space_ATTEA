"""Developer debug gating for ASBO.

Debug output is rendered ONLY when BOTH conditions hold:
  1. DEBUG_MODE is explicitly True (default False), and
  2. the current user's role is 'admin'.

Even with both enabled, sensitive content (passwords, password hashes, tokens,
token hashes, cookies, API keys, secrets) is never displayed — show_debug blocks
any value whose text matches a forbidden keyword. SQL strings are intended to be
shown only through this gate, never to normal users.
"""
import streamlit as st

# Default OFF. Set to True ONLY for local development; never ship as True.
DEBUG_MODE = False

# Substrings that must never appear in debug output, regardless of mode.
_FORBIDDEN = (
    "password",
    "hash",
    "token",
    "cookie",
    "secret",
    "api_key",
    "apikey",
)


def debug_enabled() -> bool:
    """True only when DEBUG_MODE is on AND the current user is an admin."""
    return bool(DEBUG_MODE) and st.session_state.get("role") == "admin"


def show_debug(label: str, value=None) -> None:
    """Render a debug caption only to admins in DEBUG_MODE.

    Refuses to print anything that looks sensitive. No-op for normal users and
    when DEBUG_MODE is off, so it is safe to leave calls in production code.
    """
    if not debug_enabled():
        return
    text = f"{label} {value if value is not None else ''}"
    if any(bad in text.lower() for bad in _FORBIDDEN):
        st.caption("🔒 디버그 출력에 민감 정보가 포함되어 표시하지 않았습니다.")
        return
    st.caption(f"🛠️ DEBUG · {text}")
