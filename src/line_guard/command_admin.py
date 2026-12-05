"""Tenant- and group-scoped text command administration.

The service is transport independent: an authorized adapter may pass normalized
sender/group identifiers and a resolved mention target. It never parses or
trusts display names as identities.
"""
from dataclasses import dataclass
import sqlite3
import time
from pathlib import Path


@dataclass(frozen=True, slots=True)
class CommandContext:
    tenant_id: str
    group_id: str
    sender_id: str
    mention_target_id: str | None = None
    module_id: str | None = None


@dataclass(frozen=True, slots=True)
class CommandResult:
    handled: bool
    authorized: bool
    response: str = ""
    action: str = "ignored"


class GroupCommandService:
    """Persistent group settings and role lists with authorization-first routing.

    SQLite remains the local/test default. When database_url is supplied, the
    existing Supabase PostgreSQL schema is used and psycopg is loaded lazily.
    """

    FEATURES = frozenset({"invite", "kick", "qr", "spam", "links", "flood", "keywords"})

    def __init__(
        self,
        database_path: str | Path = ":memory:",
        database_url: str | None = None,
    ) -> None:
        self.database_path = str(database_path)
        self.database_url = database_url.strip() if database_url and database_url.strip() else None
        if not self.database_url and self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @property
    def uses_postgres(self) -> bool:
        return self.database_url is not None

    def _connect(self):
        if self.database_url:
            import psycopg
            from psycopg.rows import dict_row

            return psycopg.connect(
                self.database_url,
                row_factory=dict_row,
                connect_timeout=10,
            )
        connection = sqlite3.connect(self.database_path)
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _execute(self, db, sql: str, params=()):
        if self.uses_postgres:
            sql = sql.replace("?", "%s")
        return db.execute(sql, params)

    @staticmethod
    def _value(row, key: str, index: int):
        return row[key] if isinstance(row, dict) else row[index]

    def _initialize(self) -> None:
        # Supabase schema is created and versioned through migrations.
        if self.uses_postgres:
            return
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS group_roles (
                    tenant_id TEXT NOT NULL, group_id TEXT NOT NULL,
                    user_id TEXT NOT NULL, role TEXT NOT NULL,
                    PRIMARY KEY (tenant_id, group_id, user_id)
                );
                CREATE TABLE IF NOT EXISTS group_membership_lists (
                    tenant_id TEXT NOT NULL, group_id TEXT NOT NULL,
                    user_id TEXT NOT NULL, list_name TEXT NOT NULL,
                    PRIMARY KEY (tenant_id, group_id, user_id, list_name)
                );
                CREATE TABLE IF NOT EXISTS group_features (
                    tenant_id TEXT NOT NULL, group_id TEXT NOT NULL,
                    feature TEXT NOT NULL, enabled INTEGER NOT NULL,
                    PRIMARY KEY (tenant_id, group_id, feature)
                );
                CREATE TABLE IF NOT EXISTS command_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL, group_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL, command TEXT NOT NULL,
                    action TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            """)

    def bootstrap_owner(self, tenant_id: str, group_id: str, owner_id: str) -> None:
        if not all(value.strip() for value in (tenant_id, group_id, owner_id)):
            raise ValueError("Tenant, group, and owner IDs are required.")
        with self._connect() as db:
            if self.uses_postgres:
                self._execute(
                    db,
                    """INSERT INTO group_roles (tenant_id, group_id, user_id, role)
                       VALUES (?, ?, ?, 'owner') ON CONFLICT (tenant_id, group_id, user_id) DO NOTHING""",
                    (tenant_id, group_id, owner_id),
                )
            else:
                self._execute(
                    db,
                    "INSERT OR IGNORE INTO group_roles VALUES (?, ?, ?, 'owner')",
                    (tenant_id, group_id, owner_id),
                )

    def role_for(self, tenant_id: str, group_id: str, user_id: str) -> str | None:
        with self._connect() as db:
            row = self._execute(
                db,
                "SELECT role FROM group_roles WHERE tenant_id=? AND group_id=? AND user_id=?",
                (tenant_id, group_id, user_id),
            ).fetchone()
        return self._value(row, "role", 0) if row else None

    def _audit(self, context: CommandContext, command: str, action: str) -> None:
        with self._connect() as db:
            self._execute(
                db,
                """INSERT INTO command_audit
                   (tenant_id, group_id, actor_id, command, action)
                   VALUES (?, ?, ?, ?, ?)""",
                (context.tenant_id, context.group_id, context.sender_id, command, action),
            )

    def execute(self, text: str, context: CommandContext) -> CommandResult:
        raw = text.strip()
        if not raw.startswith((".", "/")):
            return CommandResult(False, False)
        # Do not disclose command availability or consume work for ordinary members.
        if self.role_for(context.tenant_id, context.group_id, context.sender_id) not in {"owner", "admin"}:
            return CommandResult(True, False, action="unauthorized_ignored")

        parts = raw[1:].strip().lower().split()
        if not parts:
            return CommandResult(True, True, "اكتب أمرًا بعد .", "invalid")
        command = " ".join(parts)
        response, action = self._dispatch(parts, context)
        self._audit(context, command, action)
        return CommandResult(True, True, response, action)

    def _dispatch(self, parts: list[str], ctx: CommandContext) -> tuple[str, str]:
        if parts == ["ping"] or parts == ["speed"]:
            start = time.perf_counter()
            # The value is command-service processing time, not LINE network latency.
            elapsed = (time.perf_counter() - start) * 1000
            return f"pong: {elapsed:.2f} ms (local processing)", "ping"

        if parts == ["settings"]:
            with self._connect() as db:
                rows = self._execute(
                    db,
                    "SELECT feature, enabled FROM group_features WHERE tenant_id=? AND group_id=? ORDER BY feature",
                    (ctx.tenant_id, ctx.group_id),
                ).fetchall()
            settings = [
                f"{self._value(row, 'feature', 0)}={'on' if self._value(row, 'enabled', 1) else 'off'}"
                for row in rows
            ]
            return ("إعدادات المجموعة: " + (", ".join(settings) if settings else "لم تُخصص إعدادات بعد")), "settings"

        if parts == ["adminlist"]:
            with self._connect() as db:
                rows = self._execute(
                    db,
                    "SELECT user_id, role FROM group_roles WHERE tenant_id=? AND group_id=? ORDER BY role, user_id",
                    (ctx.tenant_id, ctx.group_id),
                ).fetchall()
            entries = [
                f"{self._value(row, 'user_id', 0)} ({self._value(row, 'role', 1)})"
                for row in rows
            ]
            return ("قائمة الإدارة: " + (", ".join(entries) if entries else "فارغة")), "adminlist"

        if len(parts) == 3 and parts[0] in {"add", "del"} and parts[1] in {"admin", "white"}:
            target = ctx.mention_target_id
            if not target:
                return "تعذر تحديد هوية الهدف. أرسل منشنًا معروفًا عبر واجهة التكامل.", "missing_target"
            if target == ctx.sender_id and parts[0] == "del" and parts[1] == "admin":
                return "لا يمكنك إزالة صلاحيتك بهذه الطريقة.", "rejected"
            role = "admin" if parts[1] == "admin" else "trusted"
            if role == "admin" and self.role_for(ctx.tenant_id, ctx.group_id, target) == "owner":
                return "لا يمكن تغيير دور مالك المجموعة من خلال أمر المشرفين.", "owner_protected"
            with self._connect() as db:
                if role == "admin":
                    if parts[0] == "add" and self.uses_postgres:
                        self._execute(
                            db,
                            """INSERT INTO group_roles (tenant_id, group_id, user_id, role)
                               VALUES (?, ?, ?, 'admin')
                               ON CONFLICT (tenant_id, group_id, user_id)
                               DO UPDATE SET role = 'admin'""",
                            (ctx.tenant_id, ctx.group_id, target),
                        )
                    elif parts[0] == "add":
                        self._execute(db, "INSERT OR REPLACE INTO group_roles VALUES (?, ?, ?, 'admin')",
                                      (ctx.tenant_id, ctx.group_id, target))
                    else:
                        self._execute(db, "DELETE FROM group_roles WHERE tenant_id=? AND group_id=? AND user_id=? AND role='admin'",
                                      (ctx.tenant_id, ctx.group_id, target))
                elif parts[0] == "add" and self.uses_postgres:
                    self._execute(
                        db,
                        """INSERT INTO group_membership_lists (tenant_id, group_id, user_id, list_name)
                           VALUES (?, ?, ?, 'trusted')
                           ON CONFLICT (tenant_id, group_id, user_id, list_name) DO NOTHING""",
                        (ctx.tenant_id, ctx.group_id, target),
                    )
                elif parts[0] == "add":
                    self._execute(db, "INSERT OR IGNORE INTO group_membership_lists VALUES (?, ?, ?, 'trusted')",
                                  (ctx.tenant_id, ctx.group_id, target))
                else:
                    self._execute(db, "DELETE FROM group_membership_lists WHERE tenant_id=? AND group_id=? AND user_id=? AND list_name='trusted'",
                                  (ctx.tenant_id, ctx.group_id, target))
            return f"تم {'تحديث' if parts[0] == 'add' else 'إزالة'} {role}: {target}", f"{parts[0]}_{role}"

        if len(parts) == 2 and parts[0] in {"ban", "unban"}:
            target = ctx.mention_target_id
            if not target:
                return "تعذر تحديد هوية الهدف. يلزم منشن محلول إلى معرّف.", "missing_target"
            with self._connect() as db:
                if parts[0] == "ban" and self.uses_postgres:
                    self._execute(
                        db,
                        """INSERT INTO group_membership_lists (tenant_id, group_id, user_id, list_name)
                           VALUES (?, ?, ?, 'blocked')
                           ON CONFLICT (tenant_id, group_id, user_id, list_name) DO NOTHING""",
                        (ctx.tenant_id, ctx.group_id, target),
                    )
                elif parts[0] == "ban":
                    self._execute(db, "INSERT OR IGNORE INTO group_membership_lists VALUES (?, ?, ?, 'blocked')",
                                  (ctx.tenant_id, ctx.group_id, target))
                else:
                    self._execute(db, "DELETE FROM group_membership_lists WHERE tenant_id=? AND group_id=? AND user_id=? AND list_name='blocked'",
                                  (ctx.tenant_id, ctx.group_id, target))
            return f"تم تحديث قائمة الحظر: {target}", parts[0]

        if len(parts) == 3 and parts[0] == "protect" and parts[1] in self.FEATURES and parts[2] in {"on", "off"}:
            enabled = parts[2] == "on"
            with self._connect() as db:
                if self.uses_postgres:
                    self._execute(
                        db,
                        """INSERT INTO group_features (tenant_id, group_id, feature, enabled)
                           VALUES (?, ?, ?, ?)
                           ON CONFLICT (tenant_id, group_id, feature)
                           DO UPDATE SET enabled = EXCLUDED.enabled""",
                        (ctx.tenant_id, ctx.group_id, parts[1], enabled),
                    )
                else:
                    self._execute(
                        db,
                        "INSERT OR REPLACE INTO group_features VALUES (?, ?, ?, ?)",
                        (ctx.tenant_id, ctx.group_id, parts[1], int(enabled)),
                    )
            return f"تم ضبط protect {parts[1]} {parts[2]}", "feature_updated"

        return "الأمر غير معروف. استخدم .settings أو .adminlist أو .ping.", "unknown_command"
