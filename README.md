# LINE Group Guard

A modular foundation for a LINE group-management service.

## Agreed product direction

The intended operating model for this project is **one independent ordinary LINE personal account per bot**. The project is not being designed around LINE Official Accounts, Business ID, or the LINE Messaging API.

Each bot identity is intended to have its own separately created LINE personal account. The shared LINE Guard core will apply the same protection rules to each bot while keeping account configuration, group assignments, and audit records isolated.

## Current implementation

- Transport-independent event models and policy evaluation.
- SQLite audit log and event processor.
- Environment-based configuration.
- Catalog of 20 modules, their command declarations, settings, and event requirements.
- Four subscription tiers with selectable module entitlements.
- Entitlement-aware command discovery and help output.
- Unit tests for policy processing and the product catalog.
- A simulator-based multi-bot registry and group administration layer are proposed in open pull requests; they are not yet merged into `main`.

## Personal-account connector status

The repository does **not currently contain a working LINE personal-account connection**. The current Render health endpoint confirms only that the core service is running; it does not confirm a LINE login, live group events, or moderation actions.

OkLine has been identified as a possible unofficial client library for a controlled technical evaluation. Its package availability and version number alone do not establish that it is compatible, secure, stable, permitted by LINE, or capable of the required group events and actions.

Before any real account is connected, the connector must be reviewed for:
- documented installation and supported Python/Node versions;
- the exact event types and group operations it supports;
- account-security and data-handling implications;
- compatibility with a disposable test account;
- LINE terms and the risk of account restrictions.

Do not use a primary LINE account for experiments. Do not commit passwords, QR-login artifacts, session tokens, cookies, or other authentication secrets to the repository, logs, or issue tracker. No private-protocol bypass or credential/session extraction is part of this project's implementation plan.

## Integration architecture

The protection engine should remain independent from the LINE transport. A connector adapter, if the evaluation passes, will translate provider events into the project's normalized event model and report only operations that the connector can genuinely perform. The simulator remains the development and test transport until a real connector has passed the compatibility and safety review.

## Known limitations

- No live LINE personal-account connection is implemented.
- No live group events are currently consumed.
- Simulator commands change internal policy/configuration only; they do not prove that a corresponding action occurred in LINE.
- Failover in the current simulator design is monitoring coordination, not automatic account replacement or re-invitation.
- Unsupported platform actions must not be represented as successful.

## Development

Python 3.11+.

    python -m pip install -e .
    python -m unittest discover -s tests -v

## Security principles

- Keep authentication material out of source control and application logs.
- Enforce tenant and group isolation for every read/write.
- Audit configuration changes and moderator actions.
- Start in observe/review mode before enabling any supported side effects.
- Never claim a LINE-side action succeeded without confirmation from the connector.

## Status

The transport-independent core and module catalog exist on `main`. Multi-bot simulation, group command administration, and server deployment are currently proposed in separate open pull requests. The next technical milestone is a documented connector feasibility review; a live personal-account integration must not be claimed until it has been independently tested.
