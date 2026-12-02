import unittest

from line_guard.commands import command_is_enabled, find_command, help_text
from line_guard.modules import MODULES, get_module
from line_guard.plans import can_use_module, enabled_modules, get_plan


class ProductCatalogTests(unittest.TestCase):
    def test_catalog_contains_twenty_unique_modules(self):
        self.assertEqual(len(MODULES), 20)
        self.assertEqual(len({module.id for module in MODULES}), 20)

    def test_every_module_has_commands_and_settings(self):
        for module in MODULES:
            with self.subTest(module=module.id):
                self.assertTrue(module.commands)
                self.assertTrue(module.settings)

    def test_plan_limits(self):
        self.assertEqual([get_plan(name).module_limit for name in ("starter", "advanced", "professional", "ultimate")], [5, 10, 15, 20])
        self.assertEqual(len(enabled_modules("ultimate")), 20)

    def test_customer_can_select_any_entitled_modules(self):
        chosen = ("guardian", "anti_spam", "link_guard", "polls", "master_control")
        self.assertEqual(enabled_modules("starter", chosen), chosen)
        self.assertTrue(can_use_module("starter", "master_control", chosen))

    def test_plan_rejects_too_many_and_unknown_modules(self):
        with self.assertRaises(ValueError):
            enabled_modules("starter", tuple(module.id for module in MODULES[:6]))
        with self.assertRaises(ValueError):
            enabled_modules("starter", ("not_a_module",))

    def test_command_lookup_and_entitlement(self):
        self.assertEqual(find_command("/links status").module_id, "link_guard")
        self.assertTrue(command_is_enabled("/links status", "starter"))
        self.assertFalse(command_is_enabled("/analytics overview", "starter"))

    def test_help_only_lists_enabled_modules(self):
        output = help_text("starter")
        self.assertIn("/guard status", output)
        self.assertNotIn("/analytics overview", output)

    def test_unknown_module_is_rejected(self):
        with self.assertRaises(ValueError):
            get_module("unknown")


if __name__ == "__main__":
    unittest.main()
