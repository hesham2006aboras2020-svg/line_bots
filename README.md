# LINE Group Guard

A modular foundation for a commercial LINE group-management service using documented and authorized integrations.

## Product direction

The product is one hosted platform with 20 independently configurable modules, not 20 user-account bots. Each customer subscribes to a plan, connects an authorized LINE Official Account integration, selects modules, and manages protected groups through a future web dashboard.

See [the full product catalog](docs/PRODUCT_CATALOG.md) for module responsibilities, commands, subscription limits, permission boundaries, and LINE API limitations.

## Current implementation

- Transport-independent event models and policy evaluation.
- SQLite audit log and event processor.
- Environment-based configuration.
- Catalog of 20 modules, their command declarations, settings, and event requirements.
- Four subscription tiers with selectable module entitlements.
- Entitlement-aware command discovery and help output.
- Unit tests for policy processing and the product catalog.

## LINE connection requirements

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

The module catalog and subscription entitlement foundation are implemented. Live LINE webhook verification, official API client, durable multi-tenant storage, command handlers, dashboard, and billing are subsequent milestones.
