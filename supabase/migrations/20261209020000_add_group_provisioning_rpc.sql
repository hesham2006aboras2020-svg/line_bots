-- Atomic, platform-owner-only group provisioning.
CREATE OR REPLACE FUNCTION public.provision_line_group(
    p_actor_id TEXT,
    p_tenant_id TEXT,
    p_group_id TEXT,
    p_owner_user_id TEXT,
    p_group_name TEXT,
    p_account_id TEXT
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM public.platform_control
        WHERE id = 1 AND owner_user_id = p_actor_id
    ) THEN
        RAISE EXCEPTION 'Platform owner permission required.' USING ERRCODE = '42501';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM public.bot_accounts
        WHERE tenant_id = p_tenant_id AND account_id = p_account_id
    ) THEN
        RAISE EXCEPTION 'Bot account does not exist in this tenant.' USING ERRCODE = '23503';
    END IF;

    IF EXISTS (
        SELECT 1 FROM public.group_control_settings
        WHERE tenant_id = p_tenant_id AND group_id = p_group_id
    ) THEN
        RAISE EXCEPTION 'Group is already registered.' USING ERRCODE = '23505';
    END IF;

    INSERT INTO public.group_control_settings
        (tenant_id, group_id, owner_user_id, group_name)
    VALUES (p_tenant_id, p_group_id, p_owner_user_id, p_group_name);

    INSERT INTO public.group_detector_settings (tenant_id, group_id)
    VALUES (p_tenant_id, p_group_id);

    INSERT INTO public.platform_group_bindings
        (tenant_id, group_id, account_id, purpose)
    VALUES (p_tenant_id, p_group_id, p_account_id, 'protection');

    INSERT INTO public.group_audit_logs
        (tenant_id, group_id, actor_id, action, details)
    VALUES (p_tenant_id, p_group_id, p_actor_id, 'group_provisioned',
            'Initial group registration and bot account binding');
END;
$$;

REVOKE ALL ON FUNCTION public.provision_line_group(TEXT, TEXT, TEXT, TEXT, TEXT, TEXT)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.provision_line_group(TEXT, TEXT, TEXT, TEXT, TEXT, TEXT)
    TO service_role;
