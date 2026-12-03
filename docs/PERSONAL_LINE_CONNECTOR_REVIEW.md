# Personal LINE account connector: feasibility and safety gate

## Target model

The product requirement is one ordinary LINE personal account for each bot identity. LINE Official Accounts, Business ID, and the Messaging API are outside the currently agreed product direction.

This document records the integration boundary. It does not claim that an unofficial personal-account connector is available or working.

## Current facts from the review

- The core policy engine is transport-independent.
- The multi-bot work currently uses simulator identities.
- The Render health endpoint checks the service process only.
- OkLine's own documentation describes QR login, personal-account messaging, an SSE operation stream, and a bot framework. These are vendor claims and have not been verified by this project.
- **Version mismatch:** the public PyPI project page currently lists 2.7.0 as its latest published release, while the OkLine GitHub repository's current `pyproject.toml` declares 2.9.2. Do not assume 2.9.2 can be installed from PyPI until the publisher releases it there.
- PyPI lists Python >=3.9, but its classifiers name Python 3.9 through 3.12 only. The current Termux Python 3.13 environment is therefore outside the explicitly listed classifier range and needs a compatibility test; the metadata alone does not prove compatibility.
- The OkLine documentation requires Node.js 18+. The current Termux Node.js 24 environment meets that stated minimum, but does not prove runtime compatibility.
- PyPI's displayed 2.7.0 release has no provenance attestation. This is not proof of maliciousness, but it means the package publication is not cryptographically linked there to a verified source build.
- OkLine's own README/FAQ explicitly warns that personal-account automation violates LINE's Terms of Service and that account suspension is a real possibility.
- No LINE account has been logged in through this repository and no live group event has been verified.

## Evaluation checklist

Before connecting even a disposable test account, verify from the library's current primary documentation and source:

1. Which exact release is published on PyPI, and whether its source tag/commit matches the published artifact.
2. Supported Python and Node.js versions, installation steps, and Android/Termux platform support.
3. Whether personal-account login is explicitly supported and what user-visible authentication flow is used.
4. Which group events are actually emitted, with example payloads.
5. Which group operations are supported, and which are read-only or unavailable.
6. Maintenance activity, release history, open security issues, and dependency health.
7. Data sent to third parties, local storage behavior, and handling of authentication material.
8. Whether the proposed use is consistent with LINE's current terms and applicable restrictions.

Record each item as verified, not verified, or unsupported. Do not infer support from marketing descriptions or examples alone.

## Security and account precautions

- Use only a separate disposable test account with no personal conversations or valuable group memberships.
- Do not share or commit passwords, QR-login artifacts, cookies, session tokens, or other authentication secrets.
- Do not extract credentials or session data, bypass authentication controls, or imitate undocumented private endpoints.
- Stop testing if the library requests unexplained sensitive data, behaves unexpectedly, or causes account warnings/restrictions.
- Keep all authentication material out of GitHub, logs, screenshots, and support requests.

## Adapter contract

Any connector that passes review should implement a narrow adapter around the existing transport-independent core:

- normalize incoming events into the internal event model;
- identify the bot account and group without mixing tenants;
- expose an explicit capability list;
- return a structured result for each requested operation;
- distinguish unsupported, rejected, failed, and confirmed operations;
- never report a platform action as successful merely because an internal command was accepted.

The simulator remains the default adapter for automated tests.

## Go / no-go decision

A real personal-account connector is a **no-go** until the checklist above is verified and a disposable-account test demonstrates the exact required events and operations without unsafe authentication handling. There is also a separate policy risk: OkLine itself says personal-account automation violates LINE's Terms of Service. If the use is not permitted, retain simulator mode rather than claiming a live bot.
