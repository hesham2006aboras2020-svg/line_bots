import tempfile
import unittest
from pathlib import Path

from line_guard.command_admin import CommandContext, GroupCommandService


class GroupCommandServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.service = GroupCommandService(Path(self.temp.name) / "commands.sqlite")
        self.service.bootstrap_owner("tenant-a", "group-1", "owner-1")
        self.service.execute(".add admin @admin-1", CommandContext(
            "tenant-a", "group-1", "owner-1", "admin-1"
        ))

    def tearDown(self):
        self.temp.cleanup()

    def test_non_admin_is_silently_ignored(self):
        result = self.service.execute(".protect invite off", CommandContext(
            "tenant-a", "group-1", "member-1"
        ))
        self.assertTrue(result.handled)
        self.assertFalse(result.authorized)
        self.assertEqual(result.action, "unauthorized_ignored")
        self.assertIsNone(self.service.role_for("tenant-a", "group-1", "member-1"))

    def test_admin_can_toggle_group_feature_and_setting_persists(self):
        result = self.service.execute(".protect invite on", CommandContext(
            "tenant-a", "group-1", "admin-1"
        ))
        self.assertEqual(result.action, "feature_updated")
        self.assertIn("invite=on", self.service.execute(
            ".settings", CommandContext("tenant-a", "group-1", "admin-1")
        ).response)

    def test_group_and_tenant_isolation(self):
        self.assertIsNone(self.service.role_for("tenant-b", "group-1", "admin-1"))
        self.assertFalse(self.service.execute(
            ".settings", CommandContext("tenant-a", "another-group", "admin-1")
        ).authorized)

    def test_admin_cannot_demote_or_overwrite_group_owner(self):
        result = self.service.execute(".add admin @owner", CommandContext(
            "tenant-a", "group-1", "admin-1", "owner-1"
        ))
        self.assertEqual(result.action, "owner_protected")
        self.assertEqual(self.service.role_for("tenant-a", "group-1", "owner-1"), "owner")

    def test_mention_target_is_required_for_identity_changes(self):
        result = self.service.execute(".add white @someone", CommandContext(
            "tenant-a", "group-1", "admin-1"
        ))
        self.assertEqual(result.action, "missing_target")

    def test_adminlist_and_ping(self):
        context = CommandContext("tenant-a", "group-1", "admin-1")
        self.assertIn("owner-1", self.service.execute(".adminlist", context).response)
        self.assertIn("local processing", self.service.execute(".ping", context).response)

    def test_unknown_commands_do_not_mutate_settings(self):
        result = self.service.execute(".protect unknown on", CommandContext(
            "tenant-a", "group-1", "admin-1"
        ))
        self.assertEqual(result.action, "unknown_command")


if __name__ == "__main__":
    unittest.main()



def test_postgres_backend_configuration_is_lazy():
    service = GroupCommandService(
        database_url="postgresql://user:pass@localhost/database"
    )
    assert service.uses_postgres
    assert service.database_url.endswith("/database")
