# Personal LINE account connector: feasibility and safety gate

## Target model

The product requirement is one ordinary LINE personal account for each bot identity. LINE Official Accounts, Business ID, and the Messaging API are outside the currently agreed product direction.

This document records the integration boundary. It does not claim that an unofficial personal-account connector is available or working.

## Current facts

- The core policy engine is transport-independent.
- The multi-bot work currently uses simulator identities.
- The Render health endpoint checks the service process only.
- OkLine 2.7.0 was found on the Python package index, but package availability is not proof of runtime compatibility, security, LINE permission, or feature completeness.
- No LINE account has been logged in through this repository and no live group event has been verified.

## Evaluation checklist

Before connecting even a disposable test account, verify from the library's current primary documentation and source:

1. Supported Python and Node.js versions, installation steps, and platform support.
2. Whether personal-account login is explicitly supported and what user-visible authentication flow is used.
3. Which group events are actually emitted, with example payloads.
4. Which group operations are supported, and which are read-only or unavailable.
5. Maintenance activity, release history, open security issues, and dependency health.
6. Data sent to third parties, local storage behavior, and handling of authentication material.
7. Whether the proposed use is consistent with LINE's current terms and applicable restrictions.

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

A real personal-account connector is a **no-go** until the checklist above is verified and a disposable-account test demonstrates the exact required events and operations without unsafe authentication handling. If critical capabilities are unavailable or the use is not permitted, retain simulator mode rather than claiming a live bot.
