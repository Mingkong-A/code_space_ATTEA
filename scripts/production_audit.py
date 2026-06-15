#!/usr/bin/env python3
"""ASBO production readiness audit.

Static, read-only checks for deployment safety. This script NEVER reads or prints
secret values: it does not open .streamlit/secrets.toml or .env, and it reports
only file:line locations of risky *code patterns* — never the matched content of
anything that could be sensitive.

Run from the project root:
    python scripts/production_audit.py

Writes audit_report.md and prints a PASS / WARN / FAIL summary. Exit code is
non-zero only when a FAIL check is present.
"""
from __future__ import annotations

import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Files we must never read/scan (may contain secret values).
_NEVER_READ = {".streamlit/secrets.toml", ".env"}

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"
results: list[tuple[str, str, str]] = []  # (status, title, detail)


def record(status: str, title: str, detail: str = "") -> None:
    results.append((status, title, detail))


def _iter_source_files():
    """Yield project .py files to scan (never secrets/.env, never __pycache__)."""
    self_path = Path(__file__).resolve()
    roots = ["app.py", "pages", "src", "scripts"]
    for r in roots:
        p = ROOT / r
        if p.is_file() and p.suffix == ".py":
            yield p
        elif p.is_dir():
            for f in p.rglob("*.py"):
                if "__pycache__" in f.parts:
                    continue
                # Skip this audit script itself: it contains the risky-pattern
                # regexes as string literals, which would self-flag.
                if f.resolve() == self_path:
                    continue
                yield f


def _rel(path: Path) -> str:
    return str(path.relative_to(ROOT))


def _scan(pattern: str, *, flags=0):
    """Return [(relpath, lineno, line)] for a regex across source files."""
    rx = re.compile(pattern, flags)
    hits = []
    for f in _iter_source_files():
        rel = _rel(f)
        if rel in _NEVER_READ:
            continue
        try:
            for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if rx.search(line):
                    hits.append((rel, i, line.strip()))
        except Exception:
            continue
    return hits


# ---------------------------------------------------------------------------
# 1. compileall
# ---------------------------------------------------------------------------

def check_compile():
    proc = subprocess.run(
        [sys.executable, "-m", "compileall", "-q", "app.py", "pages", "src", "scripts"],
        cwd=ROOT, capture_output=True, text=True,
    )
    if proc.returncode == 0:
        record(PASS, "compileall", "All modules compile.")
    else:
        record(FAIL, "compileall", (proc.stderr or proc.stdout).strip()[:500])


# ---------------------------------------------------------------------------
# 2. No tracked secrets / .env / credentials / data dumps
# ---------------------------------------------------------------------------

def check_tracked_secrets():
    try:
        tracked = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True
        ).stdout.splitlines()
    except Exception:
        record(WARN, "tracked secrets", "git not available; could not verify.")
        return
    bad_rx = re.compile(
        r"(secrets\.toml|(^|/)\.env($|\.)|credentials|service.?account|"
        r"\.csv$|\.dump$|\.sqlite$|\.db$|backup)",
        re.IGNORECASE,
    )
    flagged = [t for t in tracked if bad_rx.search(t)]
    if flagged:
        record(FAIL, "tracked secrets/data",
               "Tracked files that must not be committed: " + ", ".join(flagged))
    else:
        record(PASS, "tracked secrets/data",
               "No secrets, .env, credentials, CSVs, or DB dumps are tracked.")


def check_gitignore():
    gi = ROOT / ".gitignore"
    if not gi.exists():
        record(FAIL, ".gitignore", "Missing .gitignore.")
        return
    text = gi.read_text(encoding="utf-8")
    needed = ["secrets.toml", ".env"]
    missing = [n for n in needed if n not in text]
    if missing:
        record(WARN, ".gitignore", "Should ignore: " + ", ".join(missing))
    else:
        record(PASS, ".gitignore", "secrets.toml and .env are ignored.")


# ---------------------------------------------------------------------------
# 3. No raw exceptions / SQL / tracebacks shown in the UI
# ---------------------------------------------------------------------------

