"""Persistent event audit log for normalized events and policy decisions."""

import json
import sqlite3
from pathlib import Path

from .models import GroupEvent, PolicyDecision


class AuditLog:
    def __init__(
        self,
        database_path: str | Path,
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

            return psycopg.connect(self.database_url, connect_timeout=10)
        connection = sqlite3.connect(self.database_path)
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        # The PostgreSQL table is managed exclusively by Supabase migrations.
        if self.uses_postgres:
            return
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_events (
                    event_id TEXT PRIMARY KEY,
                    group_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor_id TEXT,
                    target_id TEXT,
                    occurred_at TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    decision_action TEXT NOT NULL,
                    decision_reason TEXT NOT NULL
                )
                """
            )

    def record(self, event: GroupEvent, decision: PolicyDecision) -> None:
        metadata = json.dumps(event.metadata, sort_keys=True)
        values = (
            event.event_id,
            event.group_id,
            event.event_type.value,
            event.actor_id,
            event.target_id,
            event.occurred_at if self.uses_postgres else event.occurred_at.isoformat(),
            metadata,
            decision.action.value,
            decision.reason,
        )
        with self._connect() as connection:
            if self.uses_postgres:
                connection.execute(
                    """
                    INSERT INTO public.audit_events (
                        event_id, group_id, event_type, actor_id, target_id,
                        occurred_at, metadata_json, decision_action, decision_reason
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)
                    ON CONFLICT (event_id) DO UPDATE SET
                        group_id = EXCLUDED.group_id,
                        event_type = EXCLUDED.event_type,
                        actor_id = EXCLUDED.actor_id,
                        target_id = EXCLUDED.target_id,
                        occurred_at = EXCLUDED.occurred_at,
                        metadata_json = EXCLUDED.metadata_json,
                        decision_action = EXCLUDED.decision_action,
                        decision_reason = EXCLUDED.decision_reason
                    """,
                    values,
                )
            else:
                connection.execute(
                    """
                    INSERT OR REPLACE INTO audit_events (
                        event_id, group_id, event_type, actor_id, target_id,
                        occurred_at, metadata_json, decision_action, decision_reason
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    values,
                )
