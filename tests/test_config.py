import unittest
from pathlib import Path

from line_guard.config import AppConfig


class ConfigTests(unittest.TestCase):
    def test_reads_policy_and_database_settings(self):
        config = AppConfig.from_env(
            {
                "LINE_GUARD_DB": "tmp/audit.sqlite3",
                "LINE_GUARD_DATABASE_URL": "postgresql://user:pass@host/db",
                "LINE_GUARD_TRUSTED_ACTORS": "admin-1, admin-2,,",
                "LINE_GUARD_GROUPS": "group-a,group-b",
                "LINE_GUARD_REVIEW_UNKNOWN_ACTORS": "false",
                "LINE_GUARD_ALERT_UNTRUSTED_INVITES": "yes",
            }
        )
        self.assertEqual(config.database_path, Path("tmp/audit.sqlite3"))
        self.assertEqual(config.database_url, "postgresql://user:pass@host/db")
        self.assertEqual(config.policy.trusted_actor_ids, frozenset({"admin-1", "admin-2"}))
        self.assertEqual(config.policy.protected_group_ids, frozenset({"group-a", "group-b"}))
        self.assertFalse(config.policy.review_unknown_actors)
        self.assertTrue(config.policy.alert_on_untrusted_invite)

    def test_empty_database_url_uses_local_mode(self):
        config = AppConfig.from_env({"LINE_GUARD_DATABASE_URL": "  "})
        self.assertIsNone(config.database_url)

    def test_rejects_invalid_boolean(self):
        with self.assertRaises(ValueError):
            AppConfig.from_env({"LINE_GUARD_REVIEW_UNKNOWN_ACTORS": "sometimes"})


if __name__ == "__main__":
    unittest.main()
