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



def test_account_module_assignment_is_one_to_one_and_persistent(tmp_path):
    store = PlatformStore(tmp_path / "platform.db")
    store.bootstrap_owner("owner_1")
    store.register_account("owner_1", "account_guard", "tenant_a", "Guardian", "/sessions/guardian.json")
    store.register_account("owner_1", "account_welcome", "tenant_a", "Welcome")

    store.assign_module(
        "owner_1",
        "tenant_a",
        "account_guard",
        "guardian",
        settings={"alert_on_leave": True},
    )
    store.assign_module(
        "owner_1",
        "tenant_a",
        "account_welcome",
        "welcome",
        enabled=False,
    )

    account = store.get_worker_account("account_guard")
    assert account["module_id"] == "guardian"

    assignments = store.list_module_assignments("owner_1", "tenant_a")
    assert [item["module_id"] for item in assignments] == ["guardian", "welcome"]
    assert assignments[0]["settings"] == {"alert_on_leave": True}
    assert assignments[1]["enabled"] is False

    store.set_module_enabled("owner_1", "account_welcome", True)
    assert store.list_module_assignments("owner_1", "tenant_a")[1]["enabled"] is True


def test_module_assignment_rejects_unknown_or_duplicate_module(tmp_path):
    store = PlatformStore(tmp_path / "platform.db")
    store.bootstrap_owner("owner_1")
    store.register_account("owner_1", "account_a", "tenant_a", "A")
    store.register_account("owner_1", "account_b", "tenant_a", "B")

    with pytest.raises(ValueError):
        store.assign_module("owner_1", "tenant_a", "account_a", "not_a_module")

    store.assign_module("owner_1", "tenant_a", "account_a", "guardian")
    with pytest.raises(Exception):
        store.assign_module("owner_1", "tenant_a", "account_b", "guardian")


def test_module_assignment_requires_platform_owner(tmp_path):
    store = PlatformStore(tmp_path / "platform.db")
    store.bootstrap_owner("owner_1")
    store.register_account("owner_1", "account_a", "tenant_a", "A")

    with pytest.raises(PermissionError):
        store.assign_module("intruder", "tenant_a", "account_a", "guardian")



def test_account_listing_exposes_assigned_module_state(tmp_path):
    store = PlatformStore(tmp_path / "platform.db")
    store.bootstrap_owner("owner_1")
    store.register_account("owner_1", "account_a", "tenant_a", "A")
    store.assign_module("owner_1", "tenant_a", "account_a", "guardian", enabled=False)

    account = store.list_accounts("owner_1")[0]
    assert account["module_id"] == "guardian"
    assert account["module_enabled"] is False


from datetime import datetime, timedelta, timezone


def test_dashboard_session_persists_and_validates(tmp_path):
    db_path = tmp_path / "platform.db"
    store = PlatformStore(db_path)

    token = "test-session-token-" + ("x" * 40)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=1)

    store.create_dashboard_session(
        "line-user-123", token, expires_at
    )

    reopened = PlatformStore(db_path)
    session = reopened.get_dashboard_session(token)

    assert session is not None
    assert session["user_id"] == "line-user-123"
    assert "token_hash" not in session


def test_dashboard_session_revocation(tmp_path):
    store = PlatformStore(tmp_path / "platform.db")
    token = "test-session-token-" + ("y" * 40)

    store.create_dashboard_session(
        "line-user-123",
        token,
        datetime.now(timezone.utc) + timedelta(hours=1),
    )

    assert store.revoke_dashboard_session(token)
    assert store.get_dashboard_session(token) is None
    assert not store.revoke_dashboard_session(token)


def test_dashboard_session_rejects_expired_token(tmp_path):
    store = PlatformStore(tmp_path / "platform.db")
    token = "test-session-token-" + ("z" * 40)

    store.create_dashboard_session(
        "line-user-123",
        token,
        datetime.now(timezone.utc) - timedelta(seconds=1),
    )

    assert store.get_dashboard_session(token) is None


def test_dashboard_session_requires_valid_inputs(tmp_path):
    store = PlatformStore(tmp_path / "platform.db")

    with pytest.raises(ValueError):
        store.create_dashboard_session(
            "", "x" * 40,
            datetime.now(timezone.utc) + timedelta(hours=1),
        )

    with pytest.raises(ValueError):
        store.create_dashboard_session(
            "line-user-123", "short",
            datetime.now(timezone.utc) + timedelta(hours=1),
        )

    with pytest.raises(ValueError):
        store.create_dashboard_session(
            "line-user-123", "x" * 40,
            datetime.now(),
        )


def test_cleanup_expired_dashboard_sessions(tmp_path):
    store = PlatformStore(tmp_path / "platform.db")

    expired_token = "expired-session-" + ("a" * 40)
    active_token = "active-session-" + ("b" * 40)

    store.create_dashboard_session(
        "line-user-123",
        expired_token,
        datetime.now(timezone.utc) - timedelta(seconds=1),
    )
    store.create_dashboard_session(
        "line-user-123",
        active_token,
        datetime.now(timezone.utc) + timedelta(hours=1),
    )

    assert store.cleanup_expired_dashboard_sessions() == 1
    assert store.get_dashboard_session(expired_token) is None
    assert store.get_dashboard_session(active_token) is not None
