"""PostgreSQL-backed platform metadata store for hosted deployments."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from .modules import MODULES



class PostgresPlatformStore:
    """PlatformStore-compatible repository backed by Supabase PostgreSQL.

    Schema creation is managed by versioned Supabase migrations, not at runtime.
    """

    def __init__(self, database_url: str) -> None:
        if not database_url or not database_url.strip():
            raise ValueError("PostgreSQL connection URL is required.")
        self.database_url = database_url

    def _connect(self):
        # Import the PostgreSQL driver only when a PostgreSQL connection is requested.
        # This keeps SQLite-only environments (including Termux) usable without libpq.
        import psycopg
        from psycopg.rows import dict_row

        return psycopg.connect(self.database_url, row_factory=dict_row, connect_timeout=10)

    def bootstrap_owner(self, owner_user_id: str) -> None:
        if not owner_user_id.strip():
            raise ValueError("Platform owner ID is required.")
        with self._connect() as db:
            db.execute(
                "INSERT INTO platform_control (id, owner_user_id) VALUES (1, %s) "
                "ON CONFLICT (id) DO NOTHING",
                (owner_user_id,),
            )
            row = db.execute(
                "SELECT owner_user_id FROM platform_control WHERE id = 1"
            ).fetchone()
            if row["owner_user_id"] != owner_user_id:
                raise PermissionError("Platform owner is already configured.")

    def is_platform_owner(self, user_id: str) -> bool:
        with self._connect() as db:
            row = db.execute(
                "SELECT 1 FROM platform_control WHERE id = 1 AND owner_user_id = %s",
                (user_id,),
            ).fetchone()
        return row is not None

    def _authorize(self, actor_id: str) -> None:
        if not self.is_platform_owner(actor_id):
            raise PermissionError("Platform owner permission required.")

    def register_account(
        self,
        actor_id: str,
        account_id: str,
        tenant_id: str,
        display_name: str,
        session_path: str | None = None,
        integration: str = "okline",
        external_account_ref: str | None = None,
        session_storage_key: str | None = None,
    ) -> None:
        self._authorize(actor_id)
        if not all(
            isinstance(value, str) and value.strip()
            for value in (account_id, tenant_id, display_name)
        ):
            raise ValueError("Account ID, tenant ID, and display name are required.")
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO bot_accounts (
                    account_id, tenant_id, display_name, integration,
                    session_storage_key, session_path, external_account_ref
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (account_id, tenant_id, display_name, integration, session_storage_key, session_path, external_account_ref),
            )

    def bind_group(
        self,
        actor_id: str,
        tenant_id: str,
        group_id: str,
        account_id: str,
        purpose: str = "protection",
    ) -> None:
        self._authorize(actor_id)
        if not group_id.strip():
            raise ValueError("Group ID is required.")
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO platform_group_bindings
                    (tenant_id, group_id, account_id, purpose)
                VALUES (%s, %s, %s, %s)
                """,
                (tenant_id, group_id, account_id, purpose),
            )

    def assign_module(
        self,
        actor_id: str,
        tenant_id: str,
        account_id: str,
        module_id: str,
        settings: dict | None = None,
        enabled: bool = True,
    ) -> None:
        self._authorize(actor_id)
        valid_modules = {module.id for module in MODULES}
        if module_id not in valid_modules:
            raise ValueError("Unknown module ID.")
        if not tenant_id.strip() or not account_id.strip():
            raise ValueError("Tenant and account IDs are required.")
        if settings is not None and not isinstance(settings, dict):
            raise TypeError("Module settings must be a dictionary.")
        encoded_settings = json.dumps(settings or {}, separators=(",", ":"))
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO bot_module_assignments
                    (account_id, tenant_id, module_id, enabled, settings)
                VALUES (%s, %s, %s, %s, %s::jsonb)
                ON CONFLICT (account_id) DO UPDATE SET
                    tenant_id = EXCLUDED.tenant_id,
                    module_id = EXCLUDED.module_id,
                    enabled = EXCLUDED.enabled,
                    settings = EXCLUDED.settings,
                    updated_at = NOW()
                """,
                (account_id, tenant_id, module_id, enabled, encoded_settings),
            )

    def unassign_module(self, actor_id: str, account_id: str) -> None:
        self._authorize(actor_id)
        with self._connect() as db:
            db.execute(
                "DELETE FROM bot_module_assignments WHERE account_id = %s",
                (account_id,),
            )

    def list_module_assignments(self, actor_id: str, tenant_id: str) -> tuple[dict[str, Any], ...]:
        self._authorize(actor_id)
        with self._connect() as db:
            rows = db.execute(
                """
                SELECT a.account_id, a.tenant_id, a.module_id, a.enabled,
                       a.settings, b.display_name, b.status
                FROM bot_module_assignments a
                JOIN bot_accounts b ON b.account_id = a.account_id
                WHERE a.tenant_id = %s
                ORDER BY a.module_id
                """,
                (tenant_id,),
            ).fetchall()
        return tuple(dict(row) for row in rows)

    def set_module_enabled(self, actor_id: str, account_id: str, enabled: bool) -> None:
        self._authorize(actor_id)
        with self._connect() as db:
            cursor = db.execute(
                """
                UPDATE bot_module_assignments
                SET enabled = %s, updated_at = NOW()
                WHERE account_id = %s
                """,
                (enabled, account_id),
            )
            if cursor.rowcount == 0:
                raise KeyError("Module assignment not found.")

    def set_status(self, actor_id: str, account_id: str, status: str) -> None:
        self._authorize(actor_id)
        if status not in {"online", "offline", "degraded", "disabled"}:
            raise ValueError("Invalid account status.")
        with self._connect() as db:
            cursor = db.execute(
                """
                UPDATE bot_accounts
                SET status = %s, updated_at = NOW()
                WHERE account_id = %s
                """,
                (status, account_id),
            )
            if cursor.rowcount == 0:
                raise KeyError("Bot account not found.")

    def get_account(self, actor_id: str, account_id: str) -> dict[str, Any]:
        self._authorize(actor_id)
        return self._read_account(account_id)

    def get_worker_account(self, account_id: str) -> dict[str, Any]:
        account = self._read_account(account_id)
        if account["status"] == "disabled":
            raise PermissionError("Disabled account cannot start.")
        if not account["session_path"]:
            raise ValueError("Account session path is not configured.")
        return account

    def _read_account(self, account_id: str) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute(
                """
                SELECT b.account_id, b.tenant_id, b.display_name, b.integration,
                       b.status, b.session_storage_key, b.session_path,
                       b.external_account_ref, a.module_id, a.enabled AS module_enabled
                FROM bot_accounts b
                LEFT JOIN bot_module_assignments a ON a.account_id = b.account_id
                WHERE b.account_id = %s
                """,
                (account_id,),
            ).fetchone()
        if row is None:
            raise KeyError("Bot account not found.")
        return dict(row)

    def list_accounts(self, actor_id: str) -> tuple[dict[str, Any], ...]:
        self._authorize(actor_id)
        with self._connect() as db:
            rows = db.execute(
                """
                SELECT b.account_id, b.tenant_id, b.display_name, b.integration,
                       b.status, b.session_storage_key, b.session_path,
                       b.external_account_ref, a.module_id, a.enabled AS module_enabled
                FROM bot_accounts b
                LEFT JOIN bot_module_assignments a ON a.account_id = b.account_id
                ORDER BY b.created_at, b.account_id
                """
            ).fetchall()
        return tuple(dict(row) for row in rows)

    def groups_for_account(
        self, actor_id: str, tenant_id: str, account_id: str
    ) -> tuple[str, ...]:
        self._authorize(actor_id)
        return self.worker_groups(tenant_id, account_id)

    def save_worker_state(
        self,
        account_id: str,
        worker_status: str,
        restart_attempts: int = 0,
        next_restart_at: float | None = None,
        last_exit_code: int | None = None,
    ) -> None:
        if worker_status not in {"stopped", "running", "restarting", "failed"}:
            raise ValueError("Invalid worker status.")
        if restart_attempts < 0:
            raise ValueError("Restart attempts cannot be negative.")
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO worker_runtime_state (
                    account_id, worker_status, restart_attempts,
                    next_restart_at, last_exit_code, updated_at
                ) VALUES (%s, %s, %s, %s, %s, NOW())
                ON CONFLICT (account_id) DO UPDATE SET
                    worker_status = EXCLUDED.worker_status,
                    restart_attempts = EXCLUDED.restart_attempts,
                    next_restart_at = EXCLUDED.next_restart_at,
                    last_exit_code = EXCLUDED.last_exit_code,
                    updated_at = NOW()
                """,
                (account_id, worker_status, restart_attempts, next_restart_at, last_exit_code),
            )

    def get_worker_state(self, account_id: str) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute(
                """
                SELECT account_id, worker_status, restart_attempts,
                       next_restart_at, last_exit_code, updated_at
                FROM worker_runtime_state WHERE account_id = %s
                """,
                (account_id,),
            ).fetchone()
        if row is None:
            return {
                "account_id": account_id,
                "worker_status": "stopped",
                "restart_attempts": 0,
                "next_restart_at": None,
                "last_exit_code": None,
                "updated_at": None,
            }
        return dict(row)

    def worker_groups(self, tenant_id: str, account_id: str) -> tuple[str, ...]:
        with self._connect() as db:
            rows = db.execute(
                """
                SELECT group_id FROM platform_group_bindings
                WHERE tenant_id = %s AND account_id = %s
                ORDER BY group_id
                """,
                (tenant_id, account_id),
            ).fetchall()
        return tuple(row["group_id"] for row in rows)

    def create_dashboard_session(
        self,
        user_id: str,
        token: str,
        expires_at: datetime,
    ) -> None:
        """Store only the hash of a dashboard session token."""
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("User ID is required.")
        if not isinstance(token, str) or len(token) < 32:
            raise ValueError("Invalid session token.")
        if expires_at.tzinfo is None:
            raise ValueError("Session expiry must be timezone-aware.")

        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        expiry = expires_at.astimezone(timezone.utc)

        with self._connect() as db:
            db.execute(
                """
                INSERT INTO dashboard_sessions (token_hash, user_id, expires_at)
                VALUES (%s, %s, %s)
                """,
                (token_hash, user_id, expiry),
            )

    def get_dashboard_session(self, token: str) -> dict[str, Any] | None:
        """Return an active session without exposing its token hash."""
        if not isinstance(token, str) or not token:
            return None

        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

        with self._connect() as db:
            row = db.execute(
                """
                SELECT user_id, created_at, expires_at
                FROM dashboard_sessions
                WHERE token_hash = %s
                  AND revoked_at IS NULL
                  AND expires_at > NOW()
                """,
                (token_hash,),
            ).fetchone()

        return dict(row) if row is not None else None

    def revoke_dashboard_session(self, token: str) -> bool:
        """Revoke a dashboard session by its original token."""
        if not isinstance(token, str) or not token:
            return False

        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

        with self._connect() as db:
            cursor = db.execute(
                """
                UPDATE dashboard_sessions
                SET revoked_at = NOW()
                WHERE token_hash = %s AND revoked_at IS NULL
                """,
                (token_hash,),
            )

        return cursor.rowcount > 0

    def cleanup_expired_dashboard_sessions(self) -> int:
        """Delete expired or revoked dashboard sessions."""
        with self._connect() as db:
            cursor = db.execute(
                """
                DELETE FROM dashboard_sessions
                WHERE expires_at <= NOW() OR revoked_at IS NOT NULL
                """
            )

        return cursor.rowcount
