-- Allow only the trusted Edge Function service role to manage module assignments.
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.bot_module_assignments TO service_role;
