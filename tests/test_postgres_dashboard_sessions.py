from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest

from line_guard.postgres_platform_store import PostgresPlatformStore


@pytest.fixture
def store():
    return PostgresPlatformStore("postgresql://test:test@localhost/test")


def test_create_session_stores_only_token_hash(store):
    token = "session-token-" + ("x" * 40)
    expires = datetime.now(timezone.utc) + timedelta(hours=1)

    with patch.object(store, "_connect") as connect:
        db = MagicMock()
        connect.return_value.__enter__.return_value = db

        store.create_dashboard_session("line-user-1", token, expires)

        args = db.execute.call_args.args
        assert "INSERT INTO dashboard_sessions" in args[0]
        assert args[1][0] != token
        assert len(args[1][0]) == 64
        assert args[1][1] == "line-user-1"


def test_get_session_returns_active_session(store):
    token = "session-token-" + ("y" * 40)

    with patch.object(store, "_connect") as connect:
        db = MagicMock()
        connect.return_value.__enter__.return_value = db
        db.execute.return_value.fetchone.return_value = {
            "user_id": "line-user-1",
            "created_at": datetime.now(timezone.utc),
            "expires_at": datetime.now(timezone.utc) + timedelta(hours=1),
        }

        result = store.get_dashboard_session(token)

        assert result["user_id"] == "line-user-1"
        assert "token_hash" not in result


def test_get_session_returns_none_when_missing(store):
    with patch.object(store, "_connect") as connect:
        db = MagicMock()
        connect.return_value.__enter__.return_value = db
        db.execute.return_value.fetchone.return_value = None

        assert store.get_dashboard_session("x" * 40) is None


def test_revoke_session_returns_true_when_updated(store):
    with patch.object(store, "_connect") as connect:
        db = MagicMock()
        connect.return_value.__enter__.return_value = db
        db.execute.return_value.rowcount = 1

        assert store.revoke_dashboard_session("x" * 40)


def test_cleanup_returns_deleted_count(store):
    with patch.object(store, "_connect") as connect:
        db = MagicMock()
        connect.return_value.__enter__.return_value = db
        db.execute.return_value.rowcount = 3

        assert store.cleanup_expired_dashboard_sessions() == 3


def test_create_session_rejects_invalid_values(store):
    with pytest.raises(ValueError):
        store.create_dashboard_session(
            "", "x" * 40,
            datetime.now(timezone.utc) + timedelta(hours=1),
        )

    with pytest.raises(ValueError):
        store.create_dashboard_session(
            "line-user-1", "short",
            datetime.now(timezone.utc) + timedelta(hours=1),
        )

    with pytest.raises(ValueError):
        store.create_dashboard_session(
            "line-user-1", "x" * 40, datetime.now()
        )
