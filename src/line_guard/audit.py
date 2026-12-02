"""Minimal SQLite audit log for normalized events and decisions."""

import json
import sqlite3
from pathlib import Path

from .models import GroupEvent, PolicyDecision


class AuditLog:
    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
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
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO audit_events (
                    event_id, group_id, event_type, actor_id, target_id,
                    occurred_at, metadata_json, decision_action, decision_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.event_id,
                    event.group_id,
                    event.event_type.value,
                    event.actor_id,
                    event.target_id,
                    event.occurred_at.isoformat(),
                    json.dumps(event.metadata, sort_keys=True),
                    decision.action.value,
                    decision.reason,
                ),
            )
