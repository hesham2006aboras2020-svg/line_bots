-- Persistent, server-managed dashboard sessions.
CREATE TABLE IF NOT EXISTS public.dashboard_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    CONSTRAINT dashboard_sessions_token_hash_length
        CHECK (length(token_hash) = 64),
    CONSTRAINT dashboard_sessions_user_id_not_empty
        CHECK (length(trim(user_id)) > 0),
    CONSTRAINT dashboard_sessions_expiry_after_creation
        CHECK (expires_at > created_at)
);

CREATE INDEX IF NOT EXISTS idx_dashboard_sessions_user
    ON public.dashboard_sessions (user_id);

CREATE INDEX IF NOT EXISTS idx_dashboard_sessions_expiry
    ON public.dashboard_sessions (expires_at);

ALTER TABLE public.dashboard_sessions ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.dashboard_sessions
    FROM PUBLIC, anon, authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE
    ON TABLE public.dashboard_sessions
    TO service_role;
