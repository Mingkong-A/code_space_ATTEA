-- Remember-me (auto-login) token storage for ASBO.
-- Run once against the Supabase/PostgreSQL database to enable "로그인 상태 유지".
--
-- Security: only the SHA-256 HASH of the remember token is stored here. The raw
-- token lives solely in the user's browser cookie, so a leaked row cannot be
-- replayed. Passwords and password hashes are NEVER stored in this table.

CREATE TABLE IF NOT EXISTS user_remember_tokens (
    id         SERIAL PRIMARY KEY,
    user_id    INT4 NOT NULL REFERENCES app_users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL,
    expires_at TIMESTAMP NOT NULL,
    created_at TIMESTAMP DEFAULT NOW(),
    revoked_at TIMESTAMP
);

-- Fast lookup by token hash during auto-login validation.
CREATE INDEX IF NOT EXISTS idx_user_remember_tokens_token_hash
    ON user_remember_tokens (token_hash);

-- Optional: helps purge expired/revoked tokens.
CREATE INDEX IF NOT EXISTS idx_user_remember_tokens_user_id
    ON user_remember_tokens (user_id);
