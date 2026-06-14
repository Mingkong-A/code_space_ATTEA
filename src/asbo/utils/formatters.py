"""Pure formatting helpers for ASBO. No Streamlit or DB dependencies."""
import re


def safe_number(value, default=0.0):
    """Coerce *value* to float, returning *default* on None/invalid input."""
    try:
        return float(value if value is not None else default)
    except (TypeError, ValueError):
        return float(default)


def format_money(value):
    amount = safe_number(value, 0.0)
    return f"{amount:,.0f}원"


def format_ingredient_quantity(quantity, unit):
    """Return a human-readable quantity string that accounts for numeric unit prefixes.

    ASBO stores ingredient quantities as counts of the stored unit.
    If the unit string starts with a number (e.g. '100g', '1개'),
    the display value is quantity × that prefix; the text part is the unit label.
    If the unit string has no numeric prefix (e.g. 'g', 'ml', '개', 'kg'),
    the value is shown as-is with the unit appended.

    Examples:
        (5.0,  '100g')  -> '500g'
        (2.5,  '100ml') -> '250ml'
        (3,    '1개')   -> '3개'
        (0.12, '100g')  -> '12g'
        (5,    'g')     -> '5g'
        (1.5,  'kg')    -> '1.5kg'
        (2,    '개')    -> '2개'
    """
    qty = safe_number(quantity, 0.0)

    unit_str = str(unit or "").strip()

    m = re.match(r'^(\d+(?:\.\d+)?)(.*)', unit_str)
    if m and float(m.group(1)) > 0:
        display_val = qty * float(m.group(1))
        text_unit = m.group(2).strip()
    else:
        display_val = qty
        text_unit = unit_str

    # Strip trailing zeros: 500.0 -> '500', 12.5 -> '12.5'
    if display_val == int(display_val):
        num_str = str(int(display_val))
    else:
        num_str = f"{display_val:.4f}".rstrip("0").rstrip(".")

    return f"{num_str}{text_unit}"
