-- Persist normalized group events and policy decisions separately from command_audit.
-- Applied to Supabase project janhzygixfhgtshzrnmf as migration
-- add_persistent_event_audit (20261205153105).

CREATE TABLE IF NOT EXISTS public.audit_events (
    event_id TEXT PRIMARY KEY,
    group_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    actor_id TEXT,
    target_id TEXT,
    occurred_at TIMESTAMPTZ NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    decision_action TEXT NOT NULL,
    decision_reason TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_events_group_occurred
    ON public.audit_events (group_id, occurred_at DESC);

ALTER TABLE public.audit_events ENABLE ROW LEVEL SECURITY;
