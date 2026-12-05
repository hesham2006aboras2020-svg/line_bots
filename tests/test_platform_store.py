import pytest

from line_guard.platform_store import PlatformStore


def test_platform_owner_bootstrap_and_authorization(tmp_path):
    db_path = tmp_path / "platform.db"
    store = PlatformStore(db_path)

    store.bootstrap_owner("owner_1")

    assert store.is_platform_owner("owner_1")
    assert not store.is_platform_owner("owner_2")

    with pytest.raises(PermissionError):
        store.register_account(
            "owner_2", "account_a", "tenant_a", "Account A"
        )


def test_platform_owner_cannot_be_replaced(tmp_path):
    store = PlatformStore(tmp_path / "platform.db")
    store.bootstrap_owner("owner_1")

    with pytest.raises(PermissionError):
        store.bootstrap_owner("owner_2")

    assert store.is_platform_owner("owner_1")
    assert not store.is_platform_owner("owner_2")


def test_account_and_group_persistence(tmp_path):
    db_path = tmp_path / "platform.db"
    store = PlatformStore(db_path)
    store.bootstrap_owner("owner_1")

    store.register_account(
        "owner_1",
        "account_a",
        "tenant_a",
        "Account A",
        "/secure/sessions/account_a.json",
    )
    store.bind_group(
        "owner_1", "tenant_a", "group_a", "account_a"
    )

    reopened = PlatformStore(db_path)

    account = reopened.get_account("owner_1", "account_a")

    assert account["display_name"] == "Account A"
    assert account["session_path"] == "/secure/sessions/account_a.json"
    assert reopened.groups_for_account(
        "owner_1", "tenant_a", "account_a"
    ) == ("group_a",)


def test_binding_requires_registered_account(tmp_path):
    store = PlatformStore(tmp_path / "platform.db")
    store.bootstrap_owner("owner_1")

    with pytest.raises(Exception):
        store.bind_group(
            "owner_1", "tenant_a", "group_a", "missing_account"
        )


def test_account_status_update(tmp_path):
    store = PlatformStore(tmp_path / "platform.db")
    store.bootstrap_owner("owner_1")

    store.register_account(
        "owner_1", "account_a", "tenant_a", "Account A"
    )
    store.set_status("owner_1", "account_a", "online")

    assert store.get_account(
        "owner_1", "account_a"
    )["status"] == "online"

    with pytest.raises(ValueError):
        store.set_status("owner_1", "account_a", "unknown")
