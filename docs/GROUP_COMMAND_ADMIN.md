# Group command administration

The command layer is transport-independent. An approved event adapter supplies a
tenant ID, group ID, sender ID, and (for identity-changing commands) a resolved
mention target ID. Display names and unverified contact-card text are never used
as authorization identities.

## Commands

- `.add admin @member` / `.del admin @member`
- `.add white @member` / `.del white @member`
- `.ban @member` / `.unban @member`
- `.protect invite on|off`
- `.protect kick on|off`
- `.protect qr on|off`
- `.protect spam|links|flood|keywords on|off`
- `.ping` / `.speed`
- `.settings` / `.adminlist`

The sender must already be an owner or admin for that exact tenant/group pair.
Unauthorized commands are ignored without a response. Group roles, lists, feature
switches, and command audit entries are stored in SQLite and survive restarts.

## Adapter contract

Call `GroupCommandService.execute(text, CommandContext(...))` only after the
adapter has normalized the event. The adapter must resolve mention IDs from
trusted structured event data; never infer an ID from a display name. Contact
cards are not an authentication mechanism.

## Scope

This layer updates internal policy/configuration only. It does not perform LINE
member removal, QR rotation, invitation cancellation, or other unsupported
platform-side moderation. `.ping` measures local command processing time, not
network round-trip latency. A future dashboard and notification adapter should
call the same service methods so authorization and tenant isolation remain
centralized.

## Group protection settings (master-control account)

The account worker also wires `GroupControlStore` into the LINE message adapter.
These commands are available only after the tenant/group has been provisioned in
`group_control_settings` and the sender has a role in that group:

- `.gstatus` — show protection level and detector toggles (owner/admin/moderator).
- `.gprotect none|basic|standard|maximum` — change protection level (owner/admin).
- `.gspam on|off` — toggle spam detector metadata (owner/admin).
- `.glinks on|off` — toggle link detector metadata (owner/admin).
- `.gflood on|off` — toggle flood detector metadata (owner/admin).

Every accepted change is written to the group audit log. These commands persist
settings only; they do not yet connect detector decisions to LINE moderation
actions. On Supabase, apply migration
`20261209010000_add_group_control_tables.sql` before using these commands.

## Platform-owner group provisioning

Registering a group is a separate platform-owner operation. The CLI sends only
group metadata to the protected Supabase Edge Function; the service-role key
never leaves Supabase.

Before use, apply these migrations in timestamp order, then deploy the Edge
Function with JWT gateway verification disabled because it authenticates with
the dedicated provisioning token in the request header:

`supabase functions deploy provision-line-group --no-verify-jwt`

1. `20261209010000_add_group_control_tables.sql`
2. `20261209020000_add_group_provisioning_rpc.sql`

The second migration creates a transaction-safe RPC that verifies the platform
owner, verifies that the selected bot account belongs to the tenant, and then
creates the group settings, default detector settings, and account/group
binding atomically. Duplicate group registration is rejected; it never silently
replaces the existing group owner.

Example (replace the placeholders with verified IDs):

```bash
python -m line_guard.group_provision_cli \
  --actor-id hesham_bots1 \
  --tenant-id YOUR_TENANT_ID \
  --group-id YOUR_LINE_GROUP_MID \
  --owner-user-id YOUR_LINE_LOGIN_USER_ID \
  --account-id YOUR_REGISTERED_BOT_ACCOUNT_ID \
  --group-name "Your group name"
```

The environment must already contain `SUPABASE_URL` and
`LINE_GUARD_PROVISION_TOKEN`. The actor ID must match the initialized platform
owner. The group ID must be the LINE group MID (not its display name), and the
account ID must identify an already registered bot account in the same tenant.
The group owner ID must be the stable LINE user ID/MID obtained from a verified
LINE event or trusted identity flow, not a display name.

This provisions ownership and configuration only. It does not prove that the
bot account is currently a member of the LINE group, nor does it activate
detector enforcement or moderation actions.
