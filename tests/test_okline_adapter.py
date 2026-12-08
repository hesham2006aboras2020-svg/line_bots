from types import SimpleNamespace

import pytest

from line_guard.accounts import BotAccount, BotRegistry
from line_guard.command_admin import GroupCommandService
from line_guard.adapters.okline_adapter import OkLineCommandAdapter


class FakeBot:
    def __init__(self):
        self.handlers = []

    def on_message(self, handler):
        self.handlers.append(handler)


class FakeContext:
    def __init__(self, text, sender, to, is_group=True):
        self.text = text
        self.sender = sender
        self.to = to
        self.is_group = is_group
        self.replies = []

    def reply(self, text):
        self.replies.append(text)


@pytest.fixture
def setup_adapter(tmp_path):
    registry = BotRegistry()
    registry.register(
        BotAccount(
            account_id="account_a",
            tenant_id="tenant_a",
            display_name="Account A",
        )
    )
    registry.bind_group("tenant_a", "group_a", "account_a")

    commands = GroupCommandService(tmp_path / "commands.db")
    commands.bootstrap_owner("tenant_a", "group_a", "owner_a")

    bot = FakeBot()
    adapter = OkLineCommandAdapter(
        bot,
        registry,
        commands,
        "tenant_a",
        "account_a",
    )
    adapter.attach()

    return adapter, bot, registry, commands


def test_authorized_group_command_replies(setup_adapter):
    adapter, bot, registry, commands = setup_adapter
    ctx = FakeContext(".ping", "owner_a", "group_a")

    bot.handlers[0](ctx)

    assert len(ctx.replies) == 1
    assert ctx.replies[0].startswith("pong:")


def test_private_message_is_ignored(setup_adapter):
    adapter, bot, registry, commands = setup_adapter
    ctx = FakeContext(".ping", "owner_a", "user_a", False)

    bot.handlers[0](ctx)

    assert ctx.replies == []


def test_unbound_group_is_ignored(setup_adapter):
    adapter, bot, registry, commands = setup_adapter
    ctx = FakeContext(".ping", "owner_a", "other_group")

    bot.handlers[0](ctx)

    assert ctx.replies == []


def test_unauthorized_member_gets_no_reply(setup_adapter):
    adapter, bot, registry, commands = setup_adapter
    ctx = FakeContext(".settings", "member_a", "group_a")

    bot.handlers[0](ctx)

    assert ctx.replies == []


def test_adapter_does_not_attach_twice(setup_adapter):
    adapter, bot, registry, commands = setup_adapter

    adapter.attach()
    adapter.attach()

    assert len(bot.handlers) == 1


def test_two_accounts_cannot_access_each_others_groups(tmp_path):
    registry = BotRegistry()

    registry.register(
        BotAccount("account_a", "tenant_a", "Account A")
    )
    registry.register(
        BotAccount("account_b", "tenant_b", "Account B")
    )

    registry.bind_group("tenant_a", "group_a", "account_a")
    registry.bind_group("tenant_b", "group_b", "account_b")

    commands = GroupCommandService(tmp_path / "multi.db")
    commands.bootstrap_owner("tenant_a", "group_a", "owner_a")
    commands.bootstrap_owner("tenant_b", "group_b", "owner_b")

    bot_a = FakeBot()
    bot_b = FakeBot()

    adapter_a = OkLineCommandAdapter(
        bot_a, registry, commands, "tenant_a", "account_a"
    )
    adapter_b = OkLineCommandAdapter(
        bot_b, registry, commands, "tenant_b", "account_b"
    )

    adapter_a.attach()
    adapter_b.attach()

    ctx_a = FakeContext(".ping", "owner_a", "group_a")
    ctx_b = FakeContext(".ping", "owner_b", "group_b")

    bot_a.handlers[0](ctx_a)
    bot_b.handlers[0](ctx_b)

    assert len(ctx_a.replies) == 1
    assert len(ctx_b.replies) == 1

    cross_context = FakeContext(".ping", "owner_b", "group_b")
    bot_a.handlers[0](cross_context)

    assert cross_context.replies == []



def test_specialized_module_does_not_run_master_commands(tmp_path):
    registry = BotRegistry()
    registry.register(BotAccount("account_welcome", "tenant_a", "Welcome"))
    registry.bind_group("tenant_a", "group_a", "account_welcome")
    commands = GroupCommandService(tmp_path / "module.db")
    commands.bootstrap_owner("tenant_a", "group_a", "owner_a")

    bot = FakeBot()
    adapter = OkLineCommandAdapter(
        bot, registry, commands, "tenant_a", "account_welcome",
        module_id="welcome", module_enabled=True,
    )
    adapter.attach()
    ctx = FakeContext(".ping", "owner_a", "group_a")
    bot.handlers[0](ctx)

    assert ctx.replies == []


def test_disabled_module_does_not_process_messages(tmp_path):
    registry = BotRegistry()
    registry.register(BotAccount("account_master", "tenant_a", "Master"))
    registry.bind_group("tenant_a", "group_a", "account_master")
    commands = GroupCommandService(tmp_path / "disabled.db")
    commands.bootstrap_owner("tenant_a", "group_a", "owner_a")

    bot = FakeBot()
    adapter = OkLineCommandAdapter(
        bot, registry, commands, "tenant_a", "account_master",
        module_id="master_control", module_enabled=False,
    )
    adapter.attach()
    ctx = FakeContext(".ping", "owner_a", "group_a")
    bot.handlers[0](ctx)

    assert ctx.replies == []


def test_master_control_module_handles_platform_commands(tmp_path):
    registry = BotRegistry()
    registry.register(BotAccount("account_master", "tenant_a", "Master"))
    registry.bind_group("tenant_a", "group_a", "account_master")
    commands = GroupCommandService(tmp_path / "master.db")
    commands.bootstrap_owner("tenant_a", "group_a", "owner_a")

    bot = FakeBot()
    adapter = OkLineCommandAdapter(
        bot, registry, commands, "tenant_a", "account_master",
        module_id="master_control", module_enabled=True,
    )
    adapter.attach()
    ctx = FakeContext(".ping", "owner_a", "group_a")
    bot.handlers[0](ctx)

    assert len(ctx.replies) == 1
    assert ctx.replies[0].startswith("pong:")


def test_group_control_commands_are_wired_into_adapter(tmp_path):
    from line_guard.group_control import GroupControlStore
    from line_guard.platform_store import PlatformStore

    registry = BotRegistry()
    registry.register(BotAccount("account_master", "tenant_a", "Master"))
    registry.bind_group("tenant_a", "group_a", "account_master")
    commands = GroupCommandService(tmp_path / "legacy.sqlite3")

    platform = PlatformStore(tmp_path / "platform.sqlite3")
    platform.bootstrap_owner("platform-owner")
    group_controls = GroupControlStore(platform)
    group_controls.register_group(
        "platform-owner", "tenant_a", "group_a", "owner_a"
    )

    bot = FakeBot()
    adapter = OkLineCommandAdapter(
        bot, registry, commands, "tenant_a", "account_master",
        module_id="master_control", module_enabled=True,
        group_controls=group_controls,
    )
    adapter.attach()

    ctx = FakeContext(".gprotect maximum", "owner_a", "group_a")
    bot.handlers[0](ctx)

    assert len(ctx.replies) == 1
    assert "maximum" in ctx.replies[0]
    assert group_controls.get_group(
        "tenant_a", "group_a"
    )["protection_level"] == "maximum"