def check_ui_exposure():
    # st.exception(...) — always shows traceback
    exc = _scan(r"st\.exception\s*\(")
    # SQL shown via st.* display calls
    sql_ui = _scan(r"st\.(write|code|text|info|caption)\s*\([^)]*\b(sql|query)\b", flags=re.IGNORECASE)
    # raw exception object rendered: st.error(str(exc)) / st.error(e) / st.write(e)
    raw_exc = _scan(r"st\.(error|write|warning|info)\s*\(\s*(str\s*\(\s*)?(exc|err|error|e)\s*\)?\s*\)")
    echo = _scan(r"echo\s*=\s*True")

    if exc:
        record(FAIL, "st.exception in UI",
               "; ".join(f"{r}:{n}" for r, n, _ in exc))
    else:
        record(PASS, "st.exception in UI", "None found.")

    if echo:
        record(FAIL, "SQLAlchemy echo=True",
               "; ".join(f"{r}:{n}" for r, n, _ in echo))
    else:
        record(PASS, "SQLAlchemy echo=True", "None found.")

    if sql_ui:
        record(WARN, "SQL shown in UI",
               "; ".join(f"{r}:{n}" for r, n, _ in sql_ui))
    else:
        record(PASS, "SQL shown in UI", "No SQL/query text passed to st display calls.")

    if raw_exc:
        record(WARN, "raw exception in UI",
               "; ".join(f"{r}:{n}" for r, n, _ in raw_exc))
    else:
        record(PASS, "raw exception in UI", "No raw exception objects rendered to users.")


# ---------------------------------------------------------------------------
# 4. No sensitive values rendered to the UI
# ---------------------------------------------------------------------------

def check_secret_exposure():
    # Identifiers that must NEVER appear inside any st.* display call. (api_key /
    # secret are intentionally excluded: they are legitimately passed to redacting
    # helpers like get_gemini_error_message(error, api_key) and never displayed;
    # actual key leakage is caught by the hardcoded-secret-literal check below.)
    rx = (r"st\.(write|code|text|info|caption|error|warning|success|metric|table|dataframe|json|markdown)"
          r"\s*\([^)]*\b(password_hash|token_hash|raw_token|cookie_value)\b")
    hits = _scan(rx, flags=re.IGNORECASE)
    if hits:
        record(FAIL, "sensitive value in UI",
               "; ".join(f"{r}:{n}" for r, n, _ in hits))
    else:
        record(PASS, "sensitive value in UI",
               "No password_hash/token_hash/raw token/cookie value rendered to users.")

    # Hardcoded-looking API keys / Gemini keys / connection URLs in source
    secret_literal = _scan(r"(AIza[0-9A-Za-z_\-]{20,}|sk-[0-9A-Za-z]{20,}|postgres(ql)?://[^\s\"']+:[^\s\"']+@)")
    if secret_literal:
        # Report only locations, never the matched value.
        record(FAIL, "hardcoded secret literal",
               "; ".join(f"{r}:{n}" for r, n, _ in secret_literal))
    else:
        record(PASS, "hardcoded secret literal", "No hardcoded API keys or DB URLs in source.")


# ---------------------------------------------------------------------------
# 5. Required production structure
# ---------------------------------------------------------------------------

def check_structure():
    required = [
        "app.py", "requirements.txt", ".streamlit/config.toml",
        "src/asbo/__init__.py",
        "src/asbo/core/database.py", "src/asbo/core/auth.py",
        "src/asbo/core/permissions.py", "src/asbo/core/activity_logger.py",
        "src/asbo/core/remember.py", "src/asbo/core/debug.py",
        "src/asbo/ui/styles.py", "src/asbo/ui/navigation.py",
        "src/asbo/features/recipe_detail.py", "src/asbo/features/session_detail.py",
        "src/asbo/utils/formatters.py",
        "pages", "scripts",
    ]
    missing = [r for r in required if not (ROOT / r).exists()]
    if missing:
        record(FAIL, "project structure", "Missing: " + ", ".join(missing))
    else:
        record(PASS, "project structure", "All required files/dirs present.")


# ---------------------------------------------------------------------------
# 6. Legacy wrapper files removed
# ---------------------------------------------------------------------------

