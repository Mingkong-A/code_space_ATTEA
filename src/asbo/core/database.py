"""Database connection and query helpers for ASBO."""
import logging

import pandas as pd
import streamlit as st

logger = logging.getLogger(__name__)


@st.cache_resource
def get_connection():
    # cache_resource: the DB connection/engine is created once and reused across
    # reruns and sessions (never recreated per rerun). Secrets are read by
    # st.connection from st.secrets — never hardcoded or logged here.
    return st.connection("supabase_db", type="sql")


def clear_data_caches() -> None:
    """Invalidate cached read-query results after a successful write.

    Clears st.cache_data (which also covers the SQL connection's query cache used
    by run_query(ttl=...)), so cached SELECTs on the dashboard / analytics pages
    refresh on their next load. Does NOT touch cache_resource (the DB connection)
    and never clears or exposes anything sensitive. Safe to call liberally.
    """
    try:
        st.cache_data.clear()
    except Exception:
        pass


def run_query(
    query: str,
    error_message: str = "데이터를 불러오는 중 문제가 발생했습니다. 잠시 후 다시 시도해주세요.",
    ttl: int = 0,
) -> pd.DataFrame:
    """Execute a SQL query and return a DataFrame.

    Pass ttl>0 (seconds) only for read-only queries whose results can be
    briefly stale (e.g. search, analytics). Write operations must use ttl=0
    (the default) so cached state is never returned after a mutation.
    """
    try:
        return get_connection().query(query, ttl=ttl)
    except Exception as exc:
        logger.error("Database query failed: %s", type(exc).__name__)
        st.error(error_message)
        return pd.DataFrame()
