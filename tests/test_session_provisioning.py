import pytest

from line_guard.session_provisioning import provision_okline_account


class FakeSessionStore:
    def __init__(self, events, fail=False):
        self.events = events
        self.fail = fail

    def upload_file(self, key, source):
        self.events.append(("upload", key, str(source)))
        if self.fail:
            raise RuntimeError("upload failed")


class FakeAccountStore:
    def __init__(self, events):
        self.events = events
        self.registered = None

    def register_account(self, **kwargs):
        self.events.append(("register", kwargs["session_storage_key"]))
        self.registered = kwargs


def test_provision_uploads_before_registering_account(tmp_path):
    session = tmp_path / "okline.json"
    session.write_text('{"tokens": ["test"]}', encoding="utf-8")
    events = []
    accounts = FakeAccountStore(events)

    key = provision_okline_account(
        store=accounts,
        session_store=FakeSessionStore(events),
        actor_id="owner",
        account_id="account-1",
        tenant_id="tenant-1",
        display_name="Test account",
        session_path=session,
    )

    assert key == "tenant-1/account-1/session.json"
    assert [event[0] for event in events] == ["upload", "register"]
    assert accounts.registered["session_storage_key"] == key
    assert accounts.registered["session_path"] == str(session.resolve())


def test_upload_failure_does_not_register_account(tmp_path):
    session = tmp_path / "okline.json"
    session.write_text('{"tokens": ["test"]}', encoding="utf-8")
    events = []
    accounts = FakeAccountStore(events)

    with pytest.raises(RuntimeError, match="upload failed"):
        provision_okline_account(
            store=accounts,
            session_store=FakeSessionStore(events, fail=True),
            actor_id="owner",
            account_id="account-1",
            tenant_id="tenant-1",
            display_name="Test account",
            session_path=session,
        )

    assert accounts.registered is None
    assert [event[0] for event in events] == ["upload"]


def test_rejects_path_like_account_identifiers_before_upload(tmp_path):
    session = tmp_path / "okline.json"
    session.write_text('{"tokens": ["test"]}', encoding="utf-8")
    events = []

    with pytest.raises(ValueError, match="Account ID"):
        provision_okline_account(
            store=FakeAccountStore(events),
            session_store=FakeSessionStore(events),
            actor_id="owner",
            account_id="../other",
            tenant_id="tenant-1",
            display_name="Test account",
            session_path=session,
        )

    assert events == []


def test_missing_session_file_does_not_register_account(tmp_path):
    events = []
    accounts = FakeAccountStore(events)

    with pytest.raises(FileNotFoundError):
        provision_okline_account(
            store=accounts,
            session_store=FakeSessionStore(events),
            actor_id="owner",
            account_id="account-1",
            tenant_id="tenant-1",
            display_name="Test account",
            session_path=tmp_path / "missing.json",
        )

    assert accounts.registered is None
    assert events == []
