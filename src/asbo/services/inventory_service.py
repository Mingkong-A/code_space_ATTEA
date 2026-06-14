"""Inventory & purchase business-logic service surface (scaffold).

Stock, purchase-registration, and reorder logic currently lives inline in
``pages/2_재료_및_재고_관리.py``. It is intentionally left there for now: the
purchase/stock workflows are business-critical and the refactor must not change
their behavior. This module is the intended home for that logic when it is
migrated out of the page in a future, separately-tested step.
"""
