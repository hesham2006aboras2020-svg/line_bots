# Multi-bot fleet architecture

## Product model

The target deployment supports up to 20 specialized bot identities, with one independent LINE account assigned to each product module. The accounts are centrally managed by one platform owner and may share a group while retaining separate identities.

Each registered account has:
- a unique account ID and external LINE identity reference;
- its own protected session object and local worker path;
- one module assignment (one account per module per tenant);
- an independent process, status, restart schedule, and logs;
- one or more explicit group bindings.

The 20 module IDs are defined in `line_guard.modules.MODULES`. A module assignment is metadata and does not imply that its commands or LINE actions are already implemented.

## Assignment storage

`bot_module_assignments` stores the one-to-one account/module mapping, an enabled flag, and module settings. Existing accounts are intentionally left unassigned until the owner explicitly maps them. This avoids silently changing the role of the current Dimo account.

The platform store exposes owner-authorized operations to assign, list, enable, disable, and remove module assignments. Both SQLite (tests/local development) and Supabase PostgreSQL (hosted deployments) implement the same contract.

## Isolation and credentials

- Every account and group binding belongs to exactly one tenant.
- Each worker reads only its own account record and session object.
- A process failure or restart for one account must not stop sibling account workers.
- Session objects and credentials are sensitive. Never print session contents, tokens, cookies, or raw authentication errors to logs.
- Never ask users to share passwords or QR codes in chat.
- Use only integrations and actions that are permitted by the provider and applicable terms.

## Fleet coordination

`AccountProcessManager` owns a separate operating-system process and lock per account. `AccountSupervisor` monitors each worker and retries failed accounts with bounded exponential backoff. This provides process isolation, not guaranteed LINE availability.

## Current implementation boundary

Implemented:
- independent account registry and worker processes;
- central account supervisor with restart backoff;
- tenant-scoped group bindings;
- one-to-one account/module assignment persistence;
- SQLite and PostgreSQL store methods for module assignments;
- per-account session storage metadata.

Still required:
- enforce module-specific event and command routing in the live adapter;
- implement and test each module's actual handlers and supported actions;
- verify two separate accounts can remain connected concurrently;
- test one worker failure without affecting another;
- dashboard and subscription enforcement for the 20-account limit;
- resource sizing and deployment strategy for the target fleet.

The current OkLine adapter is experimental and uses a non-official session flow. It is not equivalent to the documented LINE Messaging API. Account stability, service availability, account limits, and compliance are not guaranteed. The architecture must not claim a module is operational until its handler and supported provider operation have passed integration tests.
