import json
import os
import pytest

from line_guard.session_storage import (
    SessionFileSync,
    SessionStorageError,
    SupabaseSessionObjectStore,
)


class FakeResponse:
    def __init__(self, content=b"ok"):
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self):
        return self.content


def test_supabase_store_upload_uses_private_server_credentials(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("line_guard.session_storage.urlopen", fake_urlopen)
    store = SupabaseSessionObjectStore(
        "https://project.supabase.co/",
        "server-secret",
        bucket="private-sessions",
    )

    store.upload_bytes("tenant-a/account-a/tokens.json", b'{"accessToken":"secret"}')

    request = captured["request"]
    assert request.full_url.endswith(
        "/storage/v1/object/private-sessions/tenant-a/account-a/tokens.json"
    )
    assert request.get_method() == "POST"
    assert request.get_header("X-upsert") == "true"
    assert request.get_header("Authorization") == "Bearer server-secret"
    assert request.data == b'{"accessToken":"secret"}'
    assert captured["timeout"] == 20.0


def test_supabase_store_download_writes_atomically_and_restricts_permissions(
    tmp_path, monkeypatch
):
    content = b'{"accessToken":"private"}'

    def fake_urlopen(request, timeout):
        assert request.get_method() == "GET"
        return FakeResponse(content)

    monkeypatch.setattr("line_guard.session_storage.urlopen", fake_urlopen)
    destination = tmp_path / "sessions" / "account.json"
    store = SupabaseSessionObjectStore(
        "https://project.supabase.co",
        "server-secret",
    )

    store.download("tenant/account.json", destination)

    assert destination.read_bytes() == content
    assert os.stat(destination).st_mode & 0o777 == 0o600
    assert not destination.with_name("account.json.download").exists()


def test_supabase_store_maps_missing_object_without_exposing_response(monkeypatch):
    from urllib.error import HTTPError

    def fake_urlopen(request, timeout):
        raise HTTPError(request.full_url, 404, "not found", {}, None)

    monkeypatch.setattr("line_guard.session_storage.urlopen", fake_urlopen)
    store = SupabaseSessionObjectStore(
        "https://project.supabase.co",
        "server-secret",
    )

    with pytest.raises(FileNotFoundError, match="session"):
        store.download_bytes("tenant/account.json")


def test_supabase_store_sanitizes_http_errors(monkeypatch):
    from urllib.error import HTTPError

    def fake_urlopen(request, timeout):
        raise HTTPError(request.full_url, 403, "forbidden", {}, None)

    monkeypatch.setattr("line_guard.session_storage.urlopen", fake_urlopen)
    store = SupabaseSessionObjectStore(
        "https://project.supabase.co",
        "server-secret",
    )

    with pytest.raises(SessionStorageError, match="HTTP 403") as error:
        store.upload_bytes("tenant/account.json", b"{}")

    assert "server-secret" not in str(error.value)


class FakeObjectStore:
    def __init__(self):
        self.uploads = []

    def download_bytes(self, key):
        raise NotImplementedError

    def upload_bytes(self, key, content):
        self.uploads.append((key, content))


def test_session_file_sync_uploads_only_valid_changed_json(tmp_path):
    path = tmp_path / "tokens.json"
    path.write_text(json.dumps({"accessToken": "initial"}), encoding="utf-8")
    store = FakeObjectStore()
    sync = SessionFileSync(store, "tenant/account/tokens.json", path)

    assert sync.sync_once() is False

    path.write_text(json.dumps({"accessToken": "rotated"}), encoding="utf-8")
    assert sync.sync_once() is True
    assert store.uploads == [
        ("tenant/account/tokens.json", b'{"accessToken": "rotated"}')
    ]
    assert sync.sync_once() is False


def test_session_file_sync_skips_invalid_or_unstable_json(tmp_path):
    path = tmp_path / "tokens.json"
    path.write_text("{", encoding="utf-8")
    store = FakeObjectStore()
    sync = SessionFileSync(store, "tenant/account/tokens.json", path)

    assert sync.sync_once() is False
    assert store.uploads == []


def test_initial_session_upload_accepts_non_empty_json_object(tmp_path, monkeypatch):
    path = tmp_path / "tokens.json"
    path.write_text(json.dumps({"accessToken": "initial"}), encoding="utf-8")
    store = SupabaseSessionObjectStore("https://project.supabase.co", "server-secret")
    uploaded = []
    monkeypatch.setattr(store, "upload_bytes", lambda key, data: uploaded.append((key, data)))

    store.upload_file("tenant/account/tokens.json", path)

    assert uploaded == [("tenant/account/tokens.json", path.read_bytes())]


@pytest.mark.parametrize("content", ["", "{", "[]", "null"])
def test_initial_session_upload_rejects_invalid_or_empty_json(
    tmp_path, monkeypatch, content
):
    path = tmp_path / "tokens.json"
    path.write_text(content, encoding="utf-8")
    store = SupabaseSessionObjectStore("https://project.supabase.co", "server-secret")
    monkeypatch.setattr(
        store, "upload_bytes", lambda key, data: pytest.fail("must not upload")
    )

    with pytest.raises(SessionStorageError, match="JSON|object"):
        store.upload_file("tenant/account/tokens.json", path)
