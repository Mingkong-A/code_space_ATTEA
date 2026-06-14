"""Authentication & account workflow service surface.

The implementation lives in :mod:`asbo.core.auth` (kept intact to avoid changing
security-critical signup/login/approval/password behavior). This module exposes
the workflow-level functions as a stable service API for pages.
"""
from asbo.core.auth import (  # noqa: F401
    check_password,
    create_user_account,
    get_password_hash,
    require_login,
    username_exists,
    verify_password,
)
