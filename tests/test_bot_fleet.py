import unittest

from line_guard.accounts import BotAccount, BotRegistry, BotStatus
from line_guard.coordination import BotFleetCoordinator


class BotFleetTests(unittest.TestCase):
    def setUp(self):
        self.registry = BotRegistry()
        self.registry.register(BotAccount("bot-a", "tenant-a", "Guardian A", status=BotStatus.ONLINE))
        self.registry.register(BotAccount("bot-b", "tenant-a", "Guardian B", status=BotStatus.ONLINE))
        self.registry.register(BotAccount("bot-x", "tenant-b", "Other tenant", status=BotStatus.ONLINE))
        self.registry.bind_group("tenant-a", "group-1", "bot-a")
        self.registry.bind_group("tenant-a", "group-1", "bot-b")
        self.coordinator = BotFleetCoordinator(self.registry)

    def test_each_bot_is_an_independent_logical_account(self):
        self.assertEqual(
            [account.account_id for account in self.registry.accounts_for_group("tenant-a", "group-1")],
            ["bot-a", "bot-b"],
        )

    def test_tenant_cannot_read_or_assign_another_tenant_account(self):
        with self.assertRaises(KeyError):
            self.registry.get("tenant-a", "bot-x")
        with self.assertRaises(KeyError):
            self.registry.bind_group("tenant-a", "group-1", "bot-x")

    def test_failover_selects_another_online_assigned_bot(self):
        plan = self.coordinator.plan_failover("tenant-a", "group-1", "bot-a")
        self.assertEqual(plan.replacement_account_id, "bot-b")
        self.assertEqual(plan.action, "switch_monitoring")

    def test_failover_notifies_owner_when_no_backup_is_online(self):
        self.registry.set_status("tenant-a", "bot-b", BotStatus.OFFLINE)
        plan = self.coordinator.plan_failover("tenant-a", "group-1", "bot-a")
        self.assertIsNone(plan.replacement_account_id)
        self.assertEqual(plan.action, "notify_owner")

    def test_failover_rejects_account_not_assigned_to_group(self):
        with self.assertRaises(ValueError):
            self.coordinator.plan_failover("tenant-a", "group-1", "bot-x")


if __name__ == "__main__":
    unittest.main()