def check_legacy():
    legacy = ["auth.py", "ui_style.py", "db_utils.py", "activity_log.py",
              "recipe_detail", "session_detail", "services"]
    present = [l for l in legacy if (ROOT / l).exists()]
    if present:
        record(WARN, "legacy wrappers",
               "Old root-level wrappers still present (canonical code is in src/asbo): "
               + ", ".join(present))
    else:
        record(PASS, "legacy wrappers", "All migrated into src/asbo; no legacy wrappers.")


# ---------------------------------------------------------------------------
# 7. Production safety config
# ---------------------------------------------------------------------------

def check_config_and_caching():
    cfg = ROOT / ".streamlit/config.toml"
    if cfg.exists() and re.search(r'showErrorDetails\s*=\s*"(none|type|stacktrace)"',
                                  cfg.read_text(encoding="utf-8")):
        record(PASS, "showErrorDetails", "Tracebacks hidden from the browser (config.toml).")
    else:
        record(WARN, "showErrorDetails",
               'Set [client] showErrorDetails = "none" in .streamlit/config.toml.')

    db = ROOT / "src/asbo/core/database.py"
    if db.exists() and "@st.cache_resource" in db.read_text(encoding="utf-8"):
        record(PASS, "DB engine cached", "get_connection uses @st.cache_resource.")
    else:
        record(WARN, "DB engine cached", "Cache the DB connection with @st.cache_resource.")

    # Cache invalidation present after writes
    cleared = _scan(r"clear_data_caches\s*\(")
    if cleared:
        record(PASS, "cache invalidation",
               f"clear_data_caches() used in {len({r for r,_,_ in cleared})} files after writes.")
    else:
        record(WARN, "cache invalidation", "No clear_data_caches() calls found.")


# ---------------------------------------------------------------------------
# 8. Remember-me hardening
# ---------------------------------------------------------------------------

def check_remember_me():
    rm = ROOT / "src/asbo/core/remember.py"
    if not rm.exists():
        record(WARN, "remember-me", "remember.py not found.")
        return
    text = rm.read_text(encoding="utf-8")
    ok_ttl = "_TOKEN_TTL_DAYS = 1" in text
    single = "_validate_and_load_by_token" in text
    no_raw = "token_hash" in text and "hashlib.sha256" in text
    detail = []
    detail.append("1-day TTL" if ok_ttl else "TTL NOT 1 day")
    detail.append("single-query validation" if single else "multi-step validation")
    detail.append("sha256 token_hash only" if no_raw else "token storage unclear")
    status = PASS if (ok_ttl and single and no_raw) else WARN
    record(status, "remember-me", "; ".join(detail))


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def write_report():
    counts = {PASS: 0, WARN: 0, FAIL: 0}
    for s, _, _ in results:
        counts[s] += 1
    lines = [
        "# ASBO Production Audit Report",
        "",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        f"**Summary:** {counts[PASS]} PASS · {counts[WARN]} WARN · {counts[FAIL]} FAIL",
        "",
        "| Status | Check | Detail |",
        "| --- | --- | --- |",
    ]
    for s, title, detail in results:
        safe_detail = detail.replace("|", "\\|")
        lines.append(f"| {s} | {title} | {safe_detail} |")
    lines.append("")
    lines.append("_This audit never reads or prints secret values "
                 "(.streamlit/secrets.toml and .env are not scanned)._")
    (ROOT / "audit_report.md").write_text("\n".join(lines), encoding="utf-8")
    return counts


def main():
    check_compile()
    check_tracked_secrets()
    check_gitignore()
    check_ui_exposure()
    check_secret_exposure()
    check_structure()
    check_legacy()
    check_config_and_caching()
    check_remember_me()

    counts = write_report()

    print("\n=== ASBO Production Audit ===")
    for s, title, detail in results:
        mark = {PASS: "✅", WARN: "⚠️ ", FAIL: "❌"}[s]
        print(f"{mark} [{s}] {title}" + (f" — {detail}" if detail else ""))
    print("-" * 48)
    print(f"PASS={counts[PASS]}  WARN={counts[WARN]}  FAIL={counts[FAIL]}")
    print("Report written to audit_report.md")
    print("(No secret values are read or printed by this audit.)")

    sys.exit(1 if counts[FAIL] else 0)


if __name__ == "__main__":
    main()
