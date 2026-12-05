# LINE Group Guard — Product catalog

This repository targets one hosted platform with 20 specialized modules, each assignable to its own independent LINE account. The accounts are centrally managed, but each has a separate identity and worker process. Assignment metadata does not mean every module handler is complete.

## Module directory

| # | Module | Main purpose | Main commands |
|---:|---|---|---|
| 1 | Guardian | Join/leave monitoring and policy alerts | `/guard status`, `/guard check` |
| 2 | Anti-Spam | Repeated-message detection | `/spam status`, `/spam report` |
| 3 | Link Guard | Allowed/blocked URL policy | `/links status`, `/links allow`, `/links block` |
| 4 | Flood Control | Message burst detection | `/flood status`, `/flood limits` |
| 5 | Keyword Guard | Configured phrase monitoring | `/keywords list/add/remove` |
| 6 | Welcome | New-member welcome messages | `/welcome preview/set` |
| 7 | Rules | Group rules and acknowledgement | `/rules`, `/rules set` |
| 8 | Member Reports | Member-to-moderator reports | `/report`, `/reports` |
| 9 | Trusted Members | Trusted-member allowlist | `/trusted list/add/remove` |
| 10 | Admin Assistant | Moderator help and status | `/admin help`, `/admin status` |
| 11 | Announcements | Moderator announcements | `/announce` |
| 12 | Scheduler | Scheduled messages | `/schedule list/create/cancel` |
| 13 | FAQ | Configured frequently asked questions | `/faq`, `/faq add` |
| 14 | Polls | Poll creation and results | `/poll create`, `/poll results` |
| 15 | Incident Manager | Incident lifecycle and notes | `/incident open/list/close` |
| 16 | Behavior Analytics | Aggregate activity patterns | `/behavior summary` |
| 17 | Risk Monitor | Explainable risk signals | `/risk status`, `/risk explain` |
| 18 | Group Analytics | Growth and activity summaries | `/analytics overview/growth` |
| 19 | Subscription Manager | Plan and feature entitlements | `/plan`, `/modules` |
| 20 | Master Control | Central module and group settings | `/master`, `/master enable/disable` |

Commands are product-level declarations. A command becomes executable only after its handler, permission check, persistence, and official LINE adapter operation are implemented. Unsupported moderation actions must remain review/alert-only.

## Subscription draft

Prices are stored as integer US cents and are proposals for testing, not validated market prices.

| Plan | Modules | Groups | Draft monthly price |
|---|---:|---:|---:|
| Starter | 5 | 1 | $4.99 |
| Advanced | 10 | 3 | $12.99 |
| Professional | 15 | 10 | $24.99 |
| Ultimate | 20 | 30 | $49.99 |

Customers may select any modules up to their plan limit. The default selection is deterministic for development only; the future dashboard must let the customer choose modules.

## Command permission model

- Read-only status/help commands may be available to group members when the tenant enables them.
- Configuration commands require a verified tenant owner or moderator.
- Report submission is available to members; report review is moderator-only.
- Subscription and master-control commands require the tenant owner.
- Never trust a role supplied in command text. Resolve authorization from trusted configuration and verified platform context.

## LINE platform capability boundary

The official Messaging API supports group membership events, group summaries, member counts/IDs/profiles, and leaving a group. It does not provide a general endpoint for a bot to kick a specific member. The API also does not expose a reliable "who invited this member" field in the documented membership event contract. Therefore, Guardian and Risk Monitor can detect supported events and alert moderators, but must not promise automatic kick-out or inviter attribution.

No module may read private account sessions, replay user tokens, impersonate personal accounts, or call undocumented endpoints.
