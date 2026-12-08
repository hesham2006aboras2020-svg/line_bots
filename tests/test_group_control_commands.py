import pytest

from line_guard.group_control import GroupControlStore
from line_guard.group_control_commands import GroupControlCommandService
from line_guard.platform_store import PlatformStore


@pytest.fixture
def service(tmp_path):
    platform = PlatformStore(tmp_path / "platform.sqlite3")
    platform.bootstrap_owner("platform-owner")
    store = GroupControlStore(platform)
    store.register_group(
        "platform-owner", "tenant-a", "group-a", "group-owner", "Test"
    )
    return GroupControlCommandService(store), store


def test_owner_can_change_protection_level_and_audit(service):
    commands, store = service
    result = commands.execute(
        ".gprotect maximum", "tenant-a", "group-a", "group-owner"
    )
    assert result.handled
    assert result.action == "protection_level_changed"
    assert store.get_group("tenant-a", "group-a")["protection_level"] == "maximum"
    assert store.get_audit_logs("tenant-a", "group-a")[0]["action"] == "protection_level_changed"


def test_owner_can_toggle_detector(service):
    commands, store = service
    result = commands.execute(
        ".gspam off", "tenant-a", "group-a", "group-owner"
    )
    assert result.action == "detect_spam_changed"
    assert store.get_detector("tenant-a", "group-a")["detect_spam"] == 0


def test_member_cannot_change_settings(service):
    commands, store = service
    result = commands.execute(
        ".gprotect none", "tenant-a", "group-a", "ordinary-member"
    )
    assert result.handled
    assert result.action == "unauthorized"
    assert store.get_group("tenant-a", "group-a")["protection_level"] == "standard"


def test_moderator_can_read_status_but_cannot_change_settings(service):
    commands, store = service
    store.set_role(
        "tenant-a", "group-a", "group-owner", "moderator-1", "moderator"
    )
    status = commands.execute(
        ".gstatus", "tenant-a", "group-a", "moderator-1"
    )
    change = commands.execute(
        ".glinks off", "tenant-a", "group-a", "moderator-1"
    )
    assert status.action == "group_status"
    assert change.action == "unauthorized"
    assert store.get_detector("tenant-a", "group-a")["detect_links"] == 1


def test_unregistered_group_fails_closed(service):
    commands, _ = service
    result = commands.execute(
        ".gstatus", "tenant-a", "unknown-group", "group-owner"
    )
    assert result.handled
    assert result.action == "group_not_provisioned"


def test_invalid_level_is_rejected_without_mutation(service):
    commands, store = service
    result = commands.execute(
        ".gprotect extreme", "tenant-a", "group-a", "group-owner"
    )
    assert result.action == "invalid"
    assert store.get_group("tenant-a", "group-a")["protection_level"] == "standard"
