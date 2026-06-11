import logging

import pandas as pd
import streamlit as st


logger = logging.getLogger(__name__)


@st.cache_resource
def get_connection():
    return st.connection("supabase_db", type="sql")


def run_query(
    query: str,
    error_message: str = "데이터베이스 연결 또는 조회 중 오류가 발생했습니다.",
):
    try:
        return get_connection().query(query, ttl=0)
    except Exception as exc:
        logger.error("Database query failed: %s", type(exc).__name__)
        st.error(error_message)
        return pd.DataFrame()
