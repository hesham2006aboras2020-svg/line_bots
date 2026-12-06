
import sys
from types import SimpleNamespace

import pytest

from line_guard.platform_store import PlatformStore
from line_guard.workers.account_worker import run_account_worker


class FakeStopEvent:
    def is_set(self):
        return False


class FakeTransport:
    def __init__(self, status_code=200):
        self.status_code = status_code

    def _send(self, method, url, **kwargs):
        return SimpleNamespace(status_code=self.status_code)


class FakeAPI:
    instances = []
    sse_status_code = 200

    def __init__(self, path):
        self.path = path
        self.closed = False
        self.transport = FakeTransport(self.sse_status_code)
        self.__class__.instances.append(self)

    def get_profile(self):
        return {"mid": "line-mid-test"}

    @classmethod
    def from_tokens_file(cls, path):
        return cls(path)

    def close(self):
        self.closed = True


class FakeBot:
    instances = []

    def __init__(self, api):
        self.api = api
        self.handlers = []
        self.run_arguments = None
        self.__class__.instances.append(self)

    def on_message(self, handler):
        self.handlers.append(handler)

    def run(self, *, reconnect=True, keepalive=False):
        self.run_arguments = {"reconnect": reconnect, "keepalive": keepalive}
        response = self.api.transport._send(
            "GET",
            "https://line-chrome-gw.line-apps.com/api/operation/receive",
            stream=True,
        )
        if response.status_code != 200:
            raise RuntimeError(f"SSE open failed: HTTP {response.status_code}")


def prepare_database(tmp_path, monkeypatch, status="offline"):
    database_path = tmp_path / "platform.db"
    session_path = tmp_path / "account_a.json"

    store = PlatformStore(database_path)
    store.bootstrap_owner("owner_1")
    store.register_account(
        "owner_1",
        "account_a",
        "tenant_a",
        "Account A",
        str(session_path),
        external_account_ref="line-mid-test",
    )
    store.bind_group(
        "owner_1",
        "tenant_a",
        "group_a",
        "account_a",
    )

    if status != "offline":
        store.set_status("owner_1", "account_a", status)

    monkeypatch.setenv("LINE_GUARD_DB", str(database_path))
    monkeypatch.setenv("LINE_GUARD_OWNER_ID", "owner_1")
    return str(session_path)


def install_fake_okline(monkeypatch):
    FakeAPI.instances.clear()
    FakeBot.instances.clear()
    monkeypatch.setitem(
        sys.modules,
        "okline",
        SimpleNamespace(
            OkLine=FakeAPI,
            Bot=FakeBot,
            endpoints=SimpleNamespace(
                SPECIAL_ENDPOINTS={"operation.receive": "api/operation/receive"}
            ),
        ),
    )


def test_worker_loads_session_and_runs_bot(tmp_path, monkeypatch):
    session_path = prepare_database(tmp_path, monkeypatch)
    install_fake_okline(monkeypatch)

    run_account_worker(
        "account_a",
        session_path,
        FakeStopEvent(),
    )

    assert len(FakeAPI.instances) == 1
    assert FakeAPI.instances[0].path == session_path
    assert FakeAPI.instances[0].closed is True

    assert len(FakeBot.instances) == 1
    assert FakeBot.instances[0].run_arguments == {"reconnect": True, "keepalive": False}
    assert len(FakeBot.instances[0].handlers) == 1
    store = PlatformStore(tmp_path / "platform.db")
    assert store.get_account("owner_1", "account_a")["status"] == "online"



def test_worker_keeps_account_degraded_when_sse_open_fails(tmp_path, monkeypatch):
    session_path = prepare_database(tmp_path, monkeypatch)
    install_fake_okline(monkeypatch)
    FakeAPI.sse_status_code = 503

    try:
        with pytest.raises(RuntimeError, match="SSE open failed"):
            run_account_worker("account_a", session_path, FakeStopEvent())
        store = PlatformStore(tmp_path / "platform.db")
        assert store.get_account("owner_1", "account_a")["status"] == "degraded"
    finally:
        FakeAPI.sse_status_code = 200


def test_worker_rejects_live_identity_mismatch(tmp_path, monkeypatch):
    session_path = prepare_database(tmp_path, monkeypatch)
    install_fake_okline(monkeypatch)
    monkeypatch.setattr(
        FakeAPI,
        "get_profile",
        lambda self: {"mid": "different-line-account"},
    )

    with pytest.raises(RuntimeError, match="identity"):
        run_account_worker("account_a", session_path, FakeStopEvent())

def test_worker_rejects_mismatched_session_path(tmp_path, monkeypatch):
    prepare_database(tmp_path, monkeypatch)

    with pytest.raises(ValueError, match="does not match"):
        run_account_worker(
            "account_a",
            str(tmp_path / "wrong.json"),
            FakeStopEvent(),
        )


def test_worker_rejects_disabled_account(tmp_path, monkeypatch):
    session_path = prepare_database(
        tmp_path,
        monkeypatch,
        status="disabled",
    )

    with pytest.raises(PermissionError, match="Disabled"):
        run_account_worker(
            "account_a",
            session_path,
            FakeStopEvent(),
        )
