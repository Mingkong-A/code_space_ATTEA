"""Activity logging helper for ASBO.

All logged-in users generate logs through their actions.
Only admins can view logs (enforced in the 활동 로그 page).

Security guarantees:
- Never logs passwords, password hashes, API keys, or secrets.
- Never crashes the calling action on failure.
- Reads user identity from st.session_state.
"""
import streamlit as st
from sqlalchemy import text

from asbo.core.database import get_connection


def log_activity(
    action_type: str,
    target_table: str | None = None,
    target_id: str | None = None,
    description: str | None = None,
) -> None:
    """Insert one row into activity_logs. Fails silently on any error.

    Call AFTER the main DB action succeeds.
    Never pass passwords, hashes, API keys, or secrets to any parameter.
    """
    user_id = st.session_state.get("user_id")
    username = st.session_state.get("username")

    try:
        conn = get_connection()
        with conn.session as session:
            session.execute(
                text("""
                    INSERT INTO activity_logs
                        (user_id, username, action_type,
                         target_table, target_id, description)
                    VALUES
                        (:user_id, :username, :action_type,
                         :target_table, :target_id, :description)
                """),
                {
                    "user_id": user_id,
                    "username": username,
                    "action_type": action_type,
                    "target_table": target_table,
                    "target_id": str(target_id) if target_id is not None else None,
                    "description": description,
                },
            )
            session.commit()
    except Exception:
        pass  # Logging must never crash the original user action
