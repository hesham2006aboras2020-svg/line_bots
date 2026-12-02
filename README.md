# LINE Group Guard

A Python foundation for policy-driven monitoring of LINE group events.

## Scope and platform constraints

This project separates event intake, policy evaluation, audit logging, and future integrations. The initial implementation uses only documented and authorized integration boundaries. It does not collect passwords, extract or replay user sessions or tokens, impersonate personal accounts, or call undocumented LINE endpoints.

Do not assume that a Messaging API bot can perform every moderation action available to a human group administrator. Any enforcement capability must be verified against current official LINE documentation and exposed by an authorized API before implementation.

## Architecture

- line_guard.models: normalized event and decision models.
- line_guard.policy: deterministic allowlist and actor-role policy evaluation.
- line_guard.audit: SQLite audit trail.
- line_guard.adapters.base: integration boundary for an authorized event source.
- tests: policy tests.

## Requirements

Python 3.11+. No third-party runtime dependencies for the initial core.

## Install and run tests

    python -m pip install -e .
    python -m unittest discover -s tests -v

The policy engine is transport-independent. Connect an event source only after confirming that the integration is permitted by LINE's current terms and official API documentation.

## Security principles

- Keep secrets outside source control.
- Never commit access tokens, session cookies, private keys, or personal account credentials.
- Start in observe/review mode and test policy decisions before enabling any permitted action.
- Keep an audit record for every event and decision.

## Status

Bootstrap foundation. No live LINE connection or group moderation action is implemented yet.
