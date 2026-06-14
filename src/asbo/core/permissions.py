"""Role-based access control surface for ASBO.

The RBAC primitives live in :mod:`asbo.core.auth` (kept together with the rest
of the security-critical auth code, moved verbatim to avoid behavior risk).
This module re-exports them so callers can express the cleaner intent
``from asbo.core.permissions import has_role`` without coupling to the full
auth module.
"""
from asbo.core.auth import (  # noqa: F401
    ADMIN_ONLY_MSG,
    PERMISSION_MSG,
    can_admin,
    can_write,
    get_current_user,
    has_role,
    require_role,
)
