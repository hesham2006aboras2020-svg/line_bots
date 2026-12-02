# Always-on VPS deployment

## Goal

Run the platform process independently of the owner's phone. The service can
remain online while the phone is powered off, provided the VPS and its network
remain available.

## Current scope

This milestone packages the transport-independent core with a health endpoint,
persistent SQLite volume, non-root container user, and automatic process restart.
It does **not** connect to LINE or consume live group events. The current
`/health` endpoint confirms process/storage initialization only, not that a
LINE integration is connected.

## Option A: Docker Compose

On a Linux VPS with Docker Engine and the Compose plugin installed:

1. Clone the repository and check out the reviewed deployment branch.
2. Build and start: `docker compose up -d --build`.
3. Inspect logs: `docker compose logs -f line-guard`.
4. Check health locally: `curl http://127.0.0.1:8080/health`.
5. Stop: `docker compose down`. The named data volume remains unless explicitly removed.

The service uses `restart: unless-stopped` and stores its database in a named
volume. Do not publish the health endpoint directly to the public internet;
place it behind a private network or authenticated reverse proxy if remote
monitoring is later required.

## Option B: systemd

1. Create a dedicated Linux user named `lineguard`.
2. Install the project into `/opt/line-guard/.venv`.
3. Create `/var/lib/line-guard` and give it to the lineguard user.
4. Copy `deploy/systemd/line-guard.service` to
   `/etc/systemd/system/line-guard.service`.
5. Run `sudo systemctl daemon-reload`.
6. Run `sudo systemctl enable --now line-guard`.
7. Inspect with `sudo systemctl status line-guard` and
   `sudo journalctl -u line-guard -f`.

## Multi-group operation

The event and policy core already carries a group ID on every event, and the
multi-tenant command service scopes roles and settings by tenant and group.
A future authorized event adapter can route events from multiple groups into
the same process. Capacity depends on VPS resources, event volume, and provider
rate limits.

## Reliability boundaries

- A restart policy recovers from process crashes; it cannot repair a VPS outage,
  expired provider credentials, a broken internet route, or provider-side limits.
- Configure VPS backups for the persistent data volume.
- Configure external uptime monitoring and alert delivery separately.
- Use PostgreSQL rather than SQLite when deploying multiple concurrent workers
  or requiring stronger operational scaling.
- Do not store personal-account passwords, session cookies, or undocumented
  provider credentials in environment files.
