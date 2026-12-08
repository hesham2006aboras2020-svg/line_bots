import json

from line_guard import group_provision_cli


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.payload


def test_group_provision_requires_endpoint_and_token(monkeypatch, capsys):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("LINE_GUARD_PROVISION_TOKEN", raising=False)

    result = group_provision_cli.main([
        "--actor-id", "platform-owner",
        "--tenant-id", "tenant-1",
        "--group-id", "C-group-1",
        "--owner-user-id", "U-owner-1",
        "--account-id", "bot-1",
    ])

    assert result == 2
    assert "SUPABASE_URL and LINE_GUARD_PROVISION_TOKEN" in capsys.readouterr().err


def test_register_group_posts_only_group_metadata_and_hides_token(monkeypatch, capsys):
    captured = {}
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("LINE_GUARD_PROVISION_TOKEN", "secret-provision-token")

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["headers"] = dict(request.header_items())
        captured["body"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return FakeResponse({
            "status": "registered",
            "tenant_id": "tenant-1",
            "group_id": "C-group-1",
            "account_id": "bot-1",
            "owner_user_id": "U-owner-1",
        })

    monkeypatch.setattr(group_provision_cli, "urlopen", fake_urlopen)
    result = group_provision_cli.main([
        "--actor-id", "platform-owner",
        "--tenant-id", "tenant-1",
        "--group-id", "C-group-1",
        "--owner-user-id", "U-owner-1",
        "--account-id", "bot-1",
        "--group-name", "Test Group",
    ])

    output = capsys.readouterr().out
    assert result == 0
    assert '"status": "registered"' in output
    assert "secret-provision-token" not in output
    assert captured["url"] == "https://project.supabase.co/functions/v1/provision-line-group"
    assert captured["headers"]["X-provision-token"] == "secret-provision-token"
    assert captured["timeout"] == 30
    assert captured["body"] == {
        "action": "register_group",
        "actor_id": "platform-owner",
        "tenant_id": "tenant-1",
        "group_id": "C-group-1",
        "owner_user_id": "U-owner-1",
        "account_id": "bot-1",
        "group_name": "Test Group",
    }


def test_invalid_group_identifier_is_rejected_before_network(monkeypatch, capsys):
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("LINE_GUARD_PROVISION_TOKEN", "token")

    def unexpected_urlopen(*args, **kwargs):
        raise AssertionError("Network must not be called for invalid identifiers.")

    monkeypatch.setattr(group_provision_cli, "urlopen", unexpected_urlopen)
    result = group_provision_cli.main([
        "--actor-id", "platform-owner",
        "--tenant-id", "tenant-1",
        "--group-id", "invalid group id",
        "--owner-user-id", "U-owner-1",
        "--account-id", "bot-1",
    ])

    assert result == 2
    assert "--group-id" in capsys.readouterr().err


def test_group_name_length_is_limited(monkeypatch, capsys):
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("LINE_GUARD_PROVISION_TOKEN", "token")

    def unexpected_urlopen(*args, **kwargs):
        raise AssertionError("Network must not be called for invalid group names.")

    monkeypatch.setattr(group_provision_cli, "urlopen", unexpected_urlopen)
    result = group_provision_cli.main([
        "--actor-id", "platform-owner",
        "--tenant-id", "tenant-1",
        "--group-id", "C-group-1",
        "--owner-user-id", "U-owner-1",
        "--account-id", "bot-1",
        "--group-name", "x" * 121,
    ])

    assert result == 2
    assert "--group-name" in capsys.readouterr().err
