-- Map each independent LINE account to exactly one specialized product module.
-- Existing accounts remain unassigned until an operator explicitly assigns a module.

CREATE TABLE IF NOT EXISTS public.bot_module_assignments (
    account_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    module_id TEXT NOT NULL CHECK (
        module_id IN (
            'guardian',
            'anti_spam',
            'link_guard',
            'flood_control',
            'keyword_guard',
            'welcome',
            'rules',
            'member_report',
            'trusted_members',
            'admin_assistant',
            'announcements',
            'scheduler',
            'faq',
            'polls',
            'incident_manager',
            'behavior_analytics',
            'risk_monitor',
            'group_analytics',
            'subscriptions',
            'master_control'
        )
    ),
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    settings JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT bot_module_assignments_one_account_per_module
        UNIQUE (tenant_id, module_id),
    CONSTRAINT bot_module_assignments_account_tenant_fk
        FOREIGN KEY (tenant_id, account_id)
        REFERENCES public.bot_accounts (tenant_id, account_id)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_bot_module_assignments_tenant_enabled
    ON public.bot_module_assignments (tenant_id, enabled);

ALTER TABLE public.bot_module_assignments ENABLE ROW LEVEL SECURITY;
