"""Pure validation helpers for ASBO. No Streamlit or DB dependencies.

These mirror validation patterns currently inlined in page forms. They are
available for incremental adoption; existing pages keep their inline checks so
no form behavior changes during the refactor.
"""

MIN_PASSWORD_LENGTH = 8


def validate_required_fields(**fields) -> list[str]:
    """Return the names of fields whose value is empty/None/blank."""
    missing = []
    for name, value in fields.items():
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(name)
    return missing


def is_valid_password(password: str, min_length: int = MIN_PASSWORD_LENGTH) -> bool:
    """Return True if the password meets the minimum length requirement."""
    return bool(password) and len(password) >= min_length
