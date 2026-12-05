from line_guard import provision_cli


def test_provision_cli_requires_database_and_storage_credentials(monkeypatch, capsys):
    monkeypatch.delenv("LINE_GUARD_DATABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)

    result = provision_cli.main([
        "--actor-id", "owner",
        "--account-id", "account-1",
        "--tenant-id", "tenant-1",
        "--display-name", "Test account",
        "--session-file", "/tmp/session.json",
    ])

    assert result == 2
    assert "LINE_GUARD_DATABASE_URL" in capsys.readouterr().err


def test_provision_cli_uses_env_credentials_and_prints_non_secret_result(
    monkeypatch, capsys
):
    captured = {}
    monkeypatch.setenv("LINE_GUARD_DATABASE_URL", "postgresql://db.example/test")
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "do-not-print-this")
    monkeypatch.setenv("SUPABASE_SESSION_BUCKET", "private-sessions")

    class FakeSessionStore:
        def __init__(self, project_url, secret_key, bucket):
            captured["storage_config"] = (project_url, secret_key, bucket)

    monkeypatch.setattr(
        provision_cli,
        "create_platform_store",
        lambda path, url: captured.setdefault("database", (path, url)),
    )
    monkeypatch.setattr(provision_cli, "SupabaseSessionObjectStore", FakeSessionStore)

    def fake_provision(**kwargs):
        captured["provision"] = kwargs
        return "tenant-1/account-1/session.json"

    monkeypatch.setattr(provision_cli, "provision_okline_account", fake_provision)

    result = provision_cli.main([
        "--actor-id", "owner",
        "--account-id", "account-1",
        "--tenant-id", "tenant-1",
        "--display-name", "Test account",
        "--session-file", "/tmp/session.json",
    ])

    output = capsys.readouterr().out
    assert result == 0
    assert '"status": "registered"' in output
    assert "do-not-print-this" not in output
    assert captured["storage_config"] == (
        "https://project.supabase.co",
        "do-not-print-this",
        "private-sessions",
    )
    assert captured["provision"]["session_path"] == "/tmp/session.json"
