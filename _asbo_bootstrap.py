"""Make the ``src/`` layout package ``asbo`` importable.

Imported purely for its side effect by the root-level compatibility shims
(auth.py, ui_style.py, db_utils.py, activity_log.py, …) and by app.py.
Streamlit always has the project root on sys.path, so ``import _asbo_bootstrap``
resolves from any page or nested module; this then puts ``src/`` on the path
so ``import asbo...`` works everywhere without an editable install.
"""
import os
import sys

_ROOT = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(_ROOT, "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)
