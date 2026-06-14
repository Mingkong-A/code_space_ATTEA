# ASBO docs

Project documentation lives here.

## Layout
- `app.py` — Streamlit entry / dashboard.
- `pages/` — Streamlit multipage entry files (UI only; thin).
- `src/asbo/` — application package:
  - `core/` — config, database, auth, permissions, activity logging.
  - `repositories/` — data-access layer (SQL per table; migration in progress).
  - `services/` — business-logic surfaces (auth, session/FEFO, recipe, gemini, …).
  - `ui/` — reusable Streamlit UI (styles, layout, navigation, components).
  - `features/` — internal detail views (recipe_detail, session_detail) — never
    listed in navigation.
  - `utils/` — pure helpers (formatters, validators, export_utils).
- `scripts/` — command-line / maintenance scripts.
- `sql/` — SQL reference & migrations.
- `tests/` — lightweight pure-function tests.

Root modules `auth.py`, `ui_style.py`, `db_utils.py`, `activity_log.py`,
`services/*.py`, `recipe_detail/`, `session_detail/` are thin compatibility
shims that re-export from `src/asbo/` so existing pages keep working unchanged.
