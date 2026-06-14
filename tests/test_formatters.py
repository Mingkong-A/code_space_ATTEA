"""Pure-function tests for asbo.utils.formatters (no Streamlit/DB needed)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from asbo.utils.formatters import (  # noqa: E402
    format_ingredient_quantity,
    format_money,
    safe_number,
)


def test_format_money_basic():
    assert format_money(1000) == "1,000원"
    assert format_money(None) == "0원"
    assert format_money("bad") == "0원"


def test_safe_number():
    assert safe_number(None) == 0.0
    assert safe_number("3.5") == 3.5
    assert safe_number("x", default=2) == 2.0


def test_format_ingredient_quantity_prefix_units():
    assert format_ingredient_quantity(5.0, "100g") == "500g"
    assert format_ingredient_quantity(3, "1개") == "3개"
    assert format_ingredient_quantity(5, "g") == "5g"
    assert format_ingredient_quantity(1.5, "kg") == "1.5kg"
