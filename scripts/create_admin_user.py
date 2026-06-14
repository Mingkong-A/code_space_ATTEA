"""Developer-only helper: create the first (or any) admin user in app_users.

Usage:
    cd /workspaces/code_space_ATTEA
    python scripts/create_admin_user.py

Requirements:
    - .streamlit/secrets.toml must have [connections.supabase_db] configured
    - bcrypt must be installed (pip install bcrypt)
    - The app_users table must already exist in the database

Security notes:
    - This script never prints the password or hash to the terminal
    - Passwords are hashed with bcrypt (cost factor 12) before storage
    - Run only in a trusted environment; never commit the output to source control
"""
import getpass
import sys

try:
    import bcrypt
except ImportError:
    print("ERROR: bcrypt is not installed. Run: pip install bcrypt")
    sys.exit(1)

try:
    import sqlalchemy
    from sqlalchemy import create_engine, text
except ImportError:
    print("ERROR: sqlalchemy is not installed. Run: pip install sqlalchemy")
    sys.exit(1)

try:
    import toml
except ImportError:
    try:
        import tomllib as toml  # type: ignore[no-redef]
    except ImportError:
        print("ERROR: install toml (pip install toml) or use Python 3.11+")
        sys.exit(1)


def load_db_url() -> str:
    """Read the database URL from .streamlit/secrets.toml."""
    secrets_path = ".streamlit/secrets.toml"
    try:
        with open(secrets_path, "rb") as f:
            try:
                secrets = toml.load(f)
            except TypeError:
                # Some toml variants take str path, not binary
                pass
    except FileNotFoundError:
        print(f"ERROR: {secrets_path} not found.")
        sys.exit(1)

    try:
        with open(secrets_path, "r") as f:
            secrets = toml.load(f)
    except Exception as exc:
        print(f"ERROR reading {secrets_path}: {exc}")
        sys.exit(1)

    conn = (
        secrets.get("connections", {})
        .get("supabase_db", {})
    )
    url = conn.get("url") or conn.get("connection_string")
    if not url:
        print(
            "ERROR: could not find connections.supabase_db.url in secrets.toml.\n"
            "Expected key: [connections.supabase_db] url = \"postgresql://...\""
        )
        sys.exit(1)
    return url


def main() -> None:
    print("=== ASBO: Create App User ===")
    print("This script inserts a new user into app_users.\n")

    username = input("Username: ").strip()
    if not username:
        print("ERROR: username cannot be empty.")
        sys.exit(1)

    display_name = input(f"Display name (press Enter to use '{username}'): ").strip()
    if not display_name:
        display_name = username

    role = input("Role [admin / manager / viewer] (default: viewer): ").strip().lower()
    if role not in ("admin", "manager", "viewer"):
        if role == "":
            role = "viewer"
        else:
            print("ERROR: role must be admin, manager, or viewer.")
            sys.exit(1)

    password = getpass.getpass("Password (input hidden): ")
    if len(password) < 8:
        print("ERROR: password must be at least 8 characters.")
        sys.exit(1)

    password_confirm = getpass.getpass("Confirm password (input hidden): ")
    if password != password_confirm:
        print("ERROR: passwords do not match.")
        sys.exit(1)

    password_hash = bcrypt.hashpw(
        password.encode("utf-8"), bcrypt.gensalt(rounds=12)
    ).decode("utf-8")

    # Clear variables holding the plaintext password immediately
    del password
    del password_confirm

    db_url = load_db_url()
    engine = create_engine(db_url)

    with engine.connect() as conn:
        existing = conn.execute(
            text("SELECT id FROM app_users WHERE username = :u"),
            {"u": username},
        ).fetchone()

        if existing:
            print(f"\nWARNING: username '{username}' already exists.")
            overwrite = input("Overwrite password and role? [y/N]: ").strip().lower()
            if overwrite != "y":
                print("Aborted.")
                sys.exit(0)
            conn.execute(
                text("""
                    UPDATE app_users
                    SET password_hash = :ph,
                        role = :role,
                        display_name = :dn,
                        is_active = TRUE
                    WHERE username = :u
                """),
                {
                    "ph": password_hash,
                    "role": role,
                    "dn": display_name,
                    "u": username,
                },
            )
            conn.commit()
            print(f"\nUser '{username}' updated successfully.")
        else:
            conn.execute(
                text("""
                    INSERT INTO app_users
                        (username, password_hash, role, display_name, is_active)
                    VALUES
                        (:u, :ph, :role, :dn, TRUE)
                """),
                {
                    "u": username,
                    "ph": password_hash,
                    "role": role,
                    "dn": display_name,
                },
            )
            conn.commit()
            print(f"\nUser '{username}' created with role '{role}'.")

    del password_hash
    print("Done. The password was never printed or stored in plaintext.")


if __name__ == "__main__":
    main()
