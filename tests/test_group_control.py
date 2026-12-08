import pytest

from line_guard.group_control import GroupControlStore
from line_guard.platform_store import PlatformStore


@pytest.fixture
def controls(tmp_path):
    platform = PlatformStore(tmp_path / "platform.sqlite3")
    platform.bootstrap_owner("platform-owner")
    control = GroupControlStore(platform)
    control.register_group(
        "platform-owner", "tenant-a", "group-a", "group-owner", "Test Group"
    )
    return control


def test_group_owner_and_moderator_roles(controls):
    assert controls.get_role("tenant-a", "group-a", "group-owner") == "owner"
    controls.set_role("tenant-a", "group-a", "group-owner", "mod-1", "moderator")
    assert controls.get_role("tenant-a", "group-a", "mod-1") == "moderator"
    with pytest.raises(PermissionError):
        controls.set_role("tenant-a", "group-a", "mod-1", "user-2", "admin")


def test_protection_and_detector_settings(controls):
    controls.set_protection_level("tenant-a", "group-a", "group-owner", "maximum")
    assert controls.get_group("tenant-a", "group-a")["protection_level"] == "maximum"
    controls.update_detector(
        "tenant-a", "group-a", "group-owner",
        detect_spam=False, duplicate_limit=8, time_window_seconds=20,
    )
    detector = controls.get_detector("tenant-a", "group-a")
    assert detector["detect_spam"] == 0
    assert detector["duplicate_limit"] == 8
    with pytest.raises(ValueError):
        controls.update_detector(
            "tenant-a", "group-a", "group-owner", duplicate_limit=0
        )


def test_subscription_and_card_ownership(controls):
    controls.set_subscription(
        "tenant-a", "group-a", "group-owner", "member-1", "pro"
    )
    assert controls.has_active_subscription("tenant-a", "group-a", "member-1")
    card = controls.create_card(
        "tenant-a", "group-a", "group-owner", "member-1"
    )
    assert controls.verify_card("tenant-a", "group-a", card, "member-1")
    assert not controls.verify_card("tenant-a", "group-a", card, "member-2")
    controls.revoke_card("tenant-a", "group-a", "group-owner", card)
    assert not controls.verify_card("tenant-a", "group-a", card, "member-1")


def test_blacklist_and_protected_bot_exemption(controls):
    controls.set_role("tenant-a", "group-a", "group-owner", "mod-1", "moderator")
    controls.add_blacklist(
        "tenant-a", "group-a", "mod-1", "bad-user", "Repeated spam"
    )
    assert controls.is_blacklisted("tenant-a", "group-a", "bad-user")
    assert controls.remove_blacklist(
        "tenant-a", "group-a", "mod-1", "bad-user"
    )
    assert not controls.is_blacklisted("tenant-a", "group-a", "bad-user")

    controls.register_protected_bot(
        "tenant-a", "group-a", "group-owner", "bot-mid-1"
    )
    assert controls.is_protected_bot("tenant-a", "group-a", "bot-mid-1")


def test_audit_log_is_group_scoped(controls):
    controls.log_action(
        "tenant-a", "group-a", "group-owner", "protection_changed",
        details="maximum",
    )
    rows = controls.get_audit_logs("tenant-a", "group-a")
    assert len(rows) == 1
    assert rows[0]["action"] == "protection_changed"

def test_panel_access_and_invite_link_permissions(controls):
    controls.set_invite_link("tenant-a", "group-a", "group-owner", True)
    assert controls.get_group("tenant-a", "group-a")["invite_link_open"] in (1, True)
    controls.set_role("tenant-a", "group-a", "group-owner", "moderator-1", "moderator")
    assert controls.has_permission("tenant-a", "group-a", "moderator-1", "view_panel")
    assert not controls.has_permission("tenant-a", "group-a", "moderator-1", "manage_settings")
    card = controls.create_card(
        "tenant-a", "group-a", "group-owner", "subscriber-1"
    )
    assert controls.can_open_panel(
        "tenant-a", "group-a", "subscriber-1", card
    )
    assert not controls.can_open_panel(
        "tenant-a", "group-a", "other-user", card
    )
    with pytest.raises(PermissionError):
        controls.set_invite_link(
            "tenant-a", "group-a", "moderator-1", False
        )
