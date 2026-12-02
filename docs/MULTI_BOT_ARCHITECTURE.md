# Multi-bot fleet architecture

## Product model

The service supports multiple independent logical bot identities per customer.
Each identity has its own stable account ID, display name, integration type,
health status, and group assignments. A customer can assign several identities
to one protected group and assign one identity to several groups, subject to
subscription limits.

The current implementation uses the simulator integration. An authorized
provider integration can be added later behind a documented adapter contract.

## Isolation and credentials

- Every account and group binding belongs to exactly one tenant.
- Registry reads and writes require the tenant ID.
- An account from another tenant cannot be assigned to or inspected by the caller.
- The registry stores only non-secret metadata and an optional external account
  reference. It must never store passwords, personal-account session tokens,
  cookies, or private client credentials.
- Production credentials for an authorized integration belong in a dedicated
  secrets manager, not in this registry or application logs.

## Fleet coordination

Several bot identities may be assigned to the same group. The coordinator can
identify online observers and produce a failover plan when one observer becomes
unavailable. A healthy assigned observer can be designated to continue
monitoring; if none exists, the plan requests owner attention.

This is monitoring failover only. It does not automatically re-add a removed
account, kick a member, or call undocumented platform operations.

## Current scope

Implemented:
- logical bot account registry;
- tenant-scoped group assignments;
- account health states;
- online observer selection;
- deterministic monitoring failover plans;
- unit tests for tenant isolation and failover behavior.

Not yet implemented:
- persistent database storage;
- background health checks and worker queue;
- dashboard and subscription enforcement for account counts;
- live provider adapter and webhook verification;
- any moderation action not explicitly supported by the selected authorized API.
