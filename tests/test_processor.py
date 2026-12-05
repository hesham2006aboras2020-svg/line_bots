import sqlite3
import tempfile
import unittest
from pathlib import Path

from line_guard.audit import AuditLog
from line_guard.models import ActorRole, DecisionAction, EventType, GroupEvent
from line_guard.policy import GuardPolicy
from line_guard.processor import EventProcessor


class EventProcessorTests(unittest.TestCase):
    def test_process_records_event_and_calls_alert_handler(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "audit.sqlite3"
            audit = AuditLog(database)
            alerts = []
            processor = EventProcessor(
                policy=GuardPolicy(),
                audit_log=audit,
                on_alert=lambda event, decision: alerts.append((event.event_id, decision.action)),
            )
            event = GroupEvent(
                event_id="event-42",
                group_id="group-1",
                event_type=EventType.MEMBER_INVITED,
                actor_id="untrusted-user",
                actor_role=ActorRole.MEMBER,
            )

            decision = processor.process(event)

            self.assertEqual(decision.action, DecisionAction.ALERT)
            self.assertEqual(alerts, [("event-42", DecisionAction.ALERT)])
            with sqlite3.connect(database) as connection:
                row = connection.execute(
                    "SELECT event_id, decision_action FROM audit_events WHERE event_id = ?",
                    ("event-42",),
                ).fetchone()
            self.assertEqual(row, ("event-42", "alert"))

    def test_alert_handler_is_not_called_for_trusted_actor(self):
        with tempfile.TemporaryDirectory() as directory:
            processor = EventProcessor(
                policy=GuardPolicy(trusted_actor_ids=frozenset({"trusted"})),
                audit_log=AuditLog(Path(directory) / "audit.sqlite3"),
                on_alert=lambda event, decision: self.fail("Unexpected alert"),
            )
            event = GroupEvent(
                event_id="event-43",
                group_id="group-1",
                event_type=EventType.MEMBER_INVITED,
                actor_id="trusted",
                actor_role=ActorRole.MEMBER,
            )
            self.assertEqual(processor.process(event).action, DecisionAction.ALLOW)


    def test_postgres_audit_backend_configuration_is_lazy(self):
        from line_guard.config import AppConfig
        from line_guard.runtime import build_processor

        config = AppConfig(
            database_path=Path(":memory:"),
            database_url="postgresql://user:pass@localhost/database",
        )
        processor = build_processor(config)
        self.assertTrue(processor.audit_log.uses_postgres)
        self.assertEqual(
            processor.audit_log.database_url,
            "postgresql://user:pass@localhost/database",
        )


if __name__ == "__main__":
    unittest.main()

