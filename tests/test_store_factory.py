from line_guard.platform_store import PlatformStore
from line_guard.postgres_platform_store import PostgresPlatformStore
from line_guard.store_factory import create_platform_store


def test_factory_keeps_sqlite_as_local_default(tmp_path):
    store = create_platform_store(tmp_path / "local.sqlite3")
    assert isinstance(store, PlatformStore)


def test_factory_selects_postgres_when_connection_url_is_set(tmp_path):
    store = create_platform_store(
        tmp_path / "local.sqlite3",
        "postgresql://user:pass@localhost/database",
    )
    assert isinstance(store, PostgresPlatformStore)
