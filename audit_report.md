# ASBO Production Audit Report

Generated: 2026-06-15 13:31:09

**Summary:** 15 PASS · 0 WARN · 0 FAIL

| Status | Check | Detail |
| --- | --- | --- |
| PASS | compileall | All modules compile. |
| PASS | tracked secrets/data | No secrets, .env, credentials, CSVs, or DB dumps are tracked. |
| PASS | .gitignore | secrets.toml and .env are ignored. |
| PASS | st.exception in UI | None found. |
| PASS | SQLAlchemy echo=True | None found. |
| PASS | SQL shown in UI | No SQL/query text passed to st display calls. |
| PASS | raw exception in UI | No raw exception objects rendered to users. |
| PASS | sensitive value in UI | No password_hash/token_hash/raw token/cookie value rendered to users. |
| PASS | hardcoded secret literal | No hardcoded API keys or DB URLs in source. |
| PASS | project structure | All required files/dirs present. |
| PASS | legacy wrappers | All migrated into src/asbo; no legacy wrappers. |
| PASS | showErrorDetails | Tracebacks hidden from the browser (config.toml). |
| PASS | DB engine cached | get_connection uses @st.cache_resource. |
| PASS | cache invalidation | clear_data_caches() used in 10 files after writes. |
| PASS | remember-me | 1-day TTL; single-query validation; sha256 token_hash only |

_This audit never reads or prints secret values (.streamlit/secrets.toml and .env are not scanned)._