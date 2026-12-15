import pytest
import unittest
from datetime import timedelta
from tempfile import TemporaryDirectory
from pathlib import Path

from line_guard.platform_store import PlatformStore
from line_guard.auth.sessions import (
    issue_dashboard_session,
    get_active_dashboard_session,
    revoke_dashboard_session,
)


class DashboardSessionServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.store = PlatformStore(
            Path(self.temp_dir.name) / "sessions.sqlite3"
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_issue_creates_random_session(self):
        session = issue_dashboard_session(self.store, "verified-line-user")

        self.assertEqual(session["user_id"], "verified-line-user")
        self.assertGreaterEqual(len(session["token"]), 32)
        self.assertIsNotNone(
            get_active_dashboard_session(self.store, session["token"])
        )

    def test_session_token_is_not_stored_directly(self):
        session = issue_dashboard_session(self.store, "verified-line-user")

        with self.store._connect() as db:
            row = db.execute(
                "SELECT token_hash FROM dashboard_sessions"
            ).fetchone()

        self.assertNotEqual(row[0], session["token"])
        self.assertEqual(len(row[0]), 64)

    def test_custom_lifetime_is_applied(self):
        session = issue_dashboard_session(
            self.store,
            "verified-line-user",
            timedelta(minutes=30),
        )

        remaining = (
            session["expires_at"] - __import__("datetime").datetime.now(
                __import__("datetime").timezone.utc
            )
        )
        self.assertGreater(remaining.total_seconds(), 0)
        self.assertLessEqual(remaining.total_seconds(), 1800)

    def test_revoked_session_is_not_active(self):
        session = issue_dashboard_session(self.store, "verified-line-user")

        self.assertTrue(revoke_dashboard_session(self.store, session["token"]))
        self.assertIsNone(
            get_active_dashboard_session(self.store, session["token"])
        )

    def test_invalid_identity_is_rejected(self):
        with self.assertRaises(ValueError):
            issue_dashboard_session(self.store, " ")

    def test_invalid_lifetime_is_rejected(self):
        with self.assertRaises(ValueError):
            issue_dashboard_session(
                self.store,
                "verified-line-user",
                timedelta(seconds=0),
            )


if __name__ == "__main__":
    unittest.main()


def test_rejects_session_lifetime_over_24_hours():
    from datetime import timedelta
    from line_guard.auth.sessions import issue_dashboard_session

    with pytest.raises(ValueError):
        issue_dashboard_session(
            PlatformStore(":memory:"),
            "verified-user",
            timedelta(hours=25),
        )


def test_rejects_user_id_with_surrounding_spaces():
    from line_guard.auth.sessions import issue_dashboard_session

    with pytest.raises(ValueError):
        issue_dashboard_session(
            PlatformStore(":memory:"),
            " verified-user ",
        )
