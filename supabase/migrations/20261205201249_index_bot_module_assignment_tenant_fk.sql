-- Cover the composite tenant/account foreign key for efficient deletes and joins.
CREATE INDEX IF NOT EXISTS idx_bot_module_assignments_tenant_account
    ON public.bot_module_assignments (tenant_id, account_id);
