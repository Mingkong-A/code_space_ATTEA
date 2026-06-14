-- ASBO: safe migration for app_users table
-- Run once before deploying the signup / user-management features.
-- All statements are idempotent (IF NOT EXISTS / IF EXISTS).

-- 1. Create the table if it has never been created.
CREATE TABLE IF NOT EXISTS app_users (
    id            SERIAL PRIMARY KEY,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'viewer',
    display_name  TEXT,
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMP DEFAULT NOW()
);

-- 2. Add new columns introduced for member-linked accounts.
--    ADD COLUMN IF NOT EXISTS is safe to run even when the column already exists.
ALTER TABLE app_users
    ADD COLUMN IF NOT EXISTS member_id  UUID REFERENCES members(id),
    ADD COLUMN IF NOT EXISTS student_id TEXT;

-- 3. (Optional) Index for faster member-linked look-ups.
CREATE INDEX IF NOT EXISTS idx_app_users_member_id
    ON app_users (member_id)
    WHERE member_id IS NOT NULL;
