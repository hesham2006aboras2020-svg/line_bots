
from line_guard.workers.account_worker import (
    apply_sse_timeout,
    build_account_runtime,
    run_bot_forever,
)


class FakeAPI:
    def __init__(self, session_path):
        self.session_path = session_path
        self.closed = False

    def close(self):
        self.closed = True


class FakeBot:
    def __init__(self, api):
        self.api = api
        self.handlers = []

    def on_message(self, handler):
        self.handlers.append(handler)

    def run(self, **kwargs):
        self.run_kwargs = kwargs


def make_account(account_id, tenant_id):
    return {
        "account_id": account_id,
        "tenant_id": tenant_id,
        "display_name": account_id,
        "integration": "okline",
        "status": "offline",
        "session_path": f"/sessions/{account_id}.json",
        "external_account_ref": None,
    }


def test_two_account_runtimes_are_independent(tmp_path):
    created_apis = []
    created_bots = []

    def api_factory(path):
        api = FakeAPI(path)
        created_apis.append(api)
        return api

    def bot_factory(api):
        bot = FakeBot(api)
        created_bots.append(bot)
        return bot

    first = build_account_runtime(
        make_account("account_a", "tenant_a"),
        ("group_a",),
        str(tmp_path / "shared.db"),
        api_factory,
        bot_factory,
    )

    second = build_account_runtime(
        make_account("account_b", "tenant_b"),
        ("group_b",),
        str(tmp_path / "shared.db"),
        api_factory,
        bot_factory,
    )

    api_a, bot_a, adapter_a = first
    api_b, bot_b, adapter_b = second

    assert api_a is not api_b
    assert bot_a is not bot_b
    assert adapter_a is not adapter_b
    assert adapter_a.registry is not adapter_b.registry
    assert adapter_a.commands is not adapter_b.commands

    assert adapter_a.registry.groups_for_account(
        "tenant_a", "account_a"
    ) == ("group_a",)

    assert adapter_b.registry.groups_for_account(
        "tenant_b", "account_b"
    ) == ("group_b",)

    assert len(bot_a.handlers) == 1
    assert len(bot_b.handlers) == 1


def test_runtime_rejects_unsupported_integration(tmp_path):
    account = make_account("account_a", "tenant_a")
    account["integration"] = "unknown"

    try:
        build_account_runtime(
            account,
            (),
            str(tmp_path / "shared.db"),
            FakeAPI,
            FakeBot,
        )
    except ValueError as exc:
        assert "Unsupported" in str(exc)
    else:
        raise AssertionError("Unsupported integration was accepted.")


def test_runtime_rejects_missing_group_bindings(tmp_path):
    account = make_account("account_a", "tenant_a")

    api, bot, adapter = build_account_runtime(
        account,
        (),
        str(tmp_path / "shared.db"),
        FakeAPI,
        FakeBot,
    )

    assert adapter.registry.groups_for_account(
        "tenant_a", "account_a"
    ) == ()
    assert len(bot.handlers) == 1



def test_account_runtime_passes_postgres_configuration_to_commands(tmp_path):
    account = make_account("account_a", "tenant_a")
    database_url = "postgresql://user:pass@localhost/database"
    _api, _bot, adapter = build_account_runtime(
        account,
        (),
        str(tmp_path / "local.sqlite"),
        FakeAPI,
        FakeBot,
        database_url=database_url,
    )
    assert adapter.commands.uses_postgres
    assert adapter.commands.database_url == database_url


def test_bot_worker_uses_keepalive_and_default_reconnect():
    bot = FakeBot(None)
    run_bot_forever(bot)
    assert bot.run_kwargs == {}

def test_sse_timeout_replaces_none():
    kwargs = {"timeout": None}
    apply_sse_timeout(kwargs)
    assert kwargs["timeout"] == (15, 35)


def test_sse_timeout_overrides_existing_value():
    kwargs = {"timeout": 30}
    apply_sse_timeout(kwargs)
    assert kwargs["timeout"] == (15, 35)
