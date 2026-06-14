"""Centralized secrets / configuration access for ASBO.

Reads from st.secrets only. Never hardcode keys; never log secret values.
This module is the intended home for secret access; existing pages that read
st.secrets inline continue to work and can be migrated here incrementally.
"""
import streamlit as st


def get_secret(name: str, default: str = "") -> str:
    """Return a secret value as a stripped string, or *default* if unavailable."""
    try:
        return str(st.secrets.get(name, default)).strip()
    except Exception:
        return default


def get_gemini_api_key() -> str:
    """Return the configured Gemini API key, or an empty string if not set."""
    return get_secret("GEMINI_API_KEY", "")
