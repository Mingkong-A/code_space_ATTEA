"""Session & FEFO business-logic service surface.

The FEFO planning/deduction logic is implemented in
:mod:`asbo.features.session_detail` and is re-exported here unchanged so the
session pages can depend on a service-level API. FEFO calculation and stock
deduction behavior is intentionally untouched by the refactor.
"""
from asbo.features.session_detail import (  # noqa: F401
    build_fefo_deduction_plan,
    execute_fefo_deduction,
    load_fefo_deduction_preview,
    load_required_ingredients,
    load_session,
    load_session_deduction_history,
    mark_session_completed,
    session_has_deduction_logs,
)
