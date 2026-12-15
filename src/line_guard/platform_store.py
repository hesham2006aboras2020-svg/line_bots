
"""Persistent platform ownership, account metadata, and group bindings."""

import hashlib
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .modules import MODULES


class PlatformStore:
    def __init__(self, database_path: str | Path = ":memory:") -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=10)
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def _initialize(self):
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS platform_control (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    owner_user_id TEXT NOT NULL UNIQUE
                );

                CREATE TABLE IF NOT EXISTS bot_accounts (
                    account_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    integration TEXT NOT NULL DEFAULT 'okline',
                    status TEXT NOT NULL DEFAULT 'offline',
                    session_path TEXT,
                    external_account_ref TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE (tenant_id, account_id)
                );

                CREATE TABLE IF NOT EXISTS platform_group_bindings (
                    tenant_id TEXT NOT NULL,
                    group_id TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    purpose TEXT NOT NULL DEFAULT 'protection',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (tenant_id, group_id, account_id),
                    FOREIGN KEY (tenant_id, account_id)
                        REFERENCES bot_accounts (tenant_id, account_id)
                        ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_platform_bindings_account
                ON platform_group_bindings (tenant_id, account_id);

                CREATE TABLE IF NOT EXISTS bot_module_assignments (
                    account_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    module_id TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    settings TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE (tenant_id, module_id),
                    FOREIGN KEY (tenant_id, account_id)
                        REFERENCES bot_accounts (tenant_id, account_id)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS worker_runtime_state (
                    account_id TEXT PRIMARY KEY,
                    worker_status TEXT NOT NULL DEFAULT 'stopped',
                    restart_attempts INTEGER NOT NULL DEFAULT 0,
                    next_restart_at REAL,
                    last_exit_code INTEGER,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (account_id)
                        REFERENCES bot_accounts (account_id)
                        ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS dashboard_sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    expires_at TEXT NOT NULL,
                    revoked_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_dashboard_sessions_user
                ON dashboard_sessions (user_id);

                CREATE INDEX IF NOT EXISTS idx_dashboard_sessions_expiry
                ON dashboard_sessions (expires_at);
            """)

    def bootstrap_owner(self, owner_user_id: str) -> None:
        if not owner_user_id.strip():
            raise ValueError("Platform owner ID is required.")
        with self._connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO platform_control (id, owner_user_id) VALUES (1, ?)",
                (owner_user_id,),
            )
            row = db.execute(
                "SELECT owner_user_id FROM platform_control WHERE id = 1"
            ).fetchone()
            if row[0] != owner_user_id:
                raise PermissionError("Platform owner is already configured.")

    def is_platform_owner(self, user_id: str) -> bool:
        with self._connect() as db:
            row = db.execute(
                "SELECT 1 FROM platform_control WHERE id = 1 AND owner_user_id = ?",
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
                    session_path, external_account_ref
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    account_id,
                    tenant_id,
                    display_name,
                    integration,
                    session_path,
                    external_account_ref,
                ),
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
                VALUES (?, ?, ?, ?)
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
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(account_id) DO UPDATE SET
                    tenant_id = excluded.tenant_id,
                    module_id = excluded.module_id,
                    enabled = excluded.enabled,
                    settings = excluded.settings,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (account_id, tenant_id, module_id, int(enabled), encoded_settings),
            )

    def unassign_module(self, actor_id: str, account_id: str) -> None:
        self._authorize(actor_id)
        with self._connect() as db:
            db.execute(
                "DELETE FROM bot_module_assignments WHERE account_id = ?",
                (account_id,),
            )

    def list_module_assignments(self, actor_id: str, tenant_id: str) -> tuple[dict, ...]:
        self._authorize(actor_id)
        with self._connect() as db:
            rows = db.execute(
                """
                SELECT a.account_id, a.tenant_id, a.module_id, a.enabled,
                       a.settings, b.display_name, b.status
                FROM bot_module_assignments a
                JOIN bot_accounts b ON b.account_id = a.account_id
                WHERE a.tenant_id = ?
                ORDER BY a.module_id
                """,
                (tenant_id,),
            ).fetchall()
        keys = (
            "account_id", "tenant_id", "module_id", "enabled",
            "settings", "display_name", "status",
        )
        result = []
        for row in rows:
            item = dict(zip(keys, row))
            item["enabled"] = bool(item["enabled"])
            item["settings"] = json.loads(item["settings"])
            result.append(item)
        return tuple(result)

    def set_module_enabled(self, actor_id: str, account_id: str, enabled: bool) -> None:
        self._authorize(actor_id)
        with self._connect() as db:
            cursor = db.execute(
                """
                UPDATE bot_module_assignments
                SET enabled = ?, updated_at = CURRENT_TIMESTAMP
                WHERE account_id = ?
                """,
                (int(enabled), account_id),
            )
            if cursor.rowcount == 0:
                raise KeyError("Module assignment not found.")

    def set_status(self, actor_id: str, account_id: str, status: str) -> None:
        self._authorize(actor_id)
        allowed = {"online", "offline", "degraded", "disabled"}
        if status not in allowed:
            raise ValueError("Invalid account status.")

        with self._connect() as db:
            cursor = db.execute(
                """
                UPDATE bot_accounts
                SET status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE account_id = ?
                """,
                (status, account_id),
            )
            if cursor.rowcount == 0:
                raise KeyError("Bot account not found.")

    def get_account(self, actor_id: str, account_id: str) -> dict:
        self._authorize(actor_id)
        return self._read_account(account_id)

    def get_worker_account(self, account_id: str) -> dict:
        """Read only the account metadata needed by its isolated worker."""
        account = self._read_account(account_id)

        if account["status"] == "disabled":
            raise PermissionError("Disabled account cannot start.")

        if not account["session_path"]:
            raise ValueError("Account session path is not configured.")

        return account

    def _read_account(self, account_id: str) -> dict:
        with self._connect() as db:
            row = db.execute(
                """
                SELECT b.account_id, b.tenant_id, b.display_name, b.integration,
                       b.status, b.session_path, b.external_account_ref,
                       a.module_id, a.enabled AS module_enabled
                FROM bot_accounts b
                LEFT JOIN bot_module_assignments a ON a.account_id = b.account_id
                WHERE b.account_id = ?
                """,
                (account_id,),
            ).fetchone()

        if row is None:
            raise KeyError("Bot account not found.")

        keys = (
            "account_id", "tenant_id", "display_name", "integration",
            "status", "session_path", "external_account_ref", "module_id", "module_enabled",
        )
        account = dict(zip(keys, row))
        if account["module_enabled"] is not None:
            account["module_enabled"] = bool(account["module_enabled"])
        return account

    def list_accounts(self, actor_id: str) -> tuple[dict, ...]:
        self._authorize(actor_id)
        with self._connect() as db:
            rows = db.execute(
                """
                SELECT b.account_id, b.tenant_id, b.display_name, b.integration,
                       b.status, b.session_path, b.external_account_ref,
                       a.module_id, a.enabled AS module_enabled
                FROM bot_accounts b
                LEFT JOIN bot_module_assignments a ON a.account_id = b.account_id
                ORDER BY b.created_at, b.account_id
                """
            ).fetchall()

        keys = (
            "account_id", "tenant_id", "display_name", "integration",
            "status", "session_path", "external_account_ref", "module_id", "module_enabled",
        )
        accounts = []
        for row in rows:
            account = dict(zip(keys, row))
            if account["module_enabled"] is not None:
                account["module_enabled"] = bool(account["module_enabled"])
            accounts.append(account)
        return tuple(accounts)

    def groups_for_account(
        self,
        actor_id: str,
        tenant_id: str,
        account_id: str,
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
        allowed = {"stopped", "running", "restarting", "failed"}
        if worker_status not in allowed:
            raise ValueError("Invalid worker status.")
        if restart_attempts < 0:
            raise ValueError("Restart attempts cannot be negative.")

        with self._connect() as db:
            db.execute(
                """
                INSERT INTO worker_runtime_state (
                    account_id, worker_status, restart_attempts,
                    next_restart_at, last_exit_code, updated_at
                )
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(account_id) DO UPDATE SET
                    worker_status = excluded.worker_status,
                    restart_attempts = excluded.restart_attempts,
                    next_restart_at = excluded.next_restart_at,
                    last_exit_code = excluded.last_exit_code,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    account_id,
                    worker_status,
                    restart_attempts,
                    next_restart_at,
                    last_exit_code,
                ),
            )

    def get_worker_state(self, account_id: str) -> dict:
        with self._connect() as db:
            row = db.execute(
                """
                SELECT account_id, worker_status, restart_attempts,
                       next_restart_at, last_exit_code, updated_at
                FROM worker_runtime_state
                WHERE account_id = ?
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

        keys = (
            "account_id",
            "worker_status",
            "restart_attempts",
            "next_restart_at",
            "last_exit_code",
            "updated_at",
        )
        return dict(zip(keys, row))

    def worker_groups(
        self,
        tenant_id: str,
        account_id: str,
    ) -> tuple[str, ...]:
        """Read group bindings for one account worker."""
        with self._connect() as db:
            rows = db.execute(
                """
                SELECT group_id FROM platform_group_bindings
                WHERE tenant_id = ? AND account_id = ?
                ORDER BY group_id
                """,
                (tenant_id, account_id),
            ).fetchall()

        return tuple(row[0] for row in rows)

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
        expiry = expires_at.astimezone(timezone.utc).isoformat()

        with self._connect() as db:
            db.execute(
                """
                INSERT INTO dashboard_sessions (token_hash, user_id, expires_at)
                VALUES (?, ?, ?)
                """,
                (token_hash, user_id, expiry),
            )

    def get_dashboard_session(self, token: str) -> dict | None:
        """Return an active session without exposing its token hash."""
        if not isinstance(token, str) or not token:
            return None

        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc).isoformat()

        with self._connect() as db:
            row = db.execute(
                """
                SELECT user_id, created_at, expires_at
                FROM dashboard_sessions
                WHERE token_hash = ?
                  AND revoked_at IS NULL
                  AND expires_at > ?
                """,
                (token_hash, now),
            ).fetchone()

        if row is None:
            return None

        return {
            "user_id": row[0],
            "created_at": row[1],
            "expires_at": row[2],
        }

    def revoke_dashboard_session(self, token: str) -> bool:
        """Revoke a dashboard session by its original token."""
        if not isinstance(token, str) or not token:
            return False

        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

        with self._connect() as db:
            cursor = db.execute(
                """
                UPDATE dashboard_sessions
                SET revoked_at = CURRENT_TIMESTAMP
                WHERE token_hash = ? AND revoked_at IS NULL
                """,
                (token_hash,),
            )

        return cursor.rowcount > 0

    def cleanup_expired_dashboard_sessions(self) -> int:
        """Delete expired or revoked dashboard sessions."""
        now = datetime.now(timezone.utc).isoformat()

        with self._connect() as db:
            cursor = db.execute(
                """
                DELETE FROM dashboard_sessions
                WHERE expires_at <= ? OR revoked_at IS NOT NULL
                """,
                (now,),
            )

        return cursor.rowcount
