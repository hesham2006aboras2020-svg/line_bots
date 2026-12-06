# LINE Group Guard

A modular foundation for a commercial LINE group-management service using documented and authorized integrations.

## Product direction

The target fleet is one hosted platform with up to 20 specialized bot identities. Each module can be assigned to its own independently managed LINE account, while all accounts share central configuration, monitoring, and subscription controls. Each account has its own worker process, session object, health state, and group bindings. The web dashboard remains a future component.

See [the full product catalog](docs/PRODUCT_CATALOG.md) for module responsibilities, commands, subscription limits, permission boundaries, and LINE API limitations.

## Current implementation

- Transport-independent event models and policy evaluation.
- SQLite audit log and event processor.
- Environment-based configuration.
- Catalog of 20 modules, their command declarations, settings, and event requirements.
- Persistent one-account-to-one-module assignment metadata in SQLite and Supabase PostgreSQL.
- Independent process lifecycle management and restart supervision per registered account.
- Four subscription tiers with selectable module entitlements.
- Entitlement-aware command discovery and help output.
- Unit tests for policy processing and the product catalog.

## LINE connection requirements

The current OkLine session adapter is an experimental integration and is not equivalent to LINE's documented Messaging API. Its availability, account limits, session stability, and compliance with LINE terms are not guaranteed. Do not treat a successful worker start as proof that all module actions are supported.

To use the official Messaging API, create a LINE Official Account, then enable Messaging API for it. This creates the Messaging API channel and provides the channel credentials used by the service. The account setup uses a LINE Business ID (or eligible LINE account sign-in).

For a hosted SaaS, choose whether your platform operates one official bot account for all customers or supports customer-owned official accounts through a secure onboarding flow. Never ask customers to share personal account passwords or session cookies.

## Important capability limits

The official Messaging API supports group membership events and several group information endpoints. It does not expose a general kick-member endpoint, and membership events do not reliably identify the inviter. Unsupported moderation must be handled by notifying a human moderator.

## Development

Python 3.11+.

    python -m pip install -e .
    python -m unittest discover -s tests -v

## Security

- Keep channel access tokens and channel secrets in a secrets manager or protected environment variables.
- Validate LINE webhook signatures before processing events.
- Deduplicate webhook deliveries by webhook event ID.
- Enforce tenant and group isolation for every read/write.
- Audit configuration changes and moderator actions.
- Start with observe/review mode before enabling any officially supported side effects.

## Status

The module catalog, subscription entitlement foundation, account-to-module assignment schema, and independent worker supervision are implemented in part. Module-specific command handlers, live event verification, supported provider integrations, dashboard, and billing remain subsequent milestones.
