import json
from line_guard import provision_cli


class FakeOkLine:
    instances = []
    profile_mid = "sample-mid"

    @classmethod
    def from_tokens_file(cls, path):
        instance = cls()
        instance.path = path
        instance.closed = False
        cls.instances.append(instance)
        return instance

    def get_profile(self):
        return {"mid": self.profile_mid, "displayName": "Test account"}

    def close(self):
        self.closed = True


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.payload


def test_provision_cli_requires_endpoint_and_token(monkeypatch, capsys):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("LINE_GUARD_PROVISION_TOKEN", raising=False)

    result = provision_cli.main(["--actor-id", "owner", "--bootstrap-owner"])

    assert result == 2
    assert "SUPABASE_URL and LINE_GUARD_PROVISION_TOKEN" in capsys.readouterr().err


def test_bootstrap_owner_uses_edge_function_and_does_not_print_token(
    monkeypatch, capsys
):
    captured = {}
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("LINE_GUARD_PROVISION_TOKEN", "do-not-print-this")

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["headers"] = dict(request.header_items())
        captured["body"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return FakeResponse({"status": "owner_initialized"})

    monkeypatch.setattr(provision_cli, "urlopen", fake_urlopen)

    result = provision_cli.main(["--actor-id", "owner-1", "--bootstrap-owner"])

    output = capsys.readouterr().out
    assert result == 0
    assert '"status": "owner_initialized"' in output
    assert "do-not-print-this" not in output
    assert captured["url"] == "https://project.supabase.co/functions/v1/provision-okline-account"
    assert captured["headers"]["X-provision-token"] == "do-not-print-this"
    assert captured["body"] == {"action": "bootstrap_owner", "actor_id": "owner-1"}


def test_register_account_sends_session_to_edge_function_without_service_key(
    monkeypatch, tmp_path, capsys
):
    session_file = tmp_path / "okline.json"
    session_data = {
        "accessToken": "sample-access-token",
        "refreshToken": "sample-refresh-token",
        "certificate": "sample-certificate",
        "mid": "sample-mid",
        "e2ee": {"mid": "sample-mid", "latestKeyId": 1, "keys": []},
    }
    session_file.write_text(json.dumps(session_data), encoding="utf-8")
    captured = {}
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("LINE_GUARD_PROVISION_TOKEN", "provision-token")
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    monkeypatch.delenv("LINE_GUARD_DATABASE_URL", raising=False)

    def fake_urlopen(request, timeout):
        captured["headers"] = dict(request.header_items())
        captured["body"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse({
            "status": "registered",
            "account_id": "account-1",
            "session_storage_key": "tenant-1/account-1/session.json",
        })

    monkeypatch.setattr(provision_cli, "OkLine", FakeOkLine)
    monkeypatch.setattr(provision_cli, "urlopen", fake_urlopen)

    result = provision_cli.main([
        "--actor-id", "owner-1",
        "--account-id", "account-1",
        "--tenant-id", "tenant-1",
        "--display-name", "Test account",
        "--session-file", str(session_file),
        "--module-id", "welcome",
    ])

    output = capsys.readouterr().out
    assert result == 0
    assert '"status": "registered"' in output
    assert FakeOkLine.instances[-1].path == str(session_file)
    assert FakeOkLine.instances[-1].closed is True
    assert captured["body"]["session"] == session_data
    assert captured["body"]["action"] == "register_account"
    assert captured["body"]["module_id"] == "welcome"
    assert captured["headers"]["X-provision-token"] == "provision-token"
    assert "SUPABASE_SECRET_KEY" not in captured["body"]
    assert "tokens" not in output


def test_register_requires_all_account_fields(monkeypatch, capsys):
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("LINE_GUARD_PROVISION_TOKEN", "token")

    result = provision_cli.main(["--actor-id", "owner"])

    assert result == 2
    assert "--account-id" in capsys.readouterr().err


def test_rejects_invalid_session_before_network_call(monkeypatch, tmp_path, capsys):
    session_file = tmp_path / "empty.json"
    session_file.write_text("[]", encoding="utf-8")
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("LINE_GUARD_PROVISION_TOKEN", "token")

    def unexpected_urlopen(*args, **kwargs):
        raise AssertionError("Network must not be called for invalid session data.")

    monkeypatch.setattr(provision_cli, "urlopen", unexpected_urlopen)

    result = provision_cli.main([
        "--actor-id", "owner",
        "--account-id", "account-1",
        "--tenant-id", "tenant-1",
        "--display-name", "Test account",
        "--session-file", str(session_file),
    ])

    assert result == 2
    assert "non-empty JSON object" in capsys.readouterr().err

def test_live_identity_mismatch_blocks_provisioning(monkeypatch, tmp_path, capsys):
    session_file = tmp_path / "okline.json"
    session_file.write_text(json.dumps({
        "accessToken": "sample-access-token",
        "refreshToken": "sample-refresh-token",
        "certificate": "sample-certificate",
        "mid": "sample-mid",
        "e2ee": {"mid": "sample-mid", "latestKeyId": 1, "keys": []},
    }), encoding="utf-8")
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("LINE_GUARD_PROVISION_TOKEN", "token")
    monkeypatch.setattr(provision_cli, "OkLine", FakeOkLine)
    FakeOkLine.profile_mid = "different-live-mid"

    def unexpected_urlopen(*args, **kwargs):
        raise AssertionError("Provisioning must not run when live identity mismatches.")

    monkeypatch.setattr(provision_cli, "urlopen", unexpected_urlopen)
    result = provision_cli.main([
        "--actor-id", "owner-1",
        "--account-id", "account-1",
        "--tenant-id", "tenant-1",
        "--display-name", "Test account",
        "--session-file", str(session_file),
    ])

    assert result == 1
    assert "does not match" in capsys.readouterr().err
    FakeOkLine.profile_mid = "sample-mid"

