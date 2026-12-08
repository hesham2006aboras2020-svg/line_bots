"""Group-level control data backed by the existing platform store.

The platform owner provisions groups and grants initial ownership. Group owners
can then manage their own moderators. This module stores policy metadata only;
it does not bypass LINE permissions or perform moderation side effects.
"""
from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any


SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS group_control_settings (
    tenant_id TEXT NOT NULL,
    group_id TEXT NOT NULL,
    owner_user_id TEXT NOT NULL,
    group_name TEXT NOT NULL DEFAULT '',
    protection_level TEXT NOT NULL DEFAULT 'standard'
        CHECK (protection_level IN ('none','basic','standard','maximum')),
    invite_link_open INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, group_id)
);
CREATE TABLE IF NOT EXISTS group_roles (
    tenant_id TEXT NOT NULL,
    group_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin','moderator','member')),
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, group_id, user_id),
    FOREIGN KEY (tenant_id, group_id)
        REFERENCES group_control_settings (tenant_id, group_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS group_subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id TEXT NOT NULL,
    group_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    plan TEXT NOT NULL DEFAULT 'basic',
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active','expired','cancelled')),
    starts_at TEXT NOT NULL,
    expires_at TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (tenant_id, group_id, user_id),
    FOREIGN KEY (tenant_id, group_id)
        REFERENCES group_control_settings (tenant_id, group_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS group_access_cards (
    card_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    group_id TEXT NOT NULL,
    owner_user_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active','expired','revoked')),
    expires_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (tenant_id, group_id)
        REFERENCES group_control_settings (tenant_id, group_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_group_access_cards_owner
    ON group_access_cards (tenant_id, owner_user_id);
CREATE TABLE IF NOT EXISTS group_detector_settings (
    tenant_id TEXT NOT NULL,
    group_id TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    detect_spam INTEGER NOT NULL DEFAULT 1,
    detect_links INTEGER NOT NULL DEFAULT 1,
    detect_flood INTEGER NOT NULL DEFAULT 1,
    duplicate_limit INTEGER NOT NULL DEFAULT 5 CHECK (duplicate_limit > 0),
    time_window_seconds INTEGER NOT NULL DEFAULT 10 CHECK (time_window_seconds > 0),
    updated_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, group_id),
    FOREIGN KEY (tenant_id, group_id)
        REFERENCES group_control_settings (tenant_id, group_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS group_blacklist (
    tenant_id TEXT NOT NULL,
    group_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    added_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, group_id, user_id),
    FOREIGN KEY (tenant_id, group_id)
        REFERENCES group_control_settings (tenant_id, group_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS group_protected_accounts (
    tenant_id TEXT NOT NULL,
    group_id TEXT NOT NULL,
    bot_mid TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, group_id, bot_mid),
    FOREIGN KEY (tenant_id, group_id)
        REFERENCES group_control_settings (tenant_id, group_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS group_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id TEXT NOT NULL,
    group_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    target_id TEXT,
    details TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_group_audit_logs_lookup
    ON group_audit_logs (tenant_id, group_id, created_at);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class GroupControlStore:
    """Group controls layered on the existing PlatformStore/PostgresPlatformStore."""

    def __init__(self, platform_store: Any) -> None:
        if not hasattr(platform_store, "_connect") or not hasattr(platform_store, "_authorize"):
            raise TypeError("A compatible platform store is required.")
        self.platform_store = platform_store
        self.postgres = hasattr(platform_store, "database_url")
        if not self.postgres:
            with platform_store._connect() as db:
                db.execute("PRAGMA journal_mode = WAL")
                db.execute("PRAGMA synchronous = NORMAL")
                db.executescript(SQLITE_SCHEMA)

    def _connect(self):
        db = self.platform_store._connect()
        if not self.postgres:
            db.row_factory = sqlite3.Row
        return db

    @property
    def _p(self) -> str:
        return "%s" if self.postgres else "?"

    def _group(self, db, tenant_id: str, group_id: str):
        p = self._p
        return db.execute(
            f"SELECT owner_user_id FROM group_control_settings WHERE tenant_id={p} AND group_id={p}",
            (tenant_id, group_id),
        ).fetchone()

    def _authorize_group(self, db, tenant_id: str, group_id: str, actor_id: str,
                         allowed: tuple[str, ...] = ("owner", "admin")) -> None:
        row = self._group(db, tenant_id, group_id)
        if row is None:
            raise KeyError("Group is not registered.")
        owner = row["owner_user_id"] if self.postgres else row["owner_user_id"]
        if actor_id == owner:
            return
        p = self._p
        role = db.execute(
            f"SELECT role FROM group_roles WHERE tenant_id={p} AND group_id={p} AND user_id={p}",
            (tenant_id, group_id, actor_id),
        ).fetchone()
        role_value = role["role"] if role else None
        if role_value not in allowed:
            raise PermissionError("You do not have permission for this group.")

    def register_group(self, actor_id: str, tenant_id: str, group_id: str,
                       owner_user_id: str, group_name: str = "") -> None:
        self.platform_store._authorize(actor_id)
        if not all(isinstance(v, str) and v.strip()
                   for v in (tenant_id, group_id, owner_user_id)):
            raise ValueError("Tenant, group and owner IDs are required.")
        p = self._p
        now = _now()
        with self._connect() as db:
            db.execute(
                f"""INSERT INTO group_control_settings
                (tenant_id,group_id,owner_user_id,group_name,created_at,updated_at)
                VALUES ({p},{p},{p},{p},{p},{p})
                ON CONFLICT (tenant_id,group_id) DO UPDATE SET
                owner_user_id=excluded.owner_user_id, group_name=excluded.group_name,
                updated_at=excluded.updated_at""" if not self.postgres else
                """INSERT INTO group_control_settings
                (tenant_id,group_id,owner_user_id,group_name,created_at,updated_at)
                VALUES (%s,%s,%s,%s,NOW(),NOW())
                ON CONFLICT (tenant_id,group_id) DO UPDATE SET
                owner_user_id=EXCLUDED.owner_user_id, group_name=EXCLUDED.group_name,
                updated_at=NOW()""",
                (tenant_id, group_id, owner_user_id, group_name, now, now)
                if not self.postgres else (tenant_id, group_id, owner_user_id, group_name),
            )
            if not self.postgres:
                db.execute(
                    "INSERT OR IGNORE INTO group_detector_settings (tenant_id,group_id,updated_at) VALUES (?,?,?)",
                    (tenant_id, group_id, now),
                )
            else:
                db.execute(
                    """INSERT INTO group_detector_settings (tenant_id,group_id,updated_at)
                    VALUES (%s,%s,NOW()) ON CONFLICT (tenant_id,group_id) DO NOTHING""",
                    (tenant_id, group_id),
                )

    def get_group(self, tenant_id: str, group_id: str) -> dict[str, Any] | None:
        p = self._p
        with self._connect() as db:
            row = db.execute(
                f"SELECT * FROM group_control_settings WHERE tenant_id={p} AND group_id={p}",
                (tenant_id, group_id),
            ).fetchone()
            return dict(row) if row else None

    def set_role(self, tenant_id: str, group_id: str, actor_id: str,
                 user_id: str, role: str) -> None:
        if role not in {"admin", "moderator", "member"}:
            raise ValueError("Invalid group role.")
        p = self._p
        now = _now()
        with self._connect() as db:
            self._authorize_group(db, tenant_id, group_id, actor_id, ("owner",))
            group = self._group(db, tenant_id, group_id)
            if user_id == group["owner_user_id"]:
                raise ValueError("The group owner role cannot be overwritten.")
            if self.postgres:
                db.execute(
                    """INSERT INTO group_roles (tenant_id,group_id,user_id,role,created_at)
                    VALUES (%s,%s,%s,%s,NOW()) ON CONFLICT (tenant_id,group_id,user_id)
                    DO UPDATE SET role=EXCLUDED.role""",
                    (tenant_id, group_id, user_id, role),
                )
            else:
                db.execute(
                    """INSERT INTO group_roles (tenant_id,group_id,user_id,role,created_at)
                    VALUES (?,?,?,?,?) ON CONFLICT (tenant_id,group_id,user_id)
                    DO UPDATE SET role=excluded.role""",
                    (tenant_id, group_id, user_id, role, now),
                )

    def get_role(self, tenant_id: str, group_id: str, user_id: str) -> str | None:
        p = self._p
        with self._connect() as db:
            group = self._group(db, tenant_id, group_id)
            if not group:
                return None
            if user_id == group["owner_user_id"]:
                return "owner"
            row = db.execute(
                f"SELECT role FROM group_roles WHERE tenant_id={p} AND group_id={p} AND user_id={p}",
                (tenant_id, group_id, user_id),
            ).fetchone()
            return row["role"] if row else None

    def has_permission(self, tenant_id: str, group_id: str, user_id: str,
                       permission: str) -> bool:
        role = self.get_role(tenant_id, group_id, user_id)
        rules = {
            "view_panel": {"owner", "admin", "moderator"},
            "moderate": {"owner", "admin", "moderator"},
            "manage_settings": {"owner", "admin"},
            "manage_roles": {"owner"},
        }
        if permission not in rules:
            return False
        return role in rules[permission]

    def can_open_panel(self, tenant_id: str, group_id: str, user_id: str,
                       card_id: str | None = None) -> bool:
        if self.has_permission(tenant_id, group_id, user_id, "view_panel"):
            return True
        if self.has_active_subscription(tenant_id, group_id, user_id):
            return True
        return bool(card_id and self.verify_card(
            tenant_id, group_id, card_id, user_id
        ))

    def remove_role(self, tenant_id: str, group_id: str, actor_id: str,
                    user_id: str) -> bool:
        p = self._p
        with self._connect() as db:
            self._authorize_group(db, tenant_id, group_id, actor_id, ("owner",))
            group = self._group(db, tenant_id, group_id)
            if user_id == group["owner_user_id"]:
                raise ValueError("The group owner role cannot be removed.")
            result = db.execute(
                f"DELETE FROM group_roles WHERE tenant_id={p} AND group_id={p} AND user_id={p}",
                (tenant_id, group_id, user_id),
            )
            return result.rowcount > 0

    def set_invite_link(self, tenant_id: str, group_id: str, actor_id: str,
                        is_open: bool) -> None:
        if not isinstance(is_open, bool):
            raise TypeError("is_open must be boolean.")
        p = self._p
        with self._connect() as db:
            self._authorize_group(db, tenant_id, group_id, actor_id)
            db.execute(
                f"UPDATE group_control_settings SET invite_link_open={p}, updated_at=" +
                ("NOW()" if self.postgres else "CURRENT_TIMESTAMP") +
                f" WHERE tenant_id={p} AND group_id={p}",
                (is_open, tenant_id, group_id),
            )

    def set_protection_level(self, tenant_id: str, group_id: str, actor_id: str,
                             level: str) -> None:
        if level not in {"none", "basic", "standard", "maximum"}:
            raise ValueError("Invalid protection level.")
        p = self._p
        with self._connect() as db:
            self._authorize_group(db, tenant_id, group_id, actor_id)
            db.execute(
                f"UPDATE group_control_settings SET protection_level={p}, updated_at=" +
                ("NOW()" if self.postgres else "CURRENT_TIMESTAMP") +
                f" WHERE tenant_id={p} AND group_id={p}",
                (level, tenant_id, group_id),
            )

    def set_subscription(self, tenant_id: str, group_id: str, actor_id: str,
                         user_id: str, plan: str, expires_at: str | None = None,
                         status: str = "active") -> None:
        if status not in {"active", "expired", "cancelled"}:
            raise ValueError("Invalid subscription status.")
        p = self._p
        with self._connect() as db:
            self._authorize_group(db, tenant_id, group_id, actor_id)
            if self.postgres:
                db.execute(
                    """INSERT INTO group_subscriptions
                    (tenant_id,group_id,user_id,plan,status,starts_at,expires_at,created_at)
                    VALUES (%s,%s,%s,%s,%s,NOW(),%s,NOW())
                    ON CONFLICT (tenant_id,group_id,user_id) DO UPDATE SET
                    plan=EXCLUDED.plan,status=EXCLUDED.status,
                    starts_at=NOW(),expires_at=EXCLUDED.expires_at""",
                    (tenant_id, group_id, user_id, plan, status, expires_at),
                )
            else:
                now = _now()
                db.execute(
                    """INSERT INTO group_subscriptions
                    (tenant_id,group_id,user_id,plan,status,starts_at,expires_at,created_at)
                    VALUES (?,?,?,?,?,?,?,?) ON CONFLICT (tenant_id,group_id,user_id)
                    DO UPDATE SET plan=excluded.plan,status=excluded.status,
                    starts_at=excluded.starts_at,expires_at=excluded.expires_at""",
                    (tenant_id, group_id, user_id, plan, status, now, expires_at, now),
                )

    def has_active_subscription(self, tenant_id: str, group_id: str, user_id: str) -> bool:
        p = self._p
        with self._connect() as db:
            if self.postgres:
                row = db.execute(
                    """SELECT 1 FROM group_subscriptions WHERE tenant_id=%s AND group_id=%s
                    AND user_id=%s AND status='active' AND (expires_at IS NULL OR expires_at>NOW())""",
                    (tenant_id, group_id, user_id),
                ).fetchone()
            else:
                row = db.execute(
                    """SELECT 1 FROM group_subscriptions WHERE tenant_id=? AND group_id=?
                    AND user_id=? AND status='active' AND (expires_at IS NULL OR expires_at>?)""",
                    (tenant_id, group_id, user_id, _now()),
                ).fetchone()
            return row is not None

    def create_card(self, tenant_id: str, group_id: str, actor_id: str,
                    owner_user_id: str, expires_at: str | None = None) -> str:
        card_id = str(uuid.uuid4())
        p = self._p
        with self._connect() as db:
            self._authorize_group(db, tenant_id, group_id, actor_id)
            if self.postgres:
                db.execute(
                    """INSERT INTO group_access_cards
                    (card_id,tenant_id,group_id,owner_user_id,expires_at,created_at)
                    VALUES (%s,%s,%s,%s,%s,NOW())""",
                    (card_id, tenant_id, group_id, owner_user_id, expires_at),
                )
            else:
                db.execute(
                    """INSERT INTO group_access_cards
                    (card_id,tenant_id,group_id,owner_user_id,expires_at,created_at)
                    VALUES (?,?,?,?,?,?)""",
                    (card_id, tenant_id, group_id, owner_user_id, expires_at, _now()),
                )
        return card_id

    def verify_card(self, tenant_id: str, group_id: str, card_id: str,
                    user_id: str) -> bool:
        p = self._p
        with self._connect() as db:
            if self.postgres:
                row = db.execute(
                    """SELECT 1 FROM group_access_cards WHERE tenant_id=%s AND group_id=%s
                    AND card_id=%s AND owner_user_id=%s AND status='active'
                    AND (expires_at IS NULL OR expires_at>NOW())""",
                    (tenant_id, group_id, card_id, user_id),
                ).fetchone()
            else:
                row = db.execute(
                    """SELECT 1 FROM group_access_cards WHERE tenant_id=? AND group_id=?
                    AND card_id=? AND owner_user_id=? AND status='active'
                    AND (expires_at IS NULL OR expires_at>?)""",
                    (tenant_id, group_id, card_id, user_id, _now()),
                ).fetchone()
            return row is not None

    def revoke_card(self, tenant_id: str, group_id: str, actor_id: str,
                    card_id: str) -> None:
        p = self._p
        with self._connect() as db:
            self._authorize_group(db, tenant_id, group_id, actor_id)
            db.execute(
                f"UPDATE group_access_cards SET status='revoked' WHERE tenant_id={p} AND group_id={p} AND card_id={p}",
                (tenant_id, group_id, card_id),
            )

    def update_detector(self, tenant_id: str, group_id: str, actor_id: str,
                        **changes: Any) -> None:
        allowed = {"enabled", "detect_spam", "detect_links", "detect_flood",
                   "duplicate_limit", "time_window_seconds"}
        if not changes or set(changes) - allowed:
            raise ValueError("Invalid detector settings.")
        for key in ("duplicate_limit", "time_window_seconds"):
            if key in changes and (not isinstance(changes[key], int) or changes[key] < 1):
                raise ValueError(f"{key} must be a positive integer.")
        values = {}
        for key, value in changes.items():
            if key in {"enabled", "detect_spam", "detect_links", "detect_flood"}:
                if not isinstance(value, bool):
                    raise TypeError(f"{key} must be boolean.")
                values[key] = value
            else:
                values[key] = value
        p = self._p
        assignments = ", ".join(f"{key}={p}" for key in values)
        now_expr = "NOW()" if self.postgres else "CURRENT_TIMESTAMP"
        with self._connect() as db:
            self._authorize_group(db, tenant_id, group_id, actor_id)
            cursor = db.execute(
                f"UPDATE group_detector_settings SET {assignments}, updated_at={now_expr} WHERE tenant_id={p} AND group_id={p}",
                (*values.values(), tenant_id, group_id),
            )
            if cursor.rowcount == 0:
                raise KeyError("Group detector settings not found.")

    def get_detector(self, tenant_id: str, group_id: str) -> dict[str, Any] | None:
        p = self._p
        with self._connect() as db:
            row = db.execute(
                f"SELECT * FROM group_detector_settings WHERE tenant_id={p} AND group_id={p}",
                (tenant_id, group_id),
            ).fetchone()
            return dict(row) if row else None

    def add_blacklist(self, tenant_id: str, group_id: str, actor_id: str,
                      user_id: str, reason: str = "") -> None:
        p = self._p
        with self._connect() as db:
            self._authorize_group(db, tenant_id, group_id, actor_id, ("owner", "admin", "moderator"))
            if self.postgres:
                db.execute(
                    """INSERT INTO group_blacklist
                    (tenant_id,group_id,user_id,reason,added_by,created_at)
                    VALUES (%s,%s,%s,%s,%s,NOW())
                    ON CONFLICT (tenant_id,group_id,user_id) DO UPDATE SET
                    reason=EXCLUDED.reason,added_by=EXCLUDED.added_by,created_at=NOW()""",
                    (tenant_id, group_id, user_id, reason, actor_id),
                )
            else:
                db.execute(
                    """INSERT INTO group_blacklist
                    (tenant_id,group_id,user_id,reason,added_by,created_at)
                    VALUES (?,?,?,?,?,?) ON CONFLICT (tenant_id,group_id,user_id)
                    DO UPDATE SET reason=excluded.reason,added_by=excluded.added_by,
                    created_at=excluded.created_at""",
                    (tenant_id, group_id, user_id, reason, actor_id, _now()),
                )

    def remove_blacklist(self, tenant_id: str, group_id: str, actor_id: str,
                         user_id: str) -> bool:
        p = self._p
        with self._connect() as db:
            self._authorize_group(db, tenant_id, group_id, actor_id, ("owner", "admin", "moderator"))
            result = db.execute(
                f"DELETE FROM group_blacklist WHERE tenant_id={p} AND group_id={p} AND user_id={p}",
                (tenant_id, group_id, user_id),
            )
            return result.rowcount > 0

    def is_blacklisted(self, tenant_id: str, group_id: str, user_id: str) -> bool:
        p = self._p
        with self._connect() as db:
            row = db.execute(
                f"SELECT 1 FROM group_blacklist WHERE tenant_id={p} AND group_id={p} AND user_id={p}",
                (tenant_id, group_id, user_id),
            ).fetchone()
            return row is not None

    def register_protected_bot(self, tenant_id: str, group_id: str,
                               actor_id: str, bot_mid: str) -> None:
        p = self._p
        with self._connect() as db:
            self._authorize_group(db, tenant_id, group_id, actor_id)
            if self.postgres:
                db.execute(
                    """INSERT INTO group_protected_accounts
                    (tenant_id,group_id,bot_mid,created_at) VALUES (%s,%s,%s,NOW())
                    ON CONFLICT (tenant_id,group_id,bot_mid) DO NOTHING""",
                    (tenant_id, group_id, bot_mid),
                )
            else:
                db.execute(
                    """INSERT OR IGNORE INTO group_protected_accounts
                    (tenant_id,group_id,bot_mid,created_at) VALUES (?,?,?,?)""",
                    (tenant_id, group_id, bot_mid, _now()),
                )

    def is_protected_bot(self, tenant_id: str, group_id: str, bot_mid: str) -> bool:
        p = self._p
        with self._connect() as db:
            row = db.execute(
                f"SELECT 1 FROM group_protected_accounts WHERE tenant_id={p} AND group_id={p} AND bot_mid={p}",
                (tenant_id, group_id, bot_mid),
            ).fetchone()
            return row is not None

    def log_action(self, tenant_id: str, group_id: str, actor_id: str,
                   action: str, target_id: str | None = None, details: str = "") -> None:
        p = self._p
        with self._connect() as db:
            if self.postgres:
                db.execute(
                    """INSERT INTO group_audit_logs
                    (tenant_id,group_id,actor_id,action,target_id,details,created_at)
                    VALUES (%s,%s,%s,%s,%s,%s,NOW())""",
                    (tenant_id, group_id, actor_id, action, target_id, details),
                )
            else:
                db.execute(
                    """INSERT INTO group_audit_logs
                    (tenant_id,group_id,actor_id,action,target_id,details,created_at)
                    VALUES (?,?,?,?,?,?,?)""",
                    (tenant_id, group_id, actor_id, action, target_id, details, _now()),
                )

    def get_audit_logs(self, tenant_id: str, group_id: str, limit: int = 100) -> list[dict[str, Any]]:
        p = self._p
        limit = max(1, min(int(limit), 1000))
        with self._connect() as db:
            rows = db.execute(
                f"""SELECT * FROM group_audit_logs WHERE tenant_id={p} AND group_id={p}
                ORDER BY id DESC LIMIT {limit}""",
                (tenant_id, group_id),
            ).fetchall()
            return [dict(row) if not self.postgres else dict(row) for row in rows]
