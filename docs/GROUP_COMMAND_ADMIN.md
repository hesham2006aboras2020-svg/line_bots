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
